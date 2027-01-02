"""Local model selection and quick-check dialogs opened from the overlay and tray."""

from __future__ import annotations

import os
import platform
import queue
import re
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Sequence
from contextlib import suppress
from copy import deepcopy
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from PySide6.QtCore import (
    QModelIndex,
    QPointF,
    QProcess,
    QProcessEnvironment,
    QRect,
    QSize,
    QStringListModel,
    Qt,
    QTimer,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QIcon,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QCompleter,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from localdive import config as config_module
from localdive import gpu as gpu_module
from localdive import install as install_module
from localdive.overlay import strings, theme
from localdive.overlay.audio_settings import (
    AudioSettingsPanel,
    settings_panel_stylesheet,
    settings_tab_stylesheet,
)
from localdive.overlay.general_settings import GeneralSettingsPanel
from localdive.overlay.settings_controls import (
    ChevronComboBox,
    ContentHeightFrame,
    ContentHeightLabel,
    InfoBadge,
)
from localdive.providers import trace_engine
from localdive.providers.detect import RuntimeInfo, detect_runtimes

_ADAPTERS = ("deixis", "holo", "uitars", "qwen2.5-vl", "os-atlas", "generic-json")
_ADAPTER_TOOLTIPS: dict[str, str] = {
    "deixis": "Normalized 0-1000 coordinates used by Deixis grounding models.",
    "holo": "Click coordinate syntax used by Holo grounding models.",
    "uitars": "Coordinate format used by UI-TARS models.",
    "qwen2.5-vl": "Bounding-box/point format used by Qwen2.5-VL models.",
    "os-atlas": "Coordinate format used by OS-Atlas grounding models.",
    "generic-json": "Standard JSON {x, y} format for general vision language models.",
}
_ROLES = ("brain", "eyes", "decider")
_ENV_VAR_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_UPPER_ENV_VAR_RE = re.compile(r"^[A-Z_][A-Z0-9_]*$")
_SECRET_KEY_PREFIXES = (
    "hf_",
    "gsk_",
    "sk_",
    "sk-",
    "pk_",
    "pk-",
    "rk_",
    "ghp_",
    "gho_",
    "ghu_",
    "ghs_",
    "ghr_",
    "github_pat_",
    "AIza",
    "xai-",
    "nvapi-",
    "glpat-",
    "csk-",
    "pplx-",
)
_LOOPBACK_HOSTS = frozenset({"", "127.0.0.1", "localhost", "::1"})


def _is_valid_api_key_env(name: str) -> bool:
    """Accept only env-var names, refusing pasted tokens like ``hf_...`` or ``gsk_...``."""
    if not name or not _ENV_VAR_RE.match(name):
        return False
    if name.startswith(_SECRET_KEY_PREFIXES):
        return False
    return bool(_UPPER_ENV_VAR_RE.match(name)) or name in os.environ


def _parse_api_url_host(url: str) -> tuple[str, bool]:
    """Extract lowercase hostname safely, returning ``(host, is_invalid)``.

    Handles schemeless addresses such as ``api.example.com/v1`` so remote warnings still
    trigger, and catches ``ValueError`` on malformed input such as ``http://[``.
    """
    raw = url.strip()
    if not raw:
        return "", False
    candidate = raw if "://" in raw else f"https://{raw}"
    try:
        parsed = urlsplit(candidate)
        _ = parsed.port
        host = (parsed.hostname or "").strip().lower()
    except ValueError:
        return "", True
    if not host:
        return "", True
    return host, False


_API_PRESETS: tuple[tuple[str, str, str, str, str], ...] = (
    # (preset_id, label_or_key, runtime, default_base_url, default_api_key_env)
    ("", "settings_api_provider_local", "", "", ""),
    ("ollama", "Ollama (http://127.0.0.1:11434/v1)", "ollama", "http://127.0.0.1:11434/v1", ""),
    (
        "lmstudio",
        "LM Studio (http://127.0.0.1:1234/v1)",
        "lmstudio",
        "http://127.0.0.1:1234/v1",
        "",
    ),
    (
        "llama.cpp",
        "llama.cpp (http://127.0.0.1:8080/v1)",
        "llama.cpp",
        "http://127.0.0.1:8080/v1",
        "",
    ),
    ("vllm", "vLLM (http://127.0.0.1:8000/v1)", "vllm", "http://127.0.0.1:8000/v1", ""),
    (
        "trace-engine",
        "Trace Engine (http://127.0.0.1:47631/v1)",
        "trace-engine",
        "http://127.0.0.1:47631/v1",
        config_module.TRACE_ENGINE_KEY_ENV,
    ),
    (
        "hosted:ollama",
        "Ollama Cloud (https://ollama.com/v1)",
        "openai",
        "https://ollama.com/v1",
        "OLLAMA_API_KEY",
    ),
    (
        "hosted:hf",
        "Hugging Face (https://router.huggingface.co/v1)",
        "openai",
        "https://router.huggingface.co/v1",
        "HF_TOKEN",
    ),
    ("openai", "settings_api_provider_custom", "openai", "", "OPENAI_API_KEY"),
)

_MODEL_NAME_ROLE = int(Qt.ItemDataRole.UserRole)
_ITEM_KIND_ROLE = _MODEL_NAME_ROLE + 1
_MODEL_META_ROLE = _MODEL_NAME_ROLE + 2
_MODEL_FAVORITE_ROLE = _MODEL_NAME_ROLE + 3

_NATURAL_NUM_RE = re.compile(r"(\d+)")
_EMBEDDING_HINTS = ("embed", "bge-", "minilm", "e5-", "rerank")
_VISION_FAMILIES = (
    "qwen3.5",
    "qwen2.5-vl",
    "qwen2.5vl",
    "qwen2-vl",
    "qwen2vl",
    "qwen3-vl",
    "qwen3vl",
    "deixis",
    "holo",
    "ui-tars",
    "os-atlas",
    "llava",
    "bakllava",
    "moondream",
    "minicpm-v",
    "pixtral",
    "llama3.2-vision",
    "gemma3",
    "gemma4",
    "internvl",
    "molmo",
    "omni",
    "vision",
    "-vl",
)
_TEXT_ONLY_FAMILIES = (
    "hermes3",
    "hermes2",
    "llama3.3",
    "llama3.2",
    "llama3.1",
    "llama3",
    "mistral",
    "mixtral",
    "phi4",
    "phi3",
    "deepseek-r1",
    "deepseek-coder",
    "codellama",
    "qwen2.5",
    "qwen3",
    "gemma2",
    "command-r",
    "starcoder",
)

_CANDIDATE_CHECK_SCRIPT = (
    "import sys; "
    "from pathlib import Path; "
    "from localdive import api, cli, config, report; "
    "report.use_safe_output(); "
    "runtime = api.Runtime(config.load_config(Path(sys.argv[1]))); "
    "report.print_events(runtime.bus, cli.typer.echo); "
    "cli._report(cli.settings_checks(runtime))"
)


def _resolve_palette(parent: QWidget | None, palette: theme.Palette | None = None) -> theme.Palette:
    if palette is not None:
        return palette
    for attr in ("_palette", "_p"):
        candidate = getattr(parent, attr, None)
        if isinstance(candidate, theme.Palette):
            return candidate
    return theme.Palette.system()


def _dialog_icon(palette: theme.Palette) -> QIcon:
    """Paint a HiDPI window icon so dialogs never fall back to the default Qt logo."""
    icon = QIcon()
    for scale in (1, 2):
        size = 32
        pixmap = QPixmap(size * scale, size * scale)
        pixmap.fill(QColor(0, 0, 0, 0))
        pixmap.setDevicePixelRatio(float(scale))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(theme.rgba(palette.text, 90), 1.5))
        painter.setBrush(palette.panel_opaque)
        painter.drawEllipse(3, 3, 26, 26)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.rgba(palette.listening, 55))
        painter.drawEllipse(QPointF(16.0, 16.0), 8.0, 8.0)
        painter.setBrush(palette.listening)
        painter.drawEllipse(QPointF(16.0, 16.0), 4.5, 4.5)
        painter.end()
        icon.addPixmap(pixmap)
    return icon


