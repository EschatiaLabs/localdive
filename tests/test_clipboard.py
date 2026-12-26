"""The clipboard watch of each system, on stand-ins. The real clipboard is never touched."""

import ctypes
import sys
from types import SimpleNamespace
from typing import Any

import pytest

from localdive.perception.clipboard import watch_clipboard


def windows(monkeypatch: pytest.MonkeyPatch, numbers: list[int]) -> None:
    def number() -> int:
        return numbers.pop(0)

    user32 = SimpleNamespace(GetClipboardSequenceNumber=number)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "WinDLL", lambda name: user32, raising=False)


def macos(monkeypatch: pytest.MonkeyPatch, numbers: list[int]) -> None:
    board = SimpleNamespace(changeCount=lambda: numbers.pop(0))
    pasteboard = SimpleNamespace(generalPasteboard=lambda: board)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setitem(sys.modules, "AppKit", SimpleNamespace(NSPasteboard=pasteboard))


@pytest.mark.parametrize("system", [windows, macos])
@pytest.mark.parametrize(("numbers", "expected"), [([7, 8], True), ([7, 7], False)])
def test_a_change_of_the_system_counter_is_a_write(
    monkeypatch: pytest.MonkeyPatch, system: Any, numbers: list[int], expected: bool
) -> None:
    system(monkeypatch, list(numbers))

    with watch_clipboard() as written:
        assert written() is expected


def test_windows_without_clipboard_access_is_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    windows(monkeypatch, [0])

    with watch_clipboard() as written:
        assert written is None


def test_windows_losing_clipboard_access_is_not_a_write(monkeypatch: pytest.MonkeyPatch) -> None:
    windows(monkeypatch, [7, 0])

    with watch_clipboard() as written:
        assert written() is False


class XServer:
    """The calls of python-xlib that the watch makes, and the events a server would send."""

    def __init__(self, *, xfixes: bool = True) -> None:
        self.extension_event = SimpleNamespace(SetSelectionOwnerNotify=(87, 0))
        self.xfixes = xfixes
        self.events: list[Any] = []
        self.watched: list[int] = []
        self.closed = False

    def has_extension(self, name: str) -> bool:
        return self.xfixes

    def intern_atom(self, name: str) -> int:
        return {"CLIPBOARD": 300}[name]

    def screen(self) -> Any:
        return SimpleNamespace(root="root")

    def xfixes_query_version(self) -> None:
        pass

    def xfixes_select_selection_input(self, window: Any, selection: int, mask: int) -> None:
        self.watched.append(selection)

    def sync(self) -> None:
        pass

    def pending_events(self) -> int:
        return len(self.events)

    def next_event(self) -> Any:
        return self.events.pop(0)

    def close(self) -> None:
        self.closed = True


def owner(window: int, selection: int = 300, code: tuple[int, int] = (87, 0)) -> Any:
    return SimpleNamespace(type=code[0], sub_code=code[1], owner=window, selection=selection)


def x11(monkeypatch: pytest.MonkeyPatch, server: XServer) -> None:
    from Xlib import display

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(display, "Display", lambda: server)


@pytest.mark.parametrize(
    ("events", "expected"),
    [
        ([owner(41)], True),
        ([], False),
        ([owner(0)], False),  # the clipboard was emptied
        ([owner(41, selection=1)], False),  # only marked text, the primary selection
        ([SimpleNamespace(type=22)], False),
    ],
)
def test_x11_tells_when_a_window_takes_the_clipboard(
    monkeypatch: pytest.MonkeyPatch, events: list[Any], expected: bool
) -> None:
    server = XServer()
    x11(monkeypatch, server)

    with watch_clipboard() as written:
        server.events.extend(events)

        assert written() is expected

    assert server.watched == [300]
    assert server.closed


def test_x11_without_xfixes_is_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    server = XServer(xfixes=False)
    x11(monkeypatch, server)

    with watch_clipboard() as written:
        assert written is None

    assert server.closed


def test_a_system_that_fails_is_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_display() -> Any:
        raise OSError("no display")

    from Xlib import display

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(display, "Display", no_display)

    with watch_clipboard() as written:
        assert written is None
