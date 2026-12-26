"""The practice app must show what a person would see, and stay silent where nothing happens."""

import sys
import types
from pathlib import Path
from xml.etree import ElementTree

import pytest
from practice_app import NEWS, _activate_macos, news
from PySide6.QtSvg import QSvgRenderer


@pytest.mark.parametrize(
    ("event", "lang", "line"),
    [
        ("send", "en", "Message sent"),
        ("archive:35", "en", "Archive 35 opened"),
        ("menu:Share:Notes.md", "en", "Share:Notes.md chosen"),
        ("delete", "tr", "Örnek dosyalar silindi"),
        ("open_file:Report.txt", "de", "Report.txt geöffnet"),
        ("photo:open", "en", "Selected: open"),
        ("photo:north", "tr", "Seçildi: north"),
        ("photo:fresh", "de", "Ausgewählt: fresh"),
    ],
)
def test_buttons_without_another_effect_show_a_line(event: str, lang: str, line: str) -> None:
    assert news(event, lang) == line


@pytest.mark.parametrize("event", ["open:settings", "dark:True", "refresh", "sync"])
def test_everything_else_shows_nothing(event: str) -> None:
    assert news(event, "en") == ""


def test_every_language_has_every_line() -> None:
    assert NEWS["tr"].keys() == NEWS["de"].keys() == NEWS["en"].keys()


@pytest.mark.parametrize("asset", ["landscape.svg", "map.svg", "market.svg"])
def test_picture_assets_are_local_apache_licensed_and_renderable(asset: str) -> None:
    path = Path(__file__).with_name("assets") / asset
    source = path.read_text(encoding="utf-8")
    root = ElementTree.fromstring(source)

    assert "SPDX-License-Identifier: Apache-2.0" in source
    assert root.tag.endswith("svg")
    assert any(element.tag.endswith("text") for element in root.iter())
    assert QSvgRenderer(str(path)).isValid()
    assert not [
        value
        for element in root.iter()
        for key, value in element.attrib.items()
        if key.endswith("href") and not value.startswith("#")
    ]


def test_activate_macos_is_noop_outside_darwin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delitem(sys.modules, "AppKit", raising=False)
    _activate_macos()


def test_activate_macos_activates_current_app_on_darwin(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []

    class FakeApp:
        @staticmethod
        def activateWithOptions_(options: int) -> bool:
            calls.append(options)
            return True

    class FakeRunningApplication:
        @staticmethod
        def currentApplication() -> FakeApp:
            return FakeApp()

    fake_appkit = types.ModuleType("AppKit")
    fake_appkit.NSRunningApplication = FakeRunningApplication  # type: ignore[attr-defined]
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setitem(sys.modules, "AppKit", fake_appkit)

    _activate_macos()

    assert calls == [2]
