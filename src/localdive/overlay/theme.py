"""Visual tokens and system preferences for the duplex overlay."""

from __future__ import annotations

import functools
import re
import shutil
import subprocess
import sys
from enum import Enum

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QPainter, QPalette, QPen

TRANSITION_MS = 180
PULSE_MS = 1200

PILL_HEIGHT = 64
PILL_RADIUS = 28
CARD_RADIUS = 22
CONTROL_RADIUS = 16
LABEL_RADIUS = 10
PANEL_MARGIN = 10
DOT_SIZE = 8
FONT_PX = 13
FONT_SMALL_PX = 11
FONT_WEIGHT = QFont.Weight.Medium
SHADOW_PASSES = 5

RING_RADIUS = 18
GHOST_GLIDE_MS = 320
GHOST_FADE_MS = 220
GHOST_LINGER_MS = 420


class Status(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    ACTING = "acting"
    PAUSED = "paused"
    SPEAKING = "speaking"
    ERROR = "error"


class Palette:
    """Semantic colours for one system appearance."""

    def __init__(self, is_dark: bool = True, high_contrast: bool = False) -> None:
        self.is_dark = is_dark
        self.high_contrast = high_contrast
        if is_dark:
            self.panel = QColor(20, 23, 29, 238)
            self.panel_opaque = QColor("#14171D")
            self.panel_alt = QColor(29, 33, 41, 246)
            self.border = QColor(255, 255, 255, 34)
            self.border_strong = QColor(255, 255, 255, 62)
            self.text = QColor("#F4F6F9")
            self.text_dim = QColor("#B3BAC5")
            self.control = QColor(255, 255, 255, 18)
            self.control_hover = QColor(255, 255, 255, 30)
            self.control_active = QColor("#DCE7FA")
            self.control_text = QColor("#14233A")
            self.field = QColor(8, 10, 14, 105)
            self.shadow = QColor(3, 5, 9, 48)
            self.callout_bg = QColor(20, 23, 29, 244)
        else:
            self.panel = QColor(250, 251, 253, 242)
            self.panel_opaque = QColor("#FAFBFD")
            self.panel_alt = QColor(242, 245, 249, 248)
            self.border = QColor(25, 32, 43, 35)
            self.border_strong = QColor(25, 32, 43, 58)
            self.text = QColor("#171A1F")
            self.text_dim = QColor("#555E6B")
            self.control = QColor(23, 34, 51, 15)
            self.control_hover = QColor(23, 34, 51, 26)
            self.control_active = QColor("#1D4F91")
            self.control_text = QColor("#F6F8FC")
            self.field = QColor(255, 255, 255, 210)
            self.shadow = QColor(48, 61, 82, 35)
            self.callout_bg = QColor(250, 251, 253, 248)

        self.accent = QColor("#4D8DFF") if is_dark else QColor("#1D5FBF")
        self.idle = QColor("#87919F") if is_dark else QColor("#687384")
        self.listening = QColor("#42C68A") if is_dark else QColor("#18794E")
        self.thinking = QColor("#72A7FF") if is_dark else QColor("#245EA8")
        self.acting = QColor("#F0AC4D") if is_dark else QColor("#9A5B00")
        self.paused = QColor("#38D6C4") if is_dark else QColor("#0F766E")
        self.speaking = QColor("#BD91FF") if is_dark else QColor("#7046A8")
        self.error = QColor("#FF7770") if is_dark else QColor("#B42318")
        self.danger = QColor("#A52A24") if is_dark else QColor("#A42620")
        self.danger_text = QColor("#FFFFFF")
        self.ring = QColor("#F0AC4D") if is_dark else QColor("#9A5B00")
        if is_dark:
            self.takeover_bg = QColor(15, 42, 46, 246)
            self.takeover_bg_opaque = QColor("#0F2A2E")
            self.takeover_border = QColor(56, 214, 196, 175)
            self.takeover_text = QColor("#ECFEFF")
        else:
            self.takeover_bg = QColor(236, 253, 250, 248)
            self.takeover_bg_opaque = QColor("#ECFDFA")
            self.takeover_border = QColor(15, 118, 110, 155)
            self.takeover_text = QColor("#0D3B38")

        if high_contrast:
            # Windows contrast themes and macOS Increase contrast ask for opaque panels,
            # solid borders and text that stays readable at 7:1 against every panel.
            if is_dark:
                self.panel = QColor("#000000")
                self.panel_opaque = QColor("#000000")
                self.panel_alt = QColor("#0A0A0A")
                self.border = QColor("#FFFFFF")
                self.border_strong = QColor("#FFFFFF")
                self.text = QColor("#FFFFFF")
                self.text_dim = QColor("#EDEDED")
                self.control = QColor("#1F1F1F")
                self.control_hover = QColor("#3A3A3A")
                self.control_active = QColor("#FFD400")
                self.control_text = QColor("#000000")
                self.field = QColor("#000000")
                self.shadow = QColor(0, 0, 0, 120)
                self.callout_bg = QColor("#000000")
                self.idle = QColor("#D6DBE2")
                self.listening = QColor("#7CF0B8")
                self.thinking = QColor("#A9C8FF")
                self.acting = QColor("#FFD08A")
                self.paused = QColor("#7CF0E0")
                self.speaking = QColor("#E0C6FF")
                self.error = QColor("#FF9E99")
                self.accent = QColor("#8FB8FF")
                self.ring = QColor("#FFD400")
                self.takeover_bg = QColor("#000000")
                self.takeover_bg_opaque = QColor("#000000")
                self.takeover_border = QColor("#FFFFFF")
                self.takeover_text = QColor("#FFFFFF")
            else:
                self.panel = QColor("#FFFFFF")
                self.panel_opaque = QColor("#FFFFFF")
                self.panel_alt = QColor("#FFFFFF")
                self.border = QColor("#000000")
                self.border_strong = QColor("#000000")
                self.text = QColor("#000000")
                self.text_dim = QColor("#1A1A1A")
                self.control = QColor("#FFFFFF")
                self.control_hover = QColor("#E6E6E6")
                self.control_active = QColor("#000000")
                self.control_text = QColor("#FFFFFF")
                self.field = QColor("#FFFFFF")
                self.shadow = QColor(0, 0, 0, 80)
                self.callout_bg = QColor("#FFFFFF")
                self.idle = QColor("#2B2B2B")
                self.listening = QColor("#00512E")
                self.thinking = QColor("#123E7A")
                self.acting = QColor("#5A3400")
                self.paused = QColor("#00504A")
                self.speaking = QColor("#3E1E66")
                self.error = QColor("#7A0F08")
                self.accent = QColor("#0B3D91")
                self.ring = QColor("#5A3400")
                self.takeover_bg = QColor("#FFFFFF")
                self.takeover_bg_opaque = QColor("#FFFFFF")
                self.takeover_border = QColor("#000000")
                self.takeover_text = QColor("#000000")

    @classmethod
    def for_mode(cls, mode: str, high_contrast: bool = False) -> Palette:
        return cls(is_dark=mode.lower() == "dark", high_contrast=high_contrast)

    @classmethod
    def system(cls) -> Palette:
        contrast = high_contrast()
        app = QGuiApplication.instance()
        if app is None:
            return cls(True, contrast)
        try:
            scheme = app.styleHints().colorScheme()
            if scheme == Qt.ColorScheme.Light:
                return cls(False, contrast)
            if scheme == Qt.ColorScheme.Dark:
                return cls(True, contrast)
        except (AttributeError, RuntimeError):
            pass
        return cls(app.palette().color(QPalette.ColorRole.Window).lightness() < 128, contrast)

    def for_status(self, status: Status) -> QColor:
        return {
            Status.IDLE: self.idle,
            Status.LISTENING: self.listening,
            Status.THINKING: self.thinking,
            Status.ACTING: self.acting,
            Status.PAUSED: self.paused,
            Status.SPEAKING: self.speaking,
            Status.ERROR: self.error,
        }[status]


def _font_stack() -> list[str]:
    system = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont).family()
    return [
        system,
        "SF Pro Text",
        "Segoe UI Variable",
        "Segoe UI",
        "Helvetica Neue",
        "Cantarell",
        "Noto Sans",
        "DejaVu Sans",
    ]


