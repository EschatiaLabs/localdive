"""Reaction harness: how long a target is on screen before the first click inside it.

The trial logic here has no Qt in it and takes an injectable clock, so it runs headless. The
Qt window is a thin wrapper that forwards paint and input events to the session. Qt is imported
only inside the functions that open a window, so this module imports on every platform.

Times come from `clock` (monotonic seconds, `time.perf_counter` by default, because
`time.monotonic` ticks in steps of about 15.6 ms on Windows before Python 3.13). A visual time
runs from the end of the paint call that drew the target to the first click inside it. It is an
end-to-end click reaction of a person and a machine together: compositor and display latency,
human reaction time, pointer travel and the input stack. The machine's share cannot be separated
out of it. The paint call ends before the display shows the frame, so published numbers must
also name the display refresh rate. The first target is a warm-up that is not recorded, because
it appears together with the window.
"""

import random
import subprocess
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from localdive import __version__
from localdive.benchmark.records import detect_hardware, make_record

BENCHMARK = "reaction"
# Version 2 added the warm-up target and renamed the spoken value, so its numbers do not
# compare with version 1.
BENCHMARK_VERSION = "2"
VARIANTS = ("visual", "spoken")
DEFAULT_TRIALS = 200
DEFAULT_TARGET_SIZE = 64
DEFAULT_WIDTH = 1000
DEFAULT_HEIGHT = 700
WARMUP_TRIALS = 1
# What marks the end of speech in the spoken variant until the ledger clock supplies it.
SPEECH_END_SOURCE = "space_key"

COMMANDS = (
    "Click the red square",
    "Click the blue square",
    "Click the green square",
    "Click the yellow square",
    "Click the square on the left",
    "Click the square on the right",
)

Clock = Callable[[], float]


class ReactionError(RuntimeError):
    """The reaction run could not finish."""


@dataclass(frozen=True)
class Target:
    x: float
    y: float
    size: float

    def contains(self, px: float, py: float) -> bool:
        return self.x <= px < self.x + self.size and self.y <= py < self.y + self.size


def plan_targets(seed: int, count: int, width: int, height: int, size: int) -> list[Target]:
    """Target positions for a run. The same seed gives the same positions."""
    if count < 1:
        raise ValueError("A run needs at least one trial.")
    if size < 1 or size >= min(width, height):
        raise ValueError("The target size must be smaller than the window.")
    rng = random.Random(seed)
    return [
        Target(rng.randint(0, width - size), rng.randint(0, height - size), size)
        for _ in range(count)
    ]


def plan_commands(seed: int, count: int) -> list[str]:
    """The spoken command shown in each trial of the spoken variant."""
    rng = random.Random(seed)
    return [rng.choice(COMMANDS) for _ in range(count)]


@dataclass
class Trial:
    target: Target
    painted_at: float | None = None
    hit_at: float | None = None
    misses: int = 0

    @property
    def reaction_ms(self) -> float:
        if self.painted_at is None or self.hit_at is None:
            raise ValueError("The trial is not finished.")
        return (self.hit_at - self.painted_at) * 1000.0


class ReactionSession:
    """Shows targets one at a time and times the first click inside each one.

    The first `warmup` targets are shown and must be hit, but are left out of the results.
    """

    def __init__(
        self, targets: list[Target], clock: Clock = time.perf_counter, *, warmup: int = 0
    ) -> None:
        if not targets:
            raise ValueError("A session needs at least one target.")
        if not 0 <= warmup < len(targets):
            raise ValueError("A session needs at least one target after the warm-up.")
        self._clock = clock
        self._trials = [Trial(target) for target in targets]
        self._index = 0
        self._warmup = warmup

    @property
    def done(self) -> bool:
        return self._index >= len(self._trials)

    @property
    def current(self) -> Target | None:
        return None if self.done else self._trials[self._index].target

    @property
    def trials(self) -> list[Trial]:
        """The finished trials after the warm-up."""
        return self._trials[self._warmup : self._index]

    @property
    def hits(self) -> int:
        return max(0, self._index - self._warmup)

    @property
    def misses(self) -> int:
        return sum(trial.misses for trial in self._trials[self._warmup :])

    def painted(self) -> None:
        """Log the time the current target was painted. Only the first paint of a trial counts."""
        if self.done:
            return
        trial = self._trials[self._index]
        if trial.painted_at is None:
            trial.painted_at = self._clock()

    def click(self, x: float, y: float) -> bool:
        """Count a click. Returns True when it hit the current target and the next trial starts.

        A click before the target was painted is ignored: nobody could have reacted to it.
        """
        if self.done:
            return False
        trial = self._trials[self._index]
        if trial.painted_at is None:
            return False
        if not trial.target.contains(x, y):
            trial.misses += 1
            return False
        trial.hit_at = self._clock()
        self._index += 1
        return True

    def reaction_times_ms(self) -> list[float]:
        return [trial.reaction_ms for trial in self.trials]


