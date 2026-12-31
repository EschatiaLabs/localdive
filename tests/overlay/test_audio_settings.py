from __future__ import annotations

import gc
import threading
import time
import weakref
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QFont, QPalette, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QFrame,
    QLabel,
    QMessageBox,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QStyleOptionButton,
    QWidget,
)

from localdive import config
from localdive.overlay import audio_settings, strings, theme
from localdive.overlay.audio_settings import (
    AudioSettingsPanel,
    deduplicate_devices,
    rms_to_percent,
    vad_rms_gate,
)
from localdive.overlay.model_settings import ModelSettingsDialog
from localdive.overlay.settings_controls import (
    ContentHeightFrame,
    InfoBadge,
    qt_key_event_to_hotkey,
)
from localdive.providers.detect import RuntimeInfo


@dataclass(frozen=True)
class FakeDevice:
    index: int
    name: str
    inputs: int
    outputs: int
    sample_rate: float = 48_000.0
    host_api: str = "Windows WASAPI"
    default_input: bool = False


def _wait_until(predicate, timeout_ms: int = 1500) -> bool:
    deadline = time.monotonic() + timeout_ms / 1000.0
    while time.monotonic() < deadline:
        if predicate():
            return True
        QTest.qWait(20)
    return bool(predicate())


def _layout_item_rect(item) -> QRect | None:
    widget = item.widget()
    if widget is not None:
        return widget.geometry() if widget.isVisible() else None
    layout = item.layout()
    if layout is not None:
        return layout.geometry()
    return None


def _assert_layout_is_whole(root: QWidget) -> None:
    widgets = [root, *root.findChildren(QWidget)]
    for widget in widgets:
        if not widget.isVisible():
            continue
        minimum_height = (
            widget.heightForWidth(widget.width())
            if widget.hasHeightForWidth()
            else widget.minimumSizeHint().height()
        )
        if minimum_height >= 0:
            assert widget.height() >= minimum_height, (
                f"{type(widget).__name__} is {widget.height()}px, below its "
                f"{minimum_height}px minimum height at {widget.width()}px wide"
            )

        layout = widget.layout()
        if layout is None:
            continue
        rects: list[tuple[int, QRect]] = []
        for index in range(layout.count()):
            rect = _layout_item_rect(layout.itemAt(index))
            if rect is not None and not rect.isEmpty():
                rects.append((index, rect))
        for offset, (left_index, left) in enumerate(rects):
            for right_index, right in rects[offset + 1 :]:
                assert not left.intersects(right), (
                    f"{type(widget).__name__} layout items {left_index} and {right_index} "
                    f"overlap at {left.intersected(right)}"
                )


def test_deduplicate_devices_merges_host_apis_wdm_ks_and_mme_truncation() -> None:
    devices = [
        FakeDevice(0, "USB Studio Microphone Long Device", 1, 0, host_api="Windows WASAPI"),
        FakeDevice(1, "USB Studio Microphone Long Devi", 1, 0, host_api="MME"),
        FakeDevice(2, "USB Studio Microphone Long Device", 1, 0, host_api="Windows DirectSound"),
        FakeDevice(3, "USB Studio Microphone Long Device Wave", 1, 0, host_api="Windows WDM-KS"),
        FakeDevice(4, "Built-in Mic", 1, 0, host_api="Windows WASAPI", default_input=True),
        FakeDevice(5, "Desktop Speakers", 0, 2, host_api="Windows WASAPI"),
        FakeDevice(6, "Desktop Speakers", 0, 2, host_api="MME"),
    ]

    assert deduplicate_devices(devices, "input") == [
        "Built-in Mic",
        "USB Studio Microphone Long Device",
    ]
    assert deduplicate_devices(devices, "output") == ["Desktop Speakers"]


def test_audio_panel_populates_devices_refreshes_and_handles_missing_sounddevice(qapp) -> None:
    batch_one = [
        FakeDevice(0, "Built-in Mic", 1, 0, default_input=True),
        FakeDevice(1, "Desk Speakers", 0, 2),
    ]
    batch_two = [
        *batch_one,
        FakeDevice(2, "USB Headset Mic", 1, 0),
        FakeDevice(3, "USB Headset Out", 0, 2),
    ]
    state = {"devices": batch_one, "refreshes": 0}

    def lister():
        return state["devices"]

    def refresher():
        state["refreshes"] += 1
        state["devices"] = batch_two

    cfg = config.profile_config("balanced")
    cfg["listen"]["input_device"] = "Built-in Mic"
    panel = AudioSettingsPanel(
        "en",
        cfg,
        palette=theme.Palette(is_dark=True),
        device_lister=lister,
        device_refresher=refresher,
    )
    assert panel.input_device.count() == 2
    assert panel.input_device.itemText(0) == "System default"
    assert panel.selected_input_device() == "Built-in Mic"
    assert panel.devices_notice.isHidden()

    panel.refresh_devices()
    assert state["refreshes"] == 1
    assert panel.input_device.count() == 3
    assert panel.output_device.count() == 3
    assert panel.selected_input_device() == "Built-in Mic"
    panel.close()

    # Missing sounddevice / PortAudio failure degrades cleanly.
    def failing_lister():
        raise RuntimeError("sounddevice is not installed")

    fallback = AudioSettingsPanel(
        "en",
        config.profile_config("balanced"),
        palette=theme.Palette(is_dark=False),
        device_lister=failing_lister,
    )
    assert fallback.input_device.count() == 1
    assert fallback.output_device.count() == 1
    assert fallback.selected_input_device() == ""
    assert not fallback.devices_notice.isHidden()
    fallback.close()


def test_audio_panel_mic_test_signal_detected_silent_and_error(qapp) -> None:
    cfg = config.profile_config("balanced")

    def signal_tester(device, agc, vad_threshold, stop_event, on_level):
        on_level(0.09, True)
        time.sleep(0.05)
        return 0.09, True

    panel = AudioSettingsPanel(
        "en",
        cfg,
        device_lister=lambda: [],
        mic_tester=signal_tester,
    )
    panel.start_mic_test()
    assert _wait_until(lambda: not panel._test_active)
    assert panel.test_status.text() == strings.text("en", "audio_mic_test_signal")
    assert panel.level_bar.value() == rms_to_percent(0.09)
    assert panel.test_button.text() == strings.text("en", "audio_mic_test")
    panel.close()

    def silent_tester(device, agc, vad_threshold, stop_event, on_level):
        on_level(0.0, False)
        return 0.0, False

    silent_panel = AudioSettingsPanel(
        "en",
        cfg,
        device_lister=lambda: [],
        mic_tester=silent_tester,
    )
    silent_panel.start_mic_test()
    assert _wait_until(lambda: not silent_panel._test_active)
    assert silent_panel.test_status.text() == strings.text("en", "audio_mic_test_no_signal")
    assert silent_panel.level_bar.value() == 0
    silent_panel.close()

    def failing_tester(device, agc, vad_threshold, stop_event, on_level):
        raise RuntimeError("Device busy")

    error_panel = AudioSettingsPanel(
        "en",
        cfg,
        device_lister=lambda: [],
        mic_tester=failing_tester,
    )
    error_panel.start_mic_test()
    assert _wait_until(lambda: not error_panel._test_active)
    assert "Device busy" in error_panel.test_status.text()
    assert error_panel.level_bar.value() == 0
    error_panel.close()


def test_audio_panel_mic_test_stops_cleanly_on_teardown(qapp) -> None:
    started = threading.Event()
    stopped = threading.Event()

    def blocking_tester(device, agc, vad_threshold, stop_event, on_level):
        started.set()
        on_level(0.08, True)
        while not stop_event.is_set():
            stop_event.wait(0.02)
        stopped.set()
        return 0.08, True

    panel = AudioSettingsPanel(
        "en",
        config.profile_config("balanced"),
        device_lister=lambda: [],
        mic_tester=blocking_tester,
    )
    panel.start_mic_test()
    assert started.wait(timeout=1.0)
    assert _wait_until(lambda: panel.vad_indicator.text() == strings.text("en", "audio_vad_speech"))

    panel.close()
    assert stopped.wait(timeout=1.0)
    assert panel._test_thread is None
    assert panel._test_active is False


