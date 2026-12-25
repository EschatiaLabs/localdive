import json
import os
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from localdive.benchmark import reaction
from localdive.benchmark.reaction import (
    ReactionError,
    ReactionSession,
    SpokenSession,
    Target,
    plan_commands,
    plan_targets,
    run_reaction,
)
from localdive.benchmark.records import RecordError, verify, write_record
from localdive.cli import app

SCREEN = {
    "display_width": 1920,
    "display_height": 1080,
    "display_scale": 1.0,
    "refresh_hz": 60.0,
}
HARDWARE = {"gpu": "Test GPU", "vram_gb": 8.0, "ram_gb": 16.0}


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now

    def advance_ms(self, ms: float) -> None:
        self.now += ms / 1000.0


class FakeInput:
    """Clicks the middle of each target after a fixed delay, optionally missing first."""

    def __init__(self, clock: FakeClock, delay_ms: float, misses: int = 0) -> None:
        self.clock, self.delay_ms, self.misses = clock, delay_ms, misses
        self.pending_misses = misses

    def next_click(self, target: Target) -> tuple[float, float]:
        self.clock.advance_ms(self.delay_ms)
        if self.pending_misses:
            self.pending_misses -= 1
            return target.x - 5, target.y - 5
        self.pending_misses = self.misses
        return target.x + target.size / 2, target.y + target.size / 2


def drive(session: ReactionSession, source: FakeInput) -> None:
    while not session.done:
        session.painted()
        target = session.current
        assert target is not None
        session.click(*source.next_click(target))


def test_targets_are_reproducible_and_inside_the_window() -> None:
    first = plan_targets(5, 300, 800, 600, 50)
    assert first == plan_targets(5, 300, 800, 600, 50)
    assert first != plan_targets(6, 300, 800, 600, 50)
    assert all(0 <= t.x <= 750 and 0 <= t.y <= 550 and t.size == 50 for t in first)
    assert len({(t.x, t.y) for t in first}) > 200


@pytest.mark.parametrize(("count", "size"), [(0, 50), (5, 0), (5, 600), (5, 800)])
def test_plan_rejects_impossible_settings(count: int, size: int) -> None:
    with pytest.raises(ValueError):
        plan_targets(1, count, 800, 600, size)


def test_target_edges_are_half_open() -> None:
    target = Target(10, 20, 30)
    assert target.contains(10, 20)
    assert target.contains(39.9, 49.9)
    assert not target.contains(40, 30)
    assert not target.contains(20, 50)


def test_timing_math_with_a_fake_clock() -> None:
    clock = FakeClock()
    session = ReactionSession(plan_targets(1, 3, 500, 500, 40), clock)
    drive(session, FakeInput(clock, delay_ms=250))
    assert session.reaction_times_ms() == pytest.approx([250.0, 250.0, 250.0])
    assert (session.hits, session.misses) == (3, 0)


def test_misses_are_counted_and_the_trial_waits_for_a_hit() -> None:
    clock = FakeClock()
    session = ReactionSession(plan_targets(2, 4, 500, 500, 40), clock)
    drive(session, FakeInput(clock, delay_ms=100, misses=2))
    # Two misses and then the hit, 100 ms each: the time runs to the first click inside.
    assert session.reaction_times_ms() == pytest.approx([300.0] * 4)
    assert (session.hits, session.misses) == (4, 8)


def test_a_click_before_the_paint_is_ignored() -> None:
    clock = FakeClock()
    session = ReactionSession([Target(0, 0, 10)], clock)
    assert session.click(5, 5) is False
    assert session.misses == 0 and not session.done
    session.painted()
    clock.advance_ms(40)
    session.painted()  # a repaint must not restart the timer
    clock.advance_ms(10)
    assert session.click(5, 5) is True
    assert session.reaction_times_ms() == pytest.approx([50.0])
    assert session.click(5, 5) is False
    session.painted()


def test_an_empty_session_is_rejected() -> None:
    with pytest.raises(ValueError):
        ReactionSession([])


