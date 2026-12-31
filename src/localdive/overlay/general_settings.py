"""General language, preferences, desktop behavior, and safety settings tab."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from localdive.hotkeys import HotkeyError, parse_hotkey
from localdive.overlay import strings, theme
from localdive.overlay.audio_settings import (
    apply_high_contrast_palette,
    settings_dialog_stylesheet,
)
from localdive.overlay.settings_controls import (
    ChevronComboBox,
    ContentHeightFrame,
    ContentHeightLabel,
    HotkeyRecorderRow,
    NoWheelDoubleSpinBox,
    NoWheelSlider,
    NoWheelSpinBox,
    PaletteCheckBox,
)

_CONFIDENCE_SCALE = 100
_CURSOR_SPEED_SCALE = 100


class GeneralSettingsPanel(QWidget):
    """Settings tab for language, custom instructions, task history, safety, and shortcuts."""

    def __init__(
        self,
        locale: str,
        config: dict[str, Any],
        parent: QWidget | None = None,
        *,
        palette: theme.Palette | None = None,
        apply_stylesheet: bool = True,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("generalSettingsPanel")
        self._locale = strings.resolve_locale(locale)
        self._palette = palette or theme.Palette.system()
        self._dirty: set[str] = set()
        self.setLayoutDirection(strings.layout_direction(self._locale))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.setMinimumWidth(560)
        apply_high_contrast_palette(self, self._palette)
        if apply_stylesheet:
            self.setStyleSheet(theme.stylesheet(settings_dialog_stylesheet(self._palette)))

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 4, 8, 4)
        root.setSpacing(8)
        root.addWidget(self._build_language_section(config))
        root.addWidget(self._build_behavior_section(config))
        root.addStretch(1)
        self._connect_dirty_tracking()

    def _mark_dirty(self, key: str) -> None:
        self._dirty.add(key)

    def _connect_dirty_tracking(self) -> None:
        dirty = self._dirty
        self.language_combo.currentIndexChanged.connect(lambda *_, d=dirty: d.add("language"))
        self.instructions_edit.textChanged.connect(lambda *_, d=dirty: d.add("instructions"))
        self.task_history.toggled.connect(lambda *_, d=dirty: d.add("task_history"))
        self.textbox_hotkey_edit.textChanged.connect(lambda *_, d=dirty: d.add("hotkeys.text_box"))
        self.confidence_spin.valueChanged.connect(lambda *_, d=dirty: d.add("act_min_confidence"))
        self.cursor_speed_spin.valueChanged.connect(lambda *_, d=dirty: d.add("cursor_speed"))
        self.max_steps_spin.valueChanged.connect(lambda *_, d=dirty: d.add("max_steps"))
        self.max_actions_spin.valueChanged.connect(lambda *_, d=dirty: d.add("max_actions"))
        self.takeover.toggled.connect(lambda *_, d=dirty: d.add("takeover"))
        self.dry_run.toggled.connect(lambda *_, d=dirty: d.add("dry_run"))
        self.allow_risky.toggled.connect(lambda *_, d=dirty: d.add("allow_risky"))
        self.square_corners.toggled.connect(lambda *_, d=dirty: d.add("square_corners"))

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

    def _checkbox_row(self, checkbox: QCheckBox, desc_key: str, parent: QWidget) -> QVBoxLayout:
        block = QVBoxLayout()
        block.setSpacing(2)
        block.addWidget(checkbox)
        helper = self._helper_label(desc_key, parent)
        helper.setContentsMargins(24, 0, 0, 0)
        block.addWidget(helper)
        return block

    def _build_language_section(self, config: dict[str, Any]) -> QFrame:
        card, layout = self._build_section_card("general_section_language")

        # Language selector
        lang_group = QVBoxLayout()
        lang_group.setSpacing(4)
        lang_group.addWidget(self._field_label("audio_language", card))
        self.language_combo = ChevronComboBox(self._palette.text_dim, card)
        self.language_combo.addItem(self._t("audio_system_default"), "")
        for code in strings.SUPPORTED_LOCALES:
            self.language_combo.addItem(strings.LOCALE_LABELS.get(code, code), code)
        current_lang = str(config.get("language") or "").strip()
        index = self.language_combo.findData(current_lang)
        if index < 0 and current_lang:
            self.language_combo.addItem(current_lang, current_lang)
            index = self.language_combo.count() - 1
        self.language_combo.setCurrentIndex(max(0, index))
        self.language_combo.align_items_to_layout()
        lang_group.addWidget(self.language_combo)
        lang_group.addWidget(self._helper_label("audio_language_desc", card))
        layout.addLayout(lang_group)

        # Custom instructions
        instr_group = QVBoxLayout()
        instr_group.setSpacing(4)
        instr_group.addWidget(self._field_label("general_instructions", card))
        self.instructions_edit = QLineEdit(str(config.get("instructions") or "").strip(), card)
        self.instructions_edit.setPlaceholderText(self._t("general_instructions_placeholder"))
        instr_group.addWidget(self.instructions_edit)
        instr_group.addWidget(self._helper_label("general_instructions_desc", card))
        layout.addLayout(instr_group)

        # Opt-in task history
        self.task_history = PaletteCheckBox(self._t("general_task_history"), self._palette, card)
        self.task_history.setChecked(bool(config.get("task_history", False)))
        layout.addLayout(self._checkbox_row(self.task_history, "general_task_history_desc", card))

        # Show-bar hotkey
        hotkeys = config.get("hotkeys") or {}
        bar_group = QVBoxLayout()
        bar_group.setSpacing(4)
        bar_group.addWidget(self._field_label("general_textbox_hotkey", card))
        initial_textbox = str(hotkeys.get("text_box", "ctrl+alt+l") or "").strip()
        self.textbox_hotkey_row = HotkeyRecorderRow(
            initial_textbox,
            record_label=self._t("audio_ptt_record"),
            recording_label=self._t("audio_ptt_recording"),
            parent=card,
        )
        self.textbox_hotkey_edit = self.textbox_hotkey_row.edit
        self.textbox_hotkey_edit.textChanged.connect(self._validate_textbox_hotkey)
        bar_group.addWidget(self.textbox_hotkey_row)
        bar_group.addWidget(self._helper_label("general_textbox_hotkey_desc", card))
        self.textbox_hotkey_error = ContentHeightLabel(self._t("audio_ptt_invalid"), card)
        self.textbox_hotkey_error.setObjectName("audioErrorText")
        self.textbox_hotkey_error.setWordWrap(True)
        self.textbox_hotkey_error.setVisible(False)
        bar_group.addWidget(self.textbox_hotkey_error)
        layout.addLayout(bar_group)
        self._validate_textbox_hotkey()
        return card

    def _build_behavior_section(self, config: dict[str, Any]) -> QFrame:
        card, layout = self._build_section_card("general_section_behavior")

        # Confidence threshold slider + spinbox
        conf_group = QVBoxLayout()
        conf_group.setSpacing(4)
        conf_group.addWidget(self._field_label("general_confidence", card))
        conf_row = QHBoxLayout()
        conf_row.setSpacing(10)
        initial_conf = max(0.0, min(1.0, float(config.get("act_min_confidence", 0.6))))
        conf_min = min(0.10, initial_conf)
        conf_max = max(0.99, initial_conf)
        self.confidence_slider = NoWheelSlider(Qt.Orientation.Horizontal, card)
        self.confidence_slider.setRange(
            int(round(conf_min * _CONFIDENCE_SCALE)),
            int(round(conf_max * _CONFIDENCE_SCALE)),
        )
        self.confidence_slider.setSingleStep(5)
        self.confidence_slider.setValue(int(round(initial_conf * _CONFIDENCE_SCALE)))
        self.confidence_spin = NoWheelDoubleSpinBox(card)
        self.confidence_spin.setRange(conf_min, conf_max)
        self.confidence_spin.setDecimals(2)
        self.confidence_spin.setSingleStep(0.05)
        self.confidence_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.confidence_spin.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.confidence_spin.setMinimumWidth(92)
        self.confidence_spin.setValue(initial_conf)
        self.confidence_slider.valueChanged.connect(self._sync_conf_from_slider)
        self.confidence_spin.valueChanged.connect(self._sync_conf_from_spin)
        conf_row.addWidget(self.confidence_slider, 1)
        conf_row.addWidget(self.confidence_spin)
        conf_group.addLayout(conf_row)
        conf_group.addWidget(self._helper_label("general_confidence_desc", card))
        layout.addLayout(conf_group)

        # Cursor glide speed slider + spinbox
        speed_group = QVBoxLayout()
        speed_group.setSpacing(4)
        speed_group.addWidget(self._field_label("general_cursor_speed", card))
        speed_row = QHBoxLayout()
        speed_row.setSpacing(10)
        initial_speed = max(0.0, float(config.get("cursor_speed", 0.2)))
        speed_max = max(1.5, initial_speed)
        self.cursor_speed_slider = NoWheelSlider(Qt.Orientation.Horizontal, card)
        self.cursor_speed_slider.setRange(0, int(round(speed_max * _CURSOR_SPEED_SCALE)))
        self.cursor_speed_slider.setSingleStep(5)
        self.cursor_speed_slider.setValue(int(round(initial_speed * _CURSOR_SPEED_SCALE)))
        self.cursor_speed_spin = NoWheelDoubleSpinBox(card)
        self.cursor_speed_spin.setRange(0.0, speed_max)
        self.cursor_speed_spin.setDecimals(2)
        self.cursor_speed_spin.setSingleStep(0.05)
        self.cursor_speed_spin.setSuffix(" s")
        self.cursor_speed_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.cursor_speed_spin.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.cursor_speed_spin.setMinimumWidth(92)
        self.cursor_speed_spin.setValue(initial_speed)
        self.cursor_speed_slider.valueChanged.connect(self._sync_speed_from_slider)
        self.cursor_speed_spin.valueChanged.connect(self._sync_speed_from_spin)
        speed_row.addWidget(self.cursor_speed_slider, 1)
        speed_row.addWidget(self.cursor_speed_spin)
        speed_group.addLayout(speed_row)
        speed_group.addWidget(self._helper_label("general_cursor_speed_desc", card))
        layout.addLayout(speed_group)

        # Max steps & max actions side by side
        limits_row = QHBoxLayout()
        limits_row.setSpacing(14)

        steps_col = QVBoxLayout()
        steps_col.setSpacing(4)
        steps_col.addWidget(self._field_label("general_max_steps", card))
        initial_steps = max(1, int(config.get("max_steps", 25)))
        self.max_steps_spin = NoWheelSpinBox(card)
        self.max_steps_spin.setRange(1, max(200, initial_steps))
        self.max_steps_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.max_steps_spin.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.max_steps_spin.setValue(initial_steps)
        steps_col.addWidget(self.max_steps_spin)
        limits_row.addLayout(steps_col, 1)

        actions_col = QVBoxLayout()
        actions_col.setSpacing(4)
        actions_col.addWidget(self._field_label("general_max_actions", card))
        initial_actions = max(0, int(config.get("max_actions", 0)))
        self.max_actions_spin = NoWheelSpinBox(card)
        self.max_actions_spin.setRange(0, max(500, initial_actions))
        self.max_actions_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.max_actions_spin.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.max_actions_spin.setValue(initial_actions)
        actions_col.addWidget(self.max_actions_spin)
        limits_row.addLayout(actions_col, 1)
        layout.addLayout(limits_row)

        # Safety & behavior checkboxes
        self.takeover = PaletteCheckBox(self._t("general_takeover"), self._palette, card)
        self.takeover.setChecked(bool(config.get("takeover", True)))
        layout.addLayout(self._checkbox_row(self.takeover, "general_takeover_desc", card))

        self.dry_run = PaletteCheckBox(self._t("general_dry_run"), self._palette, card)
        self.dry_run.setChecked(bool(config.get("dry_run", False)))
        layout.addLayout(self._checkbox_row(self.dry_run, "general_dry_run_desc", card))

        self.allow_risky = PaletteCheckBox(self._t("general_allow_risky"), self._palette, card)
        self.allow_risky.setChecked(bool(config.get("allow_risky", False)))
        layout.addLayout(self._checkbox_row(self.allow_risky, "general_allow_risky_desc", card))

        self.square_corners = PaletteCheckBox(
            self._t("general_square_corners"), self._palette, card
        )
        self.square_corners.setChecked(bool(config.get("square_corners", False)))
        layout.addLayout(
            self._checkbox_row(self.square_corners, "general_square_corners_desc", card)
        )
        return card

    def _sync_conf_from_slider(self, value: int) -> None:
        self.confidence_spin.blockSignals(True)
        self.confidence_spin.setValue(value / _CONFIDENCE_SCALE)
        self.confidence_spin.blockSignals(False)
        self._mark_dirty("act_min_confidence")

    def _sync_conf_from_spin(self, value: float) -> None:
        self.confidence_slider.blockSignals(True)
        self.confidence_slider.setValue(int(round(value * _CONFIDENCE_SCALE)))
        self.confidence_slider.blockSignals(False)

    def _sync_speed_from_slider(self, value: int) -> None:
        self.cursor_speed_spin.blockSignals(True)
        self.cursor_speed_spin.setValue(value / _CURSOR_SPEED_SCALE)
        self.cursor_speed_spin.blockSignals(False)
        self._mark_dirty("cursor_speed")

    def _sync_speed_from_spin(self, value: float) -> None:
        self.cursor_speed_slider.blockSignals(True)
        self.cursor_speed_slider.setValue(int(round(value * _CURSOR_SPEED_SCALE)))
        self.cursor_speed_slider.blockSignals(False)

    def _validate_textbox_hotkey(self, *_args: object) -> bool:
        value = self.textbox_hotkey_edit.text().strip()
        if not value:
            self.textbox_hotkey_error.setVisible(False)
            return True
        try:
            parse_hotkey(value)
        except HotkeyError:
            self.textbox_hotkey_error.setVisible(True)
            return False
        self.textbox_hotkey_error.setVisible(False)
        return True

    def validate(self) -> bool:
        return self._validate_textbox_hotkey()

    def stop_recording(self) -> None:
        self.textbox_hotkey_row.stop_recording()

    def hideEvent(self, event) -> None:  # noqa: N802
        self.stop_recording()
        super().hideEvent(event)

    def apply_to_config(self, config: dict[str, Any]) -> dict[str, Any]:
        """Merge edited general, language, safety, and shortcut settings into ``config``."""
        if "language" in self._dirty:
            config["language"] = str(self.language_combo.currentData() or "").strip()
        if "instructions" in self._dirty:
            config["instructions"] = self.instructions_edit.text().strip()
        if "task_history" in self._dirty:
            config["task_history"] = bool(self.task_history.isChecked())
        if "takeover" in self._dirty:
            config["takeover"] = bool(self.takeover.isChecked())
        if "act_min_confidence" in self._dirty:
            config["act_min_confidence"] = round(float(self.confidence_spin.value()), 2)
        if "cursor_speed" in self._dirty:
            config["cursor_speed"] = round(float(self.cursor_speed_spin.value()), 2)
        if "max_steps" in self._dirty:
            config["max_steps"] = int(self.max_steps_spin.value())
        if "max_actions" in self._dirty:
            config["max_actions"] = int(self.max_actions_spin.value())
        if "dry_run" in self._dirty:
            config["dry_run"] = bool(self.dry_run.isChecked())
        if "allow_risky" in self._dirty:
            config["allow_risky"] = bool(self.allow_risky.isChecked())
        if "square_corners" in self._dirty:
            config["square_corners"] = bool(self.square_corners.isChecked())
        if "hotkeys.text_box" in self._dirty:
            hotkeys = dict(config.get("hotkeys") or {})
            hotkeys["text_box"] = self.textbox_hotkey_edit.text().strip()
            config["hotkeys"] = hotkeys
        return config