def test_late_mic_test_completion_does_not_stop_a_new_test(qapp) -> None:
    first_started = threading.Event()
    first_release = threading.Event()
    first_finished = threading.Event()
    second_started = threading.Event()
    second_stopped = threading.Event()
    stop_events: list[threading.Event] = []

    def slow_tester(device, agc, vad_threshold, stop_event, on_level):
        stop_events.append(stop_event)
        if len(stop_events) == 1:
            first_started.set()
            first_release.wait(timeout=2.0)
            first_finished.set()
        else:
            second_started.set()
            stop_event.wait(timeout=2.0)
            second_stopped.set()
        return 0.08, True

    panel = AudioSettingsPanel(
        "en",
        config.profile_config("balanced"),
        device_lister=lambda: [],
        mic_tester=slow_tester,
    )
    try:
        panel.start_mic_test()
        assert first_started.wait(timeout=1.0)
        panel.stop_mic_test()

        panel.start_mic_test()
        assert second_started.wait(timeout=1.0)
        first_release.set()
        assert first_finished.wait(timeout=1.0)
        QTest.qWait(100)

        assert panel._test_active is True
        panel.stop_mic_test()
        assert second_stopped.wait(timeout=1.0)
    finally:
        first_release.set()
        for stop_event in stop_events:
            stop_event.set()
        panel.close()


def test_audio_panel_sliders_spinboxes_and_apply_to_config(qapp) -> None:
    cfg = config.profile_config("balanced")
    cfg["listen"]["model"] = "accurate"
    cfg["reply"]["voice_name"] = "M1"
    devices = [
        FakeDevice(0, "USB Mic", 1, 0),
        FakeDevice(1, "Headphones", 0, 2),
    ]
    panel = AudioSettingsPanel("de", cfg, device_lister=lambda: devices)

    panel.input_device.setCurrentIndex(panel.input_device.findData("USB Mic"))
    panel.output_device.setCurrentIndex(panel.output_device.findData("Headphones"))
    panel.listen_mode.setCurrentIndex(panel.listen_mode.findData("push_to_talk"))
    panel.barge_in.setCurrentIndex(panel.barge_in.findData("off"))
    panel.reply_voice.setChecked(False)
    panel.agc_enabled.setChecked(True)
    panel.input_gain_slider.setValue(125)  # 12.5 dB
    assert panel.input_gain_spin.value() == pytest.approx(12.5)
    panel.vad_threshold_spin.setValue(0.35)
    assert panel.vad_threshold_slider.value() == 35
    panel.echo_cancellation.setChecked(False)

    updated = panel.apply_to_config(cfg)
    assert updated["listen"]["input_device"] == "USB Mic"
    assert updated["listen"]["mode"] == "push_to_talk"
    assert updated["listen"]["barge_in"] == "off"
    assert updated["listen"]["agc"] is True
    assert updated["listen"]["input_gain_db"] == pytest.approx(12.5)
    assert updated["listen"]["vad_threshold"] == pytest.approx(0.35)
    assert updated["listen"]["echo_cancellation"] is False
    assert updated["listen"]["model"] == "accurate"
    assert updated["reply"]["voice"] is False
    assert updated["reply"]["output_device"] == "Headphones"
    assert updated["reply"]["voice_name"] == "M1"
    panel.close()


def test_audio_panel_uses_shared_chevrons_hides_spin_buttons_and_aligns_rtl(qapp) -> None:
    panel = AudioSettingsPanel(
        "ar",
        config.profile_config("balanced"),
        device_lister=lambda: [],
    )
    dialog = ModelSettingsDialog(
        "ar",
        config=config.profile_config("balanced"),
        runtimes=[],
    )

    combos = [panel.input_device, panel.output_device, panel.listen_mode, panel.barge_in]
    expected_alignment = int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    for combo in combos:
        assert type(combo) is type(dialog.profile)
        assert combo.layoutDirection() is Qt.LayoutDirection.RightToLeft
        assert combo.itemData(0, Qt.ItemDataRole.TextAlignmentRole) == expected_alignment

    for spin in (panel.input_gain_spin, panel.vad_threshold_spin):
        assert spin.buttonSymbols() is QAbstractSpinBox.ButtonSymbols.NoButtons
        assert spin.alignment() & Qt.AlignmentFlag.AlignRight

    before = panel.input_gain_spin.value()
    panel.input_gain_spin.setFocus()
    QTest.keyClick(panel.input_gain_spin, Qt.Key.Key_Up)
    assert panel.input_gain_spin.value() > before
    dialog.close()
    panel.close()


@pytest.mark.parametrize("high_contrast", [False, True])
def test_audio_checkboxes_use_palette_indicator_and_focus_ring(qapp, high_contrast: bool) -> None:
    palette = theme.Palette(is_dark=True, high_contrast=high_contrast)
    panel = AudioSettingsPanel(
        "en",
        config.profile_config("balanced"),
        palette=palette,
        device_lister=lambda: [],
    )
    panel.show()
    checkbox = panel.reply_voice
    checkbox.setFocus(Qt.FocusReason.TabFocusReason)
    qapp.processEvents()

    checked = checkbox.grab().toImage()
    checked_colors = {
        checked.pixelColor(x, y).rgba()
        for x in range(checked.width())
        for y in range(checked.height())
    }
    assert palette.accent.rgba() in checked_colors
    assert palette.ring.rgba() in checked_colors

    checkbox.clearFocus()
    checkbox.setChecked(False)
    qapp.processEvents()
    unchecked = checkbox.grab().toImage()
    unchecked_colors = {
        unchecked.pixelColor(x, y).rgba()
        for x in range(unchecked.width())
        for y in range(unchecked.height())
    }
    assert palette.accent.rgba() not in unchecked_colors
    if high_contrast:
        assert palette.control.rgba() in unchecked_colors
        assert palette.border_strong.rgba() in unchecked_colors
    panel.close()


def test_settings_dialog_keeps_models_compact_and_scrolls_audio(qapp) -> None:
    dialog = ModelSettingsDialog(
        "en",
        config=config.profile_config("balanced"),
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["qwen3.5:4b", "mertkayacs/deixis-4b:q4_k_m"],
            )
        ],
    )
    dialog.show()
    qapp.processEvents()

    for badge in dialog.runtime_labels.values():
        assert badge.height() == badge.sizeHint().height()
        assert badge.sizePolicy().verticalPolicy() is QSizePolicy.Policy.Fixed
        assert badge.parentWidget().sizePolicy().verticalPolicy() is QSizePolicy.Policy.Fixed

    first_badge = next(iter(dialog.runtime_labels.values()))
    models_layout = first_badge.parentWidget().parentWidget().layout()
    assert models_layout.itemAt(models_layout.count() - 1).spacerItem() is not None
    assert dialog.maximumHeight() <= 720
    models_scroll = dialog.tabs.widget(0)
    audio_scroll = dialog.tabs.widget(1)
    assert isinstance(models_scroll, QScrollArea)
    assert isinstance(audio_scroll, QScrollArea)
    assert models_scroll is dialog.models_scroll
    assert audio_scroll is dialog.audio_scroll
    assert audio_scroll.widget() is dialog.audio_panel
    dialog.close()


@pytest.mark.parametrize("high_contrast", [False, True])
def test_audio_scroll_uses_dark_dialog_background(qapp, high_contrast: bool) -> None:
    palette = theme.Palette(is_dark=True, high_contrast=high_contrast)
    dialog = ModelSettingsDialog(
        "en",
        config=config.profile_config("balanced"),
        runtimes=[],
        palette=palette,
    )
    dialog.show()
    dialog.tabs.setCurrentWidget(dialog.audio_scroll)
    qapp.processEvents()

    expected = palette.panel_opaque
    assert dialog.audio_scroll.palette().color(QPalette.ColorRole.Window) == expected
    assert dialog.audio_scroll.viewport().palette().color(QPalette.ColorRole.Window) == expected
    assert dialog.audio_panel.palette().color(QPalette.ColorRole.Window) == expected
    dialog.close()