@functools.lru_cache(maxsize=16)
def font(pixel_size: int = FONT_PX, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    """Return the platform UI font at an explicit pixel size."""
    result = QFont()
    result.setFamilies(_font_stack())
    result.setPixelSize(pixel_size)
    result.setWeight(weight)
    return result


def rgba(color: QColor, alpha: int) -> QColor:
    result = QColor(color)
    result.setAlpha(alpha)
    return result


_reduced: bool | None = None
_os_reduced: bool | None = None


def set_reduced_motion(value: bool | None) -> None:
    global _reduced
    _reduced = value


def reduced_motion() -> bool:
    global _os_reduced
    if _reduced is not None:
        return _reduced
    if _os_reduced is None:
        _os_reduced = _os_prefers_reduced_motion()
    return _os_reduced


_high_contrast: bool | None = None
_os_high_contrast: bool | None = None


def set_high_contrast(value: bool | None) -> None:
    """Override the detected contrast setting; None restores detection."""
    global _high_contrast
    _high_contrast = value


def high_contrast() -> bool:
    global _os_high_contrast
    if _high_contrast is not None:
        return _high_contrast
    if _os_high_contrast is None:
        _os_high_contrast = _os_prefers_high_contrast()
    return _os_high_contrast


def _os_prefers_high_contrast() -> bool:
    if sys.platform == "darwin":
        try:
            from AppKit import NSWorkspace

            return bool(NSWorkspace.sharedWorkspace().accessibilityDisplayShouldIncreaseContrast())
        except Exception:
            return False
    if sys.platform == "win32":
        try:
            import ctypes

            class HIGHCONTRASTW(ctypes.Structure):
                _fields_ = [
                    ("cbSize", ctypes.c_uint),
                    ("dwFlags", ctypes.c_uint),
                    ("lpszDefaultScheme", ctypes.c_wchar_p),
                ]

            high_contrast_on = 0x00000001
            settings = HIGHCONTRASTW()
            settings.cbSize = ctypes.sizeof(HIGHCONTRASTW)
            spi_get_high_contrast = 0x0042
            if not ctypes.windll.user32.SystemParametersInfoW(
                spi_get_high_contrast, settings.cbSize, ctypes.byref(settings), 0
            ):
                return False
            return bool(settings.dwFlags & high_contrast_on)
        except Exception:
            return False
    # Linux keeps the current palettes in this change.
    return False


def motion_duration() -> int:
    return 0 if reduced_motion() else TRANSITION_MS


def _os_prefers_reduced_motion() -> bool:
    if sys.platform == "darwin":
        try:
            from AppKit import NSWorkspace

            return bool(NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion())
        except Exception:
            return False
    if sys.platform == "win32":
        try:
            import ctypes

            enabled = ctypes.c_int(1)
            get_client_area_animation = 0x1042
            if not ctypes.windll.user32.SystemParametersInfoW(
                get_client_area_animation, 0, ctypes.byref(enabled), 0
            ):
                return False
            return not enabled.value
        except Exception:
            return False
    if sys.platform.startswith("linux"):
        return _gnome_animations_disabled()
    return False


def _gnome_animations_disabled() -> bool:
    gsettings = shutil.which("gsettings")
    if gsettings is None:
        return False
    try:
        # The overlay waits for this answer, so a stuck settings service must not hold it up.
        result = subprocess.run(
            [gsettings, "get", "org.gnome.desktop.interface", "enable-animations"],
            capture_output=True,
            text=True,
            timeout=1,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0 and result.stdout.strip() == "false"


_square_corners = False
_BORDER_RADIUS = re.compile(r"(border(?:-[a-z]+)*-radius\s*:\s*)[^;}]+")


def set_square_corners(value: bool) -> None:
    global _square_corners
    _square_corners = bool(value)


def corner(radius: float) -> float:
    """The radius to paint with: zero when the user asked for square corners."""
    return 0 if _square_corners else radius


def stylesheet(qss: str) -> str:
    """A Qt stylesheet with its corners squared when the user asked for that."""
    return _BORDER_RADIUS.sub(r"\g<1>0px", qss) if _square_corners else qss


def square_window(widget) -> None:
    """Ask Windows 11 not to round a top-level window. Older Windows ignores the request."""
    # winId() is a real window only on the native platform.
    if not _square_corners or QGuiApplication.platformName() != "windows":
        return
    try:
        import ctypes

        window_corner_preference = 33
        do_not_round = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(int(widget.winId())),
            window_corner_preference,
            ctypes.byref(do_not_round),
            ctypes.sizeof(do_not_round),
        )
    except Exception:
        return


def draw_shadow(painter: QPainter, body: QRect, radius: int, color: QColor) -> None:
    """Paint a compact stack of tinted shadow passes."""
    painter.setPen(Qt.PenStyle.NoPen)
    for step in range(SHADOW_PASSES, 0, -1):
        grow = step * 2
        shadow = QColor(color)
        shadow.setAlpha(max(3, color.alpha() // (step + 1)))
        painter.setBrush(shadow)
        painter.drawRoundedRect(
            body.adjusted(-grow, -grow + 4, grow, grow + 7),
            corner(radius + grow),
            corner(radius + grow),
        )


def draw_glass(painter: QPainter, body: QRect, radius: int, bg: QColor, border: QColor) -> None:
    painter.setBrush(bg)
    painter.setPen(QPen(border, 1.0))
    painter.drawRoundedRect(body.adjusted(0, 0, -1, -1), corner(radius), corner(radius))
    highlight = QColor(255, 255, 255, 22 if bg.lightness() < 128 else 95)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(highlight, 1.0))
    painter.drawRoundedRect(body.adjusted(1, 1, -2, -2), corner(radius - 1), corner(radius - 1))


def placeholder_color(widget, color: QColor) -> None:
    palette = widget.palette()
    palette.setColor(QPalette.ColorRole.PlaceholderText, color)
    widget.setPalette(palette)
