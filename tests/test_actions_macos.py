"""The Quartz events of the macOS backend, built for real and recorded instead of sent."""

import sys
import threading
import time
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest

if sys.platform != "darwin":
    pytest.skip("macOS only", allow_module_level=True)

import Quartz
from Foundation import NSDate, NSRunLoop

import localdive.actions.macos as macos
import localdive.hotkeys.macos as hotkeys_macos
from localdive.actions.macos import MacBackend

COMMAND, SHIFT = Quartz.kCGEventFlagMaskCommand, Quartz.kCGEventFlagMaskShift
FN = Quartz.kCGEventFlagMaskSecondaryFn


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    events: list[Any] = []
    monkeypatch.setattr(Quartz, "CGPreflightPostEventAccess", lambda: True)
    monkeypatch.setattr(Quartz, "CGEventPost", lambda tap, event: events.append(event))
    monkeypatch.setattr(Quartz, "CGEventPostToPid", lambda pid, event: events.append(event))
    monkeypatch.setattr(macos, "_front_pid", lambda: 10)
    return events


def test_double_click_carries_the_click_count(sent: list[Any]) -> None:
    backend = MacBackend()
    backend.move_to(10, 20)
    for clicks in (1, 2):
        backend.mouse_down("left", clicks)
        backend.mouse_up("left", clicks)

    field = Quartz.kCGMouseEventClickState
    counts = [Quartz.CGEventGetIntegerValueField(event, field) for event in sent[1:]]
    assert counts == [1, 1, 2, 2]
    assert all(tuple(Quartz.CGEventGetLocation(event)) == (10, 20) for event in sent)


def test_moving_with_a_held_button_is_a_drag(sent: list[Any]) -> None:
    backend = MacBackend()
    backend.mouse_down("left")
    backend.move_to(5, 5)
    backend.mouse_up("left")
    backend.move_to(6, 6)

    assert [Quartz.CGEventGetType(event) for event in sent] == [
        Quartz.kCGEventLeftMouseDown,
        Quartz.kCGEventLeftMouseDragged,
        Quartz.kCGEventLeftMouseUp,
        Quartz.kCGEventMouseMoved,
    ]


def test_shortcut_carries_its_modifiers(sent: list[Any]) -> None:
    backend = MacBackend()
    backend.key_down("cmd")
    backend.key_down("c")
    backend.key_up("c")
    backend.key_up("cmd")

    flags = [Quartz.CGEventGetFlags(event) for event in sent]
    assert flags == [COMMAND, COMMAND, COMMAND, 0]


@pytest.mark.parametrize(
    "key, expected_code",
    [
        ("a", 12),
        ("q", 0),
    ],
)
def test_shortcut_uses_active_keyboard_layout(
    sent: list[Any],
    monkeypatch: pytest.MonkeyPatch,
    key: str,
    expected_code: int,
) -> None:
    layout = {
        "a": (12, 0),
        "q": (0, 0),
    }

    monkeypatch.setattr(MacBackend, "_layout", lambda self: layout)

    backend = MacBackend()
    backend.key_down("cmd")
    backend.key_down(key)
    backend.key_up(key)
    backend.key_up("cmd")

    field = Quartz.kCGKeyboardEventKeycode

    assert Quartz.CGEventGetIntegerValueField(sent[1], field) == expected_code
    assert Quartz.CGEventGetIntegerValueField(sent[2], field) == expected_code
    assert Quartz.CGEventGetFlags(sent[1]) == COMMAND


def test_shortcut_falls_back_to_us_layout(sent: list[Any], monkeypatch: pytest.MonkeyPatch) -> None:
    layout = {"α": (0, 0), "ψ": (8, 0)}
    monkeypatch.setattr(MacBackend, "_layout", lambda self: layout)

    backend = MacBackend()
    backend.key_down("cmd")
    backend.key_down("c")
    backend.key_up("c")
    backend.key_up("cmd")

    field = Quartz.kCGKeyboardEventKeycode

    assert Quartz.CGEventGetIntegerValueField(sent[1], field) == 8
    assert Quartz.CGEventGetIntegerValueField(sent[2], field) == 8
    assert Quartz.CGEventGetFlags(sent[1]) == COMMAND


