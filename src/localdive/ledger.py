"""Time every stage of a task with one monotonic clock and keep the spans in the action log.

Instrumentation only. Nothing here changes when or how a stage runs. A span is one stage of one
task. They go to the JSONL action log when the task ends, one line each, with kind "span". Clock
zero is the end of the user's speech for a spoken request and the moment the request arrived for
a typed or API one. Set ledger = false in the configuration to record and write nothing.
"""

import contextvars
import json
import math
import os
import threading
import time
from collections import deque
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
"""Written as "v" on every record. A file from before the ledger has none and still loads."""

STAGES = (
    "speech_end",
    "endpoint_wait",
    "stt_final",
    "route",
    "capture",
    "a11y_read",
    "ground",
    "decide",
    "confirm_wait",
    "pointer_glide",
    "input_dispatch",
    "settle_wait",
    "proof_wait",
    "task_total",
)
_KEPT = 5000
_STALE_HEARD = 30.0
_TIMING = ("prompt_eval_count", "prompt_eval_duration", "eval_duration", "load_duration")
_CAPTURES = frozenset({"capture", "capture_at"})
_INPUTS = frozenset({"click", "type_text", "press_keys", "scroll", "drag"})


@dataclass(frozen=True)
class Origin:
    """Where clock zero of a request is. The voice fields are set for a spoken request."""

    zero: float
    kind: str = "api"
    endpoint_wait: float | None = None
    stt_final: float | None = None
    stt_start: float | None = None


class _Open:
    """A span that has started."""

    __slots__ = ("name", "start", "fields", "task", "thread")

    def __init__(self, name: str, start: float, fields: dict[str, Any], task: str, thread: int):
        self.name, self.start, self.fields, self.task, self.thread = (
            name,
            start,
            fields,
            task,
            thread,
        )


class _Scope:
    """The context manager of one span. Fields can be added while it runs."""

    __slots__ = ("_ledger", "_open")

    def __init__(self, ledger: "Ledger", opened: _Open | None) -> None:
        self._ledger, self._open = ledger, opened

    def set(self, **fields: Any) -> None:
        if self._open is not None:
            self._open.fields.update(fields)

    def __enter__(self) -> "_Scope":
        return self

    def __exit__(self, *exc: object) -> None:
        self._ledger.stop(self._open)


