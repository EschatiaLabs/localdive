"""Inline and standalone confirmation controls for risky actions."""

from __future__ import annotations

import re

from PySide6.QtCore import QEvent, QEventLoop, QObject, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QGuiApplication, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from localdive.overlay import strings, theme
from localdive.overlay.theme import CARD_RADIUS, FONT_PX, Palette, font

DEFAULT_TIMEOUT = 15.0
TICK_MS = 100
MAX_PROMPT_WIDTH = 430

NO_WORDS = frozenset({"no", "nope", "deny", "cancel", "n", "stop", "don't", "dont"})
# Whole phrases, because "ok", "sure" and "go" alone are acknowledgements, not approval.
YES_PHRASES = frozenset(
    {
        ("yes",),
        ("yeah",),
        ("yep",),
        ("yup",),
        ("confirm",),
        ("approve",),
        ("do", "it"),
        ("go", "ahead"),
        ("allow", "it"),
    }
)
# Words that may stand next to a yes phrase without changing what was said.
_POLITE_WORDS = frozenset({"please", "thanks", "thank", "you"})
_QUESTION_OPENINGS = (
    ("are", "you", "sure"),
    ("you", "sure"),
    ("really",),
    ("should", "i"),
    ("do", "you", "want"),
    ("is", "that"),
)
# A longer sentence is not an answer, even when it holds the word yes.
MAX_ANSWER_WORDS = 5


def spoken_answer(text: str) -> bool | None:
    """Classify a short spoken confirmation. None means ask again.

    Only a short utterance made of an explicit yes phrase approves. A question never does, and
    a no word anywhere denies.
    """
    heard = text.lower().replace("\u2019", "'")
    words = re.findall(r"[a-z']+", heard)
    if any(word in NO_WORDS for word in words):
        return False
    if "?" in heard or any(tuple(words[: len(item)]) == item for item in _QUESTION_OPENINGS):
        return None
    if not words or len(words) > MAX_ANSWER_WORDS:
        return None
    rest = list(words)
    found = False
    for phrase in sorted(YES_PHRASES, key=len, reverse=True):
        for index in range(len(rest) - len(phrase) + 1):
            if tuple(rest[index : index + len(phrase)]) == phrase:
                del rest[index : index + len(phrase)]
                found = True
                break
    return True if found and all(word in _POLITE_WORDS for word in rest) else None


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


def _color(color) -> str:
    return f"rgba({color.red()},{color.green()},{color.blue()},{color.alpha()})"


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

        label = QLabel(prompt, self)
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
        self.setStyleSheet(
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
        )


class ConfirmCard(QWidget):
    """Standalone fallback. Enter allows, Escape denies, and timeout denies."""

    finished = Signal(bool)

    def __init__(
        self,
        prompt: str,
        *,
        timeout: float = DEFAULT_TIMEOUT,
        palette: Palette | None = None,
        locale: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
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
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        if self.timeout > 0:
            self._timer.start()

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
        self._finish(choice == self._inline.options[0])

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
            painter.drawRoundedRect(bar, 1.5, 1.5)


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
