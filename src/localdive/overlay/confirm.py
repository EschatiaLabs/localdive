"""Inline and standalone confirmation controls for risky actions."""

from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QEventLoop, QObject, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QGuiApplication, QKeyEvent, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from localdive.overlay import strings, theme
from localdive.overlay.theme import CARD_RADIUS, FONT_PX, Palette, font
from localdive.voice.commands import yes_or_no

DEFAULT_TIMEOUT = 15.0
#: The card takes the focus as it appears, so the next key of a person typing in another app
#: lands on it. Nothing allows the card until it has held the focus this long.
ARM_SECONDS = 0.8
TICK_MS = 100
MAX_PROMPT_WIDTH = 430


def spoken_answer(text: str) -> bool | None:
    """Classify a short spoken confirmation. None means ask again.

    The rules live in voice.commands so that the live session and this card agree.
    """
    return yes_or_no(text)


# Input that a person made arrives from the window system and is spontaneous. An event that
# the program built itself, with sendEvent or postEvent, never answers a question.
_INPUT_EVENTS = frozenset(
    {
        QEvent.Type.KeyPress,
        QEvent.Type.KeyRelease,
        QEvent.Type.MouseButtonPress,
        QEvent.Type.MouseButtonRelease,
        QEvent.Type.MouseButtonDblClick,
    }
)


_ALLOW_KEYS = frozenset({Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space, Qt.Key.Key_Y})
_now = time.monotonic


def _color(color) -> str:
    return f"rgba({color.red()},{color.green()},{color.blue()},{color.alpha()})"


class _PromptLabel(QLabel):
    """A wrapping label that asks for the height it needs at its maximum width."""

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        # The layout asks with the full width of the card, also when the label stays narrower.
        return super().heightForWidth(min(width, self.maximumWidth()))


