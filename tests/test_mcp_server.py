import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Literal

import pytest
from mcp import Client
from mcp.types import ElicitResult, ImageContent, TextContent
from PIL import Image

from localdive import api, mcp_server
from localdive.a11y.types import Element, Snapshot
from localdive.agent.decision import ConfirmationUnavailable
from localdive.decide.types import Decision, FieldResult
from localdive.interfaces import Point, Shot
from localdive.mcp_server import _http_bind, create_server


def test_status_tool_output_shape_without_models(monkeypatch: Any) -> None:
    runtime = SimpleNamespace(
        config={}, stop=SimpleNamespace(stopped=False), overlay=None, tts=None
    )
    monkeypatch.setattr(api, "_get_runtime", lambda: runtime)
    server = create_server()

    async def scenario() -> dict[str, Any]:
        async with Client(server) as session:
            return structured(await session.call_tool("status", {}))

    result = asyncio.run(scenario())
    assert set(result) == {"ok", "version", "profile", "stopped", "overlay", "voice"}
    assert isinstance(result["ok"], bool) and result["ok"]
    assert isinstance(result["version"], str)
    assert result["profile"] is None or isinstance(result["profile"], str)
    for field in ("stopped", "overlay", "voice"):
        assert isinstance(result[field], bool)


@pytest.mark.parametrize(
    "address",
    ["0.0.0.0:8765", "192.168.1.5:8765", "127.0.0.1:0", "127.0.0.1:99999"],
)
def test_http_rejects_non_loopback_and_invalid_ports(address: str) -> None:
    with pytest.raises(ValueError):
        mcp_server.main(http=address)


@pytest.mark.parametrize(
    "address,host",
    [("127.0.0.1:8765", "127.0.0.1"), ("localhost:8765", "localhost")],
)
def test_http_accepts_loopback(address: str, host: str, monkeypatch: Any) -> None:
    calls: list[tuple[str, int, str]] = []

    class FakeServer:
        # SDK 2.x takes host/port on run(), not on the server constructor.
        def run(self, transport: str, *, host: str, port: int) -> None:
            calls.append((host, port, transport))

    def fake_create_server(*, allow_risky: bool) -> FakeServer:
        return FakeServer()

    monkeypatch.setattr(mcp_server, "create_server", fake_create_server)
    mcp_server.main(http=address)
    assert calls == [(host, 8765, "streamable-http")]


class FakeScreen:
    def capture(self, monitor: int | None = None) -> Shot:
        return Shot(Image.new("RGB", (4, 2), "white"), 1, (0, 0), 1.0)


class FakeGrounder:
    def locate(self, shot: Shot, target: str) -> Point:
        return Point(25, 50)


class FakeActuator:
    def __init__(self) -> None:
        self.clicks: list[tuple[int, int]] = []

    def click(self, x: int, y: int, button: str = "left", double: bool = False) -> None:
        self.clicks.append((x, y))


def structured(result: Any) -> dict[str, Any]:
    assert result.structured_content is not None
    return dict(result.structured_content)


def test_mcp_tools_screenshot_and_risk_refusal(tmp_path: Path) -> None:
    actuator = FakeActuator()
    api.use_runtime(
        api.Runtime(
            {"action_log": str(tmp_path / "actions.jsonl")},
            screen=FakeScreen(),
            actuator=actuator,
            grounder=FakeGrounder(),
        )
    )
    server = create_server()

    async def scenario() -> None:
        async with Client(server) as session:
            tools = await session.list_tools()
            names = {tool.name for tool in tools.tools}
            assert {
                "screenshot",
                "locate",
                "click",
                "type_text",
                "press_keys",
                "scroll",
                "open",
                "point",
                "say",
                "listen",
                "run_task",
                "status",
            } <= names

            captured = await session.call_tool("screenshot", {"max_side": 1280})
            assert any(isinstance(item, ImageContent) for item in captured.content)
            text = next(item for item in captured.content if isinstance(item, TextContent))
            assert json.loads(text.text)["width"] == 4

            refused = await session.call_tool("click", {"target": "Send"})
            assert not structured(refused)["ok"]
            assert actuator.clicks == []

    asyncio.run(scenario())


@pytest.mark.parametrize("mode", ["auto", "legacy"])
def test_mcp_elicitation_allow_and_decline(
    tmp_path: Path, mode: Literal["auto", "legacy"]
) -> None:
    actuator = FakeActuator()
    api.use_runtime(
        api.Runtime(
            {"action_log": str(tmp_path / "actions.jsonl")},
            screen=FakeScreen(),
            actuator=actuator,
            grounder=FakeGrounder(),
        )
    )
    server = create_server()

    responses = iter(
        [
            ElicitResult(action="accept", content={"approved": True}),
            ElicitResult(action="decline"),
        ]
    )

    async def respond(context: Any, params: Any) -> ElicitResult:
        return next(responses)

    async def scenario() -> None:
        async with Client(server, mode=mode, elicitation_callback=respond) as session:
            approved = await session.call_tool("click", {"target": "Send"})
            declined = await session.call_tool("click", {"target": "Send"})
            assert structured(approved)["ok"], structured(approved)
            assert not structured(declined)["ok"]
            assert actuator.clicks == [(25, 50)]

    asyncio.run(scenario())


