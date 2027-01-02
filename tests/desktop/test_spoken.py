"""Spoken requests on a real desktop, from the microphone to the click. It needs no model.

It presses keys and moves the mouse, so it only runs when LOCALDIVE_DESKTOP=1.
"""

import contextlib
import json
import os
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from worlds import HERE, NotReady, PracticeWindow, end, wait_for

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.environ.get("LOCALDIVE_DESKTOP") != "1", reason="needs a real desktop"),
]


class Overlay:
    """localdive with its bar in a process of its own, and the events of its session."""

    def __init__(self, folder: Path, say: str, *, mode: str = "push_to_talk") -> None:
        self.log = folder / "events.jsonl"
        self.output = folder / "overlay.txt"
        self.cue = folder / "speak"
        wish: dict[str, Any] = {
            "events": str(self.log),
            "home": str(folder),
            "say": say,
            "mode": mode,
        }
        if mode == "always":
            wish["speak_on"] = str(self.cue)
        with self.output.open("wb") as output:
            self.process = subprocess.Popen(
                [sys.executable, str(HERE / "drivers.py"), "spoken", json.dumps(wish)],
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
            )

    def speak(self) -> None:
        """Let the fake microphone deliver one spoken sentence followed by silence."""
        self.cue.write_text("go", encoding="utf-8")

    def events(self, kind: str) -> list[dict[str, Any]]:
        """Return the data of every event of one kind, oldest first."""
        rows = []
        with contextlib.suppress(FileNotFoundError):
            for line in self.log.read_text(encoding="utf-8").splitlines():
                with contextlib.suppress(ValueError):  # The last line may be half written.
                    rows.append(json.loads(line))
        return [row["data"] for row in rows if row["type"] == kind]

    def wait(self, kind: str, seconds: float, **wanted: Any) -> dict[str, Any]:
        """Wait for an event that has the wanted values."""

        def found() -> dict[str, Any] | None:
            for data in self.events(kind):
                if wanted.items() <= data.items():
                    return data
            return None

        try:
            return dict(wait_for(found, seconds, f"no {kind} event with {wanted}"))
        except NotReady as error:
            log = self.log.read_text("utf-8", "replace") if self.log.exists() else ""
            output = self.output.read_text("utf-8", "replace")
            raise AssertionError(f"{error}\n{output}\n{log}") from None


@pytest.fixture
def practice(tmp_path: Path) -> Iterator[PracticeWindow]:
    window = PracticeWindow("window", tmp_path)
    yield window
    end(window.process)


@pytest.fixture
def overlay(tmp_path: Path) -> Iterator[Overlay]:
    running = Overlay(tmp_path, "Click Back")
    yield running
    end(running.process)


@pytest.fixture
def always_overlay(tmp_path: Path) -> Iterator[Overlay]:
    running = Overlay(tmp_path, "Click Back", mode="always")
    yield running
    end(running.process)


@contextlib.contextmanager
def held(shortcut: str) -> Iterator[None]:
    """Hold a shortcut such as ctrl+alt+space down."""
    from pynput.keyboard import Controller, Key

    keyboard = Controller()
    keys = [Key[name] for name in shortcut.split("+")]
    try:
        for key in keys:
            keyboard.press(key)
        yield
    finally:
        for key in reversed(keys):
            keyboard.release(key)


def test_a_spoken_request_clicks_the_button_once(
    overlay: Overlay, practice: PracticeWindow
) -> None:
    # Another program can own the default shortcut. The bar shows the one that works.
    shortcut = overlay.wait("shortcuts", 60)["push_to_talk"]
    overlay.wait("session.state", 30, voice="ready", listening=False)
    # The window of the bar is much larger than what it shows, and localdive does not click a
    # control behind it. On a small screen only the left and right edges are free.
    practice.open("--screen", "appearance", "--at", "0,40")
    wait_for(lambda: practice.read()["active"], 10, "the practice app is not in front")
    time.sleep(0.5)
    assert not overlay.events("input_audio.speech_started"), "it listened without the talk key"

    with held(shortcut):
        overlay.wait("session.state", 5, listening=True)
        time.sleep(0.5)
    heard = overlay.wait("transcript.final", 5)
    done = overlay.wait("response.done", 30)

    assert heard["text"] == "Click Back"
    assert done["status"] == "completed", overlay.log.read_text(encoding="utf-8")
    wait_for(lambda: practice.read()["events"], 5, "the click did not arrive")
    time.sleep(1)  # A second click would arrive by now.
    state = practice.read()
    assert state["events"] == ["open:settings"]
    assert state["presses"] == 1
    assert len(overlay.events("transcript.final")) == 1


def test_an_always_listening_request_clicks_the_button_once(
    always_overlay: Overlay, practice: PracticeWindow
) -> None:
    always_overlay.wait("session.state", 60, voice="ready", listening=True)
    # The window of the bar is much larger than what it shows, and localdive does not click a
    # control behind it. On a small screen only the left and right edges are free.
    practice.open("--screen", "appearance", "--at", "0,40")
    wait_for(lambda: practice.read()["active"], 10, "the practice app is not in front")
    time.sleep(0.5)
    assert not always_overlay.events("input_audio.speech_started"), "it heard speech during silence"

    always_overlay.speak()
    always_overlay.wait("input_audio.speech_started", 5)
    heard = always_overlay.wait("transcript.final", 10)
    done = always_overlay.wait("response.done", 30)

    assert heard["text"] == "Click Back"
    assert done["status"] == "completed", always_overlay.log.read_text(encoding="utf-8")
    wait_for(lambda: practice.read()["events"], 5, "the click did not arrive")
    time.sleep(1)  # A second click or response would arrive by now.
    state = practice.read()
    assert state["events"] == ["open:settings"]
    assert state["presses"] == 1
    assert len(always_overlay.events("transcript.final")) == 1
    assert len(always_overlay.events("response.done")) == 1
