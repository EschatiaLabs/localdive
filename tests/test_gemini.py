from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from PIL import Image

from localdive import doctor
from localdive.config import hosted_config, resolve_model
from localdive.decide import make_decider
from localdive.decide.gemini import GeminiDecider
from localdive.decide.types import UNKNOWN, Question
from localdive.providers import ProviderError, make_brain

KEY = "gemini-test-key"
ROOT = "https://generativelanguage.googleapis.com/v1beta"
ACTION = {"action": Question("choice", {"click:1": "click Save", "click:2": "click Cancel"})}


@pytest.fixture(autouse=True)
def _key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", KEY)


class Google:
    """Answers requests in order and keeps them."""

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answers.pop(0)

    def body(self, index: int = -1) -> dict[str, Any]:
        return json.loads(self.requests[index].content)


def _error(status: int, message: str) -> httpx.Response:
    # The OpenAI-compatible address of Google wraps the error in a list.
    return httpx.Response(status, json=[{"error": {"code": status, "message": message}}])


def _chat(content: str = "ok") -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def _answers(**answers: dict[str, Any]) -> httpx.Response:
    return httpx.Response(200, json={"answers": answers, "usage": {}})


def _decider(google: Google) -> GeminiDecider:
    settings = resolve_model(hosted_config("gemini"), "decider")
    decider = make_decider(settings, transport=httpx.MockTransport(google))
    assert isinstance(decider, GeminiDecider)
    return decider


def _brain(google: Google, **changes: Any) -> Any:
    settings = {**resolve_model(hosted_config("gemini"), "brain"), **changes}
    return make_brain(settings, transport=httpx.MockTransport(google))


def test_choice_goes_to_the_decisions_api_with_the_shared_address_and_key() -> None:
    table = {"A": 0.9, "B": 0.08, "C": 0.02}
    google = Google(_answers(q0={"type": "choice", "choice": "A", "probabilities": table}))

    decision = _decider(google).decide(
        {"goal": "Save the file"}, ACTION, image=Image.new("RGB", (8, 8))
    )

    request = google.requests[0]
    assert str(request.url) == f"{ROOT}/decisions"
    assert request.headers["x-goog-api-key"] == KEY
    assert "authorization" not in request.headers
    body = google.body()
    assert body["model"] == "gemini-decision-2"
    assert isinstance(body["input"], str) and "Save the file" in body["input"]
    question = body["questions"]["q0"]
    assert question["type"] == "choice"
    assert "action" in question["instructions"]
    assert question["criteria"]["A"] == "click:1: click Save"
    assert list(question["criteria"]) == ["A", "B", "C"]
    field = decision.fields["action"]
    assert field.value == "click:1"
    assert field.confidence == pytest.approx(0.9)
    assert field.probs[UNKNOWN] == pytest.approx(0.02)
    assert decision.calibrated


def test_yes_or_no_and_choice_share_one_request() -> None:
    google = Google(
        _answers(
            q0={"type": "noul", "noul": 0.2},
            q1={"type": "choice", "probabilities": {"A": 0.3, "B": 0.7}},
        )
    )
    questions = {"goal_complete": Question("noul"), **ACTION}

    decision = _decider(google).decide({"goal": "Save"}, questions)

    assert len(google.requests) == 1
    assert google.body()["questions"]["q0"]["instructions"].startswith("Goal complete?")
    assert "criteria" not in google.body()["questions"]["q0"]
    assert decision.fields["goal_complete"].value == "no"
    assert decision.fields["goal_complete"].confidence == pytest.approx(0.8)
    assert decision.fields["action"].value == "click:2"


@pytest.mark.parametrize(
    "answer",
    [
        {},
        {"probabilities": {}},
        {"probabilities": {"A": "high"}},
        {"probabilities": {"A": True}},
        {"probabilities": [1]},
        None,
    ],
)
def test_an_answer_without_probabilities_is_an_error(answer: Any) -> None:
    google = Google(httpx.Response(200, json={"answers": {"q0": answer}}))
    with pytest.raises(ProviderError) as error:
        _decider(google).decide({}, ACTION)
    assert error.value.kind == "invalid"


def test_a_missing_answer_is_an_error() -> None:
    with pytest.raises(ProviderError) as error:
        _decider(Google(httpx.Response(200, json={}))).decide({}, ACTION)
    assert error.value.kind == "invalid"


def test_the_decision_model_cannot_be_another_role() -> None:
    with pytest.raises(ProviderError, match="only makes decisions"):
        _brain(Google(), model="gemini-decision-2")


def test_gemini_is_asked_for_the_least_thinking() -> None:
    google = Google(_chat(), _chat())
    assert _brain(google).step([{"role": "user", "content": "Hi"}], []).content == "ok"
    assert str(google.requests[0].url) == f"{ROOT}/openai/chat/completions"
    for index in (0, 1):
        assert google.body(index)["reasoning_effort"] == "minimal"
        assert "enable_thinking" not in google.body(index)
        assert "chat_template_kwargs" not in google.body(index)


def test_a_model_without_that_thinking_level_uses_its_own_default() -> None:
    google = Google(_error(400, "Thinking level MINIMAL is not supported."), _chat(), _chat())
    brain = _brain(google, model="gemini-3.8-flash")
    assert brain.step([{"role": "user", "content": "Hi"}], []).content == "ok"
    assert "reasoning_effort" not in google.body(1)
    assert "reasoning_effort" not in google.body(2)


def test_a_gemini_chat_model_without_logprobs_can_still_decide() -> None:
    refused = _error(400, "Logprobs is not enabled for this model")
    google = Google(_chat(), refused, _chat('{"answer": "A"}'), _chat('{"answer": "C"}'))
    settings = {
        **resolve_model(hosted_config("gemini"), "decider"),
        "model": "gemini-3.5-flash-lite",
    }
    decider = make_decider(settings, transport=httpx.MockTransport(google))
    question = {"action": Question("choice", {"a": "x", "b": "y", "c": "z"}, abstain=False)}
    # The refusal is dropped and the request sent again, then the answers are counted.
    google.answers.insert(2, _chat())
    assert decider.decide({}, question).fields["action"].value == "a"
    assert "logprobs" not in google.body(2)


@pytest.mark.parametrize(
    ("status", "message", "said", "fix"),
    [
        (400, "API key not valid. Please pass a valid API key.", "rejected the API key", "Check"),
        (400, "Please pass a valid API key", "rejected the API key", "Check"),
        (400, "Missing or invalid Authorization header.", "rejected the API key", "Check"),
        (402, "Your prepayment credits are depleted.", "no credit left", "Add credit"),
        (429, "You exceeded your current quota.\nMore text", "reached a limit", "Wait a minute"),
    ],
)
def test_key_and_quota_errors_say_what_to_do(
    status: int, message: str, said: str, fix: str
) -> None:
    with pytest.raises(ProviderError, match=said) as error:
        _brain(Google(_error(status, message))).load()
    assert fix in error.value.fix
    assert "\n" not in str(error.value)
    assert KEY not in str(error.value)


def test_ping_uses_the_decisions_api(monkeypatch: pytest.MonkeyPatch) -> None:
    google = Google(_answers(q0={"noul": 1.0}))
    monkeypatch.setattr(doctor, "make_decider", lambda _settings: _decider(google))
    settings = resolve_model(hosted_config("gemini"), "decider")
    assert doctor._ping(settings, "decider", "Ping").status == "ok"
    assert google.requests[0].url.path.endswith("/decisions")
