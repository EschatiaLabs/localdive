import json
import sys
import threading
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from PIL import Image

from localdive.config import require_hosted_consent
from localdive.interfaces import ModelError
from localdive.providers import LiteLLMBrain, ProviderError, make_brain
from localdive.providers.litellm import runs_here
from localdive.providers.openai_compat import parse_tool_call, vision_message

pytest.importorskip("litellm")

Reply = tuple[int, Any]
USER = [{"role": "user", "content": "Hi"}]
KEY = "sk-test-key-0123456789"


class Server:
    """A model server on this machine that answers each path with what a test sets."""

    def __init__(self) -> None:
        self.routes: dict[str, Callable[[dict[str, Any]], Reply]] = {}
        self.seen: list[tuple[str, dict[str, Any], str]] = []
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_: object) -> None:
                pass

            def _answer(self, body: dict[str, Any]) -> None:
                path = self.path.partition("?")[0]
                server.seen.append((path, body, self.headers.get("Authorization", "")))
                route = server.routes.get(path)
                status, data = route(body) if route else (404, {"error": "no route"})
                if isinstance(data, list):  # Server-sent events.
                    raw = "".join(f"data: {json.dumps(event)}\n\n" for event in data)
                    raw += "data: [DONE]\n\n"
                    kind = "text/event-stream"
                else:
                    raw, kind = json.dumps(data), "application/json"
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(raw.encode())))
                self.end_headers()
                self.wfile.write(raw.encode())

            def do_GET(self) -> None:
                self._answer({})

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                self._answer(json.loads(self.rfile.read(length) or b"{}"))

        self._http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._http.server_address[1]}"
        threading.Thread(target=self._http.serve_forever, daemon=True).start()

    def chats(self) -> list[dict[str, Any]]:
        return [body for path, body, _ in self.seen if path == "/v1/chat/completions"]

    def close(self) -> None:
        self._http.shutdown()
        self._http.server_close()