def test_spoken_latency_runs_from_command_end_to_first_change() -> None:
    clock = FakeClock()
    session = SpokenSession(["one", "two"], clock)
    assert session.current == "one"
    assert session.window_changed() is False  # nothing was said yet
    session.command_ended()
    clock.advance_ms(420)
    assert session.window_changed() is True
    clock.advance_ms(50)
    assert session.window_changed() is False  # only the first change counts
    session.command_ended(at=clock.now)
    assert session.window_changed(at=clock.now + 0.3) is True
    assert session.latencies_ms == pytest.approx([420.0, 300.0])
    assert session.done and session.current is None
    session.command_ended()
    assert session.window_changed() is False


def test_commands_are_reproducible() -> None:
    assert plan_commands(3, 20) == plan_commands(3, 20)
    assert len(plan_commands(3, 20)) == 20


def fake_visual_runner(clock: FakeClock, delay_ms: float) -> Any:
    def runner(session: Any, width: int, height: int) -> None:
        drive(session, FakeInput(clock, delay_ms, misses=1))

    return runner


def test_run_reaction_produces_a_verifiable_record(tmp_path: Path) -> None:
    clock = FakeClock()
    record = run_reaction(
        trials=200,
        seed=11,
        hardware=HARDWARE,
        clock=clock,
        runner=fake_visual_runner(clock, 80),
        screen=lambda: dict(SCREEN),
    )
    assert record["benchmark"]["name"] == "reaction"
    assert record["counts"] == {"trials": 200, "hits": 200, "misses": 200}
    assert len(record["measurements"]["visual_reaction_ms"]) == 200
    assert record["measurements"]["visual_reaction_ms"][0] == pytest.approx(160.0)
    assert record["settings"]["seed"] == 11
    assert record["settings"]["flags"]["target_size_px"] == 64
    assert record["hardware"]["refresh_hz"] == 60.0
    assert record["software"]["models"] == []
    path = tmp_path / "reaction.json"
    write_record(path, record)
    assert verify(path)["sha256"] == record["sha256"]


def test_run_reaction_spoken_variant() -> None:
    clock = FakeClock()

    def runner(session: Any, width: int, height: int) -> None:
        while not session.done:
            session.command_ended()
            clock.advance_ms(350)
            session.window_changed()

    record = run_reaction(
        variant="spoken",
        trials=5,
        seed=1,
        hardware=HARDWARE,
        clock=clock,
        runner=runner,
        screen=lambda: dict(SCREEN),
    )
    # No speech is measured: Space stands in for the end of speech, so the name says so.
    assert record["measurements"] == {"space_to_input_ms": pytest.approx([350.0] * 5)}
    assert record["settings"]["flags"]["speech_end_source"] == "space_key"
    assert "spoken_latency_ms" not in json.dumps(record)
    assert record["counts"] == {"trials": 5}


def test_run_reaction_needs_the_hardware_fields_the_machine_cannot_report() -> None:
    clock = FakeClock()
    with pytest.raises(RecordError, match="hardware block is missing"):
        run_reaction(
            trials=3,
            seed=1,
            clock=clock,
            runner=fake_visual_runner(clock, 10),
            screen=lambda: {},
            hardware={},
        )


def test_run_reaction_fails_when_the_window_closes_early() -> None:
    with pytest.raises(ReactionError, match="closed"):
        run_reaction(
            trials=3,
            seed=1,
            hardware=HARDWARE,
            runner=lambda session, width, height: None,
            screen=lambda: dict(SCREEN),
        )
    with pytest.raises(ValueError, match="variant"):
        run_reaction(variant="loud", seed=1, hardware=HARDWARE)