def test_shortcut_respects_dvorak_command_switch(
    sent: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    def simulated_event(event: Any) -> SimpleNamespace:
        code = Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventKeycode)
        flags = Quartz.CGEventGetFlags(event)
        expected_code = 8 if flags & COMMAND else 34
        character = "c" if code == expected_code else ""

        return SimpleNamespace(characters=lambda: character)

    monkeypatch.setattr(
        macos,
        "NSEvent",
        SimpleNamespace(eventWithCGEvent_=simulated_event),
    )
    monkeypatch.setattr(
        macos,
        "time",
        SimpleNamespace(monotonic=lambda: 0.0),
    )

    backend = MacBackend()
    assert backend._layout()["c"] == (34, 0)
    backend.key_down("cmd")
    assert backend._layout()["c"] == (8, 0)
    backend.key_down("c")
    backend.key_up("c")
    backend.key_up("cmd")

    field = Quartz.kCGKeyboardEventKeycode

    assert Quartz.CGEventGetIntegerValueField(sent[1], field) == 8
    assert Quartz.CGEventGetIntegerValueField(sent[2], field) == 8
    assert Quartz.CGEventGetFlags(sent[1]) == COMMAND
    assert backend._layout()["c"] == (34, 0)


@pytest.fixture
def layout_reads(monkeypatch: pytest.MonkeyPatch) -> list[threading.Thread]:
    """The threads that read the keyboard layout, a German one: Z and Y have changed places."""
    threads: list[threading.Thread] = []

    def german_event(event: Any) -> SimpleNamespace:
        threads.append(threading.current_thread())
        code = Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventKeycode)
        return SimpleNamespace(characters=lambda: {16: "z", 6: "y"}.get(code, ""))

    event_class = SimpleNamespace(eventWithCGEvent_=german_event)
    monkeypatch.setattr(macos, "NSEvent", event_class)
    monkeypatch.setattr(hotkeys_macos, "NSEvent", event_class)
    return threads


def run_on_worker(work: Callable[[], object], *, event_loop: bool) -> None:
    """Run it on another thread, while this one runs an event loop or only waits."""
    errors: list[BaseException] = []

    def run() -> None:
        try:
            work()
        except BaseException as exc:
            errors.append(exc)

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    end = time.monotonic() + 10
    while worker.is_alive() and time.monotonic() < end:
        if event_loop:
            NSRunLoop.mainRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(0.01))
        else:
            worker.join(0.01)
    assert not worker.is_alive()
    assert errors == []


def test_shortcut_from_a_task_thread_reads_the_layout_on_the_main_thread(
    sent: list[Any], monkeypatch: pytest.MonkeyPatch, layout_reads: list[threading.Thread]
) -> None:
    monkeypatch.setattr(macos, "NSApp", lambda: SimpleNamespace(isRunning=lambda: True))
    backend = MacBackend()

    def press() -> None:
        backend.key_down("cmd")
        backend.key_down("z")
        backend.key_up("z")
        backend.key_up("cmd")

    run_on_worker(press, event_loop=True)

    assert set(layout_reads) == {threading.main_thread()}
    field = Quartz.kCGKeyboardEventKeycode
    assert [Quartz.CGEventGetIntegerValueField(event, field) for event in sent[1:3]] == [16, 16]
    assert Quartz.CGEventGetFlags(sent[1]) == COMMAND


def test_shortcut_without_a_running_app_does_not_wait_for_the_main_thread(
    sent: list[Any], monkeypatch: pytest.MonkeyPatch, layout_reads: list[threading.Thread]
) -> None:
    monkeypatch.setattr(macos, "NSApp", lambda: None)
    backend = MacBackend()

    run_on_worker(lambda: backend.key_down("z"), event_loop=False)

    assert Quartz.CGEventGetIntegerValueField(sent[0], Quartz.kCGKeyboardEventKeycode) == 16