def chat(message: dict[str, Any]) -> Callable[[dict[str, Any]], Reply]:
    def answer(body: dict[str, Any]) -> Reply:
        reply = {
            "id": "1",
            "object": "chat.completion",
            "created": 1,
            "model": body["model"],
            "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 9, "completion_tokens": 2, "total_tokens": 11},
        }
        return 200, reply

    return answer


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Iterator[Server]:
    for name in ("LITELLM_PROXY_API_BASE", "LITELLM_PROXY_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    running = Server()
    running.routes["/v1/chat/completions"] = chat({"role": "assistant", "content": "Hello"})
    yield running
    running.close()


def brain(server: Server, model: str = "openai/test-model", **kwargs: Any) -> LiteLLMBrain:
    return LiteLLMBrain(model, api_base=f"{server.url}/v1", api_key=KEY, **kwargs)


def test_step_sends_images_and_tools_and_reads_the_tool_call(server: Server) -> None:
    call = {"id": "1", "type": "function", "function": {"name": "click", "arguments": '{"x":3}'}}
    server.routes["/v1/chat/completions"] = chat(
        {"role": "assistant", "content": None, "tool_calls": [call]}
    )
    message = vision_message("Find OK", Image.new("RGB", (2, 2), "white"))
    tools = [{"type": "function", "function": {"name": "click", "parameters": {}}}]

    reply = brain(server).step([message], tools, max_tokens=64)

    sent = server.chats()[-1]
    assert sent["model"] == "test-model"
    assert sent["temperature"] == 0
    assert sent["max_tokens"] == 64
    assert sent["tool_choice"] == "auto"
    assert sent["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/png")
    assert server.seen[-1][2] == f"Bearer {KEY}"
    assert reply.content is None
    assert parse_tool_call(reply.tool_calls[0]) == ("click", {"x": 3})


def test_a_model_without_schema_support_is_asked_for_json_in_words(server: Server) -> None:
    server.routes["/v1/chat/completions"] = chat(
        {"role": "assistant", "content": 'Sure: {"a": "b"} done'}
    )

    reply = brain(server).step(USER, [], schema={"type": "object"})

    sent = server.chats()[-1]
    assert "response_format" not in sent
    assert sent["messages"][0]["role"] == "system"
    assert json.loads(reply.content or "") == {"a": "b"}


def test_a_refused_schema_becomes_an_instruction_from_then_on(server: Server) -> None:
    def answer(body: dict[str, Any]) -> Reply:
        if "response_format" in body:
            error = {"message": "Invalid schema for response_format", "code": "400"}
            return 400, {"error": {**error, "param": "response_format"}}
        return chat({"role": "assistant", "content": '{"a": "b"}'})(body)

    server.routes["/v1/chat/completions"] = answer
    model = brain(server, "openai/gpt-4.1-mini", timeout=5.0)

    first = model.step(USER, [], schema={"type": "object"})
    second = model.step(USER, [], schema={"type": "object"})

    sent = server.chats()
    assert [("response_format" in body) for body in sent] == [False, True, False, False]
    assert [body["messages"][0]["role"] for body in sent[2:]] == ["system", "system"]
    assert json.loads(first.content or "") == json.loads(second.content or "") == {"a": "b"}


def test_a_proxy_is_asked_to_drop_what_the_model_does_not_take(server: Server) -> None:
    LiteLLMBrain("litellm_proxy/vision", api_base=f"{server.url}/v1", api_key=KEY).step(USER, [])

    sent = server.chats()[-1]
    assert sent["model"] == "vision"
    assert sent["drop_params"] is True
    assert sent["reasoning_effort"] == "none"


def test_the_first_call_loads_the_model_and_is_reported(server: Server) -> None:
    events: list[dict[str, Any]] = []
    model = brain(server, on_event=events.append)

    model.step(USER, [])
    model.step(USER, [])

    assert [body["max_tokens"] for body in server.chats()] == [1, 1024, 1024]
    assert [event["phase"] for event in events] == ["loading", "ready", "call", "call"]


def test_stream_yields_the_text_as_it_is_written(server: Server) -> None:
    def events(body: dict[str, Any]) -> Reply:
        if not body.get("stream"):
            return chat({"role": "assistant", "content": "ok"})(body)
        parts = [{"content": "Hel"}, {"content": "lo"}, {}]
        return 200, [
            {"id": "1", "object": "chat.completion.chunk", "created": 1, "model": "m",
             "choices": [{"index": 0, "delta": part, "finish_reason": None}]}
            for part in parts
        ]  # fmt: skip

    server.routes["/v1/chat/completions"] = events

    assert "".join(brain(server).stream(USER, [])) == "Hello"
    assert server.chats()[-1]["stream"] is True


def test_first_token_of_a_raw_prompt_reads_completion_logprobs(server: Server) -> None:
    server.routes["/v1/completions"] = lambda body: (
        200,
        {
            "id": "1",
            "object": "text_completion",
            "created": 1,
            "model": body["model"],
            "choices": [
                {
                    "index": 0,
                    "text": "A",
                    "finish_reason": "length",
                    "logprobs": {
                        "tokens": ["A"],
                        "token_logprobs": [-0.1],
                        "top_logprobs": [{"A": -0.1, "B": -2.5}],
                        "text_offset": [0],
                    },
                }
            ],
        },
    )

    table = brain(server).first_token("Decide: ")

    completion = next(body for path, body, _ in server.seen if path == "/v1/completions")
    assert completion["prompt"] == "Decide: "
    assert completion["logprobs"] == 20
    assert table == {"A": -0.1, "B": -2.5}


@pytest.mark.parametrize(
    ("status", "error", "kind"),
    [
        (401, {"error": {"message": "bad key", "type": "auth_error", "code": "401"}}, "error"),
        (404, {"error": {"message": "model not found", "code": "404"}}, "missing"),
        (400, {"error": {"message": "context length exceeded", "code": "400"}}, "unsupported"),
        (429, {"error": {"message": "quota exceeded", "code": "429"}}, "error"),
    ],
)
def test_failed_calls_have_a_kind(server: Server, status: int, error: Any, kind: str) -> None:
    server.routes["/v1/chat/completions"] = lambda body: (status, error)

    with pytest.raises(ProviderError) as raised:
        brain(server, timeout=5.0).step(USER, [])

    assert isinstance(raised.value, ModelError)
    assert raised.value.kind == kind
    assert raised.value.fix


def test_a_server_that_is_not_running_is_unreachable(server: Server) -> None:
    url = server.url
    server.close()

    with pytest.raises(ProviderError) as raised:
        LiteLLMBrain("openai/test-model", api_base=f"{url}/v1", api_key=KEY).step(USER, [])

    assert raised.value.kind == "unreachable"


def test_the_api_key_is_left_out_of_errors(server: Server) -> None:
    server.routes["/v1/chat/completions"] = lambda body: (
        500,
        {"error": {"message": f"upstream refused {KEY}", "code": "500"}},
    )

    with pytest.raises(ProviderError) as raised:
        brain(server, timeout=5.0).step(USER, [])

    assert KEY not in str(raised.value)
    assert KEY not in raised.value.fix


def test_make_brain_builds_the_litellm_runtime(server: Server) -> None:
    settings = {"runtime": "litellm", "model": "openai/test-model", "base_url": f"{server.url}/v1"}
    model = make_brain({**settings, "api_key": KEY, "timeout": 7}, role="eyes")

    assert isinstance(model, LiteLLMBrain)
    assert (model.role, model.api_base, model.timeout) == ("eyes", f"{server.url}/v1", 7.0)


def test_a_model_without_a_known_provider_is_refused() -> None:
    with pytest.raises(ProviderError) as raised:
        LiteLLMBrain("no-such-model-name")

    assert raised.value.kind == "invalid"


def test_without_the_sdk_the_runtime_says_how_to_install_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "litellm", None)

    with pytest.raises(ProviderError) as raised:
        LiteLLMBrain("openai/test-model")

    assert raised.value.kind == "missing"


