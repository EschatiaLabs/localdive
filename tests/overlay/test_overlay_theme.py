import math
import subprocess

import pytest
from PySide6.QtGui import QColor

from localdive.overlay import theme
from localdive.overlay.theme import Palette, Status


def _luminance(rgb: tuple[int, int, int]) -> float:
    def channel(value: float) -> float:
        value /= 255
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4

    red, green, blue = (channel(value) for value in rgb)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(a: QColor, b: QColor) -> float:
    first = _luminance((a.red(), a.green(), a.blue()))
    second = _luminance((b.red(), b.green(), b.blue()))
    high, low = sorted((first, second), reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("dark", [False, True])
def test_palette_keeps_text_and_controls_at_wcag_aa(dark: bool) -> None:
    palette = Palette.for_mode("dark" if dark else "light")

    assert _contrast(palette.text, palette.panel_opaque) >= 7
    assert _contrast(palette.text_dim, palette.panel_opaque) >= 4.5
    assert _contrast(palette.control_text, palette.control_active) >= 4.5
    assert _contrast(palette.danger_text, palette.danger) >= 4.5
    assert _contrast(palette.takeover_text, palette.takeover_bg_opaque) >= 7
    assert _contrast(palette.paused, palette.takeover_bg_opaque) >= 4.5
    assert _contrast(palette.paused, palette.panel_opaque) >= 4.5


def test_light_and_dark_palettes_are_distinct() -> None:
    light = Palette.for_mode("light")
    dark = Palette.for_mode("dark")

    assert light.is_dark is False
    assert dark.is_dark is True
    assert light.panel.lightness() > dark.panel.lightness()
    assert light.text.lightness() < dark.text.lightness()


def test_every_operating_state_has_a_colour() -> None:
    palette = Palette.for_mode("dark")

    assert {palette.for_status(status).name() for status in Status} == {
        palette.idle.name(),
        palette.listening.name(),
        palette.thinking.name(),
        palette.acting.name(),
        palette.paused.name(),
        palette.speaking.name(),
        palette.error.name(),
    }


def test_motion_uses_the_brief_duration_and_respects_reduction() -> None:
    theme.set_reduced_motion(False)
    assert 150 <= theme.motion_duration() <= 250
    theme.set_reduced_motion(True)
    assert theme.motion_duration() == 0
    theme.set_reduced_motion(None)


@pytest.mark.parametrize(
    ("returncode", "stdout", "reduced"),
    [
        (0, "false\n", True),
        (0, "true\n", False),
        (0, "", False),
        # A missing schema or key makes gsettings exit with 1.
        (1, "", False),
        (1, "false\n", False),
    ],
)
def test_linux_follows_the_gnome_animation_setting(
    monkeypatch: pytest.MonkeyPatch, returncode: int, stdout: str, reduced: bool
) -> None:
    calls = []

    def run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, returncode, stdout, "")

    monkeypatch.setattr(theme.sys, "platform", "linux")
    monkeypatch.setattr(theme.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(theme.subprocess, "run", run)

    assert theme._os_prefers_reduced_motion() is reduced
    [(command, kwargs)] = calls
    assert command == [
        "/usr/bin/gsettings",
        "get",
        "org.gnome.desktop.interface",
        "enable-animations",
    ]
    assert 0 < kwargs["timeout"] <= 2


def test_linux_without_gsettings_keeps_motion(monkeypatch: pytest.MonkeyPatch) -> None:
    def run(*args: object, **kwargs: object) -> None:
        pytest.fail("gsettings is not installed, so nothing should run")

    monkeypatch.setattr(theme.sys, "platform", "linux")
    monkeypatch.setattr(theme.shutil, "which", lambda name: None)
    monkeypatch.setattr(theme.subprocess, "run", run)

    assert theme._os_prefers_reduced_motion() is False


@pytest.mark.parametrize("reduced", [True, False])
def test_macos_follows_reduce_motion_setting(
    monkeypatch: pytest.MonkeyPatch, reduced: bool
) -> None:
    import sys
    import types

    calls = []

    class FakeWorkspace:
        def accessibilityDisplayShouldReduceMotion(self) -> bool:
            calls.append(True)
            return reduced

    fake_ns_workspace = types.SimpleNamespace(sharedWorkspace=lambda: FakeWorkspace())
    fake_appkit = types.ModuleType("AppKit")
    fake_appkit.NSWorkspace = fake_ns_workspace  # type: ignore[attr-defined]

    monkeypatch.setattr(theme.sys, "platform", "darwin")
    monkeypatch.setitem(sys.modules, "AppKit", fake_appkit)

    assert theme._os_prefers_reduced_motion() is reduced
    assert calls == [True]


def test_macos_keeps_motion_when_appkit_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    import sys
    import types

    class FakeWorkspace:
        def accessibilityDisplayShouldReduceMotion(self) -> bool:
            raise RuntimeError("workspace unavailable")

    fake_appkit = types.ModuleType("AppKit")
    fake_appkit.NSWorkspace = types.SimpleNamespace(sharedWorkspace=lambda: FakeWorkspace())  # type: ignore[attr-defined]

    monkeypatch.setattr(theme.sys, "platform", "darwin")
    monkeypatch.setitem(sys.modules, "AppKit", fake_appkit)

    assert theme._os_prefers_reduced_motion() is False


@pytest.mark.parametrize(
    ("call_ok", "animations_enabled", "expected_reduced"),
    [
        (1, 0, True),
        (1, 1, False),
        (0, 0, False),
    ],
)
def test_windows_follows_client_area_animation_setting(
    monkeypatch: pytest.MonkeyPatch,
    call_ok: int,
    animations_enabled: int,
    expected_reduced: bool,
) -> None:
    import ctypes
    import sys
    import types

    calls = []

    def system_parameters_info_w(action: int, param: int, out_ptr: object, win_ini: int) -> int:
        calls.append((action, param, win_ini))
        target = ctypes.cast(out_ptr, ctypes.POINTER(ctypes.c_int))
        target.contents.value = animations_enabled
        return call_ok

    fake_ctypes = types.SimpleNamespace(
        c_int=ctypes.c_int,
        byref=ctypes.byref,
        windll=types.SimpleNamespace(
            user32=types.SimpleNamespace(SystemParametersInfoW=system_parameters_info_w)
        ),
    )

    monkeypatch.setattr(theme.sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "ctypes", fake_ctypes)

    assert theme._os_prefers_reduced_motion() is expected_reduced
    assert calls == [(0x1042, 0, 0)]


def test_windows_keeps_motion_when_system_call_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    import ctypes
    import sys
    import types

    def system_parameters_info_w(*args: object) -> int:
        raise OSError("user32 failure")

    fake_ctypes = types.SimpleNamespace(
        c_int=ctypes.c_int,
        byref=ctypes.byref,
        windll=types.SimpleNamespace(
            user32=types.SimpleNamespace(SystemParametersInfoW=system_parameters_info_w)
        ),
    )

    monkeypatch.setattr(theme.sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "ctypes", fake_ctypes)

    assert theme._os_prefers_reduced_motion() is False


@pytest.mark.parametrize(
    "error", [subprocess.TimeoutExpired("gsettings", 1), OSError("cannot execute")]
)
def test_linux_keeps_motion_when_gsettings_fails(
    monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    def run(*args: object, **kwargs: object) -> None:
        raise error

    monkeypatch.setattr(theme.sys, "platform", "linux")
    monkeypatch.setattr(theme.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(theme.subprocess, "run", run)

    assert theme._os_prefers_reduced_motion() is False


def test_geometry_tokens_match_the_overlay_brief() -> None:
    assert theme.PILL_RADIUS == 28
    assert theme.CARD_RADIUS <= theme.PILL_RADIUS
    assert math.isfinite(theme.PANEL_MARGIN)


@pytest.mark.parametrize("dark", [False, True])
def test_high_contrast_palette_is_opaque_and_reaches_seven_to_one(dark: bool) -> None:
    palette = Palette.for_mode("dark" if dark else "light", high_contrast=True)

    assert palette.high_contrast
    surfaces = (
        palette.panel,
        palette.panel_alt,
        palette.panel_opaque,
        palette.callout_bg,
        palette.field,
        palette.takeover_bg,
        palette.takeover_bg_opaque,
    )
    for surface in surfaces:
        assert surface.alpha() == 255, "high contrast panels must be opaque"
    for panel in (palette.panel, palette.panel_alt):
        assert _contrast(palette.text, panel) >= 7
        assert _contrast(palette.text_dim, panel) >= 7
        for status in Status:
            assert _contrast(palette.for_status(status), panel) >= 7
    assert _contrast(palette.takeover_text, palette.takeover_bg_opaque) >= 7
    assert _contrast(palette.paused, palette.takeover_bg_opaque) >= 7


def test_high_contrast_override_drives_the_system_palette() -> None:
    theme.set_high_contrast(True)
    try:
        assert theme.high_contrast() is True
        assert Palette.system().high_contrast is True
        assert Palette.system().panel.alpha() == 255
    finally:
        theme.set_high_contrast(None)
    assert Palette.system().high_contrast is False