class Ledger:
    def __init__(
        self,
        *,
        clock: Callable[[], float] | None = None,
        wall: Callable[[], float] = time.time,
        path: Path | None = None,
        enabled: bool = True,
    ) -> None:
        # The default reads time.monotonic at call time, so a test can replace it.
        self._clock = clock or (lambda: time.monotonic())
        self._wall = wall
        self.path = path
        self.enabled = enabled
        self._lock = threading.RLock()
        # The open spans live in the context, so a call that the kill switch runs on a thread of
        # its own still adds its model timing to the span of its caller.
        self._stack: contextvars.ContextVar[tuple[_Open, ...]] = contextvars.ContextVar(
            "ledger_spans", default=()
        )
        self._task: str | None = None
        self._depth = 0
        self._zero = 0.0
        self._counts: dict[str, int] = {}
        self._origin = Origin(0.0)
        self._lines: list[dict[str, Any]] = []
        self._next = 0
        self._heard: tuple[Origin, float] | None = None
        self.recent: deque[dict[str, Any]] = deque(maxlen=_KEPT)

    def configure(self, *, enabled: bool, path: Path | None) -> None:
        with self._lock:
            self.enabled, self.path = enabled, path

    @property
    def active(self) -> bool:
        return self.enabled and self._task is not None

    # Tasks

    @contextmanager
    def task(self, origin: Origin | None = None) -> Iterator[str | None]:
        """One task. A task inside a task joins it, so the outermost one owns task_total."""
        if not self.enabled:
            yield None
            return
        with self._lock:
            self._depth += 1
            if self._depth == 1:
                now = self._clock()
                self._next += 1
                stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime(self._wall()))
                # The process id keeps the tasks of two processes that share a log apart.
                self._task = f"{stamp}-{os.getpid()}-{self._next}"
                self._zero = origin.zero if origin is not None else now
                self._counts, self._lines = {}, []
                self._origin = origin or Origin(now)
                self._begin_voice(self._origin, now)
            name = self._task
        try:
            yield name
        finally:
            done = None
            with self._lock:
                self._depth -= 1
                if self._depth == 0 and self._task is not None:
                    done = self._finish()
            # The disk write is outside the lock, so other threads do not wait for it.
            if done is not None:
                _write(*done)

    def _begin_voice(self, origin: Origin, now: float) -> None:
        if origin.kind != "spoken":
            return
        self._emit("speech_end", origin.zero, 0.0, {})
        if origin.endpoint_wait is not None:
            self._emit("endpoint_wait", origin.zero, origin.endpoint_wait, {})
        if origin.stt_final is not None:
            start = origin.stt_start if origin.stt_start is not None else origin.zero
            self._emit("stt_final", start, origin.stt_final, {})

    def _finish(self) -> tuple[list[dict[str, Any]], Path] | None:
        """End the task. Returns the lines to write and where, if there is a log."""
        if not self.enabled:
            # The flag can be turned off inside a task, when the first call builds the runtime.
            self._task, self._lines = None, []
            return None
        end = self._clock()
        self._emit("task_total", self._zero, end - self._zero, {"origin": self._origin.kind})
        lines, path = self._lines, self.path
        self._task, self._lines = None, []
        self.recent.extend(lines)
        return None if path is None else (lines, path)

    # Spans

    def start(self, name: str, **fields: Any) -> _Open | None:
        if not self.enabled or self._task is None:
            return None
        opened = _Open(name, self._clock(), dict(fields), self._task, threading.get_ident())
        self._stack.set((*self._stack.get(), opened))
        return opened

    def stop(self, opened: _Open | None, **fields: Any) -> None:
        if opened is None:
            return
        end = self._clock()
        stack = self._stack.get()
        if opened in stack:
            self._stack.set(tuple(item for item in stack if item is not opened))
        with self._lock:
            # A span that outlived its task has nowhere to go.
            if self._task != opened.task:
                return
            self._emit(opened.name, opened.start, end - opened.start, {**opened.fields, **fields})

    def span(self, name: str, **fields: Any) -> _Scope:
        return _Scope(self, self.start(name, **fields))

    def mark(self, name: str, **fields: Any) -> None:
        """A point in time, as a span without length."""
        if self.enabled and self._task is not None:
            with self._lock:
                self._emit(name, self._clock(), 0.0, fields)

    def note(self, **fields: Any) -> None:
        """Add to the innermost span that this context has open. Numbers add up over calls."""
        stack = self._stack.get()
        if stack:
            _merge(stack[-1].fields, fields)

    def _emit(self, name: str, start: float, dur: float, fields: dict[str, Any]) -> None:
        if self._task is None or not self.enabled:
            return
        number = self._counts[name] = self._counts.get(name, 0) + 1
        line = {
            "v": SCHEMA_VERSION,
            "kind": "span",
            "task": self._task,
            "name": name,
            "t": round(start - self._zero, 6),
            "dur": round(max(dur, 0.0), 6),
            "n": number,
        }
        # A field of a stage never replaces one of the keys that every span has.
        self._lines.append({**line, **{k: v for k, v in fields.items() if k not in line}})

    # What the microphone heard, kept until the request that it became is made

    def heard(self, origin: Origin) -> None:
        if self.enabled:
            with self._lock:
                self._heard = origin, self._clock()

    def take_heard(self) -> Origin | None:
        """The speech that the last transcript came from, once. None when it is not recent."""
        with self._lock:
            heard, self._heard = self._heard, None
        if heard is None or self._clock() - heard[1] > _STALE_HEARD:
            return None
        return heard[0]

    def now(self) -> float:
        return self._clock()


def _write(lines: list[dict[str, Any]], path: Path) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        text = "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(text)
    except OSError:
        # A log that cannot be written must not stop the task.
        pass


def _merge(target: dict[str, Any], fields: dict[str, Any]) -> None:
    for key, value in fields.items():
        old = target.get(key)
        if isinstance(value, dict):
            if not isinstance(old, dict):
                old = target[key] = {}
            _merge(old, value)
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            target[key] = (old if isinstance(old, (int, float)) else 0) + value
        else:
            target[key] = value


