"""localdive's own glide never reads as the user's hand, and the user's hand still does.

The real watcher and the real actuator, with a fake pointer. The glide runs on its own thread
and stops inside every move, after the pointer has moved and before move_to returns, which is
where the watcher thread can look in a live run.
"""

import threading
import time
from types import SimpleNamespace

import pytest

from localdive.actions import input as actions
from localdive.actions.input import PynputActuator
from localdive.safety.killswitch import KillSwitch
from localdive.safety.takeover import TakeoverWatcher

# The glide of the Takeover A/B runs: from the parked pointer to the middle of the screen.
START, MIDDLE = (1850, 600), (959, 537)


class Pointer:
    """A pointer that holds every move until the test lets it go on."""

    def __init__(self):
        self.place = START
        self.moved = threading.Semaphore(0)
        self.go_on = threading.Semaphore(0)

    def position(self):
        return self.place

    def move_to(self, x, y):
        self.place = (x, y)
        self.moved.release()
        assert self.go_on.acquire(timeout=5), "the test did not let the move end"


@pytest.fixture(params=["real clock", "equal timestamps"])
def clock(request, monkeypatch):
    """The one clock of the actuator and the watcher.

    On Windows before Python 3.13 time.monotonic() ticks every 15.6 ms, so the steps of a glide
    can all carry the same timestamp. The watcher must not need them to differ.
    """
    ticks = time.monotonic
    if request.param == "equal timestamps":
        frozen = time.monotonic()
        ticks = lambda: frozen  # noqa: E731
    monkeypatch.setattr(actions, "time", SimpleNamespace(monotonic=ticks))
    return ticks


class Glide:
    def __init__(self, clock):
        self.stop = KillSwitch()
        self.pointer = Pointer()
        self.actuator = PynputActuator(
            self.pointer, stop=self.stop, sleep=lambda seconds: None, cursor_speed=0.2
        )
        self.later = 0.0
        self.watcher = TakeoverWatcher(
            self.stop,
            self.pointer.position,
            actuator=self.actuator,
            clock=lambda: clock() + self.later,
        )
        self.watcher.poll_once()  # the watcher's first look, before localdive moves
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.error = None

    def _run(self):
        try:
            self.actuator.move(*MIDDLE)
        except Exception as error:  # a stopped glide ends here
            self.error = error

    def steps(self):
        """Each move of the glide, while it is held after the pointer moved."""
        self.thread.start()
        try:
            while self.thread.is_alive():
                if self.pointer.moved.acquire(timeout=0.05):
                    yield self.pointer.place
                    self.pointer.go_on.release()
        finally:
            for _ in range(20):
                self.pointer.go_on.release()
            self.thread.join(5)


def test_the_glide_alone_never_pauses(clock):
    glide = Glide(clock)
    for _ in glide.steps():
        glide.watcher.poll_once()
        assert not glide.watcher.active, f"a takeover at {glide.pointer.place}"
    assert glide.error is None and glide.pointer.place == MIDDLE


def test_a_watcher_that_saw_only_part_of_the_glide_does_not_pause_after_it(clock):
    glide = Glide(clock)
    for step, _ in enumerate(glide.steps()):
        if step == 3:
            glide.watcher.poll_once()
    glide.later = 1.0  # the watcher looks again well after the glide
    glide.watcher.poll_once()
    assert glide.error is None and not glide.watcher.active


def test_the_user_moving_during_the_glide_pauses(clock):
    glide, paused = Glide(clock), False
    for step, (x, y) in enumerate(glide.steps()):
        if step == 4:
            glide.pointer.place = (x, y + 200)  # the hand pulls the pointer away
            glide.watcher.poll_once()
            paused = glide.watcher.active
            break
    assert paused


def test_the_user_moving_right_after_the_glide_pauses(clock):
    glide = Glide(clock)
    for _ in glide.steps():
        pass
    glide.pointer.place = (MIDDLE[0], MIDDLE[1] + 100)  # off the glide's line, at once
    glide.watcher.poll_once()
    assert glide.watcher.active


def test_the_user_moving_along_the_glides_line_right_after_it_pauses(clock):
    glide = Glide(clock)
    for _ in glide.steps():
        pass
    glide.pointer.place = (MIDDLE[0] + 100, MIDDLE[1])  # back the way the glide came
    glide.watcher.poll_once()
    glide.later = 1.0
    glide.watcher.poll_once()
    assert glide.watcher.active


def test_a_watcher_that_saw_none_of_the_glide_does_not_pause_after_it(clock):
    glide = Glide(clock)
    for _ in glide.steps():
        pass
    glide.later = 1.0
    glide.watcher.poll_once()
    assert glide.error is None and not glide.watcher.active