@pytest.mark.parametrize("locale", strings.SUPPORTED_LOCALES)
def test_settings_tabs_keep_every_layout_item_whole(qapp, locale: str) -> None:
    dialog = ModelSettingsDialog(
        locale,
        config=config.profile_config("balanced"),
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["qwen3.5:4b", "mertkayacs/deixis-4b:q4_k_m"],
            )
        ],
    )
    dialog.resize(dialog.minimumWidth(), 640)
    dialog.show()

    for index, content in (
        (0, dialog.models_scroll.widget()),
        (1, dialog.audio_panel),
        (2, dialog.general_panel),
    ):
        dialog.tabs.setCurrentIndex(index)
        qapp.processEvents()
        assert content is not None
        _assert_layout_is_whole(content)
    dialog.tabs.setCurrentIndex(0)
    dialog.api_toggle.setChecked(True)
    qapp.processEvents()
    _assert_layout_is_whole(dialog.models_scroll.widget())
    dialog.close()


def test_settings_tabs_fit_wrapped_content_with_application_fonts(qapp) -> None:
    original_font = QFont(qapp.font())
    fonts = (
        QFont("DejaVu Sans", 8),
        QFont("FreeSans", 11),
        QFont("DejaVu Serif", 13),
    )
    try:
        for font in fonts:
            qapp.setFont(font)
            for locale in strings.SUPPORTED_LOCALES:
                dialog = ModelSettingsDialog(
                    locale,
                    config=config.profile_config("balanced"),
                    runtimes=[
                        RuntimeInfo(
                            "ollama",
                            "http://127.0.0.1:11434/v1",
                            ["qwen3.5:4b", "mertkayacs/deixis-4b:q4_k_m"],
                        )
                    ],
                )
                dialog.resize(dialog.minimumWidth(), 640)
                dialog.show()

                for index, content in (
                    (0, dialog.models_scroll.widget()),
                    (1, dialog.audio_panel),
                    (2, dialog.general_panel),
                ):
                    dialog.tabs.setCurrentIndex(index)
                    qapp.processEvents()
                    assert content is not None
                    _assert_layout_is_whole(content)
                dialog.close()
                dialog.deleteLater()
                qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    finally:
        qapp.setFont(original_font)
        qapp.processEvents()


@pytest.mark.parametrize("locale", strings.SUPPORTED_LOCALES)
def test_audio_mode_help_stays_close_to_input_gain(qapp, locale: str) -> None:
    dialog = ModelSettingsDialog(
        locale,
        config=config.profile_config("balanced"),
        runtimes=[],
    )
    dialog.resize(680, 480)
    dialog.show()
    dialog.tabs.setCurrentWidget(dialog.audio_scroll)
    qapp.processEvents()

    panel = dialog.audio_panel
    labels = {label.text(): label for label in panel.findChildren(QLabel)}
    help_labels = [
        labels[strings.text(locale, "audio_listen_mode_desc")],
        labels[strings.text(locale, "audio_barge_in_desc")],
    ]
    gain_label = labels[strings.text(locale, "audio_input_gain")]
    assert all(label.parentWidget() is gain_label.parentWidget() for label in help_labels)
    gap = gain_label.geometry().top() - max(label.geometry().bottom() for label in help_labels) - 1
    assert 0 <= gap <= 24
    dialog.close()


@pytest.mark.parametrize("locale", strings.SUPPORTED_LOCALES)
def test_audio_mode_help_text_starts_are_top_aligned(qapp, locale: str) -> None:
    dialog = ModelSettingsDialog(
        locale,
        config=config.profile_config("balanced"),
        runtimes=[],
    )
    dialog.show()
    dialog.tabs.setCurrentWidget(dialog.audio_scroll)
    qapp.processEvents()

    labels = {label.text(): label for label in dialog.audio_panel.findChildren(QLabel)}
    help_labels = [
        labels[strings.text(locale, "audio_listen_mode_desc")],
        labels[strings.text(locale, "audio_barge_in_desc")],
    ]
    assert help_labels[0].geometry().top() == help_labels[1].geometry().top()
    assert all(label.alignment() & Qt.AlignmentFlag.AlignTop for label in help_labels)
    dialog.close()


@pytest.mark.parametrize("locale", strings.SUPPORTED_LOCALES)
def test_audio_scroll_ends_at_last_card_plus_bottom_margin(qapp, locale: str) -> None:
    dialog = ModelSettingsDialog(
        locale,
        config=config.profile_config("balanced"),
        runtimes=[],
    )
    dialog.resize(680, 480)
    dialog.show()
    dialog.tabs.setCurrentWidget(dialog.audio_scroll)
    qapp.processEvents()

    panel = dialog.audio_panel
    cards = [card for card in panel.findChildren(QFrame) if card.objectName() == "audioSectionCard"]
    assert len(cards) == 2
    bar = dialog.audio_scroll.verticalScrollBar()
    bar.setValue(bar.maximum())
    qapp.processEvents()

    card_bottom = (
        cards[-1].mapTo(dialog.audio_scroll.viewport(), QPoint(0, cards[-1].height() - 1)).y()
    )
    bottom_gap = dialog.audio_scroll.viewport().height() - card_bottom - 1
    assert bottom_gap == panel.layout().contentsMargins().bottom()
    dialog.close()


@pytest.mark.parametrize("locale", strings.SUPPORTED_LOCALES)
def test_audio_cards_follow_content_height_at_viewport_width(qapp, locale: str) -> None:
    dialog = ModelSettingsDialog(
        locale,
        config=config.profile_config("balanced"),
        runtimes=[],
    )
    dialog.show()
    dialog.tabs.setCurrentWidget(dialog.audio_scroll)
    qapp.processEvents()
    default_width = dialog.width()

    for width in (default_width, round(default_width * 1.25)):
        dialog.resize(width, dialog.height())
        qapp.processEvents()

        panel = dialog.audio_panel
        cards = [
            card for card in panel.findChildren(QFrame) if card.objectName() == "audioSectionCard"
        ]
        assert len(cards) == 2
        for card in cards:
            expected = card.layout().totalHeightForWidth(card.width())
            assert abs(card.height() - expected) <= 2

        labels = {label.text(): label for label in panel.findChildren(QLabel)}
        mode_labels = [
            labels[strings.text(locale, "audio_listen_mode")],
            labels[strings.text(locale, "audio_barge_in")],
        ]
        mode_helps = [
            labels[strings.text(locale, "audio_listen_mode_desc")],
            labels[strings.text(locale, "audio_barge_in_desc")],
        ]
        assert mode_labels[0].geometry().top() == mode_labels[1].geometry().top()
        assert panel.listen_mode.geometry().top() == panel.barge_in.geometry().top()
        assert mode_helps[0].geometry().top() == mode_helps[1].geometry().top()

        checkbox_helps = [
            (panel.reply_voice, labels[strings.text(locale, "audio_reply_voice_desc")]),
            (panel.agc_enabled, labels[strings.text(locale, "audio_agc_desc")]),
            (panel.echo_cancellation, labels[strings.text(locale, "audio_aec_desc")]),
        ]
        for checkbox, helper in checkbox_helps:
            gap = helper.geometry().top() - checkbox.geometry().bottom() - 1
            assert gap <= 8
            assert helper.height() <= helper.heightForWidth(helper.width()) + 2

    dialog.close()


@pytest.mark.parametrize("locale", ["en", "ar"])
def test_settings_content_keeps_margin_from_visible_scrollbar(qapp, locale: str) -> None:
    dialog = ModelSettingsDialog(
        locale,
        config=config.profile_config("balanced"),
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["qwen3.5:4b", "mertkayacs/deixis-4b:q4_k_m"],
            )
        ],
    )
    dialog.resize(680, 480)
    dialog.show()

    for index, scroll in enumerate((dialog.models_scroll, dialog.audio_scroll)):
        dialog.tabs.setCurrentIndex(index)
        qapp.processEvents()
        bar = scroll.verticalScrollBar()
        content = scroll.widget()
        assert bar.isVisible()
        assert content is not None and content.layout() is not None

        contents = content.layout().contentsRect()
        content_left = content.mapToGlobal(QPoint(contents.left(), 0)).x()
        content_right = content.mapToGlobal(QPoint(contents.right(), 0)).x()
        bar_left = bar.mapToGlobal(QPoint(0, 0)).x()
        bar_right = bar_left + bar.width() - 1
        if bar_left > content.mapToGlobal(content.rect().center()).x():
            gap = bar_left - content_right - 1
        else:
            gap = content_left - bar_right - 1
        assert gap >= 8
    dialog.close()