default = Ledger()


def configure(config: dict[str, Any], path: Path | None) -> None:
    default.configure(enabled=bool(config.get("ledger", True)), path=path)


def task(origin: Origin | None = None) -> Any:
    return default.task(origin)


def span(name: str, **fields: Any) -> _Scope:
    return default.span(name, **fields)


def start(name: str, **fields: Any) -> _Open | None:
    return default.start(name, **fields)


def stop(opened: _Open | None, **fields: Any) -> None:
    default.stop(opened, **fields)


def mark(name: str, **fields: Any) -> None:
    default.mark(name, **fields)


def note(**fields: Any) -> None:
    default.note(**fields)


def note_ollama(data: Any) -> None:
    """Keep the timing that Ollama reports and that was dropped before."""
    if isinstance(data, dict):
        default.note(**{key: data[key] for key in _TIMING if isinstance(data.get(key), int)})


def note_usage(data: Any) -> None:
    """Keep the usage and timing of an OpenAI-compatible reply, as the server wrote them."""
    if isinstance(data, dict):
        default.note(**{key: data[key] for key in ("usage", "timings") if key in data})


# Timing wrappers for objects that are used in many places


class TimedScreen:
    """A screen that records every capture. Everything else goes to the screen itself."""

    def __init__(self, screen: Any) -> None:
        self.wrapped = screen

    def __getattr__(self, name: str) -> Any:
        # Only what the screen has is offered, so getattr(screen, "capture_at", None) still works.
        member = getattr(self.wrapped, name)
        if name not in _CAPTURES or not callable(member):
            return member

        def timed(*args: Any, **kwargs: Any) -> Any:
            with default.span("capture"):
                return member(*args, **kwargs)

        return timed

    def __setattr__(self, name: str, value: Any) -> None:
        if name == "wrapped":
            object.__setattr__(self, name, value)
        else:
            setattr(self.wrapped, name, value)


def timed_screen(screen: Any) -> Any:
    return screen if isinstance(screen, TimedScreen) else TimedScreen(screen)


