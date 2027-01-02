# ruff: noqa: E501
"""Follow-ups repeat the last instant command inside a short window."""

import pytest

from localdive.agent import followup
from localdive.agent.commands import Command
from localdive.agent.route import route as route_request
from localdive.events import EventBus

SCROLL = [Command("scroll", direction="down", amount=5)]


@pytest.fixture(autouse=True)
def clean_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(followup, "_last", None)
    monkeypatch.setattr(followup, "_last_at", 0.0)


def _fresh(monkeypatch: pytest.MonkeyPatch, commands: list[Command] | None = None) -> None:
    monkeypatch.setattr(followup.time, "monotonic", lambda: 1000.0)
    followup.remember(commands or SCROLL)


def test_followups_repeat_the_last_command(monkeypatch: pytest.MonkeyPatch) -> None:
    _fresh(monkeypatch)
    for phrase in (
        "more",
        "a little more",
        "a little bit more",
        "some more",
        "again",
        "one more",
        "repeat that",
        "noch mehr",
        "nochmal",
        "wieder",
        "wiederhol das",
        "etwas mehr",
        "encore",
        "un poco más",
        "otra vez",
        "ancora",
        "di nuovo",
        "mais um",
        "de novo",
        "biraz daha",
        "tekrar",
        "もっと",
        "もう一度",
        "再来一点",
        "再多一点",
        "重复一次",
        "مرة أخرى",
        "المزيد",
        "كرر ذلك",
        "और",
        "थोड़ा और",
        "थोड़ा और।",
        "एक बार और",
        "फिर से",
        "दोबारा",
        "दोहराओ",
        "আরও",
        "আরেকটু",
        "আরেকটু।",
        "আরেকবার",
        "আবার",
        "আবার করো",
        "zaidi",
        "kidogo zaidi",
        "tena",
        "mara moja zaidi",
        "rudia",
        "rudia hiyo",
    ):
        assert followup.follow_up(phrase) == SCROLL, phrase


def test_the_memory_expires_with_the_window(monkeypatch: pytest.MonkeyPatch) -> None:
    _fresh(monkeypatch)
    monkeypatch.setattr(followup.time, "monotonic", lambda: 1000.0 + followup.WINDOW + 0.1)
    assert followup.follow_up("more") is None


def test_any_other_request_drops_the_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    _fresh(monkeypatch)
    assert followup.follow_up("scroll to the bottom") is None
    assert followup.follow_up("more") is None


def test_a_new_command_replaces_the_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    _fresh(monkeypatch)
    followup.remember([Command("click", "OK")])
    assert followup.follow_up("again") == [Command("click", "OK")]


def test_followups_need_a_finished_command(monkeypatch: pytest.MonkeyPatch) -> None:
    assert followup.follow_up("more") is None


class NoDecider:
    def decide(self, *args: object, **kwargs: object) -> None:
        raise AssertionError("the instant path must decide alone")


@pytest.mark.parametrize("phrase", ["a little more", "थोड़ा और", "আরেকটু", "kidogo zaidi"])
def test_a_followup_routes_without_a_model(monkeypatch: pytest.MonkeyPatch, phrase: str) -> None:
    _fresh(monkeypatch)
    assert route_request(phrase, "", NoDecider(), EventBus()) == "act"


def test_a_followup_of_a_point_stays_a_show(monkeypatch: pytest.MonkeyPatch) -> None:
    _fresh(monkeypatch, [Command("point", "Save")])
    assert route_request("again", "", NoDecider(), EventBus()) == "show"