@dataclass
class SpokenSession:
    """Times from the end of a command to the first change in the window.

    No speech is recognised yet. The Qt window marks the end of the command with a Space press
    and counts the person's next click or key press as the change, so the record calls the
    value `space_to_input_ms` and sets `speech_end_source` to `space_key`.

    `command_ended` and `window_changed` take an optional timestamp so a ledger clock can supply
    the end of speech later. Timestamps must come from the same clock as `clock`.
    """

    commands: list[str]
    clock: Clock = time.perf_counter
    latencies_ms: list[float] = field(default_factory=list)
    _ended_at: float | None = field(default=None, init=False, repr=False)

    @property
    def done(self) -> bool:
        return len(self.latencies_ms) >= len(self.commands)

    @property
    def current(self) -> str | None:
        return None if self.done else self.commands[len(self.latencies_ms)]

    def command_ended(self, at: float | None = None) -> None:
        """The user finished speaking the current command."""
        if not self.done:
            self._ended_at = self.clock() if at is None else at

    def window_changed(self, at: float | None = None) -> bool:
        """The window changed. Only the first change after a command counts."""
        if self._ended_at is None or self.done:
            return False
        now = self.clock() if at is None else at
        self.latencies_ms.append((now - self._ended_at) * 1000.0)
        self._ended_at = None
        return True


def reaction_record(
    *,
    variant: str,
    seed: int,
    trials: int,
    target_size: int,
    width: int,
    height: int,
    measurements_ms: list[float],
    hits: int,
    misses: int,
    hardware: dict[str, Any],
    started_at: str,
    ended_at: str,
) -> dict[str, Any]:
    """A sealed record of a finished reaction run. It names no model: none is involved."""
    visual = variant == "visual"
    counts = {"trials": trials, "hits": hits, "misses": misses} if visual else {"trials": trials}
    return make_record(
        benchmark=BENCHMARK,
        benchmark_version=BENCHMARK_VERSION,
        jobset_sha256=None,
        jobs=[],
        measurements={"visual_reaction_ms" if visual else "space_to_input_ms": measurements_ms},
        counts=counts,
        hardware=hardware,
        software={
            "localdive_version": __version__,
            "localdive_commit": _commit(),
            "models": [],
            "runtime": {"name": "none", "version": "n/a"},
            "brain_provider": "none",
        },
        settings={
            "seed": seed,
            "planner_mode": "none",
            "flags": {
                "variant": variant,
                "trials": trials,
                "target_size_px": target_size,
                "window_width_px": width,
                "window_height_px": height,
                **(
                    {"warmup_trials": WARMUP_TRIALS}
                    if visual
                    else {"speech_end_source": SPEECH_END_SOURCE}
                ),
            },
        },
        started_at=started_at,
        ended_at=ended_at,
    )