class TimedActuator:
    """An actuator that records the time of every input and every move of the pointer."""

    def __init__(self, actuator: Any) -> None:
        self.wrapped = actuator

    def move(self, *args: Any, **kwargs: Any) -> Any:
        with default.span("pointer_glide", via="cursor"):
            return self.wrapped.move(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        member = getattr(self.wrapped, name)
        if name not in _INPUTS or not callable(member):
            return member

        def timed(*args: Any, **kwargs: Any) -> Any:
            with default.span("input_dispatch", input=name):
                return member(*args, **kwargs)

        return timed

    def __setattr__(self, name: str, value: Any) -> None:
        if name == "wrapped":
            object.__setattr__(self, name, value)
        else:
            setattr(self.wrapped, name, value)


def timed_actuator(actuator: Any) -> Any:
    return actuator if isinstance(actuator, TimedActuator) else TimedActuator(actuator)


# Reading the log and summing it up


def percentile(values: Sequence[float], fraction: float) -> float | None:
    """The value at a fraction (0 to 1) of the sorted values, between neighbours. None if empty."""
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * min(max(fraction, 0.0), 1.0)
    low = math.floor(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def load(path: Path) -> list[dict[str, Any]]:
    """The spans of a log. Lines of actions, lines that are not JSON and unknown fields are fine.

    A span of a newer schema version is skipped, because its fields may mean something else.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    spans: list[dict[str, Any]] = []
    for line in text.splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if (
            isinstance(record, dict)
            and record.get("kind") == "span"
            and "name" in record
            and record.get("v", SCHEMA_VERSION) == SCHEMA_VERSION
        ):
            spans.append(record)
    return spans


def _union(spans: Iterable[dict[str, Any]]) -> float:
    total, end = 0.0, -math.inf
    for item in sorted(spans, key=lambda item: item["t"]):
        begin, finish = item["t"], item["t"] + item["dur"]
        if finish <= end:
            continue
        total += finish - max(begin, end)
        end = finish
    return total


def derive(spans: Sequence[dict[str, Any]]) -> dict[str, float | None]:
    """The numbers of one task. Time that the user took to answer a question is left out."""
    waits = [item for item in spans if item["name"] == "confirm_wait"]

    def net(point: float) -> float:
        waited = sum(min(w["t"] + w["dur"], point) - w["t"] for w in waits if w["t"] < point)
        return float(point - waited)

    def first(names: tuple[str, ...]) -> float | None:
        starts = [item["t"] for item in spans if item["name"] in names]
        return net(min(starts)) if starts else None

    proven = [
        item["t"] + item["dur"]
        for item in spans
        if item["name"] == "proof_wait" and item.get("ok") and item.get("act") == "click"
    ]
    total = next((item["dur"] for item in spans if item["name"] == "task_total"), None)

    def count(name: str) -> int:
        return sum(item["name"] == name for item in spans)

    actions = count("input_dispatch")
    active = None if total is None else total - sum(w["dur"] for w in waits)
    model = _union(item for item in spans if item["name"] in {"decide", "ground"})
    return {
        "speech_end_to_first_command": first(("pointer_glide", "input_dispatch")),
        "speech_end_to_proven_click": net(min(proven)) if proven else None,
        "captures_per_action": count("capture") / actions if actions else None,
        "decider_calls": float(count("decide")),
        "non_model_share": 1 - model / active if active else None,
        "active_seconds": active,
    }


def _stage_table(spans: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    by_name: dict[str, list[float]] = {}
    for item in spans:
        by_name.setdefault(item["name"], []).append(float(item["dur"]))
    order = {name: index for index, name in enumerate(STAGES)}
    return {
        name: {
            "count": len(values),
            "p50": percentile(values, 0.5),
            "p95": percentile(values, 0.95),
            "total": sum(values),
        }
        for name, values in sorted(by_name.items(), key=lambda pair: order.get(pair[0], 99))
    }


def summarize(spans: Iterable[dict[str, Any]], last: int = 0) -> dict[str, Any]:
    """Per task and over all tasks: count, p50 and p95 of every stage, and the derived numbers.

    last keeps only the newest tasks in the per-task list, 0 keeps them all. The overall table
    always covers every task in the input.
    """
    tasks: dict[str, list[dict[str, Any]]] = {}
    for item in spans:
        tasks.setdefault(str(item.get("task")), []).append(item)
    kept = list(tasks.items())[-last:] if last else list(tasks.items())
    return {
        "schema": SCHEMA_VERSION,
        "tasks": [
            {"task": name, "stages": _stage_table(items), "derived": derive(items)}
            for name, items in kept
        ],
        "overall": {
            "count": len(tasks),
            "stages": _stage_table(item for items in tasks.values() for item in items),
        },
    }


def render(summary: dict[str, Any]) -> list[str]:
    """The summary as plain lines, times in milliseconds."""

    def ms(value: float | None) -> str:
        return "-" if value is None else f"{value * 1000:.0f}"

    def table(stages: dict[str, dict[str, Any]]) -> list[str]:
        lines = [f"  {'stage':<15}{'count':>6}{'p50 ms':>9}{'p95 ms':>9}"]
        for name, row in stages.items():
            lines.append(f"  {name:<15}{row['count']:>6}{ms(row['p50']):>9}{ms(row['p95']):>9}")
        return lines

    if not summary["tasks"]:
        return ["No timed tasks yet. Run a task, then run this again."]
    lines = []
    for entry in summary["tasks"]:
        lines.append(f"Task {entry['task']}")
        lines.extend(table(entry["stages"]))
        derived = entry["derived"]
        for key in ("speech_end_to_first_command", "speech_end_to_proven_click"):
            lines.append(f"  {key}: {ms(derived[key])} ms")
        share, per = derived["non_model_share"], derived["captures_per_action"]
        lines.append(f"  non_model_share: {'-' if share is None else f'{share:.0%}'}")
        lines.append(f"  captures_per_action: {'-' if per is None else f'{per:.1f}'}")
        lines.append(f"  decider_calls: {derived['decider_calls']:.0f}")
        lines.append("")
    overall = summary["overall"]
    lines.append(f"All {overall['count']} tasks")
    lines.extend(table(overall["stages"]))
    return lines
