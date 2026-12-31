"""Shared controls for the overlay settings dialogs."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPointF, QSize, Qt
from PySide6.QtGui import QColor, QKeyEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QStyle,
    QStyleOptionButton,
    QWidget,
)

from localdive.overlay import theme

_QT_WIDGET_SIZE_MAX = (1 << 24) - 1

_QT_KEY_NAMES: dict[int, str] = {
    int(Qt.Key.Key_Space): "space",
    int(Qt.Key.Key_Return): "enter",
    int(Qt.Key.Key_Enter): "enter",
    int(Qt.Key.Key_Tab): "tab",
    int(Qt.Key.Key_Backspace): "backspace",
    int(Qt.Key.Key_Pause): "pause",
    int(Qt.Key.Key_ScrollLock): "scroll_lock",
    int(Qt.Key.Key_Insert): "insert",
    int(Qt.Key.Key_Delete): "delete",
    int(Qt.Key.Key_Home): "home",
    int(Qt.Key.Key_End): "end",
    int(Qt.Key.Key_PageUp): "page_up",
    int(Qt.Key.Key_PageDown): "page_down",
    int(Qt.Key.Key_Left): "left",
    int(Qt.Key.Key_Right): "right",
    int(Qt.Key.Key_Up): "up",
    int(Qt.Key.Key_Down): "down",
    int(Qt.Key.Key_Print): "print_screen",
    int(Qt.Key.Key_CapsLock): "caps_lock",
    int(Qt.Key.Key_NumLock): "num_lock",
    int(Qt.Key.Key_Menu): "menu",
    int(Qt.Key.Key_VolumeMute): "media_volume_mute",
    int(Qt.Key.Key_VolumeDown): "media_volume_down",
    int(Qt.Key.Key_VolumeUp): "media_volume_up",
    int(Qt.Key.Key_MediaNext): "media_next",
    int(Qt.Key.Key_MediaPrevious): "media_previous",
    int(Qt.Key.Key_MediaTogglePlayPause): "media_play_pause",
    int(Qt.Key.Key_MediaPlay): "media_play_pause",
} | {int(Qt.Key.Key_F1) + offset: f"f{offset + 1}" for offset in range(24)}

_MODIFIER_ONLY_KEYS = frozenset(
    {
        int(Qt.Key.Key_Shift),
        int(Qt.Key.Key_Control),
        int(Qt.Key.Key_Alt),
        int(Qt.Key.Key_AltGr),
        int(Qt.Key.Key_Meta),
        int(Qt.Key.Key_Super_L),
        int(Qt.Key.Key_Super_R),
    }
)


def qt_key_event_to_hotkey(
    key: int,
    modifiers: Qt.KeyboardModifier,
) -> str | None:
    """Convert a Qt key press into a localdive hotkey string (e.g. ``ctrl+alt+space``, ``f13``)."""
    if key in _MODIFIER_ONLY_KEYS or key == int(Qt.Key.Key_Escape):
        return None
    key_name = _QT_KEY_NAMES.get(key)
    if key_name is None:
        if int(Qt.Key.Key_A) <= key <= int(Qt.Key.Key_Z):
            key_name = chr(key).lower()
        elif int(Qt.Key.Key_0) <= key <= int(Qt.Key.Key_9):
            key_name = chr(key)
        else:
            return None
    parts: list[str] = []
    if modifiers & Qt.KeyboardModifier.ControlModifier:
        parts.append("ctrl")
    if modifiers & Qt.KeyboardModifier.AltModifier:
        parts.append("alt")
    if modifiers & Qt.KeyboardModifier.ShiftModifier:
        parts.append("shift")
    if modifiers & Qt.KeyboardModifier.MetaModifier:
        parts.append("cmd")
    parts.append(key_name)
    return "+".join(parts)


class ContentHeightFrame(QFrame):
    """Frame whose height follows its layout's wrapped content at the current width."""

    _INVALIDATE_EVENTS = {
        QEvent.Type.FontChange,
        QEvent.Type.LanguageChange,
        QEvent.Type.StyleChange,
    }

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._fitting_height = False

    def event(self, event: QEvent) -> bool:
        handled = super().event(event)
        event_type = event.type()
        if event_type == QEvent.Type.LayoutRequest:
            self._fit_height_to_width(invalidate=False)
        elif event_type in self._INVALIDATE_EVENTS:
            self._fit_height_to_width(invalidate=True)
        return handled

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self._fit_height_to_width(invalidate=True)

    def _fit_height_to_width(self, *, invalidate: bool = True) -> None:
        layout = self.layout()
        if self._fitting_height or layout is None or self.width() <= 0:
            return
        self._fitting_height = True
        try:
            if invalidate:
                layout.invalidate()
                layout.activate()
            min_height = layout.totalMinimumSize().height()
            if layout.hasHeightForWidth():
                height = max(layout.totalHeightForWidth(self.width()), min_height)
            else:
                height = max(layout.totalSizeHint().height(), min_height)
            if height > 0 and (self.minimumHeight() != height or self.maximumHeight() != height):
                self.setFixedHeight(height)
        finally:
            self._fitting_height = False


