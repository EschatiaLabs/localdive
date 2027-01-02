"""Connect Trace: the approval flow, the address it accepts and where the key is kept."""

from __future__ import annotations

import json
import sys
import threading
from collections.abc import Callable

import httpx
import pytest

from localdive import cli, config
from localdive.providers import make_brain, trace_engine

PENDING = {"device_code": "device-1", "user_code": "TULIP-42", "expires_in": 300, "interval": 0}
GRANTED = {"access_token": "issued-key", "base_url": "http://127.0.0.1:4100/v1"}


def gateway(
    *answers: tuple[int, dict[str, object]], seen: list[httpx.Request] | None = None
) -> httpx.MockTransport:
    left = list(answers)

    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        if request.url.path == "/oauth/device_authorization":
            return httpx.Response(200, json=PENDING)
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "gemma4:e4b"}]})
        status, body = left.pop(0)
        return httpx.Response(status, json=body)

    return httpx.MockTransport(handler)


@pytest.fixture(autouse=True)
def _running(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(config.TRACE_ENGINE_KEY_ENV, raising=False)
    monkeypatch.setattr(trace_engine, "_read_port", lambda: 4100)
    monkeypatch.setattr(trace_engine, "_open_app", lambda: False)


def test_approval_returns_the_address_key_and_models() -> None:
    seen: list[httpx.Request] = []
    codes: list[str] = []
    transport = gateway((400, {"error": "authorization_pending"}), (200, GRANTED), seen=seen)

    connection = trace_engine.connect(codes.append, threading.Event(), transport)

    assert connection == trace_engine.TraceEngineConnection(
        GRANTED["base_url"], "issued-key", ["default", "gemma4:e4b"]
    )
    assert codes == ["TULIP-42"]
    assert json.loads(seen[0].content) == {"client_name": "localdive"}
    assert json.loads(seen[2].content)["device_code"] == "device-1"
    assert {request.url.host for request in seen} == {"127.0.0.1"}


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        ((400, {"error": "access_denied"}), "denied"),
        ((400, {"error": "expired_token"}), "failed"),
        ((200, {**GRANTED, "base_url": "http://192.168.1.9:4100/v1"}), "failed"),
        ((200, {**GRANTED, "base_url": "http://127.0.0.1.example.test/v1"}), "failed"),
    ],
)
def test_refusals_and_other_addresses_fail(
    answer: tuple[int, dict[str, object]], reason: str
) -> None:
    with pytest.raises(trace_engine.TraceEngineError) as error:
        trace_engine.connect(lambda _code: None, threading.Event(), gateway(answer))
    assert error.value.reason == reason


@pytest.mark.parametrize("path", ["/oauth/device_authorization", "/oauth/token"])
def test_a_redirect_is_not_followed(path: str) -> None:
    hosts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        hosts.append(request.url.host)
        if request.url.path == path:
            return httpx.Response(307, headers={"location": "http://example.test/"})
        return httpx.Response(200, json=PENDING)

    with pytest.raises(trace_engine.TraceEngineError):
        trace_engine.connect(lambda _code: None, threading.Event(), httpx.MockTransport(handler))
    assert set(hosts) == {"127.0.0.1"}


def _cancel_while_starting(cancel: threading.Event, patch: pytest.MonkeyPatch) -> None:
    patch.setattr(trace_engine, "_read_port", lambda: None)
    patch.setattr(trace_engine, "_open_app", lambda: cancel.set() or True)


def _cancel_while_asking(cancel: threading.Event, patch: pytest.MonkeyPatch) -> None:
    patch.setattr(trace_engine, "_read_port", lambda: cancel.set() or 4100)


@pytest.mark.parametrize("cancel_at", [_cancel_while_starting, _cancel_while_asking])
def test_cancel_works_before_the_code_arrives(
    cancel_at: Callable[[threading.Event, pytest.MonkeyPatch], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cancel = threading.Event()
    cancel_at(cancel, monkeypatch)
    codes: list[str] = []
    assert trace_engine.connect(codes.append, cancel, gateway((200, GRANTED))) is None
    assert codes == []


def test_trace_engine_that_is_not_installed_is_named(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(trace_engine, "_read_port", lambda: None)
    with pytest.raises(trace_engine.TraceEngineError) as error:
        trace_engine.connect(lambda _code: None, threading.Event())
    assert error.value.reason == "missing"


def test_the_saved_key_is_private_used_and_redacted(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = {
        "runtime": "trace-engine",
        "model": "default",
        "api_key_env": config.TRACE_ENGINE_KEY_ENV,
    }
    assert cli._key_state(settings) == ("not set", config.TRACE_ENGINE_KEY_ENV)

    trace_engine.save_key("issued-key")

    if sys.platform != "win32":
        assert config.trace_engine_key_path().stat().st_mode & 0o777 == 0o600
    assert cli._key_state(settings) == ("set", config.TRACE_ENGINE_KEY_ENV)
    assert config.configured_secrets({"brain": settings}) == ["issued-key"]
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": "42"}}]})

    brain = make_brain(settings, transport=httpx.MockTransport(handler))
    assert brain.step([{"role": "user", "content": "17 plus 25?"}], []).content == "42"
    assert seen[-1].url == "http://127.0.0.1:47631/v1/chat/completions"
    assert seen[-1].headers["authorization"] == "Bearer issued-key"

    monkeypatch.setenv(config.TRACE_ENGINE_KEY_ENV, "own-key")
    assert config.env_api_key(config.TRACE_ENGINE_KEY_ENV) == "own-key"


def test_earlier_requests_are_not_sent_to_a_model_that_may_run_elsewhere() -> None:
    settings = {"model": "default", "base_url": GRANTED["base_url"]}
    # A 404 for /api/tags: a server that is not Ollama.
    transport = httpx.MockTransport(lambda _request: httpx.Response(404))
    for runtime, here in (("trace-engine", False), ("vllm", True)):
        with make_brain({**settings, "runtime": runtime}, transport=transport) as brain:
            assert brain.runs_here() is here