def test_mcp_run_task_accepts_auto(monkeypatch: Any) -> None:
    calls: list[tuple[str, str, int]] = []

    def fake_run_task(goal: str, mode: str, max_steps: int) -> dict[str, Any]:
        calls.append((goal, mode, max_steps))
        return {"ok": True, "summary": "Routed"}

    monkeypatch.setattr(api, "run_task", fake_run_task)
    server = create_server()
    prompts: list[str] = []

    async def respond(context: Any, params: Any) -> ElicitResult:
        prompts.append(params.message)
        return ElicitResult(action="accept", content={"approved": True})

    async def scenario() -> None:
        async with Client(server, elicitation_callback=respond) as session:
            tools = await session.list_tools()
            run_task = next(tool for tool in tools.tools if tool.name == "run_task")
            assert "auto" in run_task.input_schema["properties"]["mode"]["enum"]
            assert "confirmation" not in run_task.input_schema["properties"]
            result = await session.call_tool(
                "run_task",
                {"goal": "What is open?", "mode": "auto"},
            )
            assert structured(result)["ok"]

    asyncio.run(scenario())
    assert calls == [("What is open?", "auto", 25)]
    assert len(prompts) == 1
    assert "What is open?" in prompts[0]


def test_mcp_run_task_confirmation_accept_decline_and_unavailable_default_mode(
    monkeypatch: Any,
) -> None:
    outcomes: list[Any] = []

    def fake_run_task(goal: str, mode: str, max_steps: int) -> dict[str, Any]:
        confirmer = api._task_confirmer.get()
        assert confirmer is not None
        try:
            outcomes.append(confirmer("Allow click?"))
        except ConfirmationUnavailable:
            outcomes.append("unavailable")
        return {"ok": True, "summary": "Routed"}

    monkeypatch.setattr(api, "run_task", fake_run_task)
    server = create_server()
    responses = iter(
        [
            ElicitResult(action="accept", content={"approved": True}),
            ElicitResult(action="decline"),
        ]
    )

    async def respond(context: Any, params: Any) -> ElicitResult:
        return next(responses)

    async def scenario() -> None:
        async with Client(server, elicitation_callback=respond) as session:
            for _ in range(2):
                result = await session.call_tool("run_task", {"goal": "Send the form"})
                assert structured(result)["ok"]
        async with Client(server) as session:
            result = await session.call_tool("run_task", {"goal": "Send the form"})
            assert structured(result)["ok"]

    asyncio.run(scenario())
    assert outcomes == [True, False, "unavailable"]


def test_mcp_http_bind_only_allows_dns_rebinding_protected_hosts() -> None:
    assert _http_bind("127.0.0.1:8765") == ("127.0.0.1", 8765)
    assert _http_bind("localhost:8765") == ("localhost", 8765)
    assert _http_bind("[::1]:8765") == ("::1", 8765)
    for http in (
        "127.0.0.2:8765",
        "127.1.2.3:8765",
        "0.0.0.0:8765",
        "[::]:8765",
        "example.com:8765",
    ):
        try:
            _http_bind(http)
        except ValueError:
            pass
        else:
            raise AssertionError(f"{http} should be refused")


class LowConfidenceDecider:
    def decide(self, state: dict[str, object], questions: dict[str, Any]) -> Decision:
        result = FieldResult("e0", {"e0": 0.48, "enter": 0.3, "done": 0.12}, 0.48)
        return Decision({"action": result}, "fake", 0.0, False)


class FakeElements:
    def snapshot(self, max_elements: int = 200, timeout_s: float = 1.5) -> Snapshot:
        button = Element(0, "button", "Save", None, (0, 0, 10, 10))
        return Snapshot("TestApp", "Editor", (button,), "fake")


def test_mcp_low_confidence_without_elicitation_lists_options(tmp_path: Path) -> None:
    actuator = FakeActuator()
    api.use_runtime(
        api.Runtime(
            {"action_log": str(tmp_path / "actions.jsonl")},
            screen=FakeScreen(),
            actuator=actuator,
            grounder=FakeGrounder(),
            decider=LowConfidenceDecider(),
            elements=FakeElements(),
        )
    )
    server = create_server()

    async def scenario() -> None:
        async with Client(server) as session:
            result = await session.call_tool("run_task", {"goal": "Save the document"})
            payload = structured(result)
            assert not payload["ok"]
            assert 'click button "Save" (48%)' in payload["error"]
            assert "press enter (30%)" in payload["error"]
            assert "the goal is complete (12%)" in payload["error"]

    asyncio.run(scenario())
    assert actuator.clicks == []