@pytest.mark.parametrize("locale", strings.SUPPORTED_LOCALES)
def test_audio_checkbox_text_starts_after_indicator(qapp, locale: str) -> None:
    panel = AudioSettingsPanel(
        locale,
        config.profile_config("balanced"),
        device_lister=lambda: [],
    )
    panel.show()
    qapp.processEvents()

    for checkbox in (panel.reply_voice, panel.agc_enabled, panel.echo_cancellation):
        option = QStyleOptionButton()
        checkbox.initStyleOption(option)
        indicator = checkbox.style().subElementRect(
            QStyle.SubElement.SE_CheckBoxIndicator,
            option,
            checkbox,
        )
        contents = checkbox.style().subElementRect(
            QStyle.SubElement.SE_CheckBoxContents,
            option,
            checkbox,
        )
        if checkbox.layoutDirection() is Qt.LayoutDirection.RightToLeft:
            assert contents.right() < indicator.left()
        else:
            assert contents.left() > indicator.right()
    panel.close()


def test_audio_panel_tab_order_follows_the_visual_controls(qapp) -> None:
    panel = AudioSettingsPanel(
        "en",
        config.profile_config("balanced"),
        device_lister=lambda: [],
    )
    expected = [
        panel.input_device,
        panel.refresh_button,
        panel.output_device,
        panel.speaker_test_button,
        panel.test_button,
        panel.listen_mode,
        panel.barge_in,
        panel.input_gain_slider,
        panel.input_gain_spin,
        panel.vad_threshold_slider,
        panel.vad_threshold_spin,
        panel.reply_voice,
        panel.agc_enabled,
        panel.echo_cancellation,
        panel.wake_word_edit,
        panel.ptt_hotkey_edit,
        panel.ptt_record_button,
    ]
    panel.show()
    expected[0].setFocus(Qt.FocusReason.TabFocusReason)
    qapp.processEvents()
    for current, following in zip(expected, expected[1:], strict=False):
        assert current.hasFocus()
        QTest.keyClick(current, Qt.Key.Key_Tab)
        qapp.processEvents()
        assert following.hasFocus()
    panel.close()


def test_tabbed_model_settings_dialog_persists_both_model_and_audio_settings(
    qapp, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(QMessageBox, "information", lambda *args: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(
        audio_settings,
        "_default_list_devices",
        lambda: [
            FakeDevice(0, "Studio Mic", 1, 0, default_input=True),
            FakeDevice(1, "Studio Monitor", 0, 2),
        ],
    )
    saved: list[dict[str, Any]] = []

    dialog = ModelSettingsDialog(
        "en",
        config=config.profile_config("balanced"),
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["qwen3.5:4b", "mertkayacs/deixis-4b:q4_k_m"],
            )
        ],
        saver=lambda value: saved.append(value) or tmp_path / "config.toml",
    )

    assert dialog.tabs.count() == 3
    assert dialog.tabs.tabText(0).replace("&&", "&") == strings.text("en", "settings_tab_models")
    assert dialog.tabs.tabText(1).replace("&&", "&") == strings.text("en", "settings_tab_audio")
    assert dialog.tabs.tabText(2).replace("&&", "&") == strings.text("en", "settings_tab_general")

    dialog.tabs.setCurrentIndex(1)
    audio_panel = dialog.audio_panel
    audio_panel.input_device.setCurrentIndex(audio_panel.input_device.findData("Studio Mic"))
    audio_panel.output_device.setCurrentIndex(audio_panel.output_device.findData("Studio Monitor"))
    audio_panel.agc_enabled.setChecked(True)
    audio_panel.input_gain_spin.setValue(6.0)
    audio_panel.vad_threshold_spin.setValue(0.35)
    audio_panel.echo_cancellation.setChecked(False)
    audio_panel.listen_mode.setCurrentIndex(audio_panel.listen_mode.findData("push_to_talk"))
    audio_panel.barge_in.setCurrentIndex(audio_panel.barge_in.findData("always"))
    audio_panel.reply_voice.setChecked(False)
    audio_panel.wake_word_edit.setText("hey computer")
    audio_panel.ptt_hotkey_edit.setText("f13")

    dialog.tabs.setCurrentIndex(2)
    general = dialog.general_panel
    general.language_combo.setCurrentIndex(general.language_combo.findData("de"))
    general.instructions_edit.setText("Reply briefly in German.")
    general.task_history.setChecked(True)
    general.takeover.setChecked(False)
    general.confidence_spin.setValue(0.75)
    general.cursor_speed_spin.setValue(0.10)
    general.max_steps_spin.setValue(18)
    general.max_actions_spin.setValue(12)
    general.dry_run.setChecked(True)
    general.allow_risky.setChecked(True)
    general.textbox_hotkey_edit.setText("f14")

    dialog._save()

    assert dialog.result() == dialog.DialogCode.Accepted
    assert len(saved) == 1
    assert saved[0]["brain"]["model"] == "qwen3.5:4b"
    assert saved[0]["language"] == "de"
    assert saved[0]["instructions"] == "Reply briefly in German."
    assert saved[0]["task_history"] is True
    assert saved[0]["takeover"] is False
    assert saved[0]["act_min_confidence"] == pytest.approx(0.75)
    assert saved[0]["cursor_speed"] == pytest.approx(0.10)
    assert saved[0]["max_steps"] == 18
    assert saved[0]["max_actions"] == 12
    assert saved[0]["dry_run"] is True
    assert saved[0]["allow_risky"] is True
    assert saved[0]["listen"]["input_device"] == "Studio Mic"
    assert saved[0]["listen"]["wake_word"] == "hey computer"
    assert saved[0]["listen"]["agc"] is True
    assert saved[0]["listen"]["input_gain_db"] == pytest.approx(6.0)
    assert saved[0]["listen"]["vad_threshold"] == pytest.approx(0.35)
    assert saved[0]["listen"]["echo_cancellation"] is False
    assert saved[0]["listen"]["mode"] == "push_to_talk"
    assert saved[0]["listen"]["barge_in"] == "always"
    assert saved[0]["reply"]["voice"] is False
    assert saved[0]["reply"]["output_device"] == "Studio Monitor"
    assert saved[0]["hotkeys"]["push_to_talk"] == "f13"
    assert saved[0]["hotkeys"]["text_box"] == "f14"


def test_audio_panel_localizes_rtl_and_helper_math(qapp) -> None:
    panel = AudioSettingsPanel(
        "ar",
        config.profile_config("balanced"),
        device_lister=lambda: [],
    )
    assert panel.layoutDirection() is Qt.LayoutDirection.RightToLeft
    assert panel.test_button.text() == strings.text("ar", "audio_mic_test")
    assert rms_to_percent(0.0) == 0
    assert rms_to_percent(0.2) == 100
    assert vad_rms_gate(0.1) < vad_rms_gate(0.5) < vad_rms_gate(0.9)
    panel.close()