def _apply_dialog_theme(
    dialog: QDialog,
    palette: theme.Palette,
    *,
    extra_stylesheet: str = "",
) -> None:
    """Apply an explicit high-contrast palette and stylesheet matching the overlay theme."""
    if palette.is_dark:
        bg = palette.panel_opaque.name()
        surface = "#1C2029"
        field_bg = "#11141B"
        popup_bg = "#191E27"
        border = "#333A48"
        button_bg = "#252B37"
        button_hover = "#31394A"
        button_pressed = "#3A4458"
        button_disabled_bg = "#1A1F28"
        button_disabled_fg = "#6D7685"
        selection_bg = "#2D5AA6"
        selection_fg = "#FFFFFF"
        tooltip_bg = "#232936"
    else:
        bg = palette.panel_opaque.name()
        surface = "#F1F4F8"
        field_bg = "#FFFFFF"
        popup_bg = "#FFFFFF"
        border = "#C6CFDC"
        button_bg = "#E7EDF5"
        button_hover = "#DCE4F0"
        button_pressed = "#CFD9E8"
        button_disabled_bg = "#EFF2F6"
        button_disabled_fg = "#8B95A5"
        selection_bg = "#1D5FBF"
        selection_fg = "#FFFFFF"
        tooltip_bg = "#FFFFFF"

    text = palette.text.name()
    dim = palette.text_dim.name()
    accent = palette.accent.name()
    warning = palette.acting.name()
    ok = palette.listening.name()
    error = palette.error.name()
    primary_bg = palette.control_active.name()
    primary_fg = palette.control_text.name()

    qt_palette = dialog.palette()
    qt_palette.setColor(QPalette.ColorRole.Window, QColor(bg))
    qt_palette.setColor(QPalette.ColorRole.WindowText, QColor(text))
    qt_palette.setColor(QPalette.ColorRole.Base, QColor(field_bg))
    qt_palette.setColor(QPalette.ColorRole.AlternateBase, QColor(surface))
    qt_palette.setColor(QPalette.ColorRole.Text, QColor(text))
    qt_palette.setColor(QPalette.ColorRole.Button, QColor(button_bg))
    qt_palette.setColor(QPalette.ColorRole.ButtonText, QColor(text))
    qt_palette.setColor(QPalette.ColorRole.Highlight, QColor(selection_bg))
    qt_palette.setColor(QPalette.ColorRole.HighlightedText, QColor(selection_fg))
    qt_palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(tooltip_bg))
    qt_palette.setColor(QPalette.ColorRole.ToolTipText, QColor(text))
    qt_palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(dim))
    dialog.setAutoFillBackground(True)
    dialog.setStyleSheet(
        f"""
        QDialog, QMessageBox {{
            background-color: {bg};
            color: {text};
        }}
        QScrollArea#settingsScrollArea,
        QWidget#settingsScrollViewport,
        QWidget#modelsSettingsPanel,
        QWidget#audioSettingsPanel,
        QWidget#generalSettingsPanel {{
            background-color: {bg};
            color: {text};
            border: none;
        }}
        QFrame#settingsCard {{
            background-color: {surface};
            border: 1px solid {border};
            border-radius: 10px;
        }}
        QLabel {{
            color: {text};
            background: transparent;
        }}
        QLabel#sectionTitle {{
            color: {text};
            font-weight: 600;
            font-size: 13px;
        }}
        QLabel#description {{
            color: {dim};
            font-size: 12px;
        }}
        QLabel#infoBadge {{
            color: {dim};
            background-color: {button_bg};
            border: 1px solid {border};
            border-radius: 9px;
            font-size: 11px;
            font-weight: 700;
        }}
        QLabel#runtimeBadge {{
            color: {dim};
            background-color: {button_bg};
            border: 1px solid {border};
            border-radius: 8px;
            padding: 2px 8px;
            font-size: 11px;
            font-weight: 600;
        }}
        QLabel#warningLabel {{
            color: {warning};
            font-size: 12px;
            font-weight: 600;
        }}
        QLabel#hardwareOk {{
            color: {ok};
            font-size: 12px;
        }}
        QLabel#statusLabel {{
            color: {text};
            font-weight: 600;
            font-size: 13px;
        }}
        QLabel#statusLabel[state="ok"] {{
            color: {ok};
        }}
        QLabel#statusLabel[state="error"] {{
            color: {error};
        }}
        QLabel#statusLabel[state="dim"] {{
            color: {dim};
        }}
        QLineEdit {{
            background-color: {field_bg};
            color: {text};
            border: 1px solid {border};
            border-radius: 7px;
            padding: 4px 10px;
        }}
        QLineEdit:focus {{
            border-color: {accent};
        }}
        QAbstractSpinBox QLineEdit,
        QComboBox QLineEdit {{
            background-color: transparent;
            border: none;
            padding: 0px;
        }}
        QComboBox {{
            background-color: {field_bg};
            color: {text};
            border: 1px solid {border};
            border-radius: 7px;
            padding: 4px 28px 4px 10px;
        }}
        QComboBox[rtl="true"] {{
            padding: 4px 10px 4px 28px;
        }}
        QComboBox:focus {{
            border-color: {accent};
        }}
        QComboBox::drop-down {{
            subcontrol-origin: padding;
            subcontrol-position: top right;
            width: 24px;
            border: none;
        }}
        QComboBox[rtl="true"]::drop-down {{
            subcontrol-position: top left;
        }}
        QComboBox::down-arrow {{
            image: none;
            width: 0px;
            height: 0px;
        }}
        QComboBox QAbstractItemView {{
            background-color: {popup_bg};
            color: {text};
            border: 1px solid {border};
            selection-background-color: {selection_bg};
            selection-color: {selection_fg};
            outline: 0;
        }}
        QScrollBar:vertical {{
            background: {bg};
            width: 10px;
            margin: 0px;
            border: none;
        }}
        QScrollBar::handle:vertical {{
            background: {border};
            min-height: 24px;
            border-radius: 5px;
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
            height: 0px;
        }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
            background: {bg};
        }}
        QPlainTextEdit {{
            background-color: {field_bg};
            color: {text};
            border: 1px solid {border};
            border-radius: 8px;
            padding: 8px;
            selection-background-color: {selection_bg};
            selection-color: {selection_fg};
        }}
        QPushButton {{
            background-color: {button_bg};
            color: {text};
            border: 1px solid {border};
            border-radius: 7px;
            padding: 6px 14px;
            min-height: 22px;
        }}
        QPushButton#apiToggleButton {{
            background-color: transparent;
            border: none;
            padding: 4px 0px;
            font-weight: 600;
            font-size: 13px;
            text-align: left;
        }}
        QPushButton#apiToggleButton:hover {{
            background-color: transparent;
            color: {accent};
        }}
        QPushButton:hover {{
            background-color: {button_hover};
        }}
        QPushButton:pressed {{
            background-color: {button_pressed};
        }}
        QPushButton:focus {{
            border-color: {accent};
        }}
        QPushButton:disabled {{
            background-color: {button_disabled_bg};
            color: {button_disabled_fg};
        }}
        QPushButton#primaryButton {{
            background-color: {primary_bg};
            color: {primary_fg};
            border-color: transparent;
            font-weight: 600;
        }}
        QPushButton#favoriteButton {{
            background-color: {button_bg};
            color: {dim};
            border: 1px solid {border};
            border-radius: 7px;
            padding: 0px;
            min-width: 30px;
            max-width: 30px;
            min-height: 26px;
            font-size: 14px;
        }}
        QPushButton#favoriteButton:hover {{
            background-color: {button_hover};
            color: {text};
        }}
        QPushButton#favoriteButton:checked {{
            color: {warning};
            border-color: {warning};
        }}
        QPushButton#favoriteButton:checked:hover {{
            color: {warning};
        }}
        QPushButton#favoriteButton:disabled {{
            background-color: {button_disabled_bg};
            color: {button_disabled_fg};
            border-color: {border};
        }}
        QPushButton#primaryButton:hover {{
            border: 1px solid {accent};
        }}
        QToolTip {{
            background-color: {tooltip_bg};
            color: {text};
            border: 1px solid {border};
            padding: 4px 6px;
        }}
        {extra_stylesheet}
        """
    )
    dialog.setPalette(qt_palette)
    dialog.ensurePolished()


def _settings_scroll_area(
    content: QWidget,
    palette: theme.Palette,
    parent: QWidget,
) -> QScrollArea:
    scroll = QScrollArea(parent)
    scroll.setObjectName("settingsScrollArea")
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroll.setWidget(content)

    background = palette.panel_opaque
    viewport = scroll.viewport()
    viewport.setObjectName("settingsScrollViewport")
    for widget in (scroll, viewport, content):
        widget_palette = widget.palette()
        widget_palette.setColor(QPalette.ColorRole.Window, background)
        widget_palette.setColor(QPalette.ColorRole.Base, background)
        widget.setPalette(widget_palette)
        widget.setAutoFillBackground(True)
    return scroll


def _inherit_stays_on_top(dialog: QDialog, parent: QWidget | None) -> None:
    """Keep modal dialogs above an always-on-top overlay parent so buttons are never covered."""
    if parent is not None and bool(parent.windowFlags() & Qt.WindowType.WindowStaysOnTopHint):
        dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)


