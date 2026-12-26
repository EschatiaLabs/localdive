from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest

from fake_desktop import Clock, Control, Desktop, Pane
from localdive import api, ledger
from localdive.agent.commands import parse
from localdive.agent.decision import DecisionLoop
from localdive.agent.executor import Executor
from localdive.decide.types import Decision, FieldResult
from localdive.ledger import STAGES, Ledger, Origin
from localdive.providers.ollama import OllamaBrain
from localdive.providers.openai_compat import OpenAICompatBrain
from localdive.voice.listener import Sentences

LOADED = {"models": [{"name": "m:latest", "context_length": 8192}]}


class Ticks:
    """A clock that moves only when the test says so."""

    def __init__(self, now: float = 100.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def tick(self, seconds: float) -> None:
        self.now += seconds


def made(tmp_path: Path, **options: Any) -> tuple[Ledger, Ticks, Path]:
    clock = Ticks()
    path = tmp_path / "actions.jsonl"
    return Ledger(clock=clock, wall=lambda: 0.0, path=path, **options), clock, path


def spans_of(path: Path) -> list[dict[str, Any]]:
    return ledger.load(path)


# Every span type


@pytest.mark.parametrize("name", [stage for stage in STAGES if stage not in {"task_total"}])
def test_a_span_has_its_start_its_length_and_its_number(tmp_path: Path, name: str) -> None:
    led, clock, path = made(tmp_path)
    with led.task():
        clock.tick(0.5)
        with led.span(name, tag="x"):
            clock.tick(0.25)
        clock.tick(0.1)
        with led.span(name):
            clock.tick(0.5)
    mine = [item for item in spans_of(path) if item["name"] == name]
    assert [(item["t"], item["dur"], item["n"]) for item in mine] == [
        (0.5, 0.25, 1),
        (0.85, 0.5, 2),
    ]
    assert mine[0]["tag"] == "x"
    assert {item["v"] for item in mine} == {ledger.SCHEMA_VERSION}


def test_task_total_covers_the_task_and_every_span_names_its_task(tmp_path: Path) -> None:
    led, clock, path = made(tmp_path)
    with led.task():
        clock.tick(1.5)
        led.mark("capture")
    with led.task():
        clock.tick(2)
    spans = spans_of(path)
    totals = [item for item in spans if item["name"] == "task_total"]
    assert [(item["t"], item["dur"]) for item in totals] == [(0, 1.5), (0, 2)]
    assert len({item["task"] for item in spans}) == 2


def test_a_spoken_request_has_its_clock_zero_at_the_end_of_the_speech(tmp_path: Path) -> None:
    led, clock, path = made(tmp_path)
    origin = Origin(zero=99.0, kind="spoken", endpoint_wait=0.5, stt_final=0.25, stt_start=99.25)
    with led.task(origin):
        clock.tick(0.5)
    got = {item["name"]: (item["t"], item["dur"]) for item in spans_of(path)}
    assert got["speech_end"] == (0, 0)
    assert got["endpoint_wait"] == (0, 0.5)
    assert got["stt_final"] == (0.25, 0.25)
    assert got["task_total"] == (0, 1.5)


def test_a_typed_request_has_its_clock_zero_when_it_arrived(tmp_path: Path) -> None:
    led, clock, path = made(tmp_path)
    arrived = Origin(clock(), "typed")
    clock.tick(0.25)
    with led.task(arrived):
        clock.tick(0.25)
    names = [item["name"] for item in spans_of(path)]
    assert names == ["task_total"]
    assert spans_of(path)[0]["dur"] == 0.5


def test_a_task_inside_a_task_joins_it(tmp_path: Path) -> None:
    led, clock, path = made(tmp_path)
    with led.task():
        with led.task():
            clock.tick(1)
        clock.tick(1)
    totals = [item for item in spans_of(path) if item["name"] == "task_total"]
    assert [item["dur"] for item in totals] == [2]


def test_a_span_outside_a_task_is_dropped(tmp_path: Path) -> None:
    led, _, path = made(tmp_path)
    with led.span("capture"):
        pass
    led.mark("capture")
    assert not path.exists()
    assert not led.recent


def test_notes_go_to_the_innermost_open_span_and_numbers_add_up(tmp_path: Path) -> None:
    led, clock, path = made(tmp_path)
    with led.task(), led.span("decide", tag="action"):
        led.note(prompt_eval_count=10, usage={"total_tokens": 5})
        with led.span("capture"):
            led.note(inner=1)
        led.note(prompt_eval_count=2, usage={"total_tokens": 3})
        clock.tick(1)
    decide = next(item for item in spans_of(path) if item["name"] == "decide")
    assert decide["prompt_eval_count"] == 12
    assert decide["usage"] == {"total_tokens": 8}
    assert "inner" not in decide
    led.note(lost=1)  # No span is open: nothing happens.


def test_spans_of_other_threads_join_the_task(tmp_path: Path) -> None:
    import threading

    led, clock, path = made(tmp_path)

    def glide() -> None:
        with led.span("pointer_glide"):
            clock.tick(0.5)

    with led.task():
        thread = threading.Thread(target=glide)
        thread.start()
        thread.join()
    assert [item["name"] for item in spans_of(path)] == ["pointer_glide", "task_total"]


def test_model_timing_from_a_call_under_the_kill_switch_reaches_the_open_span(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from localdive.safety.killswitch import KillSwitch

    led, _, path = made(tmp_path)
    monkeypatch.setattr(ledger, "default", led)

    def model() -> str:
        # The kill switch runs this on a thread of its own.
        ledger.note_ollama({"prompt_eval_count": 7, "eval_duration": 3})
        return "answer"

    with led.task(), led.span("decide", tag="action"):
        assert KillSwitch().during(model) == "answer"
        with led.span("ground"):
            KillSwitch().during(lambda: ledger.note_ollama({"prompt_eval_count": 2}))
    decide = next(item for item in spans_of(path) if item["name"] == "decide")
    ground = next(item for item in spans_of(path) if item["name"] == "ground")
    assert decide["prompt_eval_count"] == 7 and decide["eval_duration"] == 3
    assert ground["prompt_eval_count"] == 2


def test_a_span_opened_under_the_kill_switch_does_not_stay_open_for_the_caller(
    tmp_path: Path,
) -> None:
    from localdive.safety.killswitch import KillSwitch

    led, _, path = made(tmp_path)

    def inner() -> None:
        with led.span("capture"):
            pass

    with led.task(), led.span("decide"):
        KillSwitch().during(inner)
        led.note(after=1)
    decide = next(item for item in spans_of(path) if item["name"] == "decide")
    assert decide["after"] == 1


# The flag


def test_a_ledger_that_is_off_writes_and_keeps_nothing(tmp_path: Path) -> None:
    led, clock, path = made(tmp_path, enabled=False)
    with led.task(Origin(0.0, "spoken", 1.0, 1.0)):
        with led.span("capture"):
            clock.tick(1)
        led.mark("route")
        led.heard(Origin(0.0, "spoken"))
    assert not path.exists()
    assert not led.recent
    assert led.take_heard() is None


def test_the_config_flag_turns_the_ledger_off_for_a_whole_task(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "actions.jsonl"
    monkeypatch.setattr(ledger, "default", Ledger())
    api.Runtime({"action_log": str(log), "ledger": False}, screen=Desktop(Pane(1, "A")))
    with ledger.task(), ledger.span("capture"):
        pass
    assert not log.exists()
    api.Runtime({"action_log": str(log)}, screen=Desktop(Pane(1, "A")))
    with ledger.task(), ledger.span("capture"):
        pass
    assert [item["name"] for item in spans_of(log)] == ["capture", "task_total"]


def test_the_first_action_after_turning_the_ledger_off_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "actions.jsonl"
    monkeypatch.setattr(ledger, "default", Ledger())

    def executor() -> Any:
        # As in api._executor: the runtime, and with it the flag, is read inside the task.
        api.Runtime({"action_log": str(log), "ledger": False}, screen=Desktop(Pane(1, "A")))
        return object()

    def work(_: Any) -> Any:
        with ledger.span("capture"):
            raise RuntimeError("no screen")

    monkeypatch.setattr(api, "_executor", executor)
    assert api._act(work)["ok"] is False
    assert not log.exists()
    assert not ledger.default.recent


def test_action_log_false_means_no_file_and_the_spans_stay_in_memory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The live benchmark sets action_log = false and reads the spans from memory.
    monkeypatch.setattr(ledger, "default", Ledger())
    runtime = api.Runtime({"action_log": False}, screen=Desktop(Pane(1, "A")))
    assert api._log_path(runtime) is None
    assert ledger.default.path is None
    with ledger.task(), ledger.span("capture"):
        pass
    assert [item["name"] for item in ledger.default.recent] == ["capture", "task_total"]


def test_the_flag_is_on_by_default() -> None:
    from localdive.config import _DEFAULTS

    assert _DEFAULTS["ledger"] is True


# The log


def test_an_old_log_without_a_version_loads(tmp_path: Path) -> None:
    path = tmp_path / "actions.jsonl"
    old_action = {"time": "2026-01-01T00:00:00+00:00", "status": "done", "action": "click"}
    old_span = {"kind": "span", "task": "a", "name": "capture", "t": 0.1, "dur": 0.2}
    path.write_text(
        "\n".join([json.dumps(old_action), "not json", json.dumps(old_span), ""]), encoding="utf-8"
    )
    assert ledger.load(path) == [old_span]
    summary = ledger.summarize(ledger.load(path))
    assert summary["tasks"][0]["stages"]["capture"]["count"] == 1


def test_a_span_of_a_newer_schema_is_skipped(tmp_path: Path) -> None:
    path = tmp_path / "actions.jsonl"
    now = {"v": 1, "kind": "span", "task": "a", "name": "capture", "t": 0.1, "dur": 0.2}
    newer = {**now, "v": ledger.SCHEMA_VERSION + 1}
    path.write_text(f"{json.dumps(now)}\n{json.dumps(newer)}\n", encoding="utf-8")
    assert ledger.load(path) == [now]


def test_fields_cannot_overwrite_the_keys_of_a_span(tmp_path: Path) -> None:
    led, clock, path = made(tmp_path)
    with led.task() as name:
        clock.tick(0.5)
        with led.span("capture", t=99, dur=99, task="other", kind="x", v=9, n=7):
            clock.tick(0.25)
    capture = next(item for item in spans_of(path) if item["name"] == "capture")
    assert (capture["task"], capture["t"], capture["dur"], capture["n"]) == (name, 0.5, 0.25, 1)
    assert (capture["kind"], capture["v"]) == ("span", ledger.SCHEMA_VERSION)


def test_task_ids_of_two_processes_differ() -> None:
    import os

    led = Ledger(wall=lambda: 0.0)
    with led.task() as name:
        pass
    assert name is not None and str(os.getpid()) in name


def test_the_log_is_written_without_holding_the_lock(tmp_path: Path) -> None:
    import io
    import threading

    led = Ledger()
    free: list[bool] = []

    class Log:
        parent = tmp_path

        def open(self, *args: Any, **kwargs: Any) -> io.StringIO:
            def other() -> None:
                got = led._lock.acquire(timeout=1)
                free.append(got)
                if got:
                    led._lock.release()

            thread = threading.Thread(target=other)
            thread.start()
            thread.join()
            return io.StringIO()

    unused: Any = Log()
    led.path = unused
    with led.task():
        pass
    assert free == [True]


def test_a_missing_log_is_an_empty_one(tmp_path: Path) -> None:
    assert ledger.load(tmp_path / "none.jsonl") == []
    assert "No timed tasks" in ledger.render(ledger.summarize([]))[0]


def test_action_records_carry_the_version(tmp_path: Path) -> None:
    path = tmp_path / "actions.jsonl"
    desktop = Desktop(Pane(1, "A", app="A"), tree=True)
    executor = Executor(
        desktop, desktop, desktop, desktop, lambda: desktop, ask=lambda _: True, log_path=path
    )
    executor.report("planned")
    record = json.loads(path.read_text(encoding="utf-8"))
    assert (record["v"], record["kind"]) == (ledger.SCHEMA_VERSION, "action")


def test_the_records_of_the_decision_and_llm_loops_carry_the_version_and_kind(
    tmp_path: Path,
) -> None:
    from localdive.agent.decision import ActionOption
    from localdive.agent.loop import AgentLoop

    path = tmp_path / "actions.jsonl"
    desktop = Desktop(Pane(1, "A"), tree=False)
    unused: Any = object()
    decision = DecisionLoop(
        unused,
        desktop,
        desktop,
        desktop,
        desktop,
        windows=desktop,
        log_path=path,
    )
    decision._emit_action("planned", ActionOption("wait", "Wait", "wait"), 1)
    decision._log_dropped_approval("click", 0)
    llm = AgentLoop(
        unused,
        desktop,
        desktop,
        desktop,
        vision=True,
        windows=desktop,
        log_path=path,
    )
    llm._emit_action("planned", "click", {"x": 1, "y": 2}, 1)
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(records) == 3
    assert all((item["v"], item["kind"]) == (ledger.SCHEMA_VERSION, "action") for item in records)


def test_a_log_that_cannot_be_written_does_not_stop_the_task(tmp_path: Path) -> None:
    blocked = tmp_path / "file"
    blocked.write_text("x")
    led = Ledger(clock=Ticks(), path=blocked / "actions.jsonl")
    with led.task():
        pass
    assert led.recent


# Percentiles


def test_percentile_of_no_values_is_none() -> None:
    assert ledger.percentile([], 0.5) is None


def test_percentile_of_one_value_is_that_value() -> None:
    assert ledger.percentile([3.0], 0.5) == 3.0
    assert ledger.percentile([3.0], 0.95) == 3.0


def test_percentile_of_two_values_lies_between_them() -> None:
    assert ledger.percentile([1.0, 3.0], 0.5) == 2.0
    assert ledger.percentile([3.0, 1.0], 0.95) == pytest.approx(2.9)


def test_percentile_of_many_values() -> None:
    values = [float(n) for n in range(100, 0, -1)]
    assert ledger.percentile(values, 0.5) == pytest.approx(50.5)
    assert ledger.percentile(values, 0.95) == pytest.approx(95.05)
    assert ledger.percentile(values, 0) == 1
    assert ledger.percentile(values, 1) == 100


# Derived numbers


def span(name: str, t: float, dur: float, **fields: Any) -> dict[str, Any]:
    return {"kind": "span", "task": "a", "name": name, "t": t, "dur": dur, "n": 1, **fields}


def test_derived_numbers_leave_out_the_time_the_user_took() -> None:
    spans = [
        span("endpoint_wait", 0, 0.4),
        span("capture", 0.5, 0.1),
        span("decide", 0.6, 1.0, tag="action"),
        span("confirm_wait", 1.6, 5.0),
        span("pointer_glide", 6.6, 0.2),
        span("input_dispatch", 6.8, 0.1, input="click"),
        span("proof_wait", 6.9, 0.3, act="click", ok=True),
        span("capture", 7.0, 0.1),
        span("decide", 7.2, 0.4, tag="goal_check"),
        span("task_total", 0, 8.0),
    ]
    derived = ledger.derive(spans)
    assert derived["speech_end_to_first_command"] == pytest.approx(1.6)
    assert derived["speech_end_to_proven_click"] == pytest.approx(2.2)
    assert derived["captures_per_action"] == 2
    assert derived["decider_calls"] == 2
    assert derived["active_seconds"] == pytest.approx(3.0)
    assert derived["non_model_share"] == pytest.approx(1 - 1.4 / 3.0)


def test_non_model_share_counts_nested_model_time_once() -> None:
    spans = [
        span("route", 0, 1.0),
        span("decide", 0.1, 0.8, tag="route"),
        span("ground", 0.5, 0.6),
        span("task_total", 0, 2.0),
    ]
    assert ledger.derive(spans)["non_model_share"] == pytest.approx(1 - 1.0 / 2.0)


def test_derived_numbers_of_an_empty_task_are_none() -> None:
    derived = ledger.derive([span("task_total", 0, 1.0)])
    assert derived["speech_end_to_first_command"] is None
    assert derived["speech_end_to_proven_click"] is None
    assert derived["captures_per_action"] is None
    assert derived["decider_calls"] == 0


def test_a_failed_proof_is_not_a_proven_click() -> None:
    spans = [span("proof_wait", 1, 1, act="click", ok=False), span("task_total", 0, 3)]
    assert ledger.derive(spans)["speech_end_to_proven_click"] is None


def test_the_summary_splits_by_task_and_sums_over_all() -> None:
    first = [span("capture", 0, 0.1), span("capture", 1, 0.3), span("task_total", 0, 2)]
    second = [{**item, "task": "b"} for item in [span("capture", 0, 0.5), span("task_total", 0, 1)]]
    summary = ledger.summarize([*first, *second])
    assert [entry["task"] for entry in summary["tasks"]] == ["a", "b"]
    assert summary["tasks"][0]["stages"]["capture"]["p50"] == pytest.approx(0.2)
    assert summary["overall"]["stages"]["capture"]["count"] == 3
    assert summary["overall"]["count"] == 2
    assert [entry["task"] for entry in ledger.summarize(first + second, last=1)["tasks"]] == ["b"]
    assert list(summary["overall"]["stages"]) == ["capture", "task_total"]
    json.dumps(summary)


def test_the_report_prints_a_table() -> None:
    lines = ledger.render(ledger.summarize([span("capture", 0, 0.123), span("task_total", 0, 1)]))
    text = "\n".join(lines)
    assert "stage" in text and "p50 ms" in text and "p95 ms" in text
    assert "capture" in text and "123" in text
    assert "All 1 tasks" in text


# The timing that providers report


def test_ollama_timing_lands_on_the_open_span(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    led, _, path = made(tmp_path)
    monkeypatch.setattr(ledger, "default", led)
    timing = {
        "prompt_eval_count": 120,
        "prompt_eval_duration": 5_000_000,
        "eval_duration": 7_000_000,
        "load_duration": 9_000_000,
        "total_duration": 1,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/ps":
            return httpx.Response(200, json=LOADED)
        return httpx.Response(200, json={"message": {"content": "hi"}, **timing})

    brain = OllamaBrain("http://x/v1", "m", transport=httpx.MockTransport(handler))
    with led.task(), led.span("decide", tag="action"):
        brain.step([{"role": "user", "content": "x"}], [])
    decide = next(item for item in spans_of(path) if item["name"] == "decide")
    assert {key: decide[key] for key in timing if key != "total_duration"} == {
        key: value for key, value in timing.items() if key != "total_duration"
    }
    assert "total_duration" not in decide


def test_a_reply_without_timing_adds_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    led, _, path = made(tmp_path)
    monkeypatch.setattr(ledger, "default", led)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/ps":
            return httpx.Response(200, json=LOADED)
        return httpx.Response(200, json={"message": {"content": "hi"}})

    brain = OllamaBrain("http://x/v1", "m", transport=httpx.MockTransport(handler))
    with led.task(), led.span("ground"):
        brain.step([{"role": "user", "content": "x"}], [])
    ground = next(item for item in spans_of(path) if item["name"] == "ground")
    assert set(ground) == {"v", "kind", "task", "name", "t", "dur", "n"}


def test_openai_compatible_usage_and_timings_are_kept_as_the_server_wrote_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    led, _, path = made(tmp_path)
    monkeypatch.setattr(ledger, "default", led)
    body = {
        "choices": [{"message": {"content": "hi"}}],
        "usage": {"prompt_tokens": 30, "completion_tokens": 4, "total_tokens": 34},
        "timings": {"prompt_ms": 12.5, "predicted_ms": 3.0},
        "id": "not kept",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "m"}]})
        return httpx.Response(200, json=body)

    brain = OpenAICompatBrain("http://x/v1", "m", transport=httpx.MockTransport(handler))
    with led.task(), led.span("decide", tag="action"):
        brain.step([{"role": "user", "content": "x"}], [])
    decide = next(item for item in spans_of(path) if item["name"] == "decide")
    assert decide["usage"] == body["usage"]
    assert decide["timings"] == body["timings"]
    assert "id" not in decide


# What the microphone and the session add


def test_the_end_of_a_sentence_leaves_the_voice_timing(monkeypatch: pytest.MonkeyPatch) -> None:
    led = Ledger(clock=Ticks(500.0))
    monkeypatch.setattr(ledger, "default", led)
    clock = Ticks(500.0)
    monkeypatch.setattr("localdive.voice.listener.time.monotonic", clock)

    class Utterance:
        def feed(self, samples: np.ndarray) -> str:
            return "open"

        def text(self) -> str:
            clock.tick(0.25)
            return "open mail"

    class Recognizer:
        def begin(self) -> Utterance:
            return Utterance()

    class Detector:
        def is_speech(self, block: np.ndarray) -> bool:
            return float(np.abs(block).max()) > 0.05

        def reset(self) -> None:
            pass

    heard: list[str] = []
    sentences = Sentences(Recognizer(), Detector(), lambda kind, value: heard.append(kind))
    for value, count in ((0.1, 10), (0.0, 40)):
        for _ in range(count):
            sentences.feed(np.full(512, value, dtype=np.float32))
    assert "final" in heard
    origin = led.take_heard()
    assert origin is not None and origin.kind == "spoken"
    assert origin.stt_final == pytest.approx(0.25)
    assert origin.endpoint_wait == pytest.approx(0.8, abs=0.05)
    assert led.take_heard() is None


@pytest.mark.parametrize("path", ["complete", "long pause", "push to talk", "too long"])
def test_the_voice_clock_starts_at_the_end_of_the_speech_and_not_after_stt(
    monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    # Audio arrives at real-time pace and the recognizer blocks for a while, as a real one does.
    clock = Ticks(500.0)
    led = Ledger(clock=clock)
    monkeypatch.setattr(ledger, "default", led)
    monkeypatch.setattr("localdive.voice.listener.time.monotonic", clock)
    block = 512
    stt = 0.4
    spoken_until: list[float] = []

    class Utterance:
        def feed(self, samples: np.ndarray) -> str:
            return "stop"

        def text(self) -> str:
            clock.tick(stt)
            return "stop"

    class Recognizer:
        def begin(self) -> Utterance:
            return Utterance()

    class Detector:
        def is_speech(self, samples: np.ndarray) -> bool:
            clock.tick(block / 16_000)
            loud = float(np.abs(samples).max()) > 0.05
            if loud:
                spoken_until.append(clock())
            return loud

        def reset(self) -> None:
            pass

    heard: list[str] = []
    sentences = Sentences(
        Recognizer(),
        Detector(),
        lambda kind, value: heard.append(kind),
        hands_free=path != "push to talk",
        complete=lambda text: path == "complete",
    )
    if path == "push to talk":
        sentences.hold(True)
        for _ in range(10):
            sentences.feed(np.full(block, 0.1, dtype=np.float32))
        sentences.hold(False)
        for _ in range(20):
            sentences.feed(np.full(block, 0.0, dtype=np.float32))
    elif path == "too long":
        # Speech that never stops is cut at the longest length, while it is still going on.
        while "final" not in heard:
            sentences.feed(np.full(block, 0.1, dtype=np.float32))
    else:
        for value, count in ((0.1, 10), (0.0, 40)):
            for _ in range(count):
                sentences.feed(np.full(block, value, dtype=np.float32))
    assert "final" in heard
    origin = led.take_heard()
    assert origin is not None and origin.stt_start is not None
    assert origin.zero == pytest.approx(spoken_until[-1], abs=0.04)
    # stt_final starts after clock zero, and the recognizer time is not part of the clock.
    assert origin.stt_start - origin.zero >= 0.0
    assert origin.stt_final == pytest.approx(stt)


def test_an_old_transcript_is_not_taken_for_a_new_request() -> None:
    clock = Ticks()
    led = Ledger(clock=clock)
    led.heard(Origin(1.0, "spoken", 0.5, 0.1))
    clock.tick(60)
    assert led.take_heard() is None


def test_a_request_of_the_session_gets_its_clock_zero_from_the_speech(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from localdive.session.duplex import DuplexSession

    led, clock, path = made(tmp_path)
    monkeypatch.setattr(ledger, "default", led)

    class Backend:
        def preload(self, on_model: Any) -> None:
            pass

        def route(self, text: str, turns: Any) -> str:
            clock.tick(0.5)
            return "answer"

        def answer(self, text: str, route: str, turns: Any, cancelled: Any) -> Any:
            return iter(["Hello."])

        def cancel(self) -> None:
            pass

    session = DuplexSession(backend=Backend(), voice=None, listen_mode="off", reply_voice=False)
    led.heard(Origin(clock() - 2.0, "spoken", 0.5, 0.25, clock() - 1.5))
    session._accept("item-1", "what is open", 1)
    request = session._waiting[0] if session._waiting else session._active
    assert request is not None and request.origin is not None
    assert request.origin.kind == "spoken"
    session._active = None
    session._waiting.clear()
    led.heard(Origin(0.0, "spoken", 0.5, 0.25))
    session._typed("what is open")
    typed = session._active or session._waiting[0]
    assert typed.origin is not None and typed.origin.kind == "typed"
    session.stop()


# Input that the loops send without the executor


@pytest.mark.parametrize("planner", ["decision", "llm"])
def test_input_that_a_loop_sends_itself_is_timed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, planner: str
) -> None:
    from localdive.agent.loop import AgentLoop

    led, _, path = made(tmp_path)
    monkeypatch.setattr(ledger, "default", led)
    desktop = Desktop(Pane(1, "A"), tree=False)
    unused: Any = object()
    loop: Any
    if planner == "decision":
        loop = DecisionLoop(unused, desktop, desktop, desktop, desktop, windows=desktop)
    else:
        loop = AgentLoop(unused, desktop, desktop, desktop, vision=True, windows=desktop)
    with led.task():
        loop.actuator.click(5, 5)
        loop.actuator.type_text("hi")
    spans = spans_of(path)
    assert [item.get("input") for item in spans if item["name"] == "input_dispatch"] == [
        "click",
        "type_text",
    ]
    assert ledger.derive(spans)["speech_end_to_first_command"] is not None


# One whole task on the fake desktop


def test_one_fake_task_leaves_the_expected_spans_in_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = Clock(monkeypatch)
    led = Ledger(path=tmp_path / "actions.jsonl")
    monkeypatch.setattr(ledger, "default", led)

    class Decider:
        def decide(
            self, state: dict[str, object], questions: dict[str, Any], *, image: Any = None
        ) -> Decision:
            field = next(iter(questions))
            if field == "goal_complete":
                result = FieldResult("yes", {"yes": 1.0, "no": 0.0}, 1.0)
            else:
                result = FieldResult("eyes", {"eyes": 0.95, "wait": 0.05}, 0.95)
            clock.sleep(0.2)
            return Decision({field: result}, "fake", 0.0, False)

    pane = Pane(1, "Probe Notes")
    button = pane.button("Settings", lambda: setattr(pane, "typed", "settings"))
    desktop = Desktop(pane, tree=False)
    goal = "find the settings button and click it"
    desktop.sees[goal] = (pane.box[0] + button.box[0] + 20, pane.box[1] + button.box[1] + 15)
    executor = Executor(desktop, desktop, desktop, desktop, lambda: desktop, ask=lambda _: True)
    loop = DecisionLoop(
        Decider(), desktop, desktop, desktop, desktop, windows=desktop, executor=executor
    )

    with led.task():
        result = loop.run(goal)

    assert result.ok
    spans = spans_of(tmp_path / "actions.jsonl")
    # A span is written when it ends, so the order of the stages is the order of their starts.
    started = [item["name"] for item in sorted(spans, key=lambda item: item["t"])]
    assert list(dict.fromkeys(started)) == [
        "task_total",
        "capture",
        "a11y_read",
        "decide",
        "ground",
        "pointer_glide",
        "settle_wait",
        "input_dispatch",
        "proof_wait",
    ]
    assert [item["name"] for item in spans][-1] == "task_total"
    assert [item["tag"] for item in spans if item["name"] == "decide"] == ["action", "goal_check"]
    click = next(item for item in spans if item["name"] == "input_dispatch")
    assert click["input"] == "click"
    proof = next(item for item in spans if item["name"] == "proof_wait")
    assert (proof["act"], proof["ok"]) == ("click", True)
    assert proof["t"] > click["t"] > next(i for i in spans if i["name"] == "ground")["t"]
    derived = ledger.derive(spans)
    assert derived["decider_calls"] == 2
    assert derived["speech_end_to_proven_click"] is not None
    assert derived["captures_per_action"] >= 1
    assert 0 < derived["non_model_share"] < 1


def test_the_timed_wrappers_hand_everything_else_through() -> None:
    desktop = Desktop(Pane(1, "A"), tree=False)
    screen = ledger.timed_screen(desktop)
    assert ledger.timed_screen(screen) is screen
    assert screen.windows() == desktop.windows()
    hands = ledger.timed_actuator(desktop)
    assert ledger.timed_actuator(hands) is hands
    hands.move(3, 4)
    assert desktop.pointer == (3, 4)


def test_a_screen_without_capture_at_stays_without_it() -> None:
    class Plain:
        def capture(self, monitor: int | None = None) -> str:
            return "shot"

    screen = ledger.timed_screen(Plain())
    assert getattr(screen, "capture_at", None) is None
    assert screen.capture() == "shot"


def test_a_dropped_approval_times_the_wait_and_the_second_look_apart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    Clock(monkeypatch)
    log = tmp_path / "actions.jsonl"
    led = Ledger(path=log)
    monkeypatch.setattr(ledger, "default", led)
    pane = Pane(1, "Probe Notes")
    closed: list[bool] = []
    pane.button("close button", lambda: closed.append(True))
    desktop = Desktop(pane)
    questions: list[str] = []

    def ask(question: str) -> bool:
        questions.append(question)
        if len(questions) == 1:
            # The screen changes while the person is answering, then the yes comes.
            pane.controls.append(Control("button", "Other", (300, 200, 150, 100)))
        return True

    executor = Executor(desktop, desktop, desktop, desktop, lambda: desktop, ask=ask, log_path=log)

    with led.task():
        executor.run(parse("Click close button")[0])

    assert len(questions) == 2
    assert closed == [True]
    lines = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert "approval_dropped" in [line.get("status") for line in lines]
    spans = sorted(spans_of(log), key=lambda row: row["t"])
    waits = [row for row in spans if row["name"] == "confirm_wait"]
    assert len(waits) == 2
    first_end = waits[0]["t"] + waits[0]["dur"]
    # The look that finds the changed screen follows the first yes and ends before the new question.
    second_look = [
        row for row in spans if row["name"] == "capture" and first_end <= row["t"] < waits[1]["t"]
    ]
    assert second_look
    # No capture happens inside a wait on the person.
    for wait in waits:
        end = wait["t"] + wait["dur"]
        inside = [row for row in spans if row["name"] == "capture" and wait["t"] <= row["t"] < end]
        assert not inside