def test_content_height_frames_settle_without_idle_layout_requests(qapp) -> None:
    dialog = ModelSettingsDialog(
        "en",
        config=config.profile_config("balanced"),
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["qwen3.5:4b", "mertkayacs/deixis-4b:q4_k_m"],
            )
        ],
    )
    dialog.show()
    for index in (0, 1, 2, 0):
        dialog.tabs.setCurrentIndex(index)
        qapp.processEvents()
    QTest.qWait(20)

    class _LayoutRequestSpy(QObject):
        def __init__(self) -> None:
            super().__init__()
            self.count = 0

        def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
            if event.type() == QEvent.Type.LayoutRequest:
                self.count += 1
            return False

    spy = _LayoutRequestSpy()
    frames = dialog.findChildren(ContentHeightFrame)
    assert frames
    for frame in frames:
        frame.installEventFilter(spy)

    try:
        QTest.qWait(60)
        assert spy.count == 0

        # Toggling a dynamic warning still resizes its card and settles back to idle.
        brain_role = dialog.warnings["brain"].parentWidget()
        assert brain_role is not None
        collapsed_height = brain_role.height()
        dialog.models["brain"].setCurrentText("uninstalled-model:9b")
        qapp.processEvents()
        QTest.qWait(20)
        assert brain_role.height() > collapsed_height
        assert (
            abs(brain_role.height() - brain_role.layout().totalHeightForWidth(brain_role.width()))
            <= 2
        )

        dialog.models["brain"].setCurrentText("qwen3.5:4b")
        qapp.processEvents()
        QTest.qWait(20)
        assert brain_role.height() == collapsed_height

        spy.count = 0
        QTest.qWait(60)
        assert spy.count == 0
    finally:
        for frame in frames:
            frame.removeEventFilter(spy)
        dialog.close()
        dialog.deleteLater()
        qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        qapp.processEvents()


def test_model_settings_dialog_is_garbage_collected_after_close(qapp) -> None:
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def _open_and_close() -> weakref.ReferenceType[ModelSettingsDialog]:
        dialog = ModelSettingsDialog(
            "en",
            config=config.profile_config("balanced"),
            runtimes=[
                RuntimeInfo(
                    "ollama",
                    "http://127.0.0.1:11434/v1",
                    ["qwen3.5:4b", "mertkayacs/deixis-4b:q4_k_m"],
                )
            ],
        )
        ref = weakref.ref(dialog)
        dialog.show()
        qapp.processEvents()
        dialog.close()
        return ref

    ref = _open_and_close()
    gc.collect()
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()
    assert ref() is None
    assert not any(isinstance(widget, ModelSettingsDialog) for widget in qapp.topLevelWidgets())


def test_deduplicate_devices_drops_windows_wdm_ks_aliases_and_trailing_space_mme() -> None:
    devices = [
        FakeDevice(
            1,
            "KG271U (NVIDIA High Definition ",  # 31 chars raw, 30 chars stripped!
            0,
            2,
            host_api="MME",
        ),
        FakeDevice(2, "KG271U (NVIDIA High Definition Audio)", 0, 2, host_api="Windows WASAPI"),
        FakeDevice(3, "Microsoft Sound Mapper - Input", 1, 0, host_api="MME"),
        FakeDevice(4, "Primary Sound Capture Driver", 1, 0, host_api="Windows DirectSound"),
        FakeDevice(5, "Microsoft Sound Mapper - Output", 0, 2, host_api="MME"),
        FakeDevice(6, "Primary Sound Driver", 0, 2, host_api="Windows DirectSound"),
        FakeDevice(
            7,
            "Kopfhörer (QCY MeloBuds N20 Hands-Free AG Audio)",
            1,
            1,
            host_api="Windows WASAPI",
        ),
        FakeDevice(
            8,
            "Kopfhörer (@System32\\drivers\\bthhfenum.sys,#2;"
            "%1 Hands-Free AG Audio%0\r\n;(QCY MeloBuds N20))",
            1,
            1,
            host_api="Windows WDM-KS",
        ),
        FakeDevice(9, "Kopfhörer ()", 0, 2, host_api="Windows WDM-KS"),
        FakeDevice(
            10, "Mikrofon (Steam Streaming Microphone Wave)", 1, 0, host_api="Windows WDM-KS"
        ),
        FakeDevice(11, "Mikrofon (Steam Streaming Microphone)", 1, 0, host_api="Windows WASAPI"),
    ]

    assert deduplicate_devices(devices, "input") == [
        "Kopfhörer (QCY MeloBuds N20 Hands-Free AG Audio)",
        "Mikrofon (Steam Streaming Microphone)",
    ]
    assert deduplicate_devices(devices, "output") == [
        "Kopfhörer (QCY MeloBuds N20 Hands-Free AG Audio)",
        "KG271U (NVIDIA High Definition Audio)",
    ]


def test_audio_panel_speaker_test_success_error_and_teardown(qapp) -> None:
    played: list[object] = []

    def ok_speaker(device, stop_event):
        played.append(device)

    panel = AudioSettingsPanel(
        "en",
        config.profile_config("balanced"),
        device_lister=lambda: [FakeDevice(0, "Headset HFP", 0, 2)],
        speaker_tester=ok_speaker,
    )
    panel.output_device.setCurrentIndex(panel.output_device.findData("Headset HFP"))
    panel.start_speaker_test()
    assert _wait_until(lambda: not panel._speaker_active)
    assert played == ["Headset HFP"]
    assert panel.test_status.text() == strings.text("en", "audio_speaker_test_done")
    assert panel.speaker_test_button.isEnabled()
    panel.close()
    panel.deleteLater()

    def failing_speaker(device, stop_event):
        raise RuntimeError("Output busy")

    err_panel = AudioSettingsPanel(
        "en",
        config.profile_config("balanced"),
        device_lister=lambda: [],
        speaker_tester=failing_speaker,
    )
    err_panel.start_speaker_test()
    assert _wait_until(lambda: not err_panel._speaker_active)
    assert "Output busy" in err_panel.test_status.text()
    assert err_panel.speaker_test_button.isEnabled()
    err_panel.close()
    err_panel.deleteLater()


def test_hotkey_recorder_captures_foot_pedal_f13_and_rejects_invalid_hotkey(
    qapp, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert qt_key_event_to_hotkey(int(Qt.Key.Key_F13), Qt.KeyboardModifier.NoModifier) == "f13"
    assert (
        qt_key_event_to_hotkey(
            int(Qt.Key.Key_Space),
            Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier,
        )
        == "ctrl+alt+space"
    )
    assert (
        qt_key_event_to_hotkey(int(Qt.Key.Key_Control), Qt.KeyboardModifier.ControlModifier) is None
    )

    panel = AudioSettingsPanel(
        "en",
        config.profile_config("balanced"),
        device_lister=lambda: [],
    )
    panel.show()
    qapp.processEvents()
    panel.ptt_record_button.click()
    assert panel.ptt_hotkey_row.is_recording
    QTest.keyClick(panel.ptt_record_button, Qt.Key.Key_F13)
    qapp.processEvents()
    assert not panel.ptt_hotkey_row.is_recording
    assert panel.ptt_hotkey_edit.text() == "f13"
    assert panel.validate()

    panel.ptt_hotkey_edit.setText("not_a_valid_key!!!")
    assert not panel.validate()
    assert not panel.ptt_hotkey_error.isHidden()
    panel.close()
    panel.deleteLater()

    warnings: list[str] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _p, _t, text: warnings.append(text))
    saved: list[dict[str, Any]] = []
    dialog = ModelSettingsDialog(
        "en",
        config=config.profile_config("balanced"),
        runtimes=[
            RuntimeInfo(
                "ollama", "http://127.0.0.1:11434/v1", ["qwen3.5:4b", "mertkayacs/deixis-4b:q4_k_m"]
            )
        ],
        saver=lambda value: saved.append(value) or tmp_path / "config.toml",
    )
    dialog.audio_panel.ptt_hotkey_edit.setText("bad+++key")
    dialog._save()
    assert saved == []
    assert len(warnings) == 1
    assert dialog.tabs.currentIndex() == 1
    dialog.close()
    dialog.deleteLater()