def test_cli_writes_a_record_that_bench_verify_accepts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = FakeClock()
    monkeypatch.setattr(reaction, "qt_runner", fake_visual_runner(clock, 90))
    monkeypatch.setattr(reaction, "qt_screen_info", lambda: dict(SCREEN))
    output = tmp_path / "out.json"
    runner = CliRunner()
    args = ["--gpu", "none", "--ram-gb", "16", "--trials", "200", "--seed", "4", "-o", str(output)]
    result = runner.invoke(app, ["bench", "reaction", *args])
    assert result.exit_code == 0, result.output
    assert "Seed 4" in result.output
    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["counts"]["trials"] == 200
    assert data["hardware"]["gpu"] is None
    assert runner.invoke(app, ["bench", "verify", str(output)]).exit_code == 0


def test_cli_explains_missing_hardware_fields(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(reaction, "qt_runner", fake_visual_runner(FakeClock(), 90))
    monkeypatch.setattr(reaction, "qt_screen_info", lambda: dict(SCREEN))
    result = CliRunner().invoke(
        app, ["bench", "reaction", "--trials", "3", "-o", str(tmp_path / "x.json")]
    )
    assert result.exit_code == 1
    assert "missing: gpu, vram_gb" in result.output
    assert "--gpu" in result.output
    assert not (tmp_path / "x.json").exists()


def test_the_qt_window_drives_a_session_headless() -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    app_ = QApplication.instance() or QApplication([])
    session = ReactionSession(plan_targets(9, 3, 400, 300, 40))
    window = reaction.visual_window(session, 400, 300)
    window.show()
    app_.processEvents()
    assert session.current is not None
    while not session.done:
        target = session.current
        assert target is not None
        QTest.qWait(10)
        QTest.mouseClick(
            window,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            QPoint(int(target.x + 5), int(target.y + 5)),
        )
        app_.processEvents()
    assert session.hits == 3
    assert all(ms >= 0 for ms in session.reaction_times_ms())
    assert reaction.qt_screen_info().keys() >= {"display_width", "refresh_hz"}


def test_the_first_target_is_a_warm_up_and_is_not_recorded() -> None:
    clock = FakeClock()

    def runner(session: Any, width: int, height: int) -> None:
        # The first target appears with the window, so the person needs much longer for it.
        first = True
        while not session.done:
            session.painted()
            target = session.current
            clock.advance_ms(5000 if first else 100)
            if first:
                session.click(target.x - 5, target.y - 5)
            session.click(target.x + 1, target.y + 1)
            first = False

    record = run_reaction(
        trials=4,
        seed=2,
        hardware=HARDWARE,
        clock=clock,
        runner=runner,
        screen=lambda: dict(SCREEN),
    )
    assert record["measurements"]["visual_reaction_ms"] == pytest.approx([100.0] * 4)
    assert record["counts"] == {"trials": 4, "hits": 4, "misses": 0}
    assert record["settings"]["flags"]["warmup_trials"] == 1
    assert record["benchmark"]["version"] == "2"


def test_a_session_with_a_warm_up_reports_only_the_timed_trials() -> None:
    clock = FakeClock()
    session = ReactionSession(plan_targets(1, 3, 500, 500, 40), clock, warmup=1)
    drive(session, FakeInput(clock, delay_ms=50, misses=1))
    assert session.reaction_times_ms() == pytest.approx([100.0, 100.0])
    assert (session.hits, session.misses) == (2, 2)
    with pytest.raises(ValueError):
        ReactionSession([Target(0, 0, 10)], clock, warmup=1)


def test_docs_say_the_visual_time_includes_the_person() -> None:
    root = Path(__file__).parent.parent
    for text in (
        (root / "docs" / "benchmark.md").read_text(encoding="utf-8"),
        (root / "src" / "localdive" / "benchmark" / "reaction.py").read_text(encoding="utf-8"),
    ):
        assert "It measures the input and paint path of the machine" not in text
        assert "human reaction time" in text


def test_the_default_clock_has_a_fine_resolution_on_every_platform() -> None:
    import inspect
    import time

    # time.monotonic ticks in steps of about 15.6 ms on Windows before Python 3.13.
    assert inspect.signature(run_reaction).parameters["clock"].default is time.perf_counter
    assert inspect.signature(ReactionSession).parameters["clock"].default is time.perf_counter
    assert SpokenSession(["x"]).clock is time.perf_counter