def _position_clear_of_parent(dialog: QDialog, parent: QWidget | None) -> None:
    """Center the dialog on the parent's screen and lift it above a bottom overlay bar."""
    if parent is None or not parent.isWindow() or not parent.isVisible():
        return
    screen = parent.screen()
    if screen is None:
        return
    area = screen.availableGeometry()
    x = area.left() + max(0, (area.width() - dialog.width()) // 2)
    y = area.top() + max(0, (area.height() - dialog.height()) // 2)
    parent_top = parent.frameGeometry().top()
    if y + dialog.height() > parent_top - 12 and parent_top > area.top() + area.height() // 2:
        y = max(area.top() + 8, parent_top - dialog.height() - 12)
    dialog.move(x, y)


def _format_model_size(size_bytes: int | None) -> str:
    if not size_bytes or size_bytes <= 0:
        return ""
    gb = size_bytes / (1024**3)
    if gb >= 1.0:
        return f"{gb:.1f} GB"
    mb = max(1, round(size_bytes / (1024**2)))
    return f"{mb} MB"


def _is_embedding_model(model: str) -> bool:
    lowered = model.casefold()
    return any(hint in lowered for hint in _EMBEDDING_HINTS)


def _natural_sort_key(text: str) -> tuple[tuple[int, int | str], ...]:
    """Sort numeric runs by integer value so e.g. 4b precedes 27b."""
    return tuple(
        (0, int(part)) if part.isdigit() else (1, part.casefold())
        for part in _NATURAL_NUM_RE.split(text)
        if part
    )


def _favorite_key(model: str) -> str:
    return model.strip().removesuffix(":latest").casefold()


def _installed_sort_key(
    role: str,
    name: str,
    *,
    vision_lookup: dict[str, bool],
    decider_names: set[str] | None = None,
) -> tuple[int, tuple[tuple[int, int | str], ...]]:
    """Order installed models by role suitability first, then natural version/size order."""
    if _is_embedding_model(name):
        return (3, _natural_sort_key(name))
    if role == "eyes":
        vision = _infer_vision(name, vision_lookup=vision_lookup)
        tier = 0 if vision is True else (1 if vision is None else 2)
        return (tier, _natural_sort_key(name))
    if role == "decider":
        is_calibrated = bool(
            decider_names
            and (name in decider_names or name.removesuffix(":latest") in decider_names)
        )
        return (0 if is_calibrated else 1, _natural_sort_key(name))
    return (0, _natural_sort_key(name))


def _catalog_vision_lookup() -> dict[str, bool]:
    lookup: dict[str, bool] = {}
    for profile in config_module.available_profiles().values():
        for role in ("brain", "eyes", "decider"):
            section = profile.get(role)
            if (
                isinstance(section, dict)
                and isinstance(section.get("model"), str)
                and "vision" in section
            ):
                name = section["model"]
                lookup[name.casefold()] = bool(section["vision"])
                lookup[name.removesuffix(":latest").casefold()] = bool(section["vision"])
    for entry in config_module.available_deciders().values():
        if isinstance(entry, dict) and isinstance(entry.get("model"), str) and "vision" in entry:
            name = entry["model"]
            lookup[name.casefold()] = bool(entry["vision"])
            lookup[name.removesuffix(":latest").casefold()] = bool(entry["vision"])
    return lookup


def _infer_vision(
    model: str,
    *,
    vision_lookup: dict[str, bool] | None = None,
) -> bool | None:
    cleaned = model.strip()
    if not cleaned:
        return None
    lookup = _catalog_vision_lookup() if vision_lookup is None else vision_lookup
    lowered = cleaned.casefold()
    if lowered in lookup:
        return lookup[lowered]
    stripped = lowered.removesuffix(":latest")
    if stripped in lookup:
        return lookup[stripped]
    stem = config_module.model_stem(cleaned)
    if any(token in stem for token in _VISION_FAMILIES):
        return True
    if any(token in stem for token in _TEXT_ONLY_FAMILIES):
        return False
    return None


def _catalog_decider_entry(model: str) -> dict[str, Any] | None:
    cleaned = model.strip()
    if not cleaned:
        return None
    catalog = config_module.available_deciders()
    if cleaned in catalog:
        return deepcopy(catalog[cleaned])
    stripped = cleaned.removesuffix(":latest")
    for entry in catalog.values():
        entry_model = str(entry.get("model", ""))
        if entry_model in {cleaned, stripped}:
            return deepcopy(entry)
    return None


def _detect_hardware(*, allow_subprocess: bool = True) -> tuple[float, float, bool]:
    """Read local RAM, GPU VRAM, and Apple Silicon status safely."""
    from localdive import cli as cli_module

    ram_gb = cli_module.system_ram_gb()
    apple_silicon = sys.platform == "darwin" and platform.machine() == "arm64"
    gpu_gb = gpu_module.adapter_memory_gb()
    if gpu_gb <= 0.0 and allow_subprocess and sys.platform != "win32":
        gpu_gb = cli_module.gpu_memory_gb()
    return ram_gb, gpu_gb, apple_silicon


def _style_completer_popup(
    popup: QAbstractItemView,
    palette: theme.Palette,
    direction: Qt.LayoutDirection,
) -> None:
    """Apply dialog theme colors, row height, and direction to a parentless completer popup."""
    popup_bg = QColor("#191E27") if palette.is_dark else QColor("#FFFFFF")
    border = QColor("#333A48") if palette.is_dark else QColor("#C6CFDC")
    selection_bg = QColor("#2D5AA6") if palette.is_dark else QColor("#1D5FBF")
    selection_fg = QColor("#FFFFFF")
    fg = QColor(palette.text)

    qt_palette = popup.palette()
    qt_palette.setColor(QPalette.ColorRole.Window, popup_bg)
    qt_palette.setColor(QPalette.ColorRole.Base, popup_bg)
    qt_palette.setColor(QPalette.ColorRole.AlternateBase, popup_bg)
    qt_palette.setColor(QPalette.ColorRole.WindowText, fg)
    qt_palette.setColor(QPalette.ColorRole.Text, fg)
    qt_palette.setColor(QPalette.ColorRole.ButtonText, fg)
    qt_palette.setColor(QPalette.ColorRole.Highlight, selection_bg)
    qt_palette.setColor(QPalette.ColorRole.HighlightedText, selection_fg)
    qt_palette.setColor(QPalette.ColorRole.Mid, border)
    qt_palette.setColor(QPalette.ColorRole.Dark, border)
    qt_palette.setColor(QPalette.ColorRole.Shadow, border)

    popup.setLayoutDirection(direction)
    popup.setPalette(qt_palette)
    popup.setAutoFillBackground(True)
    viewport = popup.viewport()
    if viewport is not None:
        viewport.setLayoutDirection(direction)
        viewport.setPalette(qt_palette)
        viewport.setAutoFillBackground(True)
    popup.setItemDelegate(_ModelItemDelegate(palette, popup))


class _ModelItemDelegate(QStyledItemDelegate):
    """Paint non-selectable group headers, favorite stars, and aligned model rows in dropdowns."""

    def __init__(self, palette: theme.Palette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex,
    ) -> None:
        kind = index.data(_ITEM_KIND_ROLE)
        if kind == "header":
            painter.save()
            header_bg = QColor("#222834") if self._palette.is_dark else QColor("#E8EDF5")
            border_color = QColor("#333A48") if self._palette.is_dark else QColor("#CBD4E1")
            painter.fillRect(option.rect, header_bg)
            if index.row() > 0:
                painter.setPen(QPen(border_color, 1))
                painter.drawLine(option.rect.topLeft(), option.rect.topRight())
            font = QFont(option.font)
            font.setBold(True)
            font.setPixelSize(max(10, theme.FONT_SMALL_PX))
            painter.setFont(font)
            painter.setPen(self._palette.text_dim)
            rtl = option.direction == Qt.LayoutDirection.RightToLeft
            align_leading = Qt.AlignmentFlag.AlignRight if rtl else Qt.AlignmentFlag.AlignLeft
            text_rect = option.rect.adjusted(10, 0, -10, 0)
            painter.drawText(
                text_rect,
                align_leading | Qt.AlignmentFlag.AlignVCenter,
                str(index.data(Qt.ItemDataRole.DisplayRole) or ""),
            )
            painter.restore()
            return

        meta = str(index.data(_MODEL_META_ROLE) or "")
        is_favorite = bool(index.data(_MODEL_FAVORITE_ROLE))

        painter.save()
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        if selected:
            bg = QColor("#2D5AA6") if self._palette.is_dark else QColor("#1D5FBF")
            fg = QColor("#FFFFFF")
            meta_fg = QColor("#DCE7FA")
            star_fg = QColor("#FFFFFF")
        else:
            bg = QColor("#191E27") if self._palette.is_dark else QColor("#FFFFFF")
            fg = self._palette.text
            meta_fg = self._palette.text_dim
            star_fg = self._palette.acting
        painter.fillRect(opt.rect, bg)
        painter.setFont(opt.font)
        meta_font = QFont(opt.font)
        meta_font.setPixelSize(max(10, theme.FONT_SMALL_PX))
        meta_width = (painter.fontMetrics().horizontalAdvance(meta) + 12) if meta else 0
        star_width = (painter.fontMetrics().horizontalAdvance("★") + 6) if is_favorite else 0
        rtl = opt.direction == Qt.LayoutDirection.RightToLeft
        align_leading = Qt.AlignmentFlag.AlignRight if rtl else Qt.AlignmentFlag.AlignLeft
        align_trailing = Qt.AlignmentFlag.AlignLeft if rtl else Qt.AlignmentFlag.AlignRight
        if rtl:
            meta_rect = QRect(opt.rect.left() + 10, opt.rect.top(), meta_width, opt.rect.height())
            star_rect = QRect(
                opt.rect.right() - 10 - star_width, opt.rect.top(), star_width, opt.rect.height()
            )
            left_pad = meta_width + 14 if meta else 10
            right_pad = 10 + star_width
            name_rect = opt.rect.adjusted(left_pad, 0, -right_pad, 0)
        else:
            star_rect = QRect(opt.rect.left() + 10, opt.rect.top(), star_width, opt.rect.height())
            meta_rect = QRect(
                opt.rect.right() - meta_width - 10, opt.rect.top(), meta_width, opt.rect.height()
            )
            left_pad = 10 + star_width
            right_pad = meta_width + 14 if meta else 10
            name_rect = opt.rect.adjusted(left_pad, 0, -right_pad, 0)

        if is_favorite:
            painter.setPen(star_fg)
            painter.drawText(
                star_rect,
                align_leading | Qt.AlignmentFlag.AlignVCenter,
                "★",
            )

        painter.setPen(fg)
        name_text = painter.fontMetrics().elidedText(
            str(index.data(Qt.ItemDataRole.DisplayRole) or ""),
            Qt.TextElideMode.ElideRight,
            max(20, name_rect.width()),
        )
        painter.drawText(
            name_rect,
            align_leading | Qt.AlignmentFlag.AlignVCenter,
            name_text,
        )
        if meta:
            painter.setFont(meta_font)
            painter.setPen(meta_fg)
            painter.drawText(
                meta_rect,
                align_trailing | Qt.AlignmentFlag.AlignVCenter,
                meta,
            )
        painter.restore()

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:
        hint = super().sizeHint(option, index)
        kind = index.data(_ITEM_KIND_ROLE)
        height = 24 if kind == "header" else max(26, hint.height() + 4)
        meta = str(index.data(_MODEL_META_ROLE) or "")
        is_favorite = bool(index.data(_MODEL_FAVORITE_ROLE))
        extra = option.fontMetrics.horizontalAdvance(meta) + 28 if meta else 20
        if is_favorite:
            extra += option.fontMetrics.horizontalAdvance("★") + 8
        return QSize(hint.width() + extra, height)


class _ScanState:
    """Thread-safe runtime/hardware scan handoff decoupled from QObject lifetime."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.closed = False
        self.generation = 0
        self.result: tuple[int, list[RuntimeInfo], tuple[float, float, bool] | None] | None = None

    def next_generation(self) -> int:
        with self.lock:
            self.generation += 1
            self.result = None
            return self.generation

    def publish(
        self,
        generation: int,
        runtimes: list[RuntimeInfo],
        hardware: tuple[float, float, bool] | None,
    ) -> None:
        with self.lock:
            if self.closed or generation != self.generation:
                return
            self.result = (generation, runtimes, hardware)

    def take(self) -> tuple[int, list[RuntimeInfo], tuple[float, float, bool] | None] | None:
        with self.lock:
            if self.closed or self.result is None:
                return None
            result = self.result
            self.result = None
            return result

    def close(self) -> None:
        with self.lock:
            self.closed = True
            self.result = None


class ModelSettingsDialog(QDialog):
    def __init__(
        self,
        locale: str,
        parent: QWidget | None = None,
        *,
        config: dict[str, Any] | None = None,
        runtimes: Sequence[RuntimeInfo] | None = None,
        saver: Callable[[dict[str, Any]], Path] | None = None,
        detector: Callable[[], Sequence[RuntimeInfo]] | None = None,
        hardware: tuple[float, float, bool] | None = None,
        palette: theme.Palette | None = None,
    ) -> None:
        super().__init__(parent)
        self._locale = strings.resolve_locale(locale)
        self._palette = _resolve_palette(parent, palette)
        self._config = deepcopy(config if config is not None else config_module.load_config())
        self._runtimes: list[RuntimeInfo] = list(runtimes) if runtimes is not None else []
        self._runtimes_loaded = runtimes is not None
        self._saver = saver or config_module.save_config
        self._detector = detector or detect_runtimes
        self._hardware: tuple[float, float, bool] | None = (
            hardware
            if hardware is not None
            else (_detect_hardware(allow_subprocess=False) if runtimes is not None else None)
        )
        self._populating = False
        self._api_modified = False
        self._restart_available = False
        self._scan_state = _ScanState()
        self._check_dialog: ModelCheckDialog | None = None
        self.saved_path: Path | None = None
        self.quick_check_requested = False
        self.restart_requested = False

        self.setLayoutDirection(strings.layout_direction(self._locale))
        self.setWindowTitle(strings.text(self._locale, "settings_models"))
        self.setWindowIcon(_dialog_icon(self._palette))
        _inherit_stays_on_top(self, parent)
        self.setModal(True)
        self.setMinimumWidth(620)

        self._scan_timer = QTimer(self)
        self._scan_timer.setInterval(40)
        self._scan_timer.timeout.connect(self._poll_scan)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        self.tabs = QTabWidget(self)
        models_tab = QWidget(self)
        models_tab.setObjectName("modelsSettingsPanel")
        models_tab.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        models_tab_layout = QVBoxLayout(models_tab)
        models_tab_layout.setContentsMargins(8, 0, 8, 0)
        models_tab_layout.setSpacing(10)

        self.hint = QLabel(strings.text(self._locale, "settings_hint"), models_tab)
        self.hint.setObjectName("description")
        self.hint.setWordWrap(True)
        models_tab_layout.addWidget(self.hint)

        runtime_bar = QHBoxLayout()
        runtime_bar.setContentsMargins(0, 0, 0, 0)
        runtime_bar.setSpacing(8)
        self.runtime_status = QLabel("", models_tab)
        self.runtime_status.setObjectName("description")
        self.runtime_status.setWordWrap(True)
        runtime_bar.addWidget(self.runtime_status, 1)
        self.refresh_button = QPushButton(
            strings.text(self._locale, "settings_refresh"), models_tab
        )
        self.refresh_button.clicked.connect(self.refresh_runtimes)
        runtime_bar.addWidget(self.refresh_button)
        models_tab_layout.addLayout(runtime_bar)

        profile_card = ContentHeightFrame(models_tab)
        profile_card.setObjectName("settingsCard")
        profile_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        profile_layout = QVBoxLayout(profile_card)
        profile_layout.setContentsMargins(14, 10, 14, 10)
        profile_layout.setSpacing(6)

        profile_row = QHBoxLayout()
        profile_row.setSpacing(8)
        profile_title = QLabel(strings.text(self._locale, "settings_profile"), profile_card)
        profile_title.setObjectName("sectionTitle")
        profile_tooltip = strings.text(self._locale, "settings_profile_tooltip")
        profile_title.setToolTip(profile_tooltip)
        profile_info = InfoBadge(profile_tooltip, profile_card)
        self.profile = ChevronComboBox(self._palette.text_dim, profile_card)
        self.profile.setToolTip(profile_tooltip)
        self._profiles = config_module.available_profiles()
        for name in self._profiles:
            self.profile.addItem(name, name)
            self.profile.setItemData(
                self.profile.count() - 1,
                self._profile_description(name),
                Qt.ItemDataRole.ToolTipRole,
            )
        self.profile.setCurrentIndex(
            max(0, self.profile.findData(str(self._config.get("profile", "balanced"))))
        )
        profile_row.addWidget(profile_title)
        profile_row.addWidget(profile_info)
        profile_row.addWidget(self.profile, 1)
        profile_layout.addLayout(profile_row)

        self.profile_desc = QLabel(
            strings.text(self._locale, "settings_profile_desc"), profile_card
        )
        self.profile_desc.setObjectName("description")
        self.profile_desc.setWordWrap(True)
        profile_layout.addWidget(self.profile_desc)

        self.hardware_hint = QLabel("", profile_card)
        self.hardware_hint.setObjectName("hardwareOk")
        self.hardware_hint.setWordWrap(True)
        self.hardware_hint.setVisible(False)
        profile_layout.addWidget(self.hardware_hint)
        models_tab_layout.addWidget(profile_card)

        models_card = ContentHeightFrame(models_tab)
        models_card.setObjectName("settingsCard")
        models_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        models_layout = QVBoxLayout(models_card)
        models_layout.setContentsMargins(14, 12, 14, 14)
        models_layout.setSpacing(14)

        self.models: dict[str, QComboBox] = {}
        self.favorite_buttons: dict[str, QPushButton] = {}
        self._completers: dict[str, QCompleter] = {}
        self._completer_models: dict[str, QStringListModel] = {}
        self._favorites: list[str] = config_module.normalize_favorite_models(
            self._config.get("favorite_models", [])
        )
        self.runtime_labels: dict[str, QLabel] = {}
        self.descriptions: dict[str, QLabel] = {}
        self.adapters: dict[str, QComboBox] = {}
        self.warnings: dict[str, QLabel] = {}
        self.model_runtimes: dict[str, str] = {}
        self.adapter_desc: QLabel | None = None

        for role in _ROLES:
            role_widget = ContentHeightFrame(models_card)
            role_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            role_box = QVBoxLayout(role_widget)
            role_box.setContentsMargins(0, 0, 0, 0)
            role_box.setSpacing(5)

            header_row = QHBoxLayout()
            header_row.setContentsMargins(0, 0, 0, 0)
            header_row.setSpacing(6)
            role_title = QLabel(strings.text(self._locale, f"settings_{role}"), role_widget)
            role_title.setObjectName("sectionTitle")
            role_tooltip = strings.text(self._locale, f"settings_{role}_tooltip")
            role_title.setToolTip(role_tooltip)
            role_info = InfoBadge(role_tooltip, role_widget)
            runtime_label = QLabel(role_widget)
            runtime_label.setObjectName("runtimeBadge")
            runtime_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            runtime_label.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            self.runtime_labels[role] = runtime_label
            header_row.addWidget(role_title)
            header_row.addWidget(role_info)
            header_row.addStretch(1)
            header_row.addWidget(runtime_label)
            role_box.addLayout(header_row)

            desc = QLabel(strings.text(self._locale, f"settings_{role}_desc"), role_widget)
            desc.setObjectName("description")
            desc.setWordWrap(True)
            self.descriptions[role] = desc
            role_box.addWidget(desc)

            model = ChevronComboBox(self._palette.text_dim, role_widget)
            model.setEditable(True)
            model.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            model.setMaxVisibleItems(14)
            model.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            model.setItemDelegate(_ModelItemDelegate(self._palette, model))
            model.setToolTip(role_tooltip)
            completer_model = QStringListModel(model)
            completer = QCompleter(completer_model, model)
            completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            completer.setFilterMode(Qt.MatchFlag.MatchContains)
            completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
            completer.setMaxVisibleItems(12)
            model.setCompleter(completer)
            _style_completer_popup(completer.popup(), self._palette, self.layoutDirection())
            self._completer_models[role] = completer_model
            self._completers[role] = completer
            self.models[role] = model

            fav_button = QPushButton("☆", role_widget)
            fav_button.setObjectName("favoriteButton")
            fav_button.setCheckable(True)
            fav_button.setCursor(Qt.CursorShape.PointingHandCursor)
            fav_button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            fav_button.setProperty("model_role", role)
            fav_button.clicked.connect(self._on_sender_favorite_clicked)
            self.favorite_buttons[role] = fav_button

            model_row = QHBoxLayout()
            model_row.setContentsMargins(0, 0, 0, 0)
            model_row.setSpacing(6)
            model_row.addWidget(model, 1)
            model_row.addWidget(fav_button)
            role_box.addLayout(model_row)

            if role == "eyes":
                adapter_container = QWidget(role_widget)
                adapter_row = QHBoxLayout(adapter_container)
                adapter_row.setContentsMargins(0, 4, 0, 0)
                adapter_row.setSpacing(8)
                adapter_tooltip = strings.text(self._locale, "settings_adapter_tooltip")
                adapter_label = QLabel(
                    strings.text(self._locale, "settings_adapter"), adapter_container
                )
                adapter_label.setToolTip(adapter_tooltip)
                adapter_info = InfoBadge(adapter_tooltip, adapter_container)
                adapter = ChevronComboBox(self._palette.text_dim, adapter_container)
                for adapter_name in _ADAPTERS:
                    adapter.addItem(adapter_name)
                    adapter.setItemData(
                        adapter.count() - 1,
                        _ADAPTER_TOOLTIPS.get(adapter_name, ""),
                        Qt.ItemDataRole.ToolTipRole,
                    )
                adapter.setMinimumWidth(140)
                adapter.setToolTip(adapter_tooltip)
                self.adapters[role] = adapter
                self.adapter_desc = QLabel(
                    strings.text(self._locale, "settings_adapter_desc"), adapter_container
                )
                self.adapter_desc.setObjectName("description")
                self.adapter_desc.setWordWrap(True)
                adapter_row.addWidget(adapter_label)
                adapter_row.addWidget(adapter_info)
                adapter_row.addWidget(adapter)
                adapter_row.addWidget(self.adapter_desc, 1)
                role_box.addWidget(adapter_container)

            warning = QLabel(role_widget)
            warning.setObjectName("warningLabel")
            warning.setWordWrap(True)
            warning.setVisible(False)
            self.warnings[role] = warning
            role_box.addWidget(warning)

            models_layout.addWidget(role_widget)

            model.setProperty("model_role", role)
            model.currentTextChanged.connect(self._on_sender_model_text_changed)
            model.currentIndexChanged.connect(self._on_sender_model_index_changed)
            if role == "eyes":
                model.currentTextChanged.connect(self._match_eyes_adapter)

        models_layout.addStretch(1)

        models_tab_layout.addWidget(models_card)
        models_tab_layout.addWidget(self._build_api_section(models_tab))

        self.check_hint = QLabel(strings.text(self._locale, "settings_check_hint"), models_tab)
        self.check_hint.setObjectName("description")
        self.check_hint.setWordWrap(True)
        models_tab_layout.addWidget(self.check_hint)

        self.audio_panel = AudioSettingsPanel(
            self._locale,
            self._config,
            self,
            palette=self._palette,
            apply_stylesheet=False,
        )
        self.general_panel = GeneralSettingsPanel(
            self._locale,
            self._config,
            self,
            palette=self._palette,
            apply_stylesheet=False,
        )
        self.models_scroll = _settings_scroll_area(models_tab, self._palette, self)
        self.audio_scroll = _settings_scroll_area(self.audio_panel, self._palette, self)
        self.general_scroll = _settings_scroll_area(self.general_panel, self._palette, self)
        self.tabs.addTab(
            self.models_scroll,
            strings.text(self._locale, "settings_tab_models").replace("&", "&&"),
        )
        self.tabs.addTab(
            self.audio_scroll,
            strings.text(self._locale, "settings_tab_audio").replace("&", "&&"),
        )
        self.tabs.addTab(
            self.general_scroll,
            strings.text(self._locale, "settings_tab_general").replace("&", "&&"),
        )
        layout.addWidget(self.tabs, 1)

        button_row = QHBoxLayout()
        button_row.setContentsMargins(0, 4, 0, 0)
        button_row.setSpacing(8)
        self.test_button = QPushButton(strings.text(self._locale, "settings_test"), self)
        self.test_button.setToolTip(strings.text(self._locale, "settings_test_hint"))
        self.test_button.clicked.connect(self._test_models)
        self.check_button = QPushButton(strings.text(self._locale, "settings_check"), self)
        self.check_button.setToolTip(strings.text(self._locale, "settings_check_hint"))
        self.check_button.clicked.connect(self._save_and_check)
        self.cancel_button = QPushButton(strings.text(self._locale, "settings_cancel"), self)
        self.cancel_button.clicked.connect(self.reject)
        self.save_button = QPushButton(strings.text(self._locale, "settings_save"), self)
        self.save_button.setObjectName("primaryButton")
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self._save)

        button_row.addWidget(self.test_button)
        button_row.addWidget(self.check_button)
        button_row.addStretch(1)
        button_row.addWidget(self.cancel_button)
        button_row.addWidget(self.save_button)
        layout.addLayout(button_row)

        _apply_dialog_theme(
            self,
            self._palette,
            extra_stylesheet=(
                settings_tab_stylesheet(self._palette) + settings_panel_stylesheet(self._palette)
            ),
        )

        self.profile.currentIndexChanged.connect(self._load_profile)
        self._populate(self._config)
        self._update_profile_details()
        self._update_runtime_status()
        self.setMaximumHeight(720)
        self.adjustSize()
        self.resize(
            max(680, self.sizeHint().width()),
            min(720, max(640, self.sizeHint().height() + 12)),
        )
        _position_clear_of_parent(self, parent)

        if runtimes is None:
            self.refresh_runtimes()

    def set_restart_available(self, available: bool) -> None:
        """Enable the 'Restart now' prompt after saving when launched from OverlayApp."""
        self._restart_available = bool(available)

    def _build_api_section(self, parent: QWidget) -> ContentHeightFrame:
        card = ContentHeightFrame(parent)
        card.setObjectName("settingsCard")
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(14, 10, 14, 10)
        card_layout.setSpacing(8)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)
        self.api_toggle = QPushButton("", card)
        self.api_toggle.setObjectName("apiToggleButton")
        self.api_toggle.setCheckable(True)
        self.api_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.api_toggle.toggled.connect(self._on_api_toggled)
        self.api_summary = QLabel("", card)
        self.api_summary.setObjectName("runtimeBadge")
        self.api_summary.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.api_summary.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        header.addWidget(self.api_toggle, 1)
        header.addWidget(self.api_summary)
        card_layout.addLayout(header)

        self.api_body = QWidget(card)
        body_layout = QVBoxLayout(self.api_body)
        body_layout.setContentsMargins(0, 4, 0, 0)
        body_layout.setSpacing(8)

        provider_row = QVBoxLayout()
        provider_row.setSpacing(4)
        provider_label = QLabel(strings.text(self._locale, "settings_api_provider"), self.api_body)
        provider_label.setObjectName("sectionTitle")
        self.provider_preset = ChevronComboBox(self._palette.text_dim, self.api_body)
        for preset_id, label_or_key, _rt, _url, _env in _API_PRESETS:
            label = (
                strings.text(self._locale, label_or_key)
                if label_or_key in strings.STRING_KEYS
                else label_or_key
            )
            self.provider_preset.addItem(label, preset_id)
        self.provider_preset.align_items_to_layout()
        provider_row.addWidget(provider_label)
        provider_row.addWidget(self.provider_preset)
        body_layout.addLayout(provider_row)

        self.trace_row = QWidget(self.api_body)
        trace_layout = QHBoxLayout(self.trace_row)
        trace_layout.setContentsMargins(0, 0, 0, 0)
        trace_layout.setSpacing(8)
        self.trace_button = QPushButton("Connect Trace", self.trace_row)
        self.trace_button.clicked.connect(self._on_trace_clicked)
        self.trace_status = ContentHeightLabel("", self.trace_row)
        self.trace_status.setObjectName("description")
        self.trace_status.setWordWrap(True)
        trace_layout.addWidget(self.trace_button)
        trace_layout.addWidget(self.trace_status, 1)
        body_layout.addWidget(self.trace_row)
        self._trace_cancel: threading.Event | None = None
        self._trace_results: queue.SimpleQueue[Any] = queue.SimpleQueue()
        self._trace_runtime: RuntimeInfo | None = None
        self._trace_timer = QTimer(self)
        self._trace_timer.setInterval(100)
        self._trace_timer.timeout.connect(self._poll_trace)

        url_row = QVBoxLayout()
        url_row.setSpacing(4)
        url_label = QLabel(strings.text(self._locale, "settings_api_base_url"), self.api_body)
        url_label.setObjectName("sectionTitle")
        self.api_base_url = QLineEdit(self.api_body)
        self.api_base_url.setPlaceholderText(
            strings.text(self._locale, "settings_api_base_url_placeholder")
        )
        url_row.addWidget(url_label)
        url_row.addWidget(self.api_base_url)
        body_layout.addLayout(url_row)

        key_row = QVBoxLayout()
        key_row.setSpacing(4)
        key_header = QHBoxLayout()
        key_header.setContentsMargins(0, 0, 0, 0)
        key_header.setSpacing(8)
        key_label = QLabel(strings.text(self._locale, "settings_api_key_env"), self.api_body)
        key_label.setObjectName("sectionTitle")
        self.api_key_status = QLabel("", self.api_body)
        self.api_key_status.setObjectName("hardwareOk")
        self.api_key_status.setVisible(False)
        key_header.addWidget(key_label)
        key_header.addStretch(1)
        key_header.addWidget(self.api_key_status)
        key_row.addLayout(key_header)

        self.api_key_env = QLineEdit(self.api_body)
        self.api_key_env.setPlaceholderText(
            strings.text(self._locale, "settings_api_key_env_placeholder")
        )
        key_row.addWidget(self.api_key_env)
        key_desc = ContentHeightLabel(
            strings.text(self._locale, "settings_api_key_env_desc"), self.api_body
        )
        key_desc.setObjectName("description")
        key_desc.setWordWrap(True)
        key_row.addWidget(key_desc)

        self.api_key_literal_warning = ContentHeightLabel(
            strings.text(self._locale, "settings_api_key_literal_warning"), self.api_body
        )
        self.api_key_literal_warning.setObjectName("warningLabel")
        self.api_key_literal_warning.setWordWrap(True)
        self.api_key_literal_warning.setVisible(False)
        key_row.addWidget(self.api_key_literal_warning)
        body_layout.addLayout(key_row)

        self.api_remote_warning = ContentHeightLabel("", self.api_body)
        self.api_remote_warning.setObjectName("warningLabel")
        self.api_remote_warning.setWordWrap(True)
        self.api_remote_warning.setVisible(False)
        body_layout.addWidget(self.api_remote_warning)

        card_layout.addWidget(self.api_body)

        brain = self._role_config(self._config, "brain")
        initial_runtime = str(brain.get("runtime", "ollama") or "ollama").strip()
        initial_url = str(brain.get("base_url") or "").strip()
        initial_key_env = str(brain.get("api_key_env") or "").strip()
        hosted = str(self._config.get("hosted") or "").strip()

        preset_id = ""
        if hosted in {"ollama", "hf"}:
            preset_id = f"hosted:{hosted}"
        elif initial_runtime == "openai" or initial_url or initial_key_env:
            for pid, _lbl, _rt, url, _env in _API_PRESETS:
                if pid and url and url == initial_url:
                    preset_id = pid
                    break
            else:
                preset_id = "openai" if initial_runtime == "openai" else initial_runtime

        self._active_api_preset = preset_id
        self._local_model_snapshot: tuple[str, dict[str, Any]] | None = None
        self._populating = True
        try:
            preset_idx = self.provider_preset.findData(preset_id)
            self.provider_preset.setCurrentIndex(max(0, preset_idx))
            self.api_base_url.setText(initial_url)
            self.api_key_env.setText(initial_key_env)
        finally:
            self._populating = False

        self.provider_preset.currentIndexChanged.connect(self._on_api_preset_changed)
        self.api_base_url.textChanged.connect(self._on_api_field_edited)
        self.api_key_env.textChanged.connect(self._on_api_field_edited)

        has_custom_api = bool(
            hosted or initial_url or initial_key_env or initial_runtime == "openai"
        )
        self.api_toggle.setChecked(has_custom_api)
        self._on_api_toggled(has_custom_api)
        self._refresh_api_indicators()
        self.api_card = card
        return card

    def _on_api_toggled(self, expanded: bool) -> None:
        arrow = "▾" if expanded else "▸"
        title = strings.text(self._locale, "settings_api_section").replace("&", "&&")
        self.api_toggle.setText(f"{arrow}  {title}")
        self.api_body.setVisible(bool(expanded))
        api_card = getattr(self, "api_card", None)
        if api_card is not None:
            api_card._fit_height_to_width(invalidate=True)

    def _selected_profile_runtime(self, role: str) -> str:
        profile = str(self.profile.currentData() or self._config.get("profile") or "balanced")
        try:
            defaults = config_module.profile_config(profile)
        except ValueError:
            return "ollama"
        if role == "decider":
            return str(config_module.resolve_decider(defaults).get("runtime") or "ollama")
        return str(self._role_config(defaults, role).get("runtime") or "ollama")

    def _snapshot_local_models(self) -> tuple[str, dict[str, Any]]:
        """Capture the current non-hosted models so trying a hosted preset is reversible."""
        profile = str(self.profile.currentData() or self._config.get("profile") or "balanced")
        brain_runtime = self.model_runtimes.get("brain") or self._selected_profile_runtime("brain")
        eyes_runtime = self.model_runtimes.get("eyes") or self._selected_profile_runtime("eyes")
        decider_runtime = self.model_runtimes.get("decider") or self._selected_profile_runtime(
            "decider"
        )
        snapshot: dict[str, Any] = {
            "profile": profile,
            "brain": {"runtime": brain_runtime, "model": self._selected_model("brain")},
            "eyes": {
                "runtime": eyes_runtime,
                "model": self._selected_model("eyes"),
                "adapter": self.adapters["eyes"].currentText(),
            },
        }
        selected_decider = self._selected_model("decider")
        if selected_decider:
            snapshot["decider"] = {"runtime": decider_runtime, "model": selected_decider}
        return profile, snapshot

    def _on_api_preset_changed(self, _index: int) -> None:
        if self._populating:
            return
        previous_preset = self._active_api_preset
        preset_id = str(self.provider_preset.currentData() or "")
        was_api_modified = self._api_modified
        if (
            preset_id.startswith("hosted:")
            and not previous_preset.startswith("hosted:")
            and (was_api_modified or not config_module._brain_is_hosted(self._config))
        ):
            self._local_model_snapshot = self._snapshot_local_models()
        self._active_api_preset = preset_id
        self._api_modified = True
        chosen_runtime = ""
        self._populating = True
        try:
            for pid, _lbl, rt, default_url, default_env in _API_PRESETS:
                if pid == preset_id:
                    chosen_runtime = rt
                    if preset_id != "openai":
                        self.api_base_url.setText(default_url)
                        self.api_key_env.setText(default_env)
                    elif not self.api_key_env.text().strip():
                        self.api_key_env.setText(default_env)
                    break
        finally:
            self._populating = False

        if preset_id.startswith("hosted:"):
            hosted_name = preset_id.split(":", 1)[1]
            try:
                hosted_cfg = config_module.hosted_config(hosted_name)
            except ValueError:
                hosted_cfg = None
            if hosted_cfg is not None:
                self._populate(hosted_cfg)
                self._refresh_api_indicators()
                return

        if previous_preset.startswith("hosted:") and preset_id != "openai":
            profile = str(self.profile.currentData() or self._config.get("profile") or "balanced")
            local_cfg: dict[str, Any] | None = None
            if self._local_model_snapshot is not None:
                snap_profile, snap_cfg = self._local_model_snapshot
                if profile == snap_profile:
                    local_cfg = deepcopy(snap_cfg)
            if local_cfg is None:
                try:
                    local_cfg = config_module.profile_config(profile)
                except ValueError:
                    local_cfg = None
            if local_cfg is not None:
                if chosen_runtime:
                    for role in _ROLES:
                        if isinstance(local_cfg.get(role), dict):
                            local_cfg[role]["runtime"] = chosen_runtime
                self._populate(local_cfg)
                self._refresh_api_indicators()
                return

        for role in _ROLES:
            restored = chosen_runtime or self._selected_profile_runtime(role)
            self.model_runtimes[role] = restored
            if role in self.runtime_labels:
                self.runtime_labels[role].setText(restored)
            self._update_warning(role)
        self._refresh_api_indicators()

    def _on_trace_clicked(self) -> None:
        if self._trace_cancel is not None:
            self._stop_trace()
            return
        cancel = threading.Event()
        results: queue.SimpleQueue[Any] = queue.SimpleQueue()
        self._trace_cancel, self._trace_results = cancel, results
        self.trace_button.setText(strings.text(self._locale, "settings_check_stop"))
        self.trace_status.setText(strings.text(self._locale, "settings_trace_opening"))

        def worker() -> None:
            try:
                results.put(trace_engine.connect(results.put, cancel))
            except trace_engine.TraceEngineError as error:
                results.put(error)

        threading.Thread(target=worker, name="localdive-connect-trace", daemon=True).start()
        self._trace_timer.start()

    def _stop_trace(self, status: str = "") -> None:
        """Stop waiting. A late answer is ignored."""
        if self._trace_cancel is not None:
            self._trace_cancel.set()
            self._trace_cancel = None
        self._trace_timer.stop()
        self.trace_button.setText("Connect Trace")
        self.trace_status.setText(status)

    def _poll_trace(self) -> None:
        if self._trace_cancel is None:
            return
        try:
            result = self._trace_results.get_nowait()
        except queue.Empty:
            return
        if isinstance(result, str):
            self.trace_status.setText(
                strings.format_text(self._locale, "settings_trace_code", code=result)
            )
        elif isinstance(result, trace_engine.TraceEngineConnection):
            self._use_trace(result)
        elif isinstance(result, trace_engine.TraceEngineError):
            self._stop_trace(
                strings.format_text(
                    self._locale,
                    f"settings_trace_{result.reason}",
                    url=trace_engine.DOWNLOAD_URL,
                )
            )

    def _use_trace(self, connection: trace_engine.TraceEngineConnection) -> None:
        try:
            trace_engine.save_key(connection.api_key)
        except OSError as error:
            self._stop_trace(str(error))
            return
        self._stop_trace(strings.text(self._locale, "settings_trace_connected"))
        self._trace_runtime = RuntimeInfo("trace-engine", connection.base_url, connection.models)
        self._runtimes = [*self._runtimes, self._trace_runtime]
        self.api_base_url.setText(connection.base_url)
        self.api_key_env.setText(config_module.TRACE_ENGINE_KEY_ENV)
        self._api_modified = True
        # Keep a model that Trace Engine has. "default" is the one chosen there.
        for role in ("brain", "eyes"):
            model = self._selected_model(role)
            if not self._match_installed(model, connection.models, "trace-engine"):
                self.models[role].setCurrentText("default")
        if self._selected_model("decider"):
            self.models["decider"].setCurrentIndex(0)
        self._refresh_model_lists_preserving_selection()
        self._match_eyes_adapter(self._selected_model("eyes"))

    def _on_api_field_edited(self, _text: str) -> None:
        if not self._populating:
            self._api_modified = True
        self._refresh_api_indicators()

    def _refresh_api_indicators(self) -> None:
        url = self.api_base_url.text().strip()
        key_env = self.api_key_env.text().strip()
        preset_id = str(self.provider_preset.currentData() or "")
        preset_runtime = next(
            (rt for pid, _lbl, rt, _u, _e in _API_PRESETS if pid == preset_id), ""
        )
        fallback_runtime = preset_runtime or (
            self._selected_profile_runtime("brain")
            if self._api_modified and not url
            else str(self._role_config(self._config, "brain").get("runtime", "ollama"))
        )
        host, url_invalid = _parse_api_url_host(url)

        is_trace = preset_id == "trace-engine"
        self.trace_row.setVisible(is_trace)
        if not is_trace and self._trace_cancel is not None:
            self._stop_trace()

        self.api_summary.setText(host or fallback_runtime)

        if not key_env:
            self.api_key_status.setVisible(False)
            self.api_key_literal_warning.setVisible(False)
        elif not _is_valid_api_key_env(key_env):
            self.api_key_status.setVisible(False)
            self.api_key_literal_warning.setVisible(True)
        else:
            self.api_key_literal_warning.setVisible(False)
            is_set = bool(config_module.env_api_key(key_env))
            self.api_key_status.setObjectName("hardwareOk" if is_set else "warningLabel")
            self.api_key_status.setText(
                strings.text(
                    self._locale,
                    "settings_api_key_set" if is_set else "settings_api_key_missing",
                )
            )
            self.api_key_status.style().unpolish(self.api_key_status)
            self.api_key_status.style().polish(self.api_key_status)
            # Connect Trace says itself whether it is connected.
            self.api_key_status.setVisible(not is_trace)
            if is_trace and is_set and self._trace_cancel is None:
                self.trace_status.setText(strings.text(self._locale, "settings_trace_connected"))

        if not url_invalid and host and host not in _LOOPBACK_HOSTS:
            self.api_remote_warning.setText(
                strings.format_text(self._locale, "settings_api_remote_warning", host=host)
            )
            self.api_remote_warning.setVisible(True)
        else:
            self.api_remote_warning.setVisible(False)

    def _profile_description(self, name: str) -> str:
        key = f"settings_profile_{name}_desc"
        if key in strings.STRING_KEYS:
            return strings.text(self._locale, key)
        profile = self._profiles.get(name, {})
        return str(profile.get("description", ""))

    def _update_profile_details(self) -> None:
        profile = str(self.profile.currentData() or "balanced")
        specific = self._profile_description(profile)
        general = strings.text(self._locale, "settings_profile_desc")
        self.profile_desc.setText(f"{specific} {general}".strip() if specific else general)

        if self._hardware is None:
            self.hardware_hint.setVisible(False)
            return
        ram_gb, gpu_gb, apple_silicon = self._hardware
        if ram_gb <= 0:
            self.hardware_hint.setVisible(False)
            return
        recommended = install_module.recommend_profile(ram_gb, gpu_gb, apple_silicon)
        oversize = install_module.too_large(profile, ram_gb, gpu_gb, apple_silicon)
        if oversize:
            self.hardware_hint.setObjectName("warningLabel")
            self.hardware_hint.setText(
                strings.format_text(
                    self._locale,
                    "settings_profile_too_large",
                    profile=profile,
                    recommended=recommended,
                )
            )
        else:
            self.hardware_hint.setObjectName("hardwareOk")
            self.hardware_hint.setText(
                strings.format_text(self._locale, "settings_hardware_rec", profile=recommended)
            )
        self.hardware_hint.style().unpolish(self.hardware_hint)
        self.hardware_hint.style().polish(self.hardware_hint)
        self.hardware_hint.setVisible(True)

    def _update_runtime_status(self, *, scanning: bool = False) -> None:
        if scanning:
            self.runtime_status.setText(strings.text(self._locale, "settings_detecting"))
            return
        if not self._runtimes_loaded:
            self.runtime_status.setText(strings.text(self._locale, "settings_detecting"))
            return
        if not self._runtimes:
            self.runtime_status.setText(strings.text(self._locale, "settings_no_runtime"))
            return
        parts = [f"{entry.runtime} ({len(entry.models)})" for entry in self._runtimes]
        self.runtime_status.setText(
            strings.format_text(self._locale, "settings_runtime_found", summary=", ".join(parts))
        )

    def refresh_runtimes(self) -> None:
        """Scan local runtimes off the Qt main thread and refresh model choices."""
        generation = self._scan_state.next_generation()
        self.refresh_button.setEnabled(False)
        self._update_runtime_status(scanning=True)
        state = self._scan_state
        detector = self._detector
        need_hardware = self._hardware is None

        def worker() -> None:
            try:
                found = list(detector())
            except Exception:
                found = []
            hw = _detect_hardware(allow_subprocess=True) if need_hardware else None
            state.publish(generation, found, hw)

        threading.Thread(target=worker, name="localdive-detect-runtimes", daemon=True).start()
        self._scan_timer.start()

    def _poll_scan(self) -> None:
        result = self._scan_state.take()
        if result is None:
            return
        self._scan_timer.stop()
        _generation, found, hw = result
        self._runtimes = [*found, *([self._trace_runtime] if self._trace_runtime else [])]
        self._runtimes_loaded = True
        if hw is not None and self._hardware is None:
            self._hardware = hw
        self.refresh_button.setEnabled(True)
        self._refresh_model_lists_preserving_selection()
        self._update_profile_details()
        self._update_runtime_status()

    def _refresh_model_lists_preserving_selection(self) -> None:
        current_models = {role: self._selected_model(role) for role in _ROLES}
        decider_reuse = not current_models["decider"]
        eyes_adapter = self.adapters["eyes"].currentText()
        for role in _ROLES:
            runtime = self.model_runtimes.get(role, "ollama")
            self._populate_role_combo(
                role,
                runtime,
                current_models[role],
                is_reuse=(role == "decider" and decider_reuse),
            )
        self._populating = True
        try:
            self.adapters["eyes"].setCurrentText(eyes_adapter)
        finally:
            self._populating = False
        for role in _ROLES:
            self._update_warning(role)

    def _runtime_models(self, runtime: str) -> list[str]:
        return sorted(
            {
                model
                for entry in self._runtimes
                if entry.runtime == runtime
                for model in entry.models
            },
            key=str.casefold,
        )

    def _runtime_model_sizes(self, runtime: str) -> dict[str, int]:
        sizes: dict[str, int] = {}
        for entry in self._runtimes:
            if entry.runtime == runtime:
                for name, size in entry.model_sizes.items():
                    if size > 0:
                        sizes[name] = size
        return sizes

    def _model_size(
        self,
        runtime: str,
        model: str,
        *,
        sizes: dict[str, int] | None = None,
    ) -> int | None:
        lookup = self._runtime_model_sizes(runtime) if sizes is None else sizes
        if model in lookup:
            return lookup[model]
        latest = f"{model}:latest"
        if latest in lookup:
            return lookup[latest]
        stripped = model.removesuffix(":latest")
        if stripped in lookup:
            return lookup[stripped]
        return None

    def _recommended_models(self, role: str, runtime: str) -> list[str]:
        raw: list[str] = []
        if role in ("brain", "eyes"):
            for profile in self._profiles.values():
                section = profile.get(role)
                if isinstance(section, dict) and isinstance(section.get("model"), str):
                    raw.append(section["model"])
        elif role == "decider":
            for entry in config_module.available_deciders().values():
                if isinstance(entry, dict) and isinstance(entry.get("model"), str):
                    raw.append(entry["model"])
            for profile in self._profiles.values():
                section = profile.get("decider")
                if isinstance(section, dict) and isinstance(section.get("model"), str):
                    raw.append(section["model"])
        unique = list(dict.fromkeys(raw))
        if runtime == "ollama":
            return unique
        return list(dict.fromkeys(config_module.model_stem(name) for name in unique))

    def _match_installed(self, tag: str, installed: list[str], runtime: str) -> str | None:
        if tag in installed:
            return tag
        latest = f"{tag}:latest"
        if latest in installed:
            return latest
        stripped = tag.removesuffix(":latest")
        if stripped in installed:
            return stripped
        if runtime != "ollama":
            return config_module.find_model(tag, installed)
        return None

    def _is_installed(self, model: str, runtime: str) -> bool:
        installed = self._runtime_models(runtime)
        if not installed:
            return True
        return self._match_installed(model, installed, runtime) is not None

    def _add_section_header(self, combo: QComboBox, title: str) -> None:
        combo.addItem(title)
        index = combo.count() - 1
        combo.setItemData(index, None, _MODEL_NAME_ROLE)
        combo.setItemData(index, "header", _ITEM_KIND_ROLE)
        combo.setItemData(index, "", _MODEL_META_ROLE)
        model = combo.model()
        if isinstance(model, QStandardItemModel):
            item = model.item(index)
            if item is not None:
                item.setFlags(Qt.ItemFlag.NoItemFlags)

    def _model_item_tooltip(
        self,
        role: str,
        name: str,
        size_bytes: int | None,
        *,
        vision_lookup: dict[str, bool] | None = None,
        decider_names: set[str] | None = None,
    ) -> str:
        parts = [name]
        size_label = _format_model_size(size_bytes)
        if size_label:
            parts.append(size_label)
        vision = _infer_vision(name, vision_lookup=vision_lookup)
        if vision is True:
            parts.append("Vision")
        elif vision is False:
            parts.append("Text-only")
        if role == "eyes":
            parts.append(f"Adapter: {config_module._adapter_of(name)}")
        elif role == "decider":
            is_calibrated = (
                name in decider_names or name.removesuffix(":latest") in decider_names
                if decider_names is not None
                else _catalog_decider_entry(name) is not None
            )
            if is_calibrated:
                parts.append("Calibrated decider")
        return " · ".join(parts)

    def _add_model_item(
        self,
        combo: QComboBox,
        name: str,
        size_bytes: int | None,
        *,
        role: str = "",
        vision_lookup: dict[str, bool] | None = None,
        decider_names: set[str] | None = None,
        is_favorite: bool = False,
    ) -> None:
        combo.addItem(name)
        index = combo.count() - 1
        combo.setItemData(index, name, _MODEL_NAME_ROLE)
        combo.setItemData(index, "model", _ITEM_KIND_ROLE)
        combo.setItemData(index, _format_model_size(size_bytes), _MODEL_META_ROLE)
        combo.setItemData(index, is_favorite, _MODEL_FAVORITE_ROLE)
        combo.setItemData(
            index,
            self._model_item_tooltip(
                role,
                name,
                size_bytes,
                vision_lookup=vision_lookup,
                decider_names=decider_names,
            ),
            Qt.ItemDataRole.ToolTipRole,
        )

    def _is_favorite(self, model: str) -> bool:
        key = _favorite_key(model)
        if not key:
            return False
        return any(_favorite_key(entry) == key for entry in self._favorites)

    def _update_favorite_button(self, role: str) -> None:
        button = self.favorite_buttons.get(role)
        if button is None:
            return
        selected = self._selected_model(role)
        enabled = bool(selected)
        pinned = enabled and self._is_favorite(selected)
        button.setEnabled(enabled)
        button.blockSignals(True)
        try:
            button.setChecked(pinned)
            button.setText("★" if pinned else "☆")
        finally:
            button.blockSignals(False)
        tip = strings.text(
            self._locale,
            "settings_favorite_remove" if pinned else "settings_favorite_add",
        )
        button.setToolTip(tip)
        button.setAccessibleName(tip)

    def _on_sender_favorite_clicked(self, _checked: bool = False) -> None:
        role = self._sender_role()
        if role is not None:
            self._toggle_favorite(role)

    def _toggle_favorite(self, role: str) -> None:
        selected = self._selected_model(role)
        if not selected:
            self._update_favorite_button(role)
            return
        target_key = _favorite_key(selected)
        if any(_favorite_key(entry) == target_key for entry in self._favorites):
            self._favorites = [
                entry for entry in self._favorites if _favorite_key(entry) != target_key
            ]
        else:
            self._favorites = [*self._favorites, selected]
        for other_role in _ROLES:
            current = self._selected_model(other_role)
            runtime = self.model_runtimes.get(other_role, "ollama")
            self._populate_role_combo(
                other_role,
                runtime,
                current,
                is_reuse=(other_role == "decider" and not current),
            )
            self._update_favorite_button(other_role)

    def _populate_role_combo(
        self,
        role: str,
        runtime: str,
        current: str,
        *,
        is_reuse: bool = False,
    ) -> None:
        combo = self.models[role]
        installed = self._runtime_models(runtime)
        sizes = self._runtime_model_sizes(runtime)
        recommended = self._recommended_models(role, runtime)
        vision_lookup = _catalog_vision_lookup()
        decider_names: set[str] | None = None
        if role == "decider":
            decider_names = set()
            for key, entry in config_module.available_deciders().items():
                decider_names.add(key)
                entry_model = str(entry.get("model", ""))
                if entry_model:
                    decider_names.add(entry_model)
                    decider_names.add(entry_model.removesuffix(":latest"))

        fav_items: list[tuple[str, int | None]] = []
        used_installed: set[str] = set()
        used_keys: set[str] = set()
        for fav in self._favorites:
            matched = self._match_installed(fav, installed, runtime) if installed else None
            if matched is None:
                key = _favorite_key(fav)
                matched = next((name for name in installed if _favorite_key(name) == key), None)
            display_name = matched or fav
            fav_key = _favorite_key(display_name)
            if fav_key in used_keys:
                continue
            used_keys.add(fav_key)
            if matched is not None:
                used_installed.add(matched)
            fav_items.append((display_name, self._model_size(runtime, display_name, sizes=sizes)))

        rec_installed: list[str] = []
        rec_missing: list[str] = []
        for candidate in recommended:
            matched = self._match_installed(candidate, installed, runtime)
            if matched is not None:
                cand_key = _favorite_key(matched)
                if matched not in used_installed and cand_key not in used_keys:
                    rec_installed.append(matched)
                    used_installed.add(matched)
                    used_keys.add(cand_key)
            else:
                cand_key = _favorite_key(candidate)
                if candidate not in rec_missing and cand_key not in used_keys:
                    rec_missing.append(candidate)
                    used_keys.add(cand_key)

        other_installed = sorted(
            [name for name in installed if name not in used_installed],
            key=lambda name: _installed_sort_key(
                role,
                name,
                vision_lookup=vision_lookup,
                decider_names=decider_names,
            ),
        )

        completion_names: list[str] = []
        self._populating = True
        try:
            combo.clear()
            if role == "decider":
                reuse_label = strings.text(self._locale, "settings_decider_reuse")
                combo.addItem(reuse_label)
                combo.setItemData(0, "", _MODEL_NAME_ROLE)
                combo.setItemData(0, "reuse", _ITEM_KIND_ROLE)
                combo.setItemData(0, "", _MODEL_META_ROLE)

            if fav_items:
                self._add_section_header(
                    combo,
                    strings.text(self._locale, "settings_group_favorites"),
                )
                for name, size_bytes in fav_items:
                    completion_names.append(name)
                    self._add_model_item(
                        combo,
                        name,
                        size_bytes,
                        role=role,
                        vision_lookup=vision_lookup,
                        decider_names=decider_names,
                        is_favorite=True,
                    )

            if rec_installed:
                self._add_section_header(
                    combo,
                    strings.text(self._locale, "settings_group_recommended_installed"),
                )
                for name in rec_installed:
                    completion_names.append(name)
                    self._add_model_item(
                        combo,
                        name,
                        self._model_size(runtime, name, sizes=sizes),
                        role=role,
                        vision_lookup=vision_lookup,
                        decider_names=decider_names,
                    )

            if other_installed:
                self._add_section_header(
                    combo,
                    strings.format_text(self._locale, "settings_group_installed", runtime=runtime),
                )
                for name in other_installed:
                    completion_names.append(name)
                    self._add_model_item(
                        combo,
                        name,
                        self._model_size(runtime, name, sizes=sizes),
                        role=role,
                        vision_lookup=vision_lookup,
                        decider_names=decider_names,
                    )

            if rec_missing:
                self._add_section_header(
                    combo,
                    strings.text(self._locale, "settings_group_recommended_missing"),
                )
                for name in rec_missing:
                    completion_names.append(name)
                    self._add_model_item(
                        combo,
                        name,
                        None,
                        role=role,
                        vision_lookup=vision_lookup,
                        decider_names=decider_names,
                    )

            completer_model = self._completer_models.get(role)
            if completer_model is not None:
                completer_model.setStringList(completion_names)

            if role == "decider" and is_reuse:
                combo.setCurrentIndex(0)
            else:
                matched_index = self._find_model_index(combo, current)
                if matched_index >= 0:
                    combo.setCurrentIndex(matched_index)
                else:
                    combo.setCurrentIndex(-1)
                    combo.setCurrentText(current)
        finally:
            self._populating = False

    def _find_model_index(self, combo: QComboBox, model_name: str) -> int:
        if not model_name:
            return -1
        stripped = model_name.removesuffix(":latest")
        fallback = -1
        for idx in range(combo.count()):
            if combo.itemData(idx, _ITEM_KIND_ROLE) != "model":
                continue
            item_model = str(combo.itemData(idx, _MODEL_NAME_ROLE) or "")
            if item_model == model_name:
                return idx
            if fallback < 0 and item_model.removesuffix(":latest") == stripped:
                fallback = idx
        return fallback

    def _sender_role(self) -> str | None:
        sender = self.sender()
        if sender is None:
            return None
        role = sender.property("model_role")
        return role if isinstance(role, str) else None

    def _on_sender_model_text_changed(self, _text: str) -> None:
        role = self._sender_role()
        if role is not None:
            self._on_model_text_changed(role)

    def _on_sender_model_index_changed(self, index: int) -> None:
        role = self._sender_role()
        if role is not None:
            self._guard_header_selection(role, index)

    def _guard_header_selection(self, role: str, index: int) -> None:
        if self._populating or index < 0:
            return
        combo = self.models[role]
        if combo.itemData(index, _ITEM_KIND_ROLE) != "header":
            return
        for candidate in range(index + 1, combo.count()):
            if combo.itemData(candidate, _ITEM_KIND_ROLE) != "header":
                combo.setCurrentIndex(candidate)
                return
        for candidate in range(index - 1, -1, -1):
            if combo.itemData(candidate, _ITEM_KIND_ROLE) != "header":
                combo.setCurrentIndex(candidate)
                return

    def _selected_model(self, role: str) -> str:
        combo = self.models[role]
        text = combo.currentText().strip()
        index = combo.currentIndex()
        if role == "decider":
            reuse_label = strings.text(self._locale, "settings_decider_reuse")
            if not text or text == reuse_label:
                return ""
            if (
                index >= 0
                and combo.itemData(index, _ITEM_KIND_ROLE) == "reuse"
                and text == combo.itemText(index)
            ):
                return ""
        if (
            index >= 0
            and combo.itemData(index, _ITEM_KIND_ROLE) == "header"
            and text == combo.itemText(index)
        ):
            return ""
        return text

    def _role_config(self, config: dict[str, Any], role: str) -> dict[str, Any]:
        if role == "decider":
            return config_module.resolve_decider(config)
        value = config.get(role, {})
        return value if isinstance(value, dict) else {}

    def _decider_reuses_brain(self, config: dict[str, Any]) -> bool:
        raw_decider = config.get("decider")
        if not raw_decider:
            return True
        if isinstance(raw_decider, dict):
            model = str(raw_decider.get("model") or "").strip()
            if not model:
                return True
            brain = self._role_config(config, "brain")
            brain_model = str(brain.get("model") or "").strip()
            decider_runtime = str(raw_decider.get("runtime", brain.get("runtime", "ollama")))
            brain_runtime = str(brain.get("runtime", "ollama"))
            if (
                model == brain_model
                and decider_runtime == brain_runtime
                and not raw_decider.get("calibration")
                and not raw_decider.get("prompt")
            ):
                return True
        return False

    def _set_model(self, role: str, config: dict[str, Any]) -> None:
        settings = self._role_config(config, role)
        runtime = str(settings.get("runtime", "ollama"))
        self.model_runtimes[role] = runtime
        self.runtime_labels[role].setText(runtime)
        is_reuse = role == "decider" and self._decider_reuses_brain(config)
        current = "" if is_reuse else str(settings.get("model", ""))
        self._populate_role_combo(role, runtime, current, is_reuse=is_reuse)
        if role == "eyes":
            adapter = str(settings.get("adapter") or config_module._adapter_of(current))
            self._populating = True
            try:
                self.adapters[role].setCurrentText(adapter)
            finally:
                self._populating = False
        self._update_warning(role)
        self._update_favorite_button(role)

    def _populate(self, config: dict[str, Any]) -> None:
        for role in _ROLES:
            self._set_model(role, config)

    def _profile_defaults(self, profile: str) -> dict[str, Any]:
        defaults = config_module.profile_config(profile)
        for role in ("brain", "eyes"):
            runtime = self._role_config(self._config, role).get("runtime")
            if isinstance(runtime, str):
                defaults[role]["runtime"] = runtime
        if "decider" in defaults:
            decider = config_module.resolve_decider(defaults)
            current_runtime = config_module.resolve_decider(self._config).get("runtime")
            if isinstance(current_runtime, str):
                decider["runtime"] = current_runtime
            defaults["decider"] = decider
        return defaults

    def _load_profile(self, *_: object) -> None:
        profile = self.profile.currentData()
        if isinstance(profile, str):
            preset_id = str(self.provider_preset.currentData() or "")
            if preset_id.startswith("hosted:"):
                self._update_profile_details()
                self._refresh_api_indicators()
                return
            if self._api_modified and not preset_id and not self.api_base_url.text().strip():
                self._populate(config_module.profile_config(profile))
            else:
                self._populate(self._profile_defaults(profile))
            self._update_profile_details()
            self._refresh_api_indicators()

    def _on_model_text_changed(self, role: str) -> None:
        self._update_warning(role)
        self._update_favorite_button(role)
        if role == "brain":
            self._update_warning("decider")
            self._update_favorite_button("decider")

    def _update_warning(self, role: str) -> None:
        runtime = self.model_runtimes.get(role, "ollama")
        installed = self._runtime_models(runtime)
        selected = self._selected_model(role)
        combo = self.models[role]
        warning = self.warnings[role]
        missing = bool(installed and selected and not self._is_installed(selected, runtime))
        warning.setText(strings.text(self._locale, "settings_not_installed"))
        warning.setVisible(missing)
        if missing:
            combo.setToolTip(strings.text(self._locale, "settings_not_installed"))
        else:
            combo.setToolTip(strings.text(self._locale, f"settings_{role}_desc"))

    def _match_eyes_adapter(self, model: str) -> None:
        if self._populating:
            return
        cleaned = model.strip()
        if not cleaned:
            return
        self.adapters["eyes"].setCurrentText(config_module._adapter_of(cleaned))

    def _updated_config(self) -> dict[str, Any]:
        config = deepcopy(self._config)
        profile = str(self.profile.currentData() or "balanced")
        defaults = self._profile_defaults(profile)
        previous_defaults = config_module.profile_config(
            str(self._config.get("profile", "balanced"))
        )
        config["profile"] = profile

        for role in ("brain", "eyes"):
            settings = deepcopy(self._role_config(defaults, role))
            previous = self._role_config(previous_defaults, role)
            current = self._role_config(self._config, role)
            for key, value in current.items():
                if key not in previous or value != previous[key]:
                    settings[key] = value
            selected_model = self._selected_model(role)
            previous_model = str(current.get("model", ""))
            default_model = str(self._role_config(defaults, role).get("model", ""))
            settings["model"] = selected_model
            if selected_model != default_model:
                settings.pop("verified", None)
            if role == "brain" and selected_model != previous_model:
                inferred = _infer_vision(selected_model)
                if inferred is not None:
                    settings["vision"] = inferred
            if role == "eyes":
                settings["adapter"] = self.adapters[role].currentText()
            config[role] = settings

        decider = config_module.resolve_decider(defaults)
        previous_decider = config_module.resolve_decider(previous_defaults)
        current_decider = config_module.resolve_decider(self._config)
        selected_decider = self._selected_model("decider")
        model_specific_keys = {"model", "calibration", "prompt", "vision", "verified"}

        for key, value in current_decider.items():
            if key in model_specific_keys:
                continue
            if (
                key not in previous_decider
                or value != previous_decider[key]
                or (key == "runtime" and value != decider.get("runtime"))
            ):
                decider[key] = value

        if not selected_decider:
            if "decider" not in defaults:
                config.pop("decider", None)
            else:
                for stale in ("calibration", "prompt", "verified"):
                    decider.pop(stale, None)
                decider["runtime"] = config["brain"]["runtime"]
                decider["model"] = config["brain"]["model"]
                decider["vision"] = config["brain"].get("vision", True)
                config["decider"] = decider
        else:
            for stale in ("calibration", "prompt", "verified"):
                decider.pop(stale, None)
            catalog_entry = _catalog_decider_entry(selected_decider)
            if catalog_entry is not None:
                for key in ("calibration", "prompt", "vision"):
                    if key in catalog_entry:
                        decider[key] = catalog_entry[key]
            else:
                inferred = _infer_vision(selected_decider)
                if inferred is not None:
                    decider["vision"] = inferred
                else:
                    decider.pop("vision", None)
            decider["model"] = selected_decider
            baseline_decider = config_module.resolve_decider(defaults)
            decider_matches_brain = (
                decider.get("runtime") == config["brain"].get("runtime")
                and decider.get("model") == config["brain"].get("model")
                and not decider.get("calibration")
                and not decider.get("prompt")
            )
            if (
                decider == baseline_decider
                and not config_module._brain_is_hosted(config)
                and ("decider" in defaults or decider_matches_brain)
            ):
                config.pop("decider", None)
            else:
                config["decider"] = decider
        config["favorite_models"] = config_module.normalize_favorite_models(self._favorites)
        self.audio_panel.apply_to_config(config)
        self.general_panel.apply_to_config(config)
        if self._api_modified:
            self._apply_api_settings(config)
        return config

    def _apply_api_settings(self, config: dict[str, Any]) -> None:
        preset_id = str(self.provider_preset.currentData() or "")
        url = self.api_base_url.text().strip()
        key_env = self.api_key_env.text().strip()

        chosen_runtime = ""
        for pid, _lbl, rt, _default_url, _default_env in _API_PRESETS:
            if pid == preset_id:
                chosen_runtime = rt
                break

        if preset_id.startswith("hosted:"):
            config["hosted"] = preset_id.split(":", 1)[1]
            config["hosted_consent"] = True
        else:
            config.pop("hosted", None)
            config.pop("hosted_consent", None)

        targets: list[tuple[str, dict[str, Any]]] = [
            ("brain", config["brain"]),
            ("eyes", config["eyes"]),
        ]
        if isinstance(config.get("decider"), dict):
            targets.append(("decider", config["decider"]))
        for role, section in targets:
            if chosen_runtime:
                section["runtime"] = chosen_runtime
            elif not url:
                # Returning to local default restores the selected profile's runtime.
                section["runtime"] = self._selected_profile_runtime(role)
            if url:
                section["base_url"] = url
            else:
                section.pop("base_url", None)
            if key_env and _is_valid_api_key_env(key_env):
                section["api_key_env"] = key_env
            else:
                section.pop("api_key_env", None)

    def _validate_models(self) -> bool:
        if not all(self._selected_model(role) for role in ("brain", "eyes")):
            self.tabs.setCurrentIndex(0)
            QMessageBox.warning(
                self, self.windowTitle(), strings.text(self._locale, "settings_hint")
            )
            return False
        if self._api_modified:
            preset_id = str(self.provider_preset.currentData() or "")
            preset_runtime = next(
                (rt for pid, _lbl, rt, _u, _e in _API_PRESETS if pid == preset_id), ""
            )
            url = self.api_base_url.text().strip()
            _, url_invalid = _parse_api_url_host(url)
            if (url and url_invalid) or (preset_runtime == "openai" and not url):
                self.tabs.setCurrentIndex(0)
                self.api_toggle.setChecked(True)
                QMessageBox.warning(
                    self,
                    self.windowTitle(),
                    f"{strings.text(self._locale, 'settings_api_base_url')}: {url or '(empty)'}",
                )
                return False
            key_env = self.api_key_env.text().strip()
            if key_env and not _is_valid_api_key_env(key_env):
                self.tabs.setCurrentIndex(0)
                self.api_toggle.setChecked(True)
                QMessageBox.warning(
                    self,
                    self.windowTitle(),
                    strings.text(self._locale, "settings_api_key_literal_warning"),
                )
                return False
        if not self.audio_panel.validate():
            self.tabs.setCurrentIndex(1)
            QMessageBox.warning(
                self, self.windowTitle(), strings.text(self._locale, "audio_ptt_invalid")
            )
            return False
        if not self.general_panel.validate():
            self.tabs.setCurrentIndex(2)
            QMessageBox.warning(
                self, self.windowTitle(), strings.text(self._locale, "audio_ptt_invalid")
            )
            return False
        return True

    def _save_config(self) -> bool:
        if not self._validate_models():
            return False
        config = self._updated_config()
        try:
            self.saved_path = self._saver(config)
        except OSError as error:
            QMessageBox.warning(self, self.windowTitle(), str(error))
            return False
        return True

    def _save(self) -> None:
        if not self._save_config():
            return
        if self._restart_available:
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Question)
            box.setWindowTitle(self.windowTitle())
            box.setText(
                f"{strings.text(self._locale, 'settings_saved_restart_prompt')}\n{self.saved_path}"
            )
            restart_btn = box.addButton(
                strings.text(self._locale, "settings_restart_now"),
                QMessageBox.ButtonRole.AcceptRole,
            )
            later_btn = box.addButton(
                strings.text(self._locale, "settings_restart_later"),
                QMessageBox.ButtonRole.RejectRole,
            )
            box.setDefaultButton(restart_btn)
            _inherit_stays_on_top(box, self)
            box.exec()
            self.restart_requested = (
                box.clickedButton() is restart_btn and restart_btn is not later_btn
            )
        else:
            QMessageBox.information(
                self,
                self.windowTitle(),
                f"{strings.text(self._locale, 'settings_saved')}\n{self.saved_path}",
            )
        self.accept()

    def _test_models(self) -> None:
        if self._check_dialog is not None or not self._validate_models():
            return
        candidate = self._updated_config()
        check_dialog = ModelCheckDialog(self._locale, self, config=candidate, palette=self._palette)
        self._check_dialog = check_dialog
        try:
            check_dialog.exec()
        finally:
            if self._check_dialog is check_dialog:
                self._check_dialog = None
            check_dialog.deleteLater()

    def _save_and_check(self) -> None:
        if not self._save_config():
            return
        self.quick_check_requested = True
        self.accept()

    def _teardown(self) -> None:
        self.audio_panel.stop_mic_test()
        self.general_panel.stop_recording()
        self._scan_timer.stop()
        self._scan_state.close()
        self._stop_trace()
        if self._check_dialog is not None:
            self._check_dialog.reject()

    def reject(self) -> None:
        self._teardown()
        super().reject()

    def done(self, result: int) -> None:
        self._teardown()
        super().done(result)

    def closeEvent(self, event) -> None:  # noqa: N802
        self._teardown()
        super().closeEvent(event)


class ModelCheckDialog(QDialog):
    """Run the configured model checks without interacting with the desktop."""

    def __init__(
        self,
        locale: str,
        parent: QWidget | None = None,
        *,
        config: dict[str, Any] | None = None,
        palette: theme.Palette | None = None,
    ) -> None:
        super().__init__(parent)
        self._locale = strings.resolve_locale(locale)
        self._palette = _resolve_palette(parent, palette)
        self._cancelled = False
        self._started_at = time.monotonic()
        self._temp_dir: tempfile.TemporaryDirectory[str] | None = None

        self.setLayoutDirection(strings.layout_direction(self._locale))
        self.setWindowTitle(strings.text(self._locale, "settings_check_title"))
        self.setWindowIcon(_dialog_icon(self._palette))
        _inherit_stays_on_top(self, parent)
        self.setModal(True)
        self.resize(680, 460)
        self.setMinimumSize(480, 320)
        _position_clear_of_parent(self, parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        self.hint = QLabel(strings.text(self._locale, "settings_check_hint"), self)
        self.hint.setObjectName("description")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)

        self.status = QLabel(f"{strings.text(self._locale, 'settings_check_running')} (0s)", self)
        self.status.setObjectName("statusLabel")
        layout.addWidget(self.status)

        self.output = QPlainTextEdit(self)
        self.output.setReadOnly(True)
        self.output.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.output.setAccessibleName(strings.text(self._locale, "settings_check_title"))
        layout.addWidget(self.output, 1)

        button_row = QHBoxLayout()
        button_row.setContentsMargins(0, 4, 0, 0)
        button_row.setSpacing(8)
        self.cancel_button = QPushButton(strings.text(self._locale, "settings_check_stop"), self)
        self.cancel_button.clicked.connect(self._cancel_check)
        self.close_button = QPushButton(strings.text(self._locale, "close"), self)
        self.close_button.clicked.connect(self.reject)
        button_row.addWidget(self.cancel_button)
        button_row.addStretch(1)
        button_row.addWidget(self.close_button)
        layout.addLayout(button_row)

        _apply_dialog_theme(self, self._palette)

        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.setInterval(1000)
        self._elapsed_timer.timeout.connect(self._update_elapsed)
        self._elapsed_timer.start()

        self._process: QProcess | None = QProcess(self)
        self._connected_process: QProcess | None = self._process
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONUNBUFFERED", "1")
        env.insert("PYTHONUTF8", "1")
        self._process.setProcessEnvironment(env)
        self._process.readyReadStandardOutput.connect(self._append_output)
        self._process.readyReadStandardError.connect(self._append_output)
        self._process.finished.connect(self._finished)
        self._process.errorOccurred.connect(self._process_error)

        if config is None:
            arguments = ["-u", "-m", "localdive", "doctor", "--models-only"]
        else:
            self._temp_dir = tempfile.TemporaryDirectory(prefix="localdive-model-check-")
            candidate_path = Path(self._temp_dir.name) / "config.toml"
            config_module.save_config(config, candidate_path)
            arguments = ["-u", "-c", _CANDIDATE_CHECK_SCRIPT, str(candidate_path)]

        self._process.start(sys.executable, arguments)

    def _set_status_state(self, state: str) -> None:
        self.status.setProperty("state", state)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def _elapsed_seconds(self) -> int:
        return max(0, int(time.monotonic() - self._started_at))

    def _update_elapsed(self) -> None:
        self.status.setText(
            f"{strings.text(self._locale, 'settings_check_running')} ({self._elapsed_seconds()}s)"
        )

    def _append_output(self) -> None:
        if self._process is None:
            return
        for read in (
            self._process.readAllStandardOutput,
            self._process.readAllStandardError,
        ):
            content = bytes(read().data()).decode("utf-8", errors="replace").strip()
            if content:
                self.output.appendPlainText(content)

    def _finished(self, exit_code: int, exit_status: QProcess.ExitStatus) -> None:
        self._elapsed_timer.stop()
        self._append_output()
        self.cancel_button.setEnabled(False)
        elapsed = self._elapsed_seconds()
        if self._cancelled:
            self.status.setText(strings.text(self._locale, "settings_check_cancelled"))
            self._set_status_state("dim")
        elif exit_code == 0 and exit_status == QProcess.ExitStatus.NormalExit:
            self.status.setText(
                f"{strings.text(self._locale, 'settings_check_passed')} ({elapsed}s)"
            )
            self._set_status_state("ok")
        else:
            self.status.setText(
                f"{strings.text(self._locale, 'settings_check_failed')} ({elapsed}s)"
            )
            self._set_status_state("error")
        self._cleanup_temp_dir()

    def _process_error(self, error: QProcess.ProcessError) -> None:
        if self._cancelled or self._process is None:
            return
        self._elapsed_timer.stop()
        self.cancel_button.setEnabled(False)
        self.status.setText(
            f"{strings.text(self._locale, 'settings_check_failed')} ({self._elapsed_seconds()}s)"
        )
        self._set_status_state("error")
        if error == QProcess.ProcessError.FailedToStart:
            self.output.appendPlainText(self._process.errorString())
        self._cleanup_temp_dir()

    def _cancel_check(self) -> None:
        if self._cancelled:
            return
        self._cancelled = True
        self._elapsed_timer.stop()
        self.cancel_button.setEnabled(False)
        self.status.setText(strings.text(self._locale, "settings_check_cancelled"))
        self._set_status_state("dim")
        process = self._process
        if process is not None and process.state() != QProcess.ProcessState.NotRunning:
            process.terminate()
            if not process.waitForFinished(200):
                process.kill()
                process.waitForFinished(500)
        self._cleanup_temp_dir()

    def _teardown_process(self) -> None:
        self._elapsed_timer.stop()
        process = self._process
        if process is None:
            self._cleanup_temp_dir()
            return
        self._process = None
        was_connected = self._connected_process is process
        if was_connected:
            self._connected_process = None
        process.blockSignals(True)
        if was_connected:
            for sig, slot in (
                (process.readyReadStandardOutput, self._append_output),
                (process.readyReadStandardError, self._append_output),
                (process.finished, self._finished),
                (process.errorOccurred, self._process_error),
            ):
                with suppress(RuntimeError, TypeError):
                    sig.disconnect(slot)
        if process.state() != QProcess.ProcessState.NotRunning:
            self._cancelled = True
            process.terminate()
            if not process.waitForFinished(200):
                process.kill()
                process.waitForFinished(500)
        process.deleteLater()
        self._cleanup_temp_dir()

    def _cleanup_temp_dir(self) -> None:
        if self._temp_dir is not None:
            temp_dir = self._temp_dir
            self._temp_dir = None
            with suppress(OSError):
                temp_dir.cleanup()

    def reject(self) -> None:
        self._teardown_process()
        super().reject()

    def done(self, result: int) -> None:
        self._teardown_process()
        super().done(result)

    def closeEvent(self, event) -> None:  # noqa: N802
        self._teardown_process()
        super().closeEvent(event)