def test_models_tab_uses_dark_viewport_stays_above_pill_and_has_explainer_tooltips(qapp) -> None:
    palette = theme.Palette(is_dark=True)
    parent = QWidget()
    parent.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    dialog = ModelSettingsDialog(
        "de",
        parent,
        config=config.profile_config("balanced"),
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["qwen3.5:4b", "mertkayacs/deixis-4b:q4_k_m"],
            )
        ],
        palette=palette,
    )
    dialog.show()
    qapp.processEvents()

    assert bool(dialog.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
    viewport = dialog.models_scroll.viewport()
    img = viewport.grab().toImage()
    # Top-left margin pixel of the models viewport must be dark, never bright white.
    corner = img.pixelColor(2, 2)
    assert corner.red() < 60 and corner.green() < 60 and corner.blue() < 60

    badges = dialog.findChildren(InfoBadge)
    assert len(badges) >= 5
    assert all(badge.toolTip().strip() for badge in badges)
    assert dialog.adapters["eyes"].itemData(0, Qt.ItemDataRole.ToolTipRole)
    dialog.close()
    dialog.deleteLater()
    parent.close()
    parent.deleteLater()


def test_api_endpoint_settings_persist_env_name_and_warn_on_literal_secret(
    qapp, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("OLLAMA_API_KEY", "test-token-value")
    monkeypatch.setattr(QMessageBox, "information", lambda *args: QMessageBox.StandardButton.Ok)
    warnings: list[str] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _p, _t, text: warnings.append(text))
    saved: list[dict[str, Any]] = []

    dialog = ModelSettingsDialog(
        "en",
        config=config.profile_config("balanced"),
        runtimes=[
            RuntimeInfo(
                "ollama", "http://127.0.0.1:11434/v1", ["qwen3.5:4b", "mertkayacs/deixis-4b:q4_k_m"]
            )
        ],
        saver=lambda value: saved.append(value) or tmp_path / "config.toml",
    )
    dialog.api_toggle.setChecked(True)
    dialog.provider_preset.setCurrentIndex(dialog.provider_preset.findData("hosted:ollama"))
    assert dialog.api_base_url.text() == "https://ollama.com/v1"
    assert dialog.api_key_env.text() == "OLLAMA_API_KEY"
    assert not dialog.api_key_status.isHidden()
    assert dialog.api_key_status.text() == strings.text("en", "settings_api_key_set")
    assert not dialog.api_remote_warning.isHidden()
    assert "ollama.com" in dialog.api_remote_warning.text()

    # Entering pasted tokens (including underscore-only keys like hf_... / gsk_...) is rejected.
    for pasted_secret in (
        "sk-live-not-an-env-var",
        "hf_AbCdEfGhIjKlMnOpQrStUv",
        "gsk_1234567890abcdef",
        "ghp_1234567890abcdef",
        "mixedCaseNotInEnv",
    ):
        dialog.api_key_env.setText(pasted_secret)
        assert not dialog.api_key_literal_warning.isHidden(), pasted_secret
        dialog._save()
        assert saved == [], pasted_secret
    assert len(warnings) == 5

    # Valid UPPER_CASE names and existing lowercase env vars are accepted.
    monkeypatch.setenv("custom_lower_key", "set")
    dialog.api_key_env.setText("custom_lower_key")
    assert dialog.api_key_literal_warning.isHidden()
    dialog.api_key_env.setText("HF_TOKEN")
    assert dialog.api_key_literal_warning.isHidden()

    # Restoring a valid env var name saves cleanly without literal secrets.
    dialog.api_key_env.setText("OLLAMA_API_KEY")
    dialog._save()
    assert len(saved) == 1
    assert saved[0]["hosted"] == "ollama"
    assert saved[0]["hosted_consent"] is True
    assert saved[0]["brain"]["runtime"] == "openai"
    assert saved[0]["brain"]["model"] == config.hosted_config("ollama")["brain"]["model"]
    assert saved[0]["eyes"]["model"] == config.hosted_config("ollama")["eyes"]["model"]
    assert saved[0]["eyes"]["adapter"] == "generic-json"
    assert saved[0]["brain"]["base_url"] == "https://ollama.com/v1"
    assert saved[0]["brain"]["api_key_env"] == "OLLAMA_API_KEY"
    assert "api_key" not in saved[0]["brain"]
    dialog.close()
    dialog.deleteLater()


@pytest.mark.parametrize("hosted_name", ["ollama", "hf", "gemini"])
def test_api_hosted_preset_switches_models_and_restores_local_defaults(
    qapp, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, hosted_name: str
) -> None:
    monkeypatch.setattr(QMessageBox, "information", lambda *args: QMessageBox.StandardButton.Ok)
    expected_hosted = config.hosted_config(hosted_name)
    expected_local = config.profile_config("balanced")
    saved: list[dict[str, Any]] = []

    dialog = ModelSettingsDialog(
        "en",
        config=expected_local,
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["qwen3.5:4b", "mertkayacs/deixis-4b:q4_k_m"],
            )
        ],
        saver=lambda value: saved.append(value) or tmp_path / "config.toml",
    )
    dialog.api_toggle.setChecked(True)
    dialog.provider_preset.setCurrentIndex(dialog.provider_preset.findData(f"hosted:{hosted_name}"))

    assert dialog.models["brain"].currentText() == expected_hosted["brain"]["model"]
    assert dialog.models["eyes"].currentText() == expected_hosted["eyes"]["model"]
    assert dialog.adapters["eyes"].currentText() == expected_hosted["eyes"]["adapter"]
    assert dialog.runtime_labels["brain"].text() == "openai"
    assert dialog.runtime_labels["eyes"].text() == "openai"
    assert dialog.warnings["brain"].isHidden()
    assert dialog.warnings["eyes"].isHidden()

    dialog._save()
    assert len(saved) == 1
    assert saved[0]["hosted"] == hosted_name
    assert saved[0]["brain"]["model"] == expected_hosted["brain"]["model"]
    assert saved[0]["eyes"]["model"] == expected_hosted["eyes"]["model"]
    assert saved[0]["eyes"]["adapter"] == expected_hosted["eyes"]["adapter"]
    resolved_decider = config.resolve_decider(saved[0])
    assert resolved_decider["model"] == expected_hosted["decider"]["model"]
    assert resolved_decider["base_url"] == expected_hosted["decider"]["base_url"]

    # Switching back to Local default restores the profile's local models and adapter.
    dialog.provider_preset.setCurrentIndex(dialog.provider_preset.findData(""))
    assert dialog.models["brain"].currentText() == expected_local["brain"]["model"]
    assert dialog.models["eyes"].currentText() == expected_local["eyes"]["model"]
    assert dialog.adapters["eyes"].currentText() == expected_local["eyes"]["adapter"]
    assert dialog.runtime_labels["brain"].text() == expected_local["brain"]["runtime"]
    assert dialog.runtime_labels["eyes"].text() == expected_local["eyes"]["runtime"]

    dialog._save()
    assert len(saved) == 2
    assert "hosted" not in saved[1]
    assert saved[1]["brain"]["model"] == expected_local["brain"]["model"]
    assert saved[1]["eyes"]["model"] == expected_local["eyes"]["model"]
    assert saved[1]["eyes"]["adapter"] == expected_local["eyes"]["adapter"]
    assert saved[1]["brain"]["runtime"] == expected_local["brain"]["runtime"]
    assert "base_url" not in saved[1]["brain"]
    dialog.close()
    dialog.deleteLater()


def test_api_hosted_preset_revert_restores_custom_local_models(
    qapp, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(QMessageBox, "information", lambda *args: QMessageBox.StandardButton.Ok)
    custom = config.profile_config("balanced")
    custom["brain"]["model"] = "my-own:12b"
    custom["decider"] = {"runtime": "ollama", "model": "my-decider:3b"}
    saved: list[dict[str, Any]] = []

    dialog = ModelSettingsDialog(
        "en",
        config=custom,
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["my-own:12b", "my-decider:3b", "mertkayacs/deixis-4b:q4_k_m"],
            )
        ],
        saver=lambda value: saved.append(value) or tmp_path / "config.toml",
    )
    dialog.api_toggle.setChecked(True)
    # Try Ollama Cloud, then Hugging Face, then go back to Local default.
    dialog.provider_preset.setCurrentIndex(dialog.provider_preset.findData("hosted:ollama"))
    assert dialog.models["brain"].currentText() == config.hosted_config("ollama")["brain"]["model"]
    dialog.provider_preset.setCurrentIndex(dialog.provider_preset.findData("hosted:hf"))
    assert dialog.models["brain"].currentText() == config.hosted_config("hf")["brain"]["model"]
    dialog.provider_preset.setCurrentIndex(dialog.provider_preset.findData(""))

    assert dialog.models["brain"].currentText() == "my-own:12b"
    assert dialog.models["decider"].currentText() == "my-decider:3b"
    assert dialog.models["eyes"].currentText() == custom["eyes"]["model"]
    assert dialog.adapters["eyes"].currentText() == custom["eyes"]["adapter"]

    dialog._save()
    assert len(saved) == 1
    assert "hosted" not in saved[0]
    assert saved[0]["brain"]["model"] == "my-own:12b"
    assert saved[0]["brain"]["runtime"] == "ollama"
    assert "base_url" not in saved[0]["brain"]
    resolved_decider = config.resolve_decider(saved[0])
    assert resolved_decider["model"] == "my-decider:3b"
    assert resolved_decider["runtime"] == "ollama"
    assert "base_url" not in resolved_decider
    dialog.close()
    dialog.deleteLater()