def test_stop_key_reads_the_layout_on_the_main_thread(
    layout_reads: list[threading.Thread],
) -> None:
    run_on_worker(lambda: hotkeys_macos.key_state("z"), event_loop=True)

    assert set(layout_reads) == {threading.main_thread()}


def test_keyboard_event_is_posted_to_the_front_app(
    sent: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    targets: list[int] = []
    monkeypatch.setattr(Quartz, "CGEventPostToPid", lambda pid, event: targets.append(pid))
    monkeypatch.setattr(macos, "_front_pid", lambda: 42)

    MacBackend().key_down("a")

    assert targets == [42]


@pytest.mark.parametrize("key", ["f9", "down", "page_down", "home", "delete"])
def test_special_key_release_clears_the_system_fn_flag(sent: list[Any], key: str) -> None:
    backend = MacBackend()

    backend.key_down(key)
    backend.key_up(key)

    assert Quartz.CGEventGetFlags(sent[-1]) & FN == 0


def test_typed_text_is_the_character_itself(sent: list[Any]) -> None:
    backend = MacBackend()
    for character in ("A", "ğ", "👍"):
        backend.type_character(character)

    texts = [Quartz.CGEventKeyboardGetUnicodeString(event, 8, None, None)[1] for event in sent]
    assert texts == ["A", "A", "ğ", "ğ", "👍", "👍"]
    assert [Quartz.CGEventGetFlags(event) for event in sent] == [0] * 6


def test_key_that_the_layout_lacks_is_an_error(sent: list[Any]) -> None:
    with pytest.raises(ValueError, match="no key for"):
        MacBackend().key_down("字")
    assert sent == []


def test_missing_permission_says_where_to_allow_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Quartz, "CGPreflightPostEventAccess", lambda: False)
    monkeypatch.setattr(Quartz, "CGRequestPostEventAccess", lambda: False)
    with pytest.raises(PermissionError, match="Privacy & Security > Accessibility"):
        MacBackend()


def test_front_pid_ignores_zero_size_transparent_and_own_windows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    own_pid = macos.os.getpid()

    def entry(
        pid: int, *, layer: int = 0, width: float = 800, height: float = 600, alpha: float = 1.0
    ) -> dict[str, object]:
        return {
            "kCGWindowLayer": layer,
            "kCGWindowOwnerPID": pid,
            "kCGWindowAlpha": alpha,
            "kCGWindowBounds": {"X": 0, "Y": 0, "Width": width, "Height": height},
        }

    entries = [
        entry(own_pid),
        entry(10, layer=25),
        entry(20, width=0),
        entry(30, height=0),
        entry(40, alpha=0.0),
        entry(50),
        entry(60),
    ]
    monkeypatch.setattr(Quartz, "CGWindowListCopyWindowInfo", lambda *args: entries)

    assert macos._front_pid() == 50


def test_on_main_thread_times_out_and_skips_late_callback(monkeypatch: pytest.MonkeyPatch) -> None:
    queued: list[Callable[[], None]] = []
    ran: list[str] = []
    monkeypatch.setattr(macos.AppHelper, "callAfter", lambda work: queued.append(work))
    errors: list[BaseException] = []

    def invoke() -> None:
        try:
            macos.on_main_thread(lambda: ran.append("executed"), timeout=0.05)
        except BaseException as exc:
            errors.append(exc)

    thread = threading.Thread(target=invoke, daemon=True)
    thread.start()
    thread.join(timeout=2.0)

    assert not thread.is_alive()
    assert len(errors) == 1
    assert isinstance(errors[0], TimeoutError)
    assert len(queued) == 1

    # Running the queued callback after timeout must not perform the stale work.
    queued[0]()
    assert ran == []