class InlineConfirm(QWidget):
    """A keyboard-accessible confirmation embedded in the reply card."""

    answered = Signal(str, str)

    def __init__(
        self,
        response_id: str,
        prompt: str,
        options: list[str],
        *,
        palette: Palette | None = None,
        locale: str = strings.DEFAULT_LOCALE,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._locale = strings.resolve_locale(locale)
        direction = strings.layout_direction(self._locale)
        self.setLayoutDirection(direction)
        self.response_id = response_id
        self.prompt = prompt
        self.options = options or ["Allow", "Deny"]
        self.buttons: list[QPushButton] = []
        self.resolved = False
        self._p = palette or Palette.system()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(strings.text(self._locale, "confirm_request_accessible"))

        label = _PromptLabel(prompt, self)
        label.setObjectName("confirmPrompt")
        label.setWordWrap(True)
        label.setMaximumWidth(MAX_PROMPT_WIDTH)
        label.setAlignment(
            Qt.AlignmentFlag.AlignLeading | Qt.AlignmentFlag.AlignVCenter
        )
        label.setAccessibleName(strings.text(self._locale, "confirm_prompt_accessible"))

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(8)
        for index, option in enumerate(self.options):
            display_option = self._display_option(option)
            button = QPushButton(display_option, self)
            button.setObjectName("confirmPrimary" if index == 0 else "confirmSecondary")
            button.setAccessibleName(display_option)
            button.clicked.connect(lambda checked=False, value=option: self.choose(value))
            button.installEventFilter(self)
            self.buttons.append(button)
            buttons.addWidget(button)
        buttons.addStretch(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(9)
        layout.addWidget(label)
        layout.addLayout(buttons)
        self._apply_styles()

    def _display_option(self, option: str) -> str:
        key = {"allow": "allow", "deny": "deny"}.get(option.casefold())
        return strings.text(self._locale, key) if key is not None else option

    def choose(self, choice: str) -> None:
        if self.resolved:
            return
        self.resolved = True
        self.answered.emit(self.response_id, choice)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        return event.type() in _INPUT_EVENTS and not event.spontaneous()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if not event.spontaneous():
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.choose(self.options[0])
            return
        if event.key() == Qt.Key.Key_Escape:
            self.choose(self.options[-1])
            return
        super().keyPressEvent(event)

    def _apply_styles(self) -> None:
        p = self._p
        self.setStyleSheet(theme.stylesheet(
            f"""
            QLabel#confirmPrompt {{ color: {_color(p.text)}; background: transparent; }}
            QPushButton {{
                border: 1px solid {_color(p.border_strong)};
                border-radius: {theme.CONTROL_RADIUS}px;
                padding: 6px 14px;
                color: {_color(p.text)};
                background: {_color(p.control)};
            }}
            QPushButton:hover {{ background: {_color(p.control_hover)}; }}
            QPushButton:focus {{ border-color: {_color(p.accent)}; }}
            QPushButton#confirmPrimary {{
                color: {_color(p.control_text)};
                background: {_color(p.control_active)};
                border-color: transparent;
                font-weight: 600;
            }}
            """
        ))


class ConfirmCard(QWidget):
    """Standalone fallback. Enter allows, Escape denies, and timeout denies.

    Keys and clicks allow only once the card has held the focus for arm seconds, and a key held
    down never allows. A no counts at once.
    """

    finished = Signal(bool)

    def __init__(
        self,
        prompt: str,
        *,
        timeout: float = DEFAULT_TIMEOUT,
        arm: float = ARM_SECONDS,
        palette: Palette | None = None,
        locale: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._arm = arm
        # Clicks wait from the moment the card appears, keys also each time it gets the focus.
        self._clicks_at = self._keys_at = _now() + arm
        self._p = palette or Palette.system()
        self._locale = strings.resolve_locale(locale or strings.system_locale())
        self.setLayoutDirection(strings.layout_direction(self._locale))
        self.prompt = prompt
        self.timeout = timeout
        self.result: bool | None = None
        self.resolved = False
        self._remaining = timeout
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setWindowTitle(strings.PRODUCT_NAME)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFont(font(FONT_PX))

        self._inline = InlineConfirm(
            "standalone",
            prompt,
            ["Allow", "Deny"],
            palette=self._p,
            locale=self._locale,
            parent=self,
        )
        self._inline.answered.connect(self._answered)
        self._allow, self._deny = self._inline.buttons
        for widget in (self._inline, self._allow):
            widget.installEventFilter(self)
        self._label = self._inline.findChild(QLabel, "confirmPrompt")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.addWidget(self._inline)
        self._timer = QTimer(self)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self._tick)
        self.adjustSize()

    @property
    def remaining(self) -> float:
        return self._remaining

    def show_card(self) -> None:
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        self.adjustSize()
        if screen is not None:
            geometry = screen.availableGeometry()
            self.move(
                geometry.x() + (geometry.width() - self.width()) // 2,
                geometry.y() + (geometry.height() - self.height()) // 3,
            )
        self._clicks_at = self._keys_at = _now() + self._arm
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        if self.timeout > 0:
            self._timer.start()

    def _armed(self, *, keys: bool) -> bool:
        return _now() >= (self._keys_at if keys else self._clicks_at)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """Until the card is armed, the Allow button and the Enter key of the question wait."""
        if isinstance(event, QKeyEvent) and event.type() == QEvent.Type.KeyPress:
            allows = event.key() in _ALLOW_KEYS
            return allows and (event.isAutoRepeat() or not self._armed(keys=True))
        return watched is self._allow and event.type() in _INPUT_EVENTS and not self._armed(
            keys=False
        )

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.WindowActivate:
            self._keys_at = _now() + self._arm
        return super().event(event)

    def allow(self) -> None:
        self._finish(True)

    def deny(self) -> None:
        self._finish(False)

    def answer(self, text: str) -> bool:
        verdict = spoken_answer(text)
        if verdict is None:
            return False
        self._finish(verdict)
        return True

    def _answered(self, response_id: str, choice: str) -> None:
        allowed = choice == self._inline.options[0]
        if allowed and not self._armed(keys=False):
            self._inline.resolved = False
            return
        self._finish(allowed)

    def _finish(self, result: bool) -> None:
        if self.resolved:
            return
        self.resolved = True
        self.result = result
        self._timer.stop()
        self.hide()
        self.finished.emit(result)

    def _tick(self) -> None:
        self._remaining = max(0.0, self._remaining - TICK_MS / 1000.0)
        self.update()
        if self._remaining <= 0:
            self.deny()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if not event.spontaneous():
            return
        allows = event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) or event.text().lower() == "y"
        if allows and (event.isAutoRepeat() or not self._armed(keys=True)):
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.allow()
        elif event.key() == Qt.Key.Key_Escape:
            self.deny()
        elif event.text().lower() in ("y", "n"):
            self._finish(event.text().lower() == "y")
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802
        if not self.resolved:
            self.deny()
        super().closeEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        body = QRect(10, 10, self.width() - 20, self.height() - 20)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme.draw_shadow(painter, body, CARD_RADIUS, self._p.shadow)
        theme.draw_glass(painter, body, CARD_RADIUS, self._p.panel, self._p.border)
        if self.timeout > 0:
            ratio = max(0.0, min(1.0, self._remaining / self.timeout))
            width = (body.width() - 16.0) * ratio
            x = body.left() + 8.0
            if self.layoutDirection() is Qt.LayoutDirection.RightToLeft:
                x = body.right() - 8.0 - width
            bar = QRectF(x, body.bottom() - 5.0, width, 3.0)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self._p.accent if ratio > 0.25 else self._p.error)
            painter.drawRoundedRect(bar, theme.corner(1.5), theme.corner(1.5))


def ask_confirm(
    prompt: str, *, timeout: float = DEFAULT_TIMEOUT, parent: QWidget | None = None
) -> bool:
    """Show a standalone confirmation and block its GUI thread until resolved."""
    card = ConfirmCard(prompt, timeout=timeout, parent=parent)
    outcome: list[bool] = []
    card.finished.connect(outcome.append)
    card.show_card()
    if not card.resolved:
        loop = QEventLoop()
        card.finished.connect(loop.quit)
        loop.exec()
    card.deleteLater()
    return bool(outcome and outcome[0])