@pytest.mark.parametrize("start_hosted", [False, True])
def test_changing_profile_while_hosted_preset_selected_keeps_hosted_models(
    qapp, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, start_hosted: bool
) -> None:
    monkeypatch.setattr(QMessageBox, "information", lambda *args: QMessageBox.StandardButton.Ok)
    expected_hosted = config.hosted_config("ollama")
    initial = expected_hosted if start_hosted else config.profile_config("balanced")
    saved: list[dict[str, Any]] = []

    dialog = ModelSettingsDialog(
        "en",
        config=initial,
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["qwen3.5:4b", "mertkayacs/deixis-4b:q4_k_m"],
            )
        ],
        saver=lambda value: saved.append(value) or tmp_path / "config.toml",
    )
    if not start_hosted:
        dialog.api_toggle.setChecked(True)
        dialog.provider_preset.setCurrentIndex(dialog.provider_preset.findData("hosted:ollama"))

    # Switching profile while Ollama Cloud is selected must keep hosted models.
    tiny_index = dialog.profile.findData("tiny")
    assert tiny_index >= 0
    dialog.profile.setCurrentIndex(tiny_index)

    assert dialog.models["brain"].currentText() == expected_hosted["brain"]["model"]
    assert dialog.models["eyes"].currentText() == expected_hosted["eyes"]["model"]
    assert dialog.adapters["eyes"].currentText() == expected_hosted["eyes"]["adapter"]
    assert dialog.runtime_labels["brain"].text() == "openai"

    dialog._save()
    assert len(saved) == 1
    assert saved[0]["hosted"] == "ollama"
    assert saved[0]["brain"]["model"] == expected_hosted["brain"]["model"]
    assert saved[0]["brain"]["base_url"] == expected_hosted["brain"]["base_url"]
    assert saved[0]["eyes"]["model"] == expected_hosted["eyes"]["model"]
    assert saved[0]["eyes"]["adapter"] == expected_hosted["eyes"]["adapter"]
    resolved_decider = config.resolve_decider(saved[0])
    assert resolved_decider["model"] == expected_hosted["decider"]["model"]
    assert resolved_decider["base_url"] == expected_hosted["decider"]["base_url"]
    dialog.close()
    dialog.deleteLater()


def test_api_provider_revert_to_local_and_url_edge_cases(
    qapp, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(QMessageBox, "information", lambda *args: QMessageBox.StandardButton.Ok)
    warnings: list[str] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _p, _t, text: warnings.append(text))
    saved: list[dict[str, Any]] = []

    hosted_cfg = config.hosted_config("ollama")
    dialog = ModelSettingsDialog(
        "en",
        config=hosted_cfg,
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["qwen3.5:4b", "mertkayacs/deixis-4b:q4_k_m"],
            )
        ],
        saver=lambda value: saved.append(value) or tmp_path / "config.toml",
    )

    # Typing a malformed URL like http://[ must never raise, and refuses save.
    dialog.api_base_url.setText("http://[")
    assert dialog.api_remote_warning.isHidden()
    dialog._save()
    assert saved == []
    assert len(warnings) == 1

    # Schemeless remote host like api.example.com/v1 must still show the remote warning.
    dialog.api_base_url.setText("api.example.com/v1")
    assert not dialog.api_remote_warning.isHidden()
    assert "api.example.com" in dialog.api_remote_warning.text()

    # Localhost without scheme stays silent.
    dialog.api_base_url.setText("localhost:11434/v1")
    assert dialog.api_remote_warning.isHidden()

    # Returning from hosted Ollama Cloud to local default restores the profile's runtime and models.
    dialog.provider_preset.setCurrentIndex(dialog.provider_preset.findData(""))
    assert dialog.api_base_url.text() == ""
    assert dialog.api_key_env.text() == ""
    assert dialog.runtime_labels["brain"].text() == "ollama"
    assert dialog.runtime_labels["eyes"].text() == "ollama"
    assert (
        dialog.models["brain"].currentText() == config.profile_config("balanced")["brain"]["model"]
    )
    assert dialog.models["eyes"].currentText() == config.profile_config("balanced")["eyes"]["model"]
    assert (
        dialog.adapters["eyes"].currentText()
        == config.profile_config("balanced")["eyes"]["adapter"]
    )
    dialog._save()

    assert len(saved) == 1
    assert "hosted" not in saved[0]
    assert "hosted_consent" not in saved[0]
    assert saved[0]["brain"]["runtime"] == "ollama"
    assert saved[0]["eyes"]["runtime"] == "ollama"
    assert "base_url" not in saved[0]["brain"]
    assert "api_key_env" not in saved[0]["brain"]
    if isinstance(saved[0].get("decider"), dict):
        assert saved[0]["decider"]["runtime"] == "ollama"
        assert "base_url" not in saved[0]["decider"]
    dialog.close()
    dialog.deleteLater()


def test_saving_untouched_general_settings_preserves_custom_out_of_range_values(
    qapp, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(QMessageBox, "information", lambda *args: QMessageBox.StandardButton.Ok)
    initial = config.profile_config("balanced")
    initial["max_steps"] = 500
    initial["max_actions"] = 2000
    initial["cursor_speed"] = 3.0

    saved: list[dict[str, Any]] = []
    dialog = ModelSettingsDialog(
        "en",
        config=initial,
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["qwen3.5:4b", "mertkayacs/deixis-4b:q4_k_m"],
            )
        ],
        saver=lambda value: saved.append(value) or tmp_path / "config.toml",
    )
    assert dialog.general_panel.max_steps_spin.value() == 500
    assert dialog.general_panel.max_actions_spin.value() == 2000
    assert dialog.general_panel.cursor_speed_spin.value() == pytest.approx(3.0)

    # Saving without touching General fields must preserve custom config values untouched.
    dialog._save()
    assert len(saved) == 1
    assert saved[0]["max_steps"] == 500
    assert saved[0]["max_actions"] == 2000
    assert saved[0]["cursor_speed"] == 3.0
    dialog.close()
    dialog.deleteLater()


