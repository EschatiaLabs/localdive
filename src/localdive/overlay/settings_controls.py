"""Shared controls for the overlay settings dialogs."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QLabel,
    QStyle,
    QStyleOptionButton,
    QWidget,
)

from localdive.overlay import theme

_QT_WIDGET_SIZE_MAX = (1 << 24) - 1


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
            height = layout.totalHeightForWidth(self.width())
            if height >= 0 and (self.minimumHeight() != height or self.maximumHeight() != height):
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
    """QComboBox with a crisp theme-matched dropdown chevron."""

    def __init__(self, chevron_color: QColor, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._chevron_color = QColor(chevron_color)
        self._fitting_minimum_height = False
        self._update_direction_property()
        self._fit_minimum_height()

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
        painter.drawRoundedRect(box_rect, 2.0, 2.0)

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
