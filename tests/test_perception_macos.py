"""macOS window reading must not take keyboard focus from the target app."""

import sys

import pytest

if sys.platform != "darwin":
    pytest.skip("macOS only", allow_module_level=True)

import Quartz

import localdive.perception.macos as macos


def test_window_order_is_used_without_querying_keyboard_focus(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def keyboard_focus() -> object:
        raise AssertionError("querying keyboard focus deactivates the target app")

    entries = [
        {
            "kCGWindowNumber": pid,
            "kCGWindowLayer": 0,
            "kCGWindowOwnerPID": pid,
            "kCGWindowBounds": {"X": 0, "Y": 0, "Width": 100, "Height": 100},
            "kCGWindowOwnerName": name,
        }
        for pid, name in ((10, "Front"), (20, "Behind"))
    ]
    monkeypatch.setattr(macos.ax, "AXUIElementCreateSystemWide", keyboard_focus)
    monkeypatch.setattr(Quartz, "CGWindowListCopyWindowInfo", lambda *args: entries)

    found = macos.MacWindows().read()

    assert [window.focused for window, _ in found] == [True, False]


def test_zero_size_windows_are_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    def entry(number: int, pid: int, width: float, height: float) -> dict[str, object]:
        return {
            "kCGWindowNumber": number,
            "kCGWindowLayer": 0,
            "kCGWindowOwnerPID": pid,
            "kCGWindowBounds": {"X": 0, "Y": 0, "Width": width, "Height": height},
            "kCGWindowOwnerName": f"App {pid}",
        }

    entries = [
        entry(1, 10, 0, 100),
        entry(2, 10, 100, 0),
        entry(3, 10, -5, 100),
        entry(4, 20, 800, 600),
        entry(5, 20, 0, 0),
        entry(6, 30, 400, 300),
    ]
    monkeypatch.setattr(Quartz, "CGWindowListCopyWindowInfo", lambda *args: entries)

    found = macos.MacWindows().read()

    assert [(window.id, window.focused) for window, _ in found] == [(4, True), (6, False)]
    assert all(window.box[2] > 0 and window.box[3] > 0 for window, _ in found)