def test_save_with_restart_available_sets_restart_requested_and_app_propagates(
    qapp, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    saved: list[dict[str, Any]] = []
    dialog = ModelSettingsDialog(
        "en",
        config=config.profile_config("balanced"),
        runtimes=[
            RuntimeInfo(
                "ollama", "http://127.0.0.1:11434/v1", ["qwen3.5:4b", "mertkayacs/deixis-4b:q4_k_m"]
            )
        ],
        saver=lambda value: saved.append(value) or tmp_path / "config.toml",
    )
    dialog.set_restart_available(True)

    def auto_click_restart(self: QMessageBox) -> int:
        btn = self.defaultButton()
        if btn is not None:
            btn.click()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", auto_click_restart)
    dialog._save()
    assert len(saved) == 1
    assert dialog.result() == dialog.DialogCode.Accepted
    assert dialog.restart_requested is True
    dialog.close()
    dialog.deleteLater()


def test_general_tab_round_trips_settings_and_all_tabs_stay_idle_without_leaks(
    qapp, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(QMessageBox, "information", lambda *args: QMessageBox.StandardButton.Ok)
    initial = config.profile_config("balanced")
    initial["language"] = "de"
    initial["instructions"] = "Antworte kurz auf Deutsch."
    initial["task_history"] = True
    initial["hotkeys"]["text_box"] = "ctrl+shift+k"
    initial["act_min_confidence"] = 0.75
    initial["cursor_speed"] = 0.35
    initial["max_steps"] = 40
    initial["max_actions"] = 12
    initial["takeover"] = False
    initial["dry_run"] = True
    initial["allow_risky"] = True

    saved: list[dict[str, Any]] = []
    dialog = ModelSettingsDialog(
        "de",
        config=initial,
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["qwen3.5:4b", "mertkayacs/deixis-4b:q4_k_m"],
            )
        ],
        saver=lambda value: saved.append(value) or tmp_path / "config.toml",
    )
    dialog.show()
    qapp.processEvents()

    panel = dialog.general_panel
    assert panel.language_combo.currentData() == "de"
    assert panel.instructions_edit.text() == "Antworte kurz auf Deutsch."
    assert panel.task_history.isChecked() is True
    assert panel.textbox_hotkey_edit.text() == "ctrl+shift+k"
    assert panel.confidence_spin.value() == pytest.approx(0.75)
    assert panel.cursor_speed_spin.value() == pytest.approx(0.35)
    assert panel.max_steps_spin.value() == 40
    assert panel.max_actions_spin.value() == 12
    assert panel.takeover.isChecked() is False
    assert panel.dry_run.isChecked() is True
    assert panel.allow_risky.isChecked() is True

    # Verify all 3 tabs settle with zero idle LayoutRequest loop.
    class _LayoutCounter(QObject):
        def __init__(self) -> None:
            super().__init__()
            self.count = 0

        def eventFilter(self, _obj: QObject, event: QEvent) -> bool:  # noqa: N802
            if event.type() == QEvent.Type.LayoutRequest:
                self.count += 1
            return False

    counter = _LayoutCounter()
    for tab_idx in (0, 1, 2):
        dialog.tabs.setCurrentIndex(tab_idx)
        for _ in range(5):
            qapp.processEvents()
        counter.count = 0
        dialog.installEventFilter(counter)
        for _ in range(10):
            qapp.processEvents()
        dialog.removeEventFilter(counter)
        assert counter.count == 0, f"tab {tab_idx} kept firing LayoutRequest while idle"

    panel.language_combo.setCurrentIndex(panel.language_combo.findData("fr"))
    panel.instructions_edit.setText("Parle brièvement.")
    panel.task_history.setChecked(False)
    panel.max_steps_spin.setValue(30)
    dialog._save()

    assert len(saved) == 1
    assert saved[0]["language"] == "fr"
    assert saved[0]["instructions"] == "Parle brièvement."
    assert saved[0]["task_history"] is False
    assert saved[0]["max_steps"] == 30

    dialog_ref = weakref.ref(dialog)
    dialog.close()
    dialog.deleteLater()
    del panel
    del dialog
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()
    gc.collect()
    assert dialog_ref() is None


def _dispatch_wheel_down(qapp, target: QWidget) -> QWidget | None:
    """Deliver a downward wheel event like QWidgetWindow: bubble ignored events to parents."""
    widget: QWidget | None = target
    while widget is not None:
        event = QWheelEvent(
            QPointF(widget.rect().center()),
            QPointF(widget.mapToGlobal(widget.rect().center())),
            QPoint(0, 0),
            QPoint(0, -120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        qapp.sendEvent(widget, event)
        if event.isAccepted():
            return widget
        widget = widget.parentWidget()
    return None


def test_settings_wheel_events_scroll_tab_without_changing_controls(qapp) -> None:
    dialog = ModelSettingsDialog(
        "en",
        config=config.profile_config("balanced"),
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                [
                    "qwen3.5:4b",
                    "nomic-embed-text:latest",
                    "mertkayacs/deixis-4b:q4_k_m",
                ],
            )
        ],
    )
    dialog.resize(680, 420)
    dialog.show()
    qapp.processEvents()

    # Models tab: wheel over profile and editable brain combobox (even focused) scrolls the tab.
    dialog.tabs.setCurrentIndex(0)
    qapp.processEvents()
    models_bar = dialog.models_scroll.verticalScrollBar()
    assert models_bar.maximum() > 0
    models_bar.setValue(0)

    initial_profile = dialog.profile.currentData()
    initial_brain = dialog.models["brain"].currentText()
    dialog.models["brain"].setFocus(Qt.FocusReason.MouseFocusReason)
    qapp.processEvents()

    brain_edit = dialog.models["brain"].lineEdit()
    assert brain_edit is not None
    for target in (dialog.profile, brain_edit, dialog.models["brain"]):
        assert _dispatch_wheel_down(qapp, target) is dialog.models_scroll.viewport()
    qapp.processEvents()

    assert dialog.profile.focusPolicy() == Qt.FocusPolicy.StrongFocus
    assert dialog.profile.currentData() == initial_profile
    assert dialog.models["brain"].currentText() == initial_brain
    assert models_bar.value() > 0

    # Audio tab: wheel over comboboxes, sliders, and spinboxes scrolls without mutating them.
    dialog.tabs.setCurrentIndex(1)
    qapp.processEvents()
    audio_bar = dialog.audio_scroll.verticalScrollBar()
    assert audio_bar.maximum() > 0
    audio_bar.setValue(0)

    audio = dialog.audio_panel
    initial_listen = audio.listen_mode.currentData()
    initial_gain = audio.input_gain_spin.value()
    initial_vad = audio.vad_threshold_spin.value()
    audio.input_gain_slider.setFocus(Qt.FocusReason.MouseFocusReason)
    qapp.processEvents()

    for widget in (
        audio.listen_mode,
        audio.input_gain_slider,
        audio.input_gain_spin,
        audio.input_gain_spin.lineEdit(),
        audio.vad_threshold_slider,
        audio.vad_threshold_spin,
    ):
        assert widget is not None
        assert _dispatch_wheel_down(qapp, widget) is dialog.audio_scroll.viewport()
    qapp.processEvents()

    assert audio.listen_mode.currentData() == initial_listen
    assert audio.input_gain_spin.value() == pytest.approx(initial_gain)
    assert audio.vad_threshold_spin.value() == pytest.approx(initial_vad)
    assert audio_bar.value() > 0

    # General tab: wheel over combobox, sliders, and spinboxes scrolls and leaves _dirty empty.
    dialog.tabs.setCurrentIndex(2)
    qapp.processEvents()
    general_bar = dialog.general_scroll.verticalScrollBar()
    assert general_bar.maximum() > 0
    general_bar.setValue(0)

    general = dialog.general_panel
    initial_lang = general.language_combo.currentData()
    initial_conf = general.confidence_spin.value()
    initial_speed = general.cursor_speed_spin.value()
    initial_steps = general.max_steps_spin.value()
    initial_actions = general.max_actions_spin.value()

    for widget in (
        general.language_combo,
        general.confidence_slider,
        general.confidence_spin,
        general.cursor_speed_slider,
        general.cursor_speed_spin,
        general.max_steps_spin,
        general.max_steps_spin.lineEdit(),
        general.max_actions_spin,
    ):
        assert widget is not None
        assert _dispatch_wheel_down(qapp, widget) is dialog.general_scroll.viewport()
    qapp.processEvents()

    assert general.language_combo.currentData() == initial_lang
    assert general.confidence_spin.value() == pytest.approx(initial_conf)
    assert general.cursor_speed_spin.value() == pytest.approx(initial_speed)
    assert general.max_steps_spin.value() == initial_steps
    assert general.max_actions_spin.value() == initial_actions
    assert general._dirty == set()
    assert general_bar.value() > 0

    # Keyboard stepping on focused controls still works normally.
    general.max_steps_spin.setFocus(Qt.FocusReason.TabFocusReason)
    QTest.keyClick(general.max_steps_spin, Qt.Key.Key_Up)
    qapp.processEvents()
    assert general.max_steps_spin.value() == initial_steps + 1

    dialog.close()
    dialog.deleteLater()
