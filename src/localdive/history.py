"""Keep one line per finished task, so that a later task knows what came before.

Off unless task_history is set. The file stays on this machine, and its lines reach only the models
that run here.
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from platformdirs import user_data_dir

from localdive.events import EventBus
from localdive.report import TextFilter

RECENT = 3
_CLIP = 160
"""Characters of a past goal or summary. Small models lose the new request in a long record."""
_TAIL = 64 * 1024


@dataclass(frozen=True)
class PastRuns:
    """The past tasks as each model may see them: empty for a model that runs elsewhere."""

    brain: str = ""
    decider: str = ""


NO_PAST = PastRuns()


def history_path() -> Path:
    return Path(user_data_dir("localdive")) / "history.jsonl"


def visible_to(model: object, past: str) -> str:
    """past when the model says that it runs on this machine. A model that cannot say gets none."""
    if not past or model is None:
        return ""
    runs_here = getattr(getattr(model, "client", model), "runs_here", None)
    return past if callable(runs_here) and runs_here() else ""


class Task:
    """One running task. result is what became of it, set by the caller before the task ends."""

    def __init__(self) -> None:
        self.result: dict[str, Any] | None = None


@contextmanager
def recorded_task(
    bus: EventBus, goal: str, mode: str, config: dict[str, Any]
) -> Iterator[Task]:
    """Write the task as one line when the block ends.

    It waits until then because typed text is known only by then, and it must not be written.
    """
    task = Task()
    if not config.get("task_history") or config.get("dry_run"):
        yield task
        return
    text = TextFilter(goal, config)
    end = text.attach(bus)
    try:
        yield task
    finally:
        end()
        if task.result is not None:
            _append(
                history_path(),
                {
                    "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "mode": mode,
                    "goal": text.clean(goal),
                    "ok": bool(task.result.get("ok")),
                    "code": str(task.result.get("code") or ""),
                    "summary": text.clean(str(task.result.get("summary") or "")),
                },
            )


def _append(path: Path, record: dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass  # A read-only home must not stop the task.


def read_tasks(limit: int, path: Path | None = None) -> list[dict[str, Any]]:
    """The last tasks, oldest first. A missing file or a damaged line is skipped."""
    try:
        with (path or history_path()).open("rb") as handle:
            start = max(0, handle.seek(0, 2) - _TAIL)
            handle.seek(start)
            lines = handle.read().split(b"\n")
    except OSError:
        return []
    if start:
        lines = lines[1:]  # The first one is cut in two.
    tasks: list[dict[str, Any]] = []
    for line in reversed(lines):
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if isinstance(record, dict) and record.get("goal"):
            tasks.append(record)
            if len(tasks) == limit:
                break
    return tasks[::-1]


def describe(task: dict[str, Any]) -> str:
    """One past task as one line."""
    when = str(task.get("time", ""))[:16].replace("T", " ")
    outcome = "done" if task.get("ok") else f"not done ({task.get('code') or 'failed'})"
    if task.get("mode") == "show":
        outcome = f"only shown, {outcome}"
    line = f"{when} UTC: \"{_clip(task.get('goal', ''))}\" -> {outcome}"
    summary = _clip(task.get("summary", ""))
    return f"{line}: {summary}" if summary else line


def recent_text(config: dict[str, Any]) -> str:
    """The last tasks for a model, oldest first. Empty while task history is off."""
    if not config.get("task_history"):
        return ""
    return "\n".join(describe(task) for task in read_tasks(RECENT))


def clear() -> bool:
    """Delete the history. Returns whether there was one."""
    try:
        history_path().unlink()
    except FileNotFoundError:
        return False
    return True


def _clip(value: object) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= _CLIP else text[: _CLIP - 3].rstrip() + "..."
