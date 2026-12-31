"""Audio and microphone settings panel embedded in the overlay settings dialog."""

from __future__ import annotations

import queue
import re
import threading
import time
from collections.abc import Callable, Sequence
from contextlib import suppress
from typing import Any

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from localdive import config as config_module
from localdive.hotkeys import HotkeyError, parse_hotkey
from localdive.overlay import strings, theme
from localdive.overlay.settings_controls import (
    ChevronComboBox,
    ContentHeightFrame,
    ContentHeightLabel,
    HotkeyRecorderRow,
    NoWheelDoubleSpinBox,
    NoWheelSlider,
    PaletteCheckBox,
)
from localdive.voice.agc import AutoGainControl

_HOST_API_PRIORITY: tuple[str, ...] = (
    "windows wasapi",
    "core audio",
    "pipewire",
    "pulseaudio",
    "alsa",
    "windows directsound",
    "mme",
)
_WINDOWS_USER_HOST_APIS: frozenset[str] = frozenset(
    {"windows wasapi", "windows directsound", "mme"}
)
_SYSTEM_ALIAS_NAMES: frozenset[str] = frozenset(
    {
        "microsoft sound mapper - input",
        "microsoft sound mapper - output",
        "primary sound capture driver",
        "primary sound driver",
    }
)
_LISTEN_MODES: tuple[tuple[str, str], ...] = (
    ("always", "audio_listen_always"),
    ("push_to_talk", "audio_listen_ptt"),
    ("off", "audio_listen_off"),
)
_BARGE_IN_MODES: tuple[tuple[str, str], ...] = (
    ("auto", "audio_barge_in_auto"),
    ("always", "audio_barge_in_always"),
    ("off", "audio_barge_in_off"),
)
SIGNAL_THRESHOLD_RMS = 0.002
DEFAULT_TEST_DURATION = 3.0
_POLL_INTERVAL_MS = 40
_GAIN_SLIDER_SCALE = 10
_VAD_SLIDER_SCALE = 100

DeviceLister = Callable[[], Sequence[Any]]
DeviceRefresher = Callable[[], None]
LevelCallback = Callable[[float, bool], None]
MicTester = Callable[
    [int | str | None, AutoGainControl, float, threading.Event, LevelCallback],
    tuple[float, bool],
]
SpeakerTester = Callable[[int | str | None, threading.Event], None]


def _host_api_rank(host_api: str) -> int:
    name = host_api.strip().lower()
    try:
        return _HOST_API_PRIORITY.index(name)
    except ValueError:
        return len(_HOST_API_PRIORITY)


def sanitize_device_display_name(name: str) -> str:
    """Collapse control whitespace/newlines so malformed driver names stay single-line in UI."""
    return re.sub(r"\s+", " ", str(name)).strip()


def _is_unusable_wdm_ks_name(raw_unstripped: str) -> bool:
    lowered = raw_unstripped.lower()
    return (
        "@system32\\" in lowered
        or "\r" in raw_unstripped
        or "\n" in raw_unstripped
        or "()" in raw_unstripped
        or lowered.strip().startswith("midi (")
    )


def _canonical_device_key(name: str, host_api: str) -> str:
    cleaned = sanitize_device_display_name(name)
    if "wdm-ks" in host_api.strip().lower():
        if cleaned.lower().endswith(" wave"):
            cleaned = cleaned[:-5].strip()
        cleaned = re.sub(r"\s+wave\)$", ")", cleaned, flags=re.IGNORECASE)
    return cleaned.casefold()


def deduplicate_devices(devices: Sequence[Any], kind: str) -> list[str]:
    """Return unique display/config names for input or output devices, preferring better APIs."""
    filtered = [
        item
        for item in devices
        if (getattr(item, "inputs", 0) > 0 if kind == "input" else getattr(item, "outputs", 0) > 0)
    ]
    if not filtered:
        return []

    has_windows_user_api = any(
        str(getattr(item, "host_api", "")).strip().lower() in _WINDOWS_USER_HOST_APIS
        for item in filtered
    )

    ordered = sorted(
        filtered,
        key=lambda item: (
            _host_api_rank(str(getattr(item, "host_api", ""))),
            not bool(kind == "input" and getattr(item, "default_input", False)),
            -len(str(getattr(item, "name", "")).strip()),
            int(getattr(item, "index", 0)),
        ),
    )

    chosen_names: list[str] = []
    chosen_mme_truncated: list[bool] = []
    seen_keys: list[str] = []
    for item in ordered:
        raw_unstripped = str(getattr(item, "name", ""))
        raw_name = raw_unstripped.strip()
        host_api = str(getattr(item, "host_api", ""))
        host_lower = host_api.strip().lower()
        if not raw_name:
            continue
        if raw_name.casefold() in _SYSTEM_ALIAS_NAMES:
            continue
        if "wdm-ks" in host_lower and (
            has_windows_user_api or _is_unusable_wdm_ks_name(raw_unstripped)
        ):
            continue
        key = _canonical_device_key(raw_name, host_api)
        if not key or key in seen_keys:
            continue
        # Fold 31-character MME truncated names (measured before stripping trailing spaces).
        is_mme_truncated = len(raw_unstripped) == 31 or (
            host_lower == "mme" and len(raw_name) >= 28
        )
        if is_mme_truncated and any(
            existing.startswith(key) and len(existing) > len(key) for existing in seen_keys
        ):
            continue
        # If a longer name arrives after a truncated prefix, replace the truncated entry.
        replaced = False
        for idx, existing in enumerate(seen_keys):
            if chosen_mme_truncated[idx] and key.startswith(existing) and len(key) > len(existing):
                seen_keys[idx] = key
                chosen_names[idx] = raw_name
                chosen_mme_truncated[idx] = is_mme_truncated
                replaced = True
                break
        if not replaced:
            seen_keys.append(key)
            chosen_names.append(raw_name)
            chosen_mme_truncated.append(is_mme_truncated)
    return chosen_names