class ContentHeightLabel(QLabel):
    """Wrapped label whose height follows its rendered text at the current width."""

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() in {
            QEvent.Type.FontChange,
            QEvent.Type.LanguageChange,
            QEvent.Type.StyleChange,
        }:
            self._fit_height_to_width()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self._fit_height_to_width()

    def _fit_height_to_width(self) -> None:
        if self.width() <= 0:
            return
        self.setMinimumHeight(0)
        self.setMaximumHeight(_QT_WIDGET_SIZE_MAX)
        height = super().heightForWidth(self.width())
        if height >= 0:
            self.setFixedHeight(height)


class ChevronComboBox(QComboBox):
    """QComboBox with a crisp theme-matched dropdown chevron.

    Ignores mouse-wheel events so scrolling a parent ``QScrollArea`` never changes the
    selected option unexpectedly; scrolling inside the open dropdown popup still works.
    """

    def __init__(self, chevron_color: QColor, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._chevron_color = QColor(chevron_color)
        self._fitting_minimum_height = False
        self._update_direction_property()
        self._fit_minimum_height()

    def wheelEvent(self, event) -> None:  # noqa: N802
        event.ignore()

    def _update_direction_property(self) -> None:
        self.setProperty("rtl", self.layoutDirection() == Qt.LayoutDirection.RightToLeft)

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802
        if event.type() == QEvent.Type.LayoutDirectionChange:
            self._update_direction_property()
            self.style().unpolish(self)
            self.style().polish(self)
        super().changeEvent(event)
        if event.type() in {QEvent.Type.FontChange, QEvent.Type.StyleChange}:
            self._fit_minimum_height()

    def _fit_minimum_height(self) -> None:
        if self._fitting_minimum_height:
            return
        self._fitting_minimum_height = True
        try:
            self.setMinimumHeight(0)
            self.setMinimumHeight(super().minimumSizeHint().height())
            if self.lineEdit() is not None:
                self.lineEdit().setMinimumHeight(self.lineEdit().minimumSizeHint().height())
        finally:
            self._fitting_minimum_height = False

    def setEditable(self, editable: bool) -> None:  # noqa: N802
        super().setEditable(editable)
        self._fit_minimum_height()

    def align_items_to_layout(self) -> None:
        alignment = Qt.AlignmentFlag.AlignVCenter
        if self.layoutDirection() == Qt.LayoutDirection.RightToLeft:
            alignment |= Qt.AlignmentFlag.AlignRight
        else:
            alignment |= Qt.AlignmentFlag.AlignLeft
        for index in range(self.count()):
            self.setItemData(index, int(alignment), Qt.ItemDataRole.TextAlignmentRole)

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(
            QPen(
                self._chevron_color,
                1.6,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        cx = 13.0 if rtl else self.width() - 13.0
        cy = self.height() / 2.0
        painter.drawLine(QPointF(cx - 3.5, cy - 1.5), QPointF(cx, cy + 2.0))
        painter.drawLine(QPointF(cx, cy + 2.0), QPointF(cx + 3.5, cy - 1.5))
        painter.end()


class NoWheelSlider(QSlider):
    """QSlider that ignores wheel events so parent scroll areas scroll smoothly."""

    def __init__(
        self,
        orientation: Qt.Orientation,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(orientation, parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def wheelEvent(self, event) -> None:  # noqa: N802
        event.ignore()


class NoWheelSpinBox(QSpinBox):
    """QSpinBox that ignores wheel events so parent scroll areas scroll smoothly."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def wheelEvent(self, event) -> None:  # noqa: N802
        event.ignore()


class NoWheelDoubleSpinBox(QDoubleSpinBox):
    """QDoubleSpinBox that ignores wheel events so parent scroll areas scroll smoothly."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def wheelEvent(self, event) -> None:  # noqa: N802
        event.ignore()


class PaletteCheckBox(QCheckBox):
    """Check box with a palette-derived indicator and keyboard focus ring."""

    def __init__(
        self,
        text: str,
        palette: theme.Palette,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(text, parent)
        self._indicator_palette = palette

    def paintEvent(self, event) -> None:  # noqa: N802
        option = QStyleOptionButton()
        self.initStyleOption(option)
        painter = QPainter(self)
        label_option = QStyleOptionButton(option)
        label_option.rect = self.style().subElementRect(
            QStyle.SubElement.SE_CheckBoxContents,
            option,
            self,
        )
        self.style().drawControl(
            QStyle.ControlElement.CE_CheckBoxLabel,
            label_option,
            painter,
            self,
        )

        indicator = self.style().subElementRect(
            QStyle.SubElement.SE_CheckBoxIndicator,
            option,
            self,
        )
        ring_rect = indicator.adjusted(0, 0, -1, -1)
        box_rect = indicator.adjusted(2, 2, -2, -2)
        checked = self.isChecked()

        if self.hasFocus():
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            painter.setPen(QPen(self._indicator_palette.ring, 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(ring_rect)

        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        fill = self._indicator_palette.accent if checked else self._indicator_palette.control
        border = (
            self._indicator_palette.accent if checked else self._indicator_palette.border_strong
        )
        painter.setPen(QPen(border, 1))
        painter.setBrush(fill)
        painter.drawRoundedRect(box_rect, theme.corner(2.0), theme.corner(2.0))

        if checked:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(
                QPen(
                    self._indicator_palette.control_text,
                    1.8,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
            )
            left = float(box_rect.left())
            top = float(box_rect.top())
            painter.drawLine(
                QPointF(left + 2.0, top + 5.0),
                QPointF(left + 4.2, top + 7.2),
            )
            painter.drawLine(
                QPointF(left + 4.2, top + 7.2),
                QPointF(left + 8.2, top + 2.8),
            )
        painter.end()


class InfoBadge(QLabel):
    """Compact circular '?' badge that displays a mouseover explanation tooltip."""

    def __init__(self, tooltip: str, parent: QWidget | None = None) -> None:
        super().__init__("?", parent)
        self.setObjectName("infoBadge")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setCursor(Qt.CursorShape.WhatsThisCursor)
        self.setToolTip(tooltip)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._fit_badge_size()

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() in {QEvent.Type.FontChange, QEvent.Type.StyleChange}:
            self._fit_badge_size()

    def _fit_badge_size(self) -> None:
        side = max(18, self.fontMetrics().height() + 4)
        self.setFixedSize(QSize(side, side))


class HotkeyRecorderRow(QWidget):
    """Line edit paired with a 'Record key' toggle that captures shortcuts and single keys."""

    def __init__(
        self,
        initial: str,
        *,
        record_label: str,
        recording_label: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._record_label = record_label
        self._recording_label = recording_label
        self._recording = False

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.edit = QLineEdit(initial, self)
        self.record_button = QPushButton(record_label, self)
        self.record_button.setCheckable(True)
        self.record_button.clicked.connect(self._toggle_recording)
        self.edit.installEventFilter(self)
        self.record_button.installEventFilter(self)
        row.addWidget(self.edit, 1)
        row.addWidget(self.record_button)

    @property
    def is_recording(self) -> bool:
        return self._recording

    def text(self) -> str:
        return self.edit.text().strip()

    def setText(self, value: str) -> None:  # noqa: N802
        self.edit.setText(value)

    def stop_recording(self) -> None:
        if not self._recording:
            return
        self._recording = False
        self.record_button.setChecked(False)
        self.record_button.setText(self._record_label)

    def _toggle_recording(self, checked: bool) -> None:
        self._recording = bool(checked)
        if self._recording:
            self.record_button.setText(self._recording_label)
            self.record_button.setFocus(Qt.FocusReason.OtherFocusReason)
        else:
            self.record_button.setText(self._record_label)

    def eventFilter(self, obj, event: QEvent) -> bool:  # noqa: N802
        if self._recording and event.type() == QEvent.Type.KeyPress:
            key_event = event
            if isinstance(key_event, QKeyEvent):
                key = int(key_event.key())
                if key == int(Qt.Key.Key_Escape):
                    self.stop_recording()
                    return True
                captured = qt_key_event_to_hotkey(key, key_event.modifiers())
                if captured is not None:
                    self.edit.setText(captured)
                    self.stop_recording()
                return True
        if self._recording and event.type() == QEvent.Type.FocusOut and obj is self.record_button:
            self.stop_recording()
        return super().eventFilter(obj, event)
