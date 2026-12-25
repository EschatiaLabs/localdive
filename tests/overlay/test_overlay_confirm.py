import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QStyle

from localdive.overlay.confirm import ConfirmCard, InlineConfirm, spoken_answer


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("yes", True),
        ("Yes.", True),
        ("yeah do it", True),
        ("go ahead", True),
        ("allow it", True),
        ("yes please", True),
        ("you sure?", None),
        ("are you sure", None),
        ("really", None),
        ("should I send it", None),
        ("do you want me to", None),
        ("is that right", None),
        ("sure", None),
        ("ok", None),
        ("okay go", None),
        ("go", None),
        ("no", False),
        ("cancel that", False),
        ("no yes", False),
        ("yes stop", False),
        ("yes but wait", False),
        ("send it?", None),
        ("yes?", None),
        ("no?", False),
        ("are you sure, no", False),
        ("don\u2019t", False),
        ("", None),
        ("   ", None),
        ("what time is it", None),
        ("well I think that yes is what I would say here", None),
    ],
)
def test_spoken_answer(text: str, expected: bool | None) -> None:
    # Cases follow the voice verdict cases in OnlyTerp/TerpPilot (Apache-2.0).
    assert spoken_answer(text) is expected


def test_a_typed_y_or_n_still_answers_the_standalone_card(qapp) -> None:
    allowed = ConfirmCard("Send?", timeout=5.0)
    allowed.show_card()
    QTest.keyClick(allowed, Qt.Key.Key_Y)
    assert allowed.result is True

    denied = ConfirmCard("Send?", timeout=5.0)
    denied.show_card()
    QTest.keyClick(denied, Qt.Key.Key_N)
    assert denied.result is False


def test_inline_confirm_supports_arbitrary_options(qapp) -> None:
    widget = InlineConfirm("r1", "Choose a destination", ["Desktop", "Documents"])
    answers: list[tuple[str, str]] = []
    widget.answered.connect(lambda response_id, choice: answers.append((response_id, choice)))

    widget.buttons[1].click()

    assert answers == [("r1", "Documents")]


def test_inline_confirm_localizes_standard_options_and_keeps_canonical_values(qapp) -> None:
    widget = InlineConfirm("r1", "Gönderilsin mi?", ["Allow", "Deny"], locale="tr")
    answers: list[tuple[str, str]] = []
    widget.answered.connect(lambda response_id, choice: answers.append((response_id, choice)))

    assert [button.text() for button in widget.buttons] == ["İzin ver", "Reddet"]
    assert widget.accessibleName() == "Onay isteği"
    assert widget.buttons[0].accessibleName() == "İzin ver"
    widget.buttons[0].click()

    assert answers == [("r1", "Allow")]


def test_arabic_confirm_mirrors_prompt_and_standard_options(qapp) -> None:
    widget = InlineConfirm("r1", "هل تريد المتابعة؟", ["Allow", "Deny"], locale="ar")
    prompt = widget.findChild(QLabel, "confirmPrompt")

    assert widget.layoutDirection() is Qt.LayoutDirection.RightToLeft
    assert prompt is not None
    assert QStyle.visualAlignment(
        prompt.layoutDirection(), prompt.alignment()
    ) & Qt.AlignmentFlag.AlignRight
    assert [button.text() for button in widget.buttons] == ["السماح", "رفض"]


def test_inline_confirm_keyboard_defaults_to_first_and_last_option(qapp) -> None:
    allowed = InlineConfirm("r1", "Send?", ["Allow", "Deny"])
    answers: list[tuple[str, str]] = []
    allowed.answered.connect(lambda response_id, choice: answers.append((response_id, choice)))
    QTest.keyClick(allowed, Qt.Key.Key_Return)

    denied = InlineConfirm("r2", "Delete?", ["Allow", "Deny"])
    denied.answered.connect(lambda response_id, choice: answers.append((response_id, choice)))
    QTest.keyClick(denied, Qt.Key.Key_Escape)

    assert answers == [("r1", "Allow"), ("r2", "Deny")]


def test_standalone_confirm_keeps_allow_deny_and_timeout_behavior(qapp, pump) -> None:
    allowed = ConfirmCard("Send?", timeout=5.0)
    allowed.show_card()
    QTest.keyClick(allowed, Qt.Key.Key_Return)
    assert allowed.result is True

    timed_out = ConfirmCard("Send?", timeout=0.1)
    timed_out.show_card()
    pump(0.3)
    assert timed_out.result is False


def _synthetic_key(widget, key: Qt.Key) -> None:
    """A key sent from inside the program. A real key press arrives spontaneous."""
    event = QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier)
    assert not event.spontaneous()
    QApplication.sendEvent(widget, event)


def test_a_key_sent_by_the_program_never_answers_the_inline_question(qapp) -> None:
    widget = InlineConfirm("r1", "Send?", ["Allow", "Deny"])
    answers: list[tuple[str, str]] = []
    widget.answered.connect(lambda response_id, choice: answers.append((response_id, choice)))

    _synthetic_key(widget, Qt.Key.Key_Return)
    _synthetic_key(widget, Qt.Key.Key_Escape)
    assert answers == [] and not widget.resolved

    QTest.keyClick(widget, Qt.Key.Key_Return)
    assert answers == [("r1", "Allow")]


def test_a_click_sent_by_the_program_never_answers_the_inline_question(qapp) -> None:
    widget = InlineConfirm("r1", "Send?", ["Allow", "Deny"])
    widget.show()
    answers: list[tuple[str, str]] = []
    widget.answered.connect(lambda response_id, choice: answers.append((response_id, choice)))
    button = widget.buttons[0]
    center = button.rect().center()

    for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
        event = QMouseEvent(
            kind,
            QPointF(center),
            QPointF(button.mapToGlobal(center)),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        assert not event.spontaneous()
        QApplication.sendEvent(button, event)
    assert answers == [] and not widget.resolved

    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert answers == [("r1", "Allow")]


def test_a_key_sent_by_the_program_never_answers_the_standalone_card(qapp) -> None:
    card = ConfirmCard("Send?", timeout=5.0)
    card.show_card()

    _synthetic_key(card, Qt.Key.Key_Return)
    _synthetic_key(card, Qt.Key.Key_Y)

    assert card.result is None and not card.resolved