@pytest.mark.parametrize(
    ("model", "api_base", "here"),
    [
        ("openai/test-model", "http://127.0.0.1:1234/v1", True),
        ("hosted_vllm/qwen3-vl", "http://localhost:8000/v1", True),
        ("ollama_chat/qwen3-vl:8b", None, True),
        ("ollama_chat/gpt-oss:120b-cloud", None, False),
        ("openai/test-model", "https://api.example.com/v1", False),
        ("anthropic/claude-sonnet-4-5", None, False),
    ],
)
def test_runs_here_follows_the_route_litellm_takes(
    model: str, api_base: str | None, here: bool
) -> None:
    assert runs_here(model, api_base, KEY) is here


def model_info(*deployments: tuple[str, dict[str, Any]]) -> Callable[[dict[str, Any]], Reply]:
    data = [{"model_name": name, "litellm_params": params} for name, params in deployments]
    return lambda body: (200, {"data": data})


@pytest.mark.parametrize(
    ("deployments", "here"),
    [
        ([{"model": "ollama_chat/qwen3-vl:8b", "api_base": "http://127.0.0.1:11434"}], True),
        ([{"model": "openai/gpt-4.1-mini"}], False),
        (
            [
                {"model": "hosted_vllm/qwen3-vl", "api_base": "http://localhost:8000/v1"},
                {"model": "vertex_ai/gemini-2.5-flash"},
            ],
            False,
        ),
        ([{"model": "litellm_proxy/vision", "api_base": "http://127.0.0.1:4001"}], False),
        ([], False),
    ],
)
def test_a_proxy_model_runs_here_only_when_every_deployment_does(
    server: Server, deployments: list[dict[str, Any]], here: bool
) -> None:
    server.routes["/v1/model/info"] = model_info(
        *[("vision", params) for params in deployments],
        ("other", {"model": "ollama_chat/qwen3-vl:8b"}),
    )

    assert runs_here("litellm_proxy/vision", server.url, KEY) is here
    assert server.seen[-1][:1] == ("/v1/model/info",)
    assert server.seen[-1][2] == f"Bearer {KEY}"


def test_a_proxy_that_does_not_answer_is_not_trusted(server: Server) -> None:
    server.routes["/v1/model/info"] = lambda body: (401, {"error": "bad key"})

    assert runs_here("litellm_proxy/vision", f"{server.url}/v1", KEY) is False


def test_a_litellm_model_off_this_machine_needs_consent(
    server: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("LOCALDIVE_HOSTED_CONSENT", raising=False)
    server.routes["/v1/model/info"] = model_info(
        ("local", {"model": "ollama_chat/qwen3-vl:8b"}), ("cloud", {"model": "openai/gpt-4.1"})
    )
    proxy = {"runtime": "litellm", "base_url": server.url, "api_key": KEY}
    local = {"brain": {**proxy, "model": "litellm_proxy/local"}}
    cloud = {"brain": {**proxy, "model": "litellm_proxy/local"}}
    cloud["eyes"] = {**proxy, "model": "litellm_proxy/cloud"}

    require_hosted_consent(local)
    with pytest.raises(ValueError):
        require_hosted_consent(cloud)
    require_hosted_consent({**cloud, "hosted_consent": True})
    monkeypatch.setenv("LOCALDIVE_HOSTED_CONSENT", "1")
    require_hosted_consent(cloud)