def _commit() -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(Path(__file__).parent), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return result.stdout.strip() or "unknown"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def run_reaction(
    *,
    variant: str = "visual",
    trials: int = DEFAULT_TRIALS,
    target_size: int = DEFAULT_TARGET_SIZE,
    seed: int,
    width: int = DEFAULT_WIDTH,
    height: int = DEFAULT_HEIGHT,
    hardware: Mapping[str, Any] | None = None,
    clock: Clock = time.perf_counter,
    runner: Callable[[ReactionSession | SpokenSession, int, int], None] | None = None,
    screen: Callable[[], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run one reaction session and return its sealed record.

    `runner` shows the window and returns when the session is done. `screen` reports the
    display fields. Both default to the Qt versions, imported only when used. `hardware`
    entries override what was detected, which is how GPU and refresh rate are supplied.
    """
    if variant not in VARIANTS:
        raise ValueError(f"The variant must be one of {', '.join(VARIANTS)}.")
    session: ReactionSession | SpokenSession
    if variant == "visual":
        targets = plan_targets(seed, trials + WARMUP_TRIALS, width, height, target_size)
        session = ReactionSession(targets, clock, warmup=WARMUP_TRIALS)
    else:
        session = SpokenSession(plan_commands(seed, trials), clock)
    detected = {**detect_hardware(), **(screen or qt_screen_info)()}
    started = _now()
    (runner or qt_runner)(session, width, height)
    ended = _now()
    if not session.done:
        raise ReactionError("The window was closed before every trial finished.")
    if isinstance(session, ReactionSession):
        measured, hits, misses = session.reaction_times_ms(), session.hits, session.misses
    else:
        measured, hits, misses = session.latencies_ms, 0, 0
    return reaction_record(
        variant=variant,
        seed=seed,
        trials=trials,
        target_size=target_size,
        width=width,
        height=height,
        measurements_ms=measured,
        hits=hits,
        misses=misses,
        hardware={**detected, **(hardware or {})},
        started_at=started,
        ended_at=ended,
    )


# ---- the Qt wrapper: thin, imported on use ----


def _application() -> Any:
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def qt_screen_info() -> dict[str, Any]:
    """Display size in device pixels, scale and refresh rate of the primary screen."""
    from PySide6.QtGui import QGuiApplication

    _application()
    screen = QGuiApplication.primaryScreen()
    if screen is None:
        return {}
    ratio = screen.devicePixelRatio()
    size = screen.size()
    return {
        "display_width": round(size.width() * ratio),
        "display_height": round(size.height() * ratio),
        "display_scale": ratio,
        "refresh_hz": screen.refreshRate(),
    }


def qt_runner(session: ReactionSession | SpokenSession, width: int, height: int) -> None:
    app = _application()
    if isinstance(session, ReactionSession):
        window = visual_window(session, width, height)
    else:
        window = spoken_window(session, width, height)
    window.show()
    app.exec()


def visual_window(session: ReactionSession, width: int, height: int) -> Any:
    from PySide6.QtGui import QColor, QPainter
    from PySide6.QtWidgets import QWidget

    class Arena(QWidget):
        def paintEvent(self, event: Any) -> None:  # noqa: N802
            painter = QPainter(self)
            painter.fillRect(self.rect(), QColor("#101418"))
            target = session.current
            if target is not None:
                painter.fillRect(
                    int(target.x),
                    int(target.y),
                    int(target.size),
                    int(target.size),
                    QColor("#f2c14e"),
                )
            painter.end()
            session.painted()

        def mousePressEvent(self, event: Any) -> None:  # noqa: N802
            point = event.position()
            session.click(point.x(), point.y())
            if session.done:
                self.close()
            else:
                self.update()

    arena = Arena()
    arena.setWindowTitle("localdive reaction")
    arena.setFixedSize(width, height)
    return arena


def spoken_window(session: SpokenSession, width: int, height: int) -> Any:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QPainter
    from PySide6.QtWidgets import QWidget

    class Board(QWidget):
        shade = 0

        def paintEvent(self, event: Any) -> None:  # noqa: N802
            painter = QPainter(self)
            painter.fillRect(self.rect(), QColor("#101418" if self.shade % 2 == 0 else "#1c2630"))
            painter.setPen(QColor("#f2c14e"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, session.current or "Done")
            painter.end()

        def change(self) -> None:
            # Space stands in for the end of speech until the ledger clock supplies it.
            if session.window_changed():
                self.shade += 1
                self.update()
            if session.done:
                self.close()

        def mousePressEvent(self, event: Any) -> None:  # noqa: N802
            self.change()

        def keyPressEvent(self, event: Any) -> None:  # noqa: N802
            if event.key() == Qt.Key.Key_Space:
                session.command_ended()
            else:
                self.change()

    board = Board()
    board.setWindowTitle("localdive spoken reaction")
    board.setFixedSize(width, height)
    return board
