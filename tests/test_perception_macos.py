"""macOS window reading must not take keyboard focus from the target app."""

import sys
from typing import Any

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


def test_transparent_windows_are_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    def entry(number: int, pid: int, alpha: float) -> dict[str, object]:
        return {
            "kCGWindowNumber": number,
            "kCGWindowLayer": 0,
            "kCGWindowOwnerPID": pid,
            "kCGWindowAlpha": alpha,
            "kCGWindowBounds": {"X": 0, "Y": 0, "Width": 800, "Height": 600},
            "kCGWindowOwnerName": f"App {pid}",
        }

    entries = [entry(1, 10, 0.0), entry(2, 20, 1.0), entry(3, 30, 1.0)]
    monkeypatch.setattr(Quartz, "CGWindowListCopyWindowInfo", lambda *args: entries)
    monkeypatch.setattr(macos, "_own_app_is_active", lambda: False)

    found = macos.MacWindows().read()

    assert [(window.id, window.focused) for window, _ in found] == [(2, True), (3, False)]


def test_active_own_app_keeps_background_windows_unfocused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    own_pid = macos.os.getpid()
    entries = [
        {
            "kCGWindowNumber": 1,
            "kCGWindowLayer": 25,
            "kCGWindowOwnerPID": own_pid,
            "kCGWindowBounds": {"X": 100, "Y": 100, "Width": 300, "Height": 60},
            "kCGWindowOwnerName": "localdive",
        },
        {
            "kCGWindowNumber": 2,
            "kCGWindowLayer": 0,
            "kCGWindowOwnerPID": 20,
            "kCGWindowBounds": {"X": 0, "Y": 0, "Width": 800, "Height": 600},
            "kCGWindowOwnerName": "Safari",
        },
    ]
    monkeypatch.setattr(Quartz, "CGWindowListCopyWindowInfo", lambda *args: entries)
    monkeypatch.setattr(macos, "_own_app_is_active", lambda: True)

    found = macos.MacWindows().read()

    assert [(window.id, window.focused) for window, _ in found] == [(1, True), (2, False)]