def rms_to_percent(rms: float) -> int:
    """Convert float32 audio RMS (0..1) into a perceptual 0..100 meter percentage."""
    if rms <= 0.0:
        return 0
    scaled = min(rms, 0.2) / 0.2
    return min(100, max(0, int(round((scaled**0.5) * 100.0))))


def vad_rms_gate(vad_threshold: float) -> float:
    """Map a Silero VAD threshold (0.05..0.95) to a live meter speech-activity RMS gate."""
    clamped = config_module.clamp_vad_threshold(vad_threshold)
    return 0.004 + (clamped * clamped) * 0.075


def _default_list_devices() -> list[Any]:
    from localdive.voice import audio

    return audio.list_devices()


def _default_refresh_devices() -> None:
    from localdive.voice import audio

    audio.refresh_devices()


def _default_mic_tester(
    device: int | str | None,
    agc: AutoGainControl,
    vad_threshold: float,
    stop_event: threading.Event,
    on_level: LevelCallback,
    *,
    duration: float = DEFAULT_TEST_DURATION,
) -> tuple[float, bool]:
    """Capture live audio blocks briefly in a worker thread and stream RMS/VAD feedback."""
    from localdive.voice.audio import Microphone

    gate = vad_rms_gate(vad_threshold)
    state = {"peak": 0.0}

    def on_block(block: np.ndarray) -> None:
        if stop_event.is_set() or block.size == 0:
            return
        processed = agc.process(block)
        if processed.size == 0:
            return
        rms = float(np.sqrt(np.mean(np.square(processed, dtype=np.float32))))
        if rms > state["peak"]:
            state["peak"] = rms
        on_level(rms, rms >= gate)

    mic = Microphone(on_block, device=device)
    mic.open()
    deadline = time.monotonic() + max(0.2, duration)
    try:
        while not stop_event.is_set() and time.monotonic() < deadline:
            stop_event.wait(0.05)
    finally:
        mic.close()
    peak = state["peak"]
    return peak, peak > SIGNAL_THRESHOLD_RMS


def _speaker_test_waveform(sample_rate: int) -> np.ndarray:
    """Synthesize a gentle 0.32 s two-tone chime (A4 -> D5) with smooth fade envelopes."""
    tone_samples = max(1, int(round(sample_rate * 0.16)))
    fade = max(1, int(round(sample_rate * 0.015)))
    segments: list[np.ndarray] = []
    for freq in (440.0, 587.33):
        t = np.arange(tone_samples, dtype=np.float32) / float(sample_rate)
        wave = (0.22 * np.sin(2.0 * np.pi * freq * t)).astype(np.float32)
        envelope = np.ones(tone_samples, dtype=np.float32)
        ramp = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, fade, dtype=np.float32)))
        envelope[:fade] = ramp
        envelope[-fade:] = ramp[::-1]
        segments.append(wave * envelope)
    return np.concatenate(segments)


