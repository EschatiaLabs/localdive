"""The words for controls: how a description is read, compared and looked up."""

import pytest

from localdive.a11y.types import Element
from localdive.agent.targets import (
    Reading,
    clean,
    close,
    ends_with_kind,
    exact,
    fold,
    nearest_names,
    place_of,
    readings,
    same_name,
    sides,
    split_kind,
    window_named,
)
from localdive.perception.windows import Window


def controls(*names: str) -> tuple[Element, ...]:
    """Controls from "role name", one under the other."""
    pairs = [text.split(" ", 1) for text in names]
    return tuple(
        Element(number, role, name, None, (0, 40 * number, 100, 30))
        for number, (role, name) in enumerate(pairs)
    )


def found(description: str, *names: str) -> list[str]:
    for reading in readings(description):
        if matches := exact(reading, controls(*names)):
            return [element.name for element in matches]
    return []


@pytest.mark.parametrize(
    ("text", "plain"),
    [
        ("İPTAL ılık", "iptal ilik"),
        ("Größe ändern", "große andern"),
        ("Configurações", "configuracoes"),
        ("삭제 게시판", "삭제 게시판"),
        ("すべて削除", "すべて削除"),
        ("हटाएं", "हटाएं"),
    ],
)
def test_fold_keeps_the_length_and_every_other_script(text: str, plain: str) -> None:
    assert fold(text) == plain
    assert len(fold(text)) == len(text)


@pytest.mark.parametrize(
    ("description", "name", "kind"),
    [
        ("Back button", "Back", "button"),
        ("button Back", "Back", "button"),
        ("Geri düğmesi", "Geri", "button"),
        ("Dark mode checkbox", "Dark mode", "checkbox"),
        ("search box", "search", "box"),
        ("Export", "Export", ""),
        ("button that says Save", "Save", "button"),
        ("button called Save", "Save", "button"),
    ],
)
def test_the_kind_of_a_control_is_no_part_of_its_name(
    description: str, name: str, kind: str
) -> None:
    assert split_kind(description) == (name, kind)


def test_coordinates_that_a_model_adds_are_dropped() -> None:
    assert clean("Back button at (75, 137)") == "Back button"
    assert clean("Back button") == "Back button"


@pytest.mark.parametrize(
    ("description", "names"),
    [
        ("the Back button", ["Back"]),
        ("the big red Delete button", ["Delete"]),
        ("the Save button at the bottom", ["Save"]),
        ("the Save button next to Cancel", ["Save"]),
        ("the number 7", ["7"]),
        ("Export button", []),
    ],
)
def test_a_description_finds_the_control_by_its_exact_name(
    description: str, names: list[str]
) -> None:
    window = ("button Back", "button Delete", "button Save", "button Cancel", "button 7")
    assert found(description, *window) == names


def test_a_close_name_is_only_for_the_last_look() -> None:
    window = controls("button Send message", "button Settings")
    assert [element.name for element in close("Send", window)] == ["Send message"]
    assert close("Export", window) == []
    assert nearest_names("Setting", window)[0] == "Settings"


@pytest.mark.parametrize(
    ("place", "wanted"),
    [
        ("at the top right", {"top", "right"}),
        ("in the lower left corner", {"bottom", "left"}),
        ("unten links", {"bottom", "left"}),
        ("arriba a la derecha", {"top", "right"}),
        ("en haut à gauche", {"top", "left"}),
        ("next to Cancel", set()),
        ("on the calculator", set()),
    ],
)
def test_a_side_of_the_window_is_understood(place: str, wanted: set[str]) -> None:
    assert sides(place_of(Reading("Save", place=place))) == wanted


@pytest.mark.parametrize(
    ("name", "title"),
    [
        ("calculator", "Rechner"),
        ("hesap makinesi", "Calculator"),
        ("notepad", "notes.txt - Notepad"),
        ("text editor", "notes.txt - Mousepad"),
        ("browser", "Example Domain - Mozilla Firefox"),
        ("Practice App", "Practice App"),
        ("terminal", "~ - Alacritty"),
    ],
)
def test_a_window_is_found_by_its_title_and_by_what_it_is(name: str, title: str) -> None:
    others = [Window(1, "Inbox"), Window(2, title), Window(3, "Music")]
    assert window_named(name, others) == others[1]


def test_no_window_is_better_than_a_wrong_one() -> None:
    assert window_named("Export", [Window(1, "Inbox"), Window(2, "Music")]) is None
    assert window_named("calculator", [Window(1, "Notes on my calculator project")]) != Window(2)


def test_the_place_is_kept_for_choosing_between_two() -> None:
    reading = next(r for r in readings("Save button next to Cancel") if r.place)
    assert (reading.name, reading.kind) == ("Save", "button")
    assert place_of(reading) == "Cancel"


def test_arabic_control_names() -> None:
    assert split_kind("زر حفظ") == ("حفظ", "button")
    assert same_name("حفظ", "Save")
    assert same_name("الإعدادات", "Settings")
    assert not same_name("حفظ", "إلغاء")


def test_hindi_bengali_swahili_control_names() -> None:
    assert split_kind("सेव बटन") == ("सेव", "button")
    assert same_name("सेटिंग", "Settings")
    assert same_name("सेव", "Save")
    assert split_kind("সেভ বাটন") == ("সেভ", "button")
    assert same_name("সেটিংস", "Settings")
    assert same_name("সেভ", "Save")
    assert split_kind("kitufe cha Hifadhi") == ("Hifadhi", "button")
    assert same_name("Mipangilio", "Settings")
    assert same_name("Hifadhi", "Save")


@pytest.mark.parametrize(
    ("description", "wanted"),
    [
        ("the Save button", True),
        ("the Save button of the form", True),
        ("the Save button on the form", True),
        ("the Save button for the form", True),
        ("the second Edit link of the toolbar", True),
        ("the button on the form", True),
        ("the button of the form", False),
        ("the list of districts", False),
        ("the table of contents", False),
        ("the box of chocolates", False),
        ("the field of study", False),
        ("the population of the Metropolitan Province", False),
        ("the second largest city", False),
        ("the box office", False),
    ],
)
def test_a_named_kind_counts_before_an_of_place_and_a_nameless_one_does_not(
    description: str, wanted: bool
) -> None:
    assert ends_with_kind(description) is wanted