def test_activate_yields_cooperatively_when_own_app_is_active(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    calls: list[tuple[str, object]] = []
    target = SimpleNamespace(
        activateFromApplication_options_=lambda source, opts: (
            calls.append(("activateFrom", (source, opts))) or True
        ),
        activateWithOptions_=lambda opts: calls.append(("activateWith", opts)) or True,
    )
    current = SimpleNamespace(isActive=lambda: True)
    ns_app = SimpleNamespace(yieldActivationToApplication_=lambda app: calls.append(("yield", app)))
    monkeypatch.setattr(
        macos,
        "NSRunningApplication",
        SimpleNamespace(
            runningApplicationWithProcessIdentifier_=lambda pid: target,
            currentApplication=lambda: current,
        ),
    )
    monkeypatch.setattr(macos, "NSApplication", SimpleNamespace(sharedApplication=lambda: ns_app))
    monkeypatch.setattr("localdive.actions.macos._app_is_running", lambda: False)

    macos._activate_app(20)

    assert calls == [("yield", target), ("activateFrom", (current, 0))]


@pytest.mark.parametrize("own_active", [False, True])
def test_activate_routes_through_main_thread_when_app_is_running(
    monkeypatch: pytest.MonkeyPatch, own_active: bool
) -> None:
    from types import SimpleNamespace

    calls: list[object] = []
    timeouts: list[float | None] = []
    target = SimpleNamespace(
        activateFromApplication_options_=lambda source, opts: calls.append("activateFrom") or True,
        activateWithOptions_=lambda opts: calls.append(("activateWith", opts)) or True,
    )
    current = SimpleNamespace(isActive=lambda: own_active)
    ns_app = SimpleNamespace(yieldActivationToApplication_=lambda app: calls.append("yield"))

    def fake_on_main_thread(work: Any, *, timeout: float | None = None) -> Any:
        timeouts.append(timeout)
        return work()

    monkeypatch.setattr(
        macos,
        "NSRunningApplication",
        SimpleNamespace(
            runningApplicationWithProcessIdentifier_=lambda pid: target,
            currentApplication=lambda: current,
        ),
    )
    monkeypatch.setattr(macos, "NSApplication", SimpleNamespace(sharedApplication=lambda: ns_app))
    monkeypatch.setattr("localdive.actions.macos._app_is_running", lambda: True)
    monkeypatch.setattr("localdive.actions.macos.on_main_thread", fake_on_main_thread)

    macos._activate_app(20)

    assert timeouts == [macos._ACTIVATE_TIMEOUT_S]
    if own_active:
        assert calls == ["yield", "activateFrom"]
    else:
        assert calls == [("activateWith", 2)]


@pytest.mark.parametrize("has_selector", [True, False])
def test_activate_falls_back_when_cooperative_activation_declines_or_is_missing(
    monkeypatch: pytest.MonkeyPatch, has_selector: bool
) -> None:
    from types import SimpleNamespace

    calls: list[tuple[str, object]] = []
    attrs: dict[str, Any] = {
        "activateWithOptions_": lambda opts: calls.append(("activateWith", opts)) or True
    }
    if has_selector:
        attrs["activateFromApplication_options_"] = lambda source, opts: (
            calls.append(("activateFrom", opts)) or False
        )
    target = SimpleNamespace(**attrs)
    current = SimpleNamespace(isActive=lambda: True)
    ns_app = SimpleNamespace(yieldActivationToApplication_=lambda app: calls.append(("yield", app)))
    monkeypatch.setattr(
        macos,
        "NSRunningApplication",
        SimpleNamespace(
            runningApplicationWithProcessIdentifier_=lambda pid: target,
            currentApplication=lambda: current,
        ),
    )
    monkeypatch.setattr(macos, "NSApplication", SimpleNamespace(sharedApplication=lambda: ns_app))
    monkeypatch.setattr("localdive.actions.macos._app_is_running", lambda: False)

    macos._activate_app(20)

    if has_selector:
        assert calls == [("yield", target), ("activateFrom", 0), ("activateWith", 2)]
    else:
        assert calls == [("yield", target), ("activateWith", 2)]


def test_activate_handles_main_thread_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    def raise_timeout(work: Any, *, timeout: float | None = None) -> Any:
        raise TimeoutError("main thread busy")

    monkeypatch.setattr("localdive.actions.macos._app_is_running", lambda: True)
    monkeypatch.setattr("localdive.actions.macos.on_main_thread", raise_timeout)

    macos._activate_app(20)


def test_activate_returns_false_when_target_stays_unfocused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from localdive.perception.windows import Window

    target = Window(2, "Example", "Safari", 20, (0, 0, 800, 600), focused=False)
    windows = macos.MacWindows()
    clock = [0.0]

    def advance(seconds: float) -> None:
        clock[0] += seconds

    monkeypatch.setattr(windows, "_element", lambda w: (object(), None))
    monkeypatch.setattr(macos.ax, "AXUIElementSetAttributeValue", lambda *args: 0)
    monkeypatch.setattr(macos, "_activate_app", lambda pid: None)
    monkeypatch.setattr(macos.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(macos.time, "sleep", advance)
    monkeypatch.setattr(
        windows,
        "read",
        lambda: [
            (Window(1, "localdive", "localdive", 10, (0, 0, 200, 50), focused=True), True),
            (target, False),
        ],
    )

    assert windows.activate(target) is False


def test_activate_returns_false_when_no_windows_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from localdive.perception.windows import Window

    target = Window(2, "Example", "Safari", 20, (0, 0, 800, 600), focused=True)
    windows = macos.MacWindows()
    clock = [0.0]

    monkeypatch.setattr(windows, "_element", lambda w: (object(), None))
    monkeypatch.setattr(macos.ax, "AXUIElementSetAttributeValue", lambda *args: 0)
    monkeypatch.setattr(macos, "_activate_app", lambda pid: None)
    monkeypatch.setattr(macos.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(macos.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(windows, "read", lambda: [])

    assert windows.activate(target) is False