def _default_speaker_tester(
    device: int | str | None,
    stop_event: threading.Event,
) -> None:
    """Play a brief test chime on the selected output device at its native sample rate."""
    from localdive.voice import audio

    pa = audio._portaudio()
    resolved = audio.resolve_device(device, "output") if device is not None else None
    rates: list[int] = []
    with suppress(Exception):
        info = pa.query_devices(resolved, "output")
        default_rate = int(round(float(info["default_samplerate"])))
        if default_rate > 0:
            rates.append(default_rate)
    for fallback in (48_000, 44_100, 24_000, 16_000):
        if fallback not in rates:
            rates.append(fallback)

    last_error: Exception | None = None
    for rate in rates:
        if stop_event.is_set():
            return
        try:
            samples = _speaker_test_waveform(rate).reshape(-1, 1)
            with pa.OutputStream(
                device=resolved,
                samplerate=rate,
                channels=1,
                dtype="float32",
            ) as stream:
                chunk = max(256, rate // 20)
                for offset in range(0, len(samples), chunk):
                    if stop_event.is_set():
                        return
                    stream.write(samples[offset : offset + chunk])
            return
        except Exception as exc:
            last_error = exc
    if last_error is not None:
        raise last_error


def settings_tab_stylesheet(palette: theme.Palette) -> str:
    """Tab-bar rules for the tabbed Settings dialog, appended to the dialog stylesheet."""
    bg = palette.panel_opaque.name()
    if palette.is_dark:
        text = "#F4F6F9"
        text_dim = "#B3BAC5"
        border = "#323947"
        tab_idle = "#101319"
        accent = "#4D8DFF"
    else:
        text = "#171A1F"
        text_dim = "#4A5360"
        border = "#C9D2DF"
        tab_idle = "#E7ECF4"
        accent = "#1D5FBF"
    return f"""
    QTabWidget::pane {{
        border: 1px solid {border};
        border-radius: 8px;
        background-color: {bg};
        padding: 8px;
    }}
    QTabBar::tab {{
        background-color: {tab_idle};
        color: {text_dim};
        border: 1px solid {border};
        border-bottom: none;
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
        padding: 7px 14px;
        margin-right: 4px;
        font-weight: 600;
    }}
    QTabBar::tab:selected {{
        background-color: {bg};
        color: {text};
        border-top: 2px solid {accent};
    }}
    """


def settings_panel_stylesheet(palette: theme.Palette) -> str:
    """Rules specific to the Audio and General settings panels."""
    bg = palette.panel_opaque.name()
    if palette.is_dark:
        card = "#1C2029"
        field = "#101319"
        text = "#F4F6F9"
        text_dim = "#B3BAC5"
        border = "#323947"
        accent = "#4D8DFF"
        meter_bg = "#0E1117"
        meter_chunk = "#42C68A"
        vad_idle_bg = "#232833"
        vad_idle_fg = "#B3BAC5"
        vad_idle_border = "#363F4F"
        vad_speech_bg = "#1D4D38"
        vad_speech_fg = "#7CE8B5"
        vad_speech_border = "#42C68A"
    else:
        card = "#F1F4F9"
        field = "#FFFFFF"
        text = "#171A1F"
        text_dim = "#4A5360"
        border = "#C9D2DF"
        accent = "#1D5FBF"
        meter_bg = "#E2E8F0"
        meter_chunk = "#18794E"
        vad_idle_bg = "#E8EDF5"
        vad_idle_fg = "#4A5360"
        vad_idle_border = "#C9D2DF"
        vad_speech_bg = "#D6F5E5"
        vad_speech_fg = "#0F5132"
        vad_speech_border = "#18794E"
    ok = palette.listening.name()
    warn = palette.acting.name()
    error = palette.error.name()
    dim = palette.text_dim.name()

    return f"""
    QWidget#audioSettingsPanel,
    QWidget#generalSettingsPanel {{
        background-color: {bg};
        color: {text};
    }}
    QFrame#audioSectionCard {{
        background-color: {card};
        border: 1px solid {border};
        border-radius: 8px;
    }}
    QLabel#audioSectionTitle {{
        color: {text};
        font-weight: 700;
        font-size: 13px;
    }}
    QLabel#audioFieldLabel {{
        color: {text};
        font-weight: 600;
        font-size: 12px;
    }}
    QLabel#audioHelperText {{
        color: {text_dim};
        font-size: 11px;
    }}
    QLabel#audioErrorText {{
        color: {error};
        font-size: 11px;
        font-weight: 600;
    }}
    QLabel#audioVadIndicator {{
        background-color: {vad_idle_bg};
        color: {vad_idle_fg};
        border: 1px solid {vad_idle_border};
        border-radius: 10px;
        padding: 4px 10px;
        font-weight: 600;
        font-size: 11px;
    }}
    QLabel#audioVadIndicator[speech="true"] {{
        background-color: {vad_speech_bg};
        color: {vad_speech_fg};
        border: 1px solid {vad_speech_border};
    }}
    QLabel#audioTestStatus {{
        color: {dim};
        font-size: 12px;
        font-weight: 600;
    }}
    QLabel#audioTestStatus[tone="ok"] {{
        color: {ok};
    }}
    QLabel#audioTestStatus[tone="warn"] {{
        color: {warn};
    }}
    QLabel#audioTestStatus[tone="error"] {{
        color: {error};
    }}
    QDoubleSpinBox, QSpinBox {{
        background-color: {field};
        color: {text};
        border: 1px solid {border};
        border-radius: 6px;
        padding: 4px 8px;
    }}
    QDoubleSpinBox:focus, QSpinBox:focus {{
        border-color: {accent};
    }}
    QCheckBox {{
        color: {text};
        spacing: 8px;
        font-weight: 600;
    }}
    QWidget#audioSettingsPanel QPushButton,
    QWidget#generalSettingsPanel QPushButton {{
        border-radius: 6px;
        padding: 6px 12px;
        font-weight: 600;
    }}
    QPushButton:checked {{
        border-color: {accent};
    }}
    QProgressBar#audioLevelMeter {{
        background-color: {meter_bg};
        border: 1px solid {border};
        border-radius: 6px;
    }}
    QProgressBar#audioLevelMeter::chunk {{
        background-color: {meter_chunk};
        border-radius: 5px;
    }}
    QSlider::groove:horizontal {{
        background-color: {border};
        height: 4px;
        border-radius: 2px;
    }}
    QSlider::sub-page:horizontal {{
        background-color: {accent};
        height: 4px;
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        background-color: {accent};
        width: 14px;
        height: 14px;
        margin: -5px 0;
        border-radius: 7px;
    }}
    """


def settings_dialog_stylesheet(palette: theme.Palette) -> str:
    """High-contrast dark/light stylesheet for standalone audio and general settings panels."""
    bg = palette.panel_opaque.name()
    if palette.is_dark:
        field = "#101319"
        text = "#F4F6F9"
        border = "#323947"
        button_bg = "#252B36"
        button_hover = "#313947"
        accent = "#4D8DFF"
    else:
        field = "#FFFFFF"
        text = "#171A1F"
        border = "#C9D2DF"
        button_bg = "#E6ECF5"
        button_hover = "#D6E0EE"
        accent = "#1D5FBF"

    return f"""
    QDialog {{
        background-color: {bg};
        color: {text};
    }}
    {settings_tab_stylesheet(palette)}
    QLabel {{
        color: {text};
        background-color: transparent;
    }}
    QComboBox, QLineEdit {{
        background-color: {field};
        color: {text};
        border: 1px solid {border};
        border-radius: 6px;
    }}
    QLineEdit {{
        padding: 4px 8px;
    }}
    QLineEdit:focus {{
        border-color: {accent};
    }}
    QComboBox {{
        padding: 4px 28px 4px 10px;
    }}
    QComboBox[rtl="true"] {{
        padding: 4px 10px 4px 28px;
    }}
    QAbstractSpinBox QLineEdit, QComboBox QLineEdit {{
        background-color: transparent;
        border: none;
        padding: 0px;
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
        background-color: {field};
        color: {text};
        selection-background-color: {accent};
        selection-color: #FFFFFF;
    }}
    QPushButton {{
        background-color: {button_bg};
        color: {text};
        border: 1px solid {border};
        border-radius: 6px;
        padding: 6px 12px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        background-color: {button_hover};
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
    {settings_panel_stylesheet(palette)}
    """


def apply_high_contrast_palette(widget: QWidget, palette: theme.Palette) -> None:
    """Apply explicit QPalette text/background colors to prevent unreadable native defaults."""
    qt_palette = widget.palette()
    bg = palette.panel_opaque
    fg = palette.text
    qt_palette.setColor(QPalette.ColorRole.Window, bg)
    qt_palette.setColor(QPalette.ColorRole.WindowText, fg)
    qt_palette.setColor(QPalette.ColorRole.Base, palette.field)
    qt_palette.setColor(QPalette.ColorRole.Text, fg)
    qt_palette.setColor(QPalette.ColorRole.ButtonText, fg)
    widget.setPalette(qt_palette)


class AudioSettingsPanel(QWidget):
    """Settings tab for microphone/speaker selection, live level test, AGC, VAD, and AEC."""

    def __init__(
        self,
        locale: str,
        config: dict[str, Any],
        parent: QWidget | None = None,
        *,
        palette: theme.Palette | None = None,
        device_lister: DeviceLister | None = None,
        device_refresher: DeviceRefresher | None = None,
        mic_tester: MicTester | None = None,
        speaker_tester: SpeakerTester | None = None,
        apply_stylesheet: bool = True,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("audioSettingsPanel")
        self._locale = strings.resolve_locale(locale)
        self._palette = palette or theme.Palette.system()
        self._device_lister = device_lister or _default_list_devices
        self._device_refresher = device_refresher or _default_refresh_devices
        self._mic_tester = mic_tester or _default_mic_tester
        self._speaker_tester = speaker_tester or _default_speaker_tester
        self.setLayoutDirection(strings.layout_direction(self._locale))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.setMinimumWidth(560)
        apply_high_contrast_palette(self, self._palette)
        if apply_stylesheet:
            self.setStyleSheet(theme.stylesheet(settings_dialog_stylesheet(self._palette)))
        self._vad_active: bool | None = None
        self._status_tone: str | None = None

        listen = config.get("listen") or {}
        reply = config.get("reply") or {}
        hotkeys = config.get("hotkeys") or {}
        self._initial_input_device = listen.get("input_device", "")
        self._initial_output_device = reply.get("output_device", "")

        self._test_queue: queue.SimpleQueue[tuple[str, Any]] = queue.SimpleQueue()
        self._test_stop: threading.Event | None = None
        self._test_stop_holder: list[threading.Event | None] = [None]
        self._test_thread: threading.Thread | None = None
        self._test_active = False
        self._speaker_queue: queue.SimpleQueue[tuple[str, Any]] = queue.SimpleQueue()
        self._speaker_stop: threading.Event | None = None
        self._speaker_stop_holder: list[threading.Event | None] = [None]
        self._speaker_thread: threading.Thread | None = None
        self._speaker_active = False
        self._test_timer = QTimer(self)
        self._test_timer.setInterval(_POLL_INTERVAL_MS)
        self._test_timer.timeout.connect(self._drain_test_events)

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 4, 8, 4)
        root.setSpacing(8)

        root.addWidget(self._build_devices_section())
        root.addWidget(self._build_processing_section(listen, reply, hotkeys))
        root.addStretch(1)

        self._populate_devices(
            selected_input=self._initial_input_device,
            selected_output=self._initial_output_device,
        )
        self._set_tab_order()
        self._set_vad_indicator(False)
        self._set_status_message(self._t("audio_mic_test_idle"), "neutral")
        stop_holder = self._test_stop_holder
        speaker_stop_holder = self._speaker_stop_holder
        self.destroyed.connect(
            lambda *_args: (
                stop_holder[0].set() if stop_holder[0] is not None else None,
                speaker_stop_holder[0].set() if speaker_stop_holder[0] is not None else None,
            )
        )

    def _t(self, key: str) -> str:
        return strings.text(self._locale, key)

    def _field_label(self, key: str, parent: QWidget) -> QLabel:
        label = QLabel(self._t(key), parent)
        label.setObjectName("audioFieldLabel")
        return label

    def _helper_label(self, key: str, parent: QWidget) -> ContentHeightLabel:
        label = ContentHeightLabel(self._t(key), parent)
        label.setObjectName("audioHelperText")
        label.setWordWrap(True)
        label.setAlignment(Qt.AlignmentFlag.AlignLeading | Qt.AlignmentFlag.AlignTop)
        label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        return label

    def _build_section_card(self, title_key: str) -> tuple[ContentHeightFrame, QVBoxLayout]:
        card = ContentHeightFrame(self)
        card.setObjectName("audioSectionCard")
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(12, 10, 12, 10)
        card_layout.setSpacing(8)
        title = QLabel(self._t(title_key), card)
        title.setObjectName("audioSectionTitle")
        card_layout.addWidget(title)
        return card, card_layout

    def _build_devices_section(self) -> QFrame:
        card, layout = self._build_section_card("audio_section_devices")

        # Microphone row
        mic_group = QVBoxLayout()
        mic_group.setSpacing(4)
        mic_group.addWidget(self._field_label("audio_input_device", card))
        input_row = QHBoxLayout()
        input_row.setSpacing(8)
        self.input_device = ChevronComboBox(self._palette.text_dim, card)
        self.input_device.setMinimumWidth(260)
        self.refresh_button = QPushButton(self._t("audio_refresh_devices"), card)
        self.refresh_button.clicked.connect(self.refresh_devices)
        input_row.addWidget(self.input_device, 1)
        input_row.addWidget(self.refresh_button)
        mic_group.addLayout(input_row)
        mic_group.addWidget(self._helper_label("audio_input_device_desc", card))
        layout.addLayout(mic_group)

        # Speaker row
        spk_group = QVBoxLayout()
        spk_group.setSpacing(4)
        spk_group.addWidget(self._field_label("audio_output_device", card))
        output_row = QHBoxLayout()
        output_row.setSpacing(8)
        self.output_device = ChevronComboBox(self._palette.text_dim, card)
        self.output_device.setMinimumWidth(260)
        self.speaker_test_button = QPushButton(self._t("audio_speaker_test"), card)
        self.speaker_test_button.clicked.connect(self.start_speaker_test)
        output_row.addWidget(self.output_device, 1)
        output_row.addWidget(self.speaker_test_button)
        spk_group.addLayout(output_row)
        spk_group.addWidget(self._helper_label("audio_output_device_desc", card))
        layout.addLayout(spk_group)

        self.devices_notice = QLabel("", card)
        self.devices_notice.setObjectName("audioHelperText")
        self.devices_notice.setWordWrap(True)
        self.devices_notice.setVisible(False)
        layout.addWidget(self.devices_notice)

        # Live test meter row
        meter_group = QVBoxLayout()
        meter_group.setSpacing(6)
        meter_row = QHBoxLayout()
        meter_row.setSpacing(10)
        self.test_button = QPushButton(self._t("audio_mic_test"), card)
        self.test_button.clicked.connect(self.toggle_mic_test)
        self.level_bar = QProgressBar(card)
        self.level_bar.setObjectName("audioLevelMeter")
        self.level_bar.setRange(0, 100)
        self.level_bar.setValue(0)
        self.level_bar.setTextVisible(False)
        self.level_bar.setAccessibleName(self._t("audio_mic_level"))
        self.vad_indicator = QLabel(card)
        self.vad_indicator.setObjectName("audioVadIndicator")
        self.vad_indicator.setAlignment(Qt.AlignmentFlag.AlignCenter)
        meter_row.addWidget(self.test_button)
        meter_row.addWidget(self.level_bar, 1)
        meter_row.addWidget(self.vad_indicator)
        meter_group.addLayout(meter_row)

        self.test_status = QLabel(card)
        self.test_status.setObjectName("audioTestStatus")
        self.test_status.setWordWrap(True)
        meter_group.addWidget(self.test_status)
        layout.addLayout(meter_group)
        return card

    def _build_processing_section(
        self,
        listen: dict[str, Any],
        reply: dict[str, Any],
        hotkeys: dict[str, Any],
    ) -> QFrame:
        card, layout = self._build_section_card("audio_section_processing")

        # Listen mode & Barge-in side by side
        modes_row = QHBoxLayout()
        modes_row.setSpacing(14)

        listen_label = self._field_label("audio_listen_mode", card)
        self.listen_mode = ChevronComboBox(self._palette.text_dim, card)
        for value, key in _LISTEN_MODES:
            self.listen_mode.addItem(self._t(key), value)
        self.listen_mode.align_items_to_layout()
        current_mode = str(listen.get("mode", "always"))
        self.listen_mode.setCurrentIndex(max(0, self.listen_mode.findData(current_mode)))
        listen_help = self._helper_label("audio_listen_mode_desc", card)

        barge_label = self._field_label("audio_barge_in", card)
        self.barge_in = ChevronComboBox(self._palette.text_dim, card)
        for value, key in _BARGE_IN_MODES:
            self.barge_in.addItem(self._t(key), value)
        self.barge_in.align_items_to_layout()
        current_barge = str(listen.get("barge_in", "auto"))
        self.barge_in.setCurrentIndex(max(0, self.barge_in.findData(current_barge)))
        barge_help = self._helper_label("audio_barge_in_desc", card)

        for widgets in (
            (listen_label, self.listen_mode, listen_help),
            (barge_label, self.barge_in, barge_help),
        ):
            mode_column = QVBoxLayout()
            mode_column.setSpacing(4)
            for widget in widgets:
                mode_column.addWidget(widget)
            mode_column.addStretch(1)
            modes_row.addLayout(mode_column, 1)
        layout.addLayout(modes_row)

        # Input gain slider + spinbox
        gain_group = QVBoxLayout()
        gain_group.setSpacing(4)
        gain_group.addWidget(self._field_label("audio_input_gain", card))
        gain_row = QHBoxLayout()
        gain_row.setSpacing(10)
        gain_low, gain_high = config_module.INPUT_GAIN_DB_RANGE
        initial_gain = config_module.clamp_input_gain_db(listen.get("input_gain_db", 0.0))
        self.input_gain_slider = NoWheelSlider(Qt.Orientation.Horizontal, card)
        self.input_gain_slider.setRange(
            int(round(gain_low * _GAIN_SLIDER_SCALE)),
            int(round(gain_high * _GAIN_SLIDER_SCALE)),
        )
        self.input_gain_slider.setSingleStep(_GAIN_SLIDER_SCALE)
        self.input_gain_slider.setPageStep(3 * _GAIN_SLIDER_SCALE)
        self.input_gain_slider.setValue(int(round(initial_gain * _GAIN_SLIDER_SCALE)))
        self.input_gain_spin = NoWheelDoubleSpinBox(card)
        self.input_gain_spin.setRange(gain_low, gain_high)
        self.input_gain_spin.setDecimals(1)
        self.input_gain_spin.setSingleStep(1.0)
        self.input_gain_spin.setSuffix(" dB")
        self.input_gain_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.input_gain_spin.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.input_gain_spin.setMinimumWidth(92)
        self.input_gain_spin.setValue(initial_gain)
        self.input_gain_slider.valueChanged.connect(self._sync_gain_from_slider)
        self.input_gain_spin.valueChanged.connect(self._sync_gain_from_spin)
        gain_row.addWidget(self.input_gain_slider, 1)
        gain_row.addWidget(self.input_gain_spin)
        gain_group.addLayout(gain_row)
        gain_group.addWidget(self._helper_label("audio_input_gain_desc", card))
        layout.addLayout(gain_group)

        # VAD sensitivity slider + spinbox
        vad_group = QVBoxLayout()
        vad_group.setSpacing(4)
        vad_group.addWidget(self._field_label("audio_vad_threshold", card))
        vad_row = QHBoxLayout()
        vad_row.setSpacing(10)
        vad_low, vad_high = config_module.VAD_THRESHOLD_RANGE
        initial_vad = config_module.clamp_vad_threshold(listen.get("vad_threshold", 0.5))
        self.vad_threshold_slider = NoWheelSlider(Qt.Orientation.Horizontal, card)
        self.vad_threshold_slider.setRange(
            int(round(vad_low * _VAD_SLIDER_SCALE)),
            int(round(vad_high * _VAD_SLIDER_SCALE)),
        )
        self.vad_threshold_slider.setSingleStep(5)
        self.vad_threshold_slider.setPageStep(10)
        self.vad_threshold_slider.setValue(int(round(initial_vad * _VAD_SLIDER_SCALE)))
        self.vad_threshold_spin = NoWheelDoubleSpinBox(card)
        self.vad_threshold_spin.setRange(vad_low, vad_high)
        self.vad_threshold_spin.setDecimals(2)
        self.vad_threshold_spin.setSingleStep(0.05)
        self.vad_threshold_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.vad_threshold_spin.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.vad_threshold_spin.setMinimumWidth(92)
        self.vad_threshold_spin.setValue(initial_vad)
        self.vad_threshold_slider.valueChanged.connect(self._sync_vad_from_slider)
        self.vad_threshold_spin.valueChanged.connect(self._sync_vad_from_spin)
        vad_row.addWidget(self.vad_threshold_slider, 1)
        vad_row.addWidget(self.vad_threshold_spin)
        vad_group.addLayout(vad_row)
        vad_group.addWidget(self._helper_label("audio_vad_threshold_desc", card))
        layout.addLayout(vad_group)

        # Feature toggles
        self.reply_voice = PaletteCheckBox(self._t("audio_reply_voice"), self._palette, card)
        self.reply_voice.setChecked(bool(reply.get("voice", True)))
        layout.addLayout(self._checkbox_row(self.reply_voice, "audio_reply_voice_desc", card))

        self.agc_enabled = PaletteCheckBox(self._t("audio_agc"), self._palette, card)
        self.agc_enabled.setChecked(bool(listen.get("agc", False)))
        layout.addLayout(self._checkbox_row(self.agc_enabled, "audio_agc_desc", card))

        self.echo_cancellation = PaletteCheckBox(self._t("audio_aec"), self._palette, card)
        self.echo_cancellation.setChecked(bool(listen.get("echo_cancellation", True)))
        layout.addLayout(self._checkbox_row(self.echo_cancellation, "audio_aec_desc", card))

        # Wake word row
        wake_group = QVBoxLayout()
        wake_group.setSpacing(4)
        wake_group.addWidget(self._field_label("audio_wake_word", card))
        self.wake_word_edit = QLineEdit(str(listen.get("wake_word") or "").strip(), card)
        self.wake_word_edit.setPlaceholderText(self._t("audio_wake_word_placeholder"))
        wake_group.addWidget(self.wake_word_edit)
        wake_group.addWidget(self._helper_label("audio_wake_word_desc", card))
        layout.addLayout(wake_group)

        # Push-to-talk hotkey row
        ptt_group = QVBoxLayout()
        ptt_group.setSpacing(4)
        ptt_group.addWidget(self._field_label("audio_ptt_hotkey", card))
        initial_ptt = str(hotkeys.get("push_to_talk", "ctrl+alt+space") or "").strip()
        self.ptt_hotkey_row = HotkeyRecorderRow(
            initial_ptt,
            record_label=self._t("audio_ptt_record"),
            recording_label=self._t("audio_ptt_recording"),
            parent=card,
        )
        self.ptt_hotkey_edit = self.ptt_hotkey_row.edit
        self.ptt_record_button = self.ptt_hotkey_row.record_button
        self.ptt_hotkey_edit.textChanged.connect(self._validate_ptt_hotkey)
        ptt_group.addWidget(self.ptt_hotkey_row)
        ptt_group.addWidget(self._helper_label("audio_ptt_hotkey_desc", card))
        self.ptt_hotkey_error = ContentHeightLabel(self._t("audio_ptt_invalid"), card)
        self.ptt_hotkey_error.setObjectName("audioErrorText")
        self.ptt_hotkey_error.setWordWrap(True)
        self.ptt_hotkey_error.setVisible(False)
        ptt_group.addWidget(self.ptt_hotkey_error)
        layout.addLayout(ptt_group)
        self._validate_ptt_hotkey()
        return card

    def _checkbox_row(self, checkbox: QCheckBox, desc_key: str, parent: QWidget) -> QVBoxLayout:
        block = QVBoxLayout()
        block.setSpacing(2)
        block.addWidget(checkbox)
        helper = self._helper_label(desc_key, parent)
        helper.setContentsMargins(24, 0, 0, 0)
        block.addWidget(helper)
        return block

    def _sync_gain_from_slider(self, value: int) -> None:
        self.input_gain_spin.blockSignals(True)
        self.input_gain_spin.setValue(value / _GAIN_SLIDER_SCALE)
        self.input_gain_spin.blockSignals(False)

    def _sync_gain_from_spin(self, value: float) -> None:
        self.input_gain_slider.blockSignals(True)
        self.input_gain_slider.setValue(int(round(value * _GAIN_SLIDER_SCALE)))
        self.input_gain_slider.blockSignals(False)

    def _sync_vad_from_slider(self, value: int) -> None:
        self.vad_threshold_spin.blockSignals(True)
        self.vad_threshold_spin.setValue(value / _VAD_SLIDER_SCALE)
        self.vad_threshold_spin.blockSignals(False)

    def _sync_vad_from_spin(self, value: float) -> None:
        self.vad_threshold_slider.blockSignals(True)
        self.vad_threshold_slider.setValue(int(round(value * _VAD_SLIDER_SCALE)))
        self.vad_threshold_slider.blockSignals(False)

    def _populate_devices(
        self,
        *,
        selected_input: object = "",
        selected_output: object = "",
    ) -> None:
        unavailable = False
        try:
            devices = list(self._device_lister())
        except Exception:
            devices = []
            unavailable = True

        self._fill_device_combo(
            self.input_device,
            deduplicate_devices(devices, "input"),
            selected_input,
        )
        self._fill_device_combo(
            self.output_device,
            deduplicate_devices(devices, "output"),
            selected_output,
        )
        self.devices_notice.setText(self._t("audio_devices_unavailable") if unavailable else "")
        self.devices_notice.setVisible(unavailable)

    def _fill_device_combo(
        self,
        combo: ChevronComboBox,
        names: Sequence[str],
        selected: object,
    ) -> None:
        combo.clear()
        combo.addItem(self._t("audio_system_default"), "")
        for name in names:
            combo.addItem(name, name)
        combo.align_items_to_layout()

        normalized = self._normalize_device_data(selected)
        if normalized == "":
            combo.setCurrentIndex(0)
            return

        index = combo.findData(normalized)
        if index < 0 and isinstance(normalized, str):
            for idx in range(combo.count()):
                data = combo.itemData(idx)
                if isinstance(data, str) and data.casefold() == normalized.casefold():
                    index = idx
                    break
        if index < 0:
            combo.addItem(sanitize_device_display_name(str(normalized)), normalized)
            index = combo.count() - 1
            combo.align_items_to_layout()
        combo.setCurrentIndex(index)

    def _set_tab_order(self) -> None:
        controls = [
            self.input_device,
            self.refresh_button,
            self.output_device,
            self.speaker_test_button,
            self.test_button,
            self.listen_mode,
            self.barge_in,
            self.input_gain_slider,
            self.input_gain_spin,
            self.vad_threshold_slider,
            self.vad_threshold_spin,
            self.reply_voice,
            self.agc_enabled,
            self.echo_cancellation,
            self.wake_word_edit,
            self.ptt_hotkey_edit,
            self.ptt_record_button,
        ]
        for current, following in zip(controls, controls[1:], strict=False):
            QWidget.setTabOrder(current, following)

    def _validate_ptt_hotkey(self, *_args: object) -> bool:
        value = self.ptt_hotkey_edit.text().strip()
        if not value:
            self.ptt_hotkey_error.setVisible(False)
            return True
        try:
            parse_hotkey(value)
        except HotkeyError:
            self.ptt_hotkey_error.setVisible(True)
            return False
        self.ptt_hotkey_error.setVisible(False)
        return True

    def validate(self) -> bool:
        """Return True when all user-entered audio/hotkey fields are valid."""
        return self._validate_ptt_hotkey()

    @staticmethod
    def _normalize_device_data(value: object) -> int | str:
        if value is None or isinstance(value, bool):
            return ""
        if isinstance(value, int):
            return value
        return str(value).strip()

    def refresh_devices(self) -> None:
        """Re-scan PortAudio devices while keeping the user's current selections."""
        current_input = self.selected_input_device()
        current_output = self.selected_output_device()
        with suppress(Exception):
            self._device_refresher()
        self._populate_devices(selected_input=current_input, selected_output=current_output)

    def selected_input_device(self) -> int | str:
        return self._normalize_device_data(self.input_device.currentData())

    def selected_output_device(self) -> int | str:
        return self._normalize_device_data(self.output_device.currentData())

    def toggle_mic_test(self) -> None:
        if self._test_active:
            self.stop_mic_test()
        else:
            self.start_mic_test()

    def start_mic_test(self) -> None:
        """Start a non-blocking microphone level test in a daemon worker thread."""
        if self._test_active:
            return
        self._drain_queue_nowait()
        event_queue: queue.SimpleQueue[tuple[str, Any]] = queue.SimpleQueue()
        self._test_queue = event_queue
        stop_event = threading.Event()
        self._test_stop = stop_event
        self._test_stop_holder[0] = stop_event
        self._test_active = True
        self.test_button.setText(self._t("audio_mic_test_stop"))
        self.level_bar.setValue(0)
        self._set_vad_indicator(False)
        self._set_status_message(self._t("audio_mic_test_running"), "neutral")

        selected = self.selected_input_device()
        device: int | str | None = None if selected == "" else selected
        agc = AutoGainControl(
            enabled=self.agc_enabled.isChecked(),
            input_gain_db=self.input_gain_spin.value(),
        )
        vad_threshold = float(self.vad_threshold_spin.value())
        tester = self._mic_tester

        def emit_level(rms: float, speech: bool) -> None:
            event_queue.put(("level", (rms, speech)))

        def worker() -> None:
            try:
                peak, detected = tester(device, agc, vad_threshold, stop_event, emit_level)
            except Exception as error:
                event_queue.put(("error", str(error)))
            else:
                event_queue.put(("done", (peak, detected)))

        self._test_thread = threading.Thread(
            target=worker,
            name="localdive-mic-test",
            daemon=True,
        )
        self._test_thread.start()
        self._test_timer.start()

    def start_speaker_test(self) -> None:
        """Play a short test tone on the selected output device in a daemon thread."""
        if self._speaker_active:
            return
        self._drain_speaker_queue_nowait()
        event_queue: queue.SimpleQueue[tuple[str, Any]] = queue.SimpleQueue()
        self._speaker_queue = event_queue
        stop_event = threading.Event()
        self._speaker_stop = stop_event
        self._speaker_stop_holder[0] = stop_event
        self._speaker_active = True
        self.speaker_test_button.setEnabled(False)
        self._set_status_message(self._t("audio_speaker_test_running"), "neutral")

        selected = self.selected_output_device()
        device: int | str | None = None if selected == "" else selected
        tester = self._speaker_tester

        def worker() -> None:
            try:
                tester(device, stop_event)
            except Exception as error:
                event_queue.put(("speaker_error", str(error)))
            else:
                event_queue.put(("speaker_done", None))

        self._speaker_thread = threading.Thread(
            target=worker,
            name="localdive-speaker-test",
            daemon=True,
        )
        self._speaker_thread.start()
        if not self._test_timer.isActive():
            self._test_timer.start()

    def stop_speaker_test(self) -> None:
        """Cancel any active speaker test cleanly."""
        stop_event = self._speaker_stop
        if stop_event is not None:
            stop_event.set()
        thread = self._speaker_thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=0.5)
        self._speaker_thread = None
        self._speaker_stop = None
        self._speaker_stop_holder[0] = None
        self._speaker_active = False
        self._drain_speaker_queue_nowait()
        self.speaker_test_button.setEnabled(True)
        if not self._test_active:
            self._test_timer.stop()

    def stop_mic_test(self) -> None:
        """Cancel any active microphone test cleanly and wait briefly for worker teardown."""
        self.ptt_hotkey_row.stop_recording()
        stop_event = self._test_stop
        if stop_event is not None:
            stop_event.set()
        thread = self._test_thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=0.5)
        self._test_thread = None
        self._test_stop = None
        self._test_stop_holder[0] = None
        self._test_active = False
        self.stop_speaker_test()
        self._test_timer.stop()
        self._drain_test_events()
        self.test_button.setText(self._t("audio_mic_test"))
        self._set_vad_indicator(False)

    def closeEvent(self, event) -> None:  # noqa: N802
        self.stop_mic_test()
        super().closeEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802
        self.ptt_hotkey_row.stop_recording()
        if self._test_active or self._speaker_active:
            self.stop_mic_test()
        super().hideEvent(event)

    def _drain_queue_nowait(self) -> None:
        while True:
            try:
                self._test_queue.get_nowait()
            except queue.Empty:
                return

    def _drain_speaker_queue_nowait(self) -> None:
        while True:
            try:
                self._speaker_queue.get_nowait()
            except queue.Empty:
                return

    def _drain_test_events(self) -> None:
        while True:
            try:
                kind, payload = self._test_queue.get_nowait()
            except queue.Empty:
                break
            if kind == "level":
                rms, speech = payload
                self.level_bar.setValue(rms_to_percent(float(rms)))
                self._set_vad_indicator(bool(speech))
                if float(rms) > SIGNAL_THRESHOLD_RMS:
                    self._set_status_message(self._t("audio_mic_test_signal"), "ok")
            elif kind == "done":
                peak, detected = payload
                self._test_active = False
                self._test_stop = None
                self._test_stop_holder[0] = None
                self._test_thread = None
                self.test_button.setText(self._t("audio_mic_test"))
                self.level_bar.setValue(rms_to_percent(float(peak)))
                self._set_vad_indicator(False)
                if detected:
                    self._set_status_message(self._t("audio_mic_test_signal"), "ok")
                else:
                    self._set_status_message(self._t("audio_mic_test_no_signal"), "warn")
            elif kind == "error":
                self._test_active = False
                self._test_stop = None
                self._test_stop_holder[0] = None
                self._test_thread = None
                self.test_button.setText(self._t("audio_mic_test"))
                self.level_bar.setValue(0)
                self._set_vad_indicator(False)
                message = strings.format_text(
                    self._locale, "audio_mic_test_error", reason=str(payload)
                )
                self._set_status_message(message, "error")

        while True:
            try:
                kind, payload = self._speaker_queue.get_nowait()
            except queue.Empty:
                break
            if kind == "speaker_done":
                self._speaker_active = False
                self._speaker_stop = None
                self._speaker_stop_holder[0] = None
                self._speaker_thread = None
                self.speaker_test_button.setEnabled(True)
                self._set_status_message(self._t("audio_speaker_test_done"), "ok")
            elif kind == "speaker_error":
                self._speaker_active = False
                self._speaker_stop = None
                self._speaker_stop_holder[0] = None
                self._speaker_thread = None
                self.speaker_test_button.setEnabled(True)
                message = strings.format_text(
                    self._locale, "audio_speaker_test_error", reason=str(payload)
                )
                self._set_status_message(message, "error")

        if not self._test_active and not self._speaker_active:
            self._test_timer.stop()

    def _set_vad_indicator(self, active: bool) -> None:
        self.vad_indicator.setText(
            self._t("audio_vad_speech") if active else self._t("audio_vad_idle")
        )
        previous = self._vad_active
        self._vad_active = bool(active)
        self.vad_indicator.setProperty("speech", "true" if active else "false")
        if previous is not None and previous != self._vad_active:
            style = self.vad_indicator.style()
            style.unpolish(self.vad_indicator)
            style.polish(self.vad_indicator)

    def _set_status_message(self, text: str, tone: str) -> None:
        self.test_status.setText(text)
        normalized = tone if tone in {"ok", "warn", "error", "neutral"} else "neutral"
        previous = self._status_tone
        self._status_tone = normalized
        self.test_status.setProperty("tone", normalized)
        if previous is not None and previous != normalized:
            style = self.test_status.style()
            style.unpolish(self.test_status)
            style.polish(self.test_status)

    def values(self) -> dict[str, dict[str, Any]]:
        """Return normalized listen, reply, and hotkey settings currently selected in the panel."""
        return {
            "listen": {
                "mode": str(self.listen_mode.currentData() or "always"),
                "barge_in": str(self.barge_in.currentData() or "auto"),
                "input_device": self.selected_input_device(),
                "wake_word": self.wake_word_edit.text().strip(),
                "agc": bool(self.agc_enabled.isChecked()),
                "input_gain_db": round(
                    config_module.clamp_input_gain_db(self.input_gain_spin.value()), 1
                ),
                "vad_threshold": round(
                    config_module.clamp_vad_threshold(self.vad_threshold_spin.value()), 2
                ),
                "echo_cancellation": bool(self.echo_cancellation.isChecked()),
            },
            "reply": {
                "voice": bool(self.reply_voice.isChecked()),
                "output_device": self.selected_output_device(),
            },
            "hotkeys": {
                "push_to_talk": self.ptt_hotkey_edit.text().strip(),
            },
        }

    def apply_to_config(self, config: dict[str, Any]) -> dict[str, Any]:
        """Merge selected audio settings into ``config`` while preserving untouched keys."""
        selected = self.values()
        listen = dict(config.get("listen") or {})
        listen.update(selected["listen"])
        config["listen"] = listen
        reply = dict(config.get("reply") or {})
        reply.update(selected["reply"])
        config["reply"] = reply
        hotkeys = dict(config.get("hotkeys") or {})
        hotkeys.update(selected["hotkeys"])
        config["hotkeys"] = hotkeys
        return config
