"""Model-free tests for the GitHub Copilot SDK provider (Issue #416)."""

from __future__ import annotations

import base64
import importlib
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from PIL import Image
from typer.testing import CliRunner

from localdive import cli
from localdive import config as config_module
from localdive.config import (
    COPILOT_POLICIES_URL,
    hosted_banner,
    hosted_config,
    hosted_consent_warning,
    hosted_host,
    require_hosted_consent,
)
from localdive.grounding import VLMLocator, adapter_for
from localdive.interfaces import Shot
from localdive.providers import ProviderError, make_brain, vision_message
from localdive.providers.copilot import (
    COPILOT_INSTALL_FIX,
    COPILOT_LOGIN_FIX,
    CopilotBrain,
    _deny_all_permissions,
    _extract_prompt_and_attachments,
)


class _FakeSession:
    def __init__(self, reply_text: str, record: dict[str, Any]) -> None:
        self._reply_text = reply_text
        self._record = record
        self.disconnected = False

    async def send_and_wait(self, prompt: str, **kwargs: Any) -> Any:
        self._record["prompt"] = prompt
        self._record["send_kwargs"] = kwargs
        return SimpleNamespace(data=SimpleNamespace(content=self._reply_text))

    async def disconnect(self) -> None:
        self.disconnected = True
        self._record["disconnected"] = True


class _FakeClient:
    def __init__(
        self,
        *,
        authenticated: bool = True,
        reply_text: str = '{"x": 500, "y": 500}',
        auth_message: str = "",
    ) -> None:
        self.authenticated = authenticated
        self.reply_text = reply_text
        self.auth_message = auth_message
        self.started = False
        self.stopped = False
        self.session_kwargs: list[dict[str, Any]] = []
        self.records: list[dict[str, Any]] = []

    async def start(self) -> None:
        self.started = True

    async def stop(self) -> None:
        self.stopped = True

    async def get_auth_status(self) -> Any:
        return SimpleNamespace(
            is_authenticated=self.authenticated,
            status_message=self.auth_message,
        )

    async def create_session(self, **kwargs: Any) -> _FakeSession:
        self.session_kwargs.append(kwargs)
        record: dict[str, Any] = {}
        self.records.append(record)
        return _FakeSession(self.reply_text, record)


def test_copilot_preset_uses_copilot_for_brain_and_eyes_and_keeps_decider_local() -> None:
    cfg = hosted_config("copilot")

    assert cfg["hosted"] == "copilot"
    assert cfg["hosted_consent"] is True
    assert cfg["brain"]["runtime"] == "copilot"
    assert cfg["brain"]["model"] == "auto"
    assert cfg["brain"]["vision"] is True
    assert cfg["eyes"]["runtime"] == "copilot"
    assert cfg["eyes"]["model"] == "auto"
    assert cfg["eyes"]["adapter"] == "generic-json"
    assert cfg["eyes"]["vision"] is True
    # Decider must stay local because Copilot SDK does not expose token logprobs.
    assert cfg["decider"]["runtime"] == "ollama"
    assert hosted_host(cfg) == "GitHub Copilot"
    assert "GitHub Copilot" in (hosted_banner(cfg) or "")


def test_copilot_setup_shows_training_opt_out_notice_and_requires_consent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = tmp_path / "config.toml"
    monkeypatch.setattr(config_module, "config_path", lambda: path)

    refused = CliRunner().invoke(cli.app, ["setup", "--hosted", "copilot"], input="n\n")
    assert refused.exit_code == 1
    assert "GitHub Copilot" in refused.output
    assert "train" in refused.output.lower()
    assert COPILOT_POLICIES_URL in refused.output
    assert not path.exists()

    existing = config_module.profile_config("tiny")
    existing["language"] = "de"
    existing["listen"]["mode"] = "push_to_talk"
    existing["listen"]["input_device"] = "Test microphone"
    existing["reply"]["output_device"] = "Test headphones"
    config_module.save_config(existing, path)

    accepted = CliRunner().invoke(cli.app, ["setup", "--hosted", "copilot"], input="y\n")
    assert accepted.exit_code == 0, accepted.output
    stored = config_module.load_config(path)
    assert stored["hosted"] == "copilot"
    assert stored["hosted_consent"] is True
    assert stored["brain"]["runtime"] == "copilot"
    assert stored["eyes"]["runtime"] == "copilot"
    assert stored["decider"]["runtime"] == "ollama"
    assert stored["profile"] == "tiny"
    assert stored["language"] == "de"
    assert stored["listen"]["mode"] == "push_to_talk"
    assert stored["listen"]["input_device"] == "Test microphone"
    assert stored["reply"]["output_device"] == "Test headphones"


def test_copilot_consent_gate_blocks_manual_runtime_without_consent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LOCALDIVE_HOSTED_CONSENT", raising=False)
    manual_cfg = config_module.profile_config("balanced")
    manual_cfg["brain"] = {"runtime": "copilot", "model": "gpt-4.1", "vision": True}

    with pytest.raises(ValueError) as exc:
        require_hosted_consent(manual_cfg)
    assert COPILOT_POLICIES_URL in str(exc.value)
    assert "setup --hosted copilot" in str(exc.value)
    assert COPILOT_POLICIES_URL in hosted_consent_warning(manual_cfg)

    monkeypatch.setenv("LOCALDIVE_HOSTED_CONSENT", "1")
    require_hosted_consent(manual_cfg)


def test_make_brain_rejects_copilot_for_decider_and_builds_for_brain_and_eyes() -> None:
    with pytest.raises(ProviderError) as exc:
        make_brain({"runtime": "copilot", "model": "gpt-4.1"}, role="decider")
    assert exc.value.kind == "unsupported"
    assert "logprobs" in str(exc.value).lower()
    assert "ollama" in exc.value.fix.lower()

    brain = make_brain({"runtime": "copilot", "model": "gpt-4.1"}, role="brain")
    eyes = make_brain({"runtime": "copilot", "model": "gpt-4.1"}, role="eyes")
    assert isinstance(brain, CopilotBrain)
    assert isinstance(eyes, CopilotBrain)
    brain.close()
    eyes.close()


def test_missing_copilot_extra_reports_clear_install_fix(monkeypatch: pytest.MonkeyPatch) -> None:
    real_import = importlib.import_module

    def missing_copilot(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "copilot" or name.startswith("copilot."):
            raise ImportError("No module named 'copilot'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(importlib, "import_module", missing_copilot)
    brain = CopilotBrain("gpt-4.1")
    try:
        with pytest.raises(ProviderError) as exc:
            brain.load()
        assert exc.value.kind == "missing"
        assert "not installed" in str(exc.value).lower()
        assert exc.value.fix == COPILOT_INSTALL_FIX
    finally:
        brain.close()


def test_unauthenticated_copilot_cli_reports_login_fix() -> None:
    fake = _FakeClient(authenticated=False, auth_message="No GitHub session")
    brain = CopilotBrain("gpt-4.1", client_factory=lambda: fake)
    try:
        with pytest.raises(ProviderError) as exc:
            brain.load()
        assert exc.value.kind == "missing"
        assert "not signed in" in str(exc.value).lower()
        assert exc.value.fix == COPILOT_LOGIN_FIX
    finally:
        brain.close()


def test_copilot_session_disables_all_builtin_tools_and_denies_permissions() -> None:
    fake = _FakeClient(authenticated=True, reply_text="Ready.")
    events: list[dict[str, Any]] = []
    brain = CopilotBrain(
        "gpt-4.1",
        role="brain",
        on_event=events.append,
        client_factory=lambda: fake,
    )
    try:
        reply = brain.step(
            [
                {"role": "system", "content": "Be brief."},
                {"role": "user", "content": "Say ready."},
            ],
            [],
        )
        assert reply.content == "Ready."
        assert len(fake.session_kwargs) == 1
        opts = fake.session_kwargs[0]

        # Every built-in file, shell, git, skill, hook, agent, and MCP tool must be disabled.
        assert opts["model"] == "gpt-4.1"
        assert opts["system_message"] == {"mode": "replace", "content": "Be brief."}
        assert opts["tools"]["available_tools"] == []
        assert "builtin:*" in opts["tools"]["excluded_tools"]
        assert "mcp:*" in opts["tools"]["excluded_tools"]
        assert opts["tools"]["manage_schedule_enabled"] is False
        assert opts["instructions"]["skip_custom_instructions"] is True
        assert opts["git"]["enable_host_git_operations"] is False
        assert opts["skills"]["enabled"] is False
        assert opts["hooks"]["enable_repository_hooks"] is False
        assert opts["hooks"]["enable_host_hooks"] is False
        assert opts["agents"]["included_builtin_agents"] == []
        assert opts["mcp"]["servers"] == {}
        assert opts["mcp"]["enable_apps"] is False
        assert opts["filesystem"]["track_file_changes"] is False
        assert opts["state"]["enable_cross_session_store"] is False
        assert opts["state"]["skip_embedding_retrieval"] is True
        assert opts["execution"]["max_tool_turns"] == 1
        assert opts["github"]["telemetry_enabled"] is False

        # Permission handler unconditionally refuses any runtime tool execution request.
        handler = opts["permissions"]["on_request"]
        decision = handler(SimpleNamespace(kind="shell"), {"session_id": "s1"})
        decision_kind = (
            decision.get("kind") if isinstance(decision, dict) else getattr(decision, "kind", "")
        )
        assert decision_kind in {"reject", "denied-by-rules"}
        assert fake.records[0]["disconnected"] is True
        assert [event["phase"] for event in events] == ["loading", "ready", "call"]
    finally:
        brain.close()
    assert fake.stopped is True


def test_copilot_eyes_sends_screenshot_blob_and_grounds_target() -> None:
    fake = _FakeClient(
        authenticated=True,
        reply_text='<think>Checking image</think>{"x": 500, "y": 250}',
    )
    brain = CopilotBrain("gpt-4.1", role="eyes", vision=True, client_factory=lambda: fake)
    try:
        image = Image.new("RGB", (200, 100), "white")
        shot = Shot(image=image, monitor=1, origin=(0, 0), scale=1.0)
        locator = VLMLocator(brain, adapter_for("generic-json"))
        point = locator.locate(shot, "Export button")

        assert point.found is True
        assert (point.x, point.y) == (100, 25)
        send_kwargs = fake.records[0]["send_kwargs"]
        attachments = send_kwargs["attachments"]
        assert len(attachments) == 1
        assert attachments[0]["type"] == "blob"
        assert attachments[0]["mimeType"] == "image/png"
        assert base64.b64decode(attachments[0]["data"]).startswith(b"\x89PNG")
        assert send_kwargs["max_tool_turns"] == 1
        # generic-json uses a top-level anyOf union, so response_schema is omitted on the wire
        # and enforced via the prompt instruction + json_text parser.
        assert "response_schema" not in send_kwargs
    finally:
        brain.close()


def test_copilot_prompt_extraction_handles_vision_and_tools_cleanly() -> None:
    image = Image.new("RGB", (32, 32), "blue")
    msg = vision_message("Click Save", image)
    tools = [
        {
            "type": "function",
            "function": {
                "name": "click",
                "description": "Click a control.",
                "parameters": {"type": "object", "properties": {"target": {"type": "string"}}},
            },
        }
    ]
    system_text, prompt, attachments = _extract_prompt_and_attachments(
        [{"role": "system", "content": "Act safely."}, msg],
        tools,
        schema=None,
    )
    assert "Act safely." in system_text
    assert '"action"' in system_text
    assert "- click: Click a control." in system_text
    assert prompt == "Click Save"
    assert len(attachments) == 1
    assert attachments[0]["mimeType"] == "image/png"

    # Deny helper works even when SDK is absent.
    fallback_decision = _deny_all_permissions(object(), None, sdk=None)
    assert isinstance(fallback_decision, dict) or hasattr(fallback_decision, "kind")


def test_copilot_preset_preserves_local_decider_across_save_and_load(tmp_path: Path) -> None:
    cfg = config_module.hosted_config("copilot")
    saved = config_module.save_config(cfg, tmp_path / "config.toml")
    reloaded = config_module.load_config(saved)
    decider = config_module.resolve_decider(reloaded)
    assert decider["runtime"] == "ollama"
    assert decider["model"] == config_module.profile_config("balanced")["brain"]["model"]
    assert "base_url" not in decider

    # Also verify a manual brain runtime="copilot" without hosted="copilot" keeps local decider.
    manual_path = tmp_path / "manual.toml"
    manual_path.write_text(
        'profile = "balanced"\n'
        "hosted_consent = true\n\n"
        "[brain]\n"
        'runtime = "copilot"\n'
        'model = "gpt-4.1"\n\n'
        "[decider]\n"
        'runtime = "ollama"\n'
        'model = "qwen3.5:4b"\n',
        encoding="utf-8",
    )
    manual_decider = config_module.resolve_decider(config_module.load_config(manual_path))
    assert manual_decider["runtime"] == "ollama"
    assert manual_decider["model"] == "qwen3.5:4b"
    assert "base_url" not in manual_decider


def test_copilot_step_populates_tool_calls_for_doctor_and_agent() -> None:
    fake = _FakeClient(
        authenticated=True,
        reply_text='```json\n{"action": "click", "arguments": {"target": "Export button"}}\n```',
    )
    brain = CopilotBrain("gpt-4.1", role="brain", client_factory=lambda: fake)
    tools = [
        {
            "type": "function",
            "function": {
                "name": "click",
                "description": "Click a control.",
                "parameters": {"type": "object", "properties": {"target": {"type": "string"}}},
            },
        }
    ]
    try:
        reply = brain.step([{"role": "user", "content": "Click Export"}], tools)
        assert len(reply.tool_calls) == 1
        assert reply.tool_calls[0]["function"]["name"] == "click"
        assert reply.tool_calls[0]["function"]["arguments"] == {"target": "Export button"}
    finally:
        brain.close()


def test_doctor_ping_closes_copilot_brain(monkeypatch: pytest.MonkeyPatch) -> None:
    from localdive import doctor

    fake = _FakeClient(authenticated=True, reply_text="pong")
    created: list[CopilotBrain] = []

    def fake_make_brain(settings: dict[str, Any], **kwargs: Any) -> CopilotBrain:
        del settings
        brain = CopilotBrain(
            "gpt-4.1", role=kwargs.get("role", "brain"), client_factory=lambda: fake
        )
        created.append(brain)
        return brain

    monkeypatch.setattr(doctor, "make_brain", fake_make_brain)
    check = doctor._ping({"runtime": "copilot", "model": "gpt-4.1"}, "brain", "Ping gpt-4.1")
    assert check.status == "ok"
    assert 'said "pong"' in check.detail
    assert len(created) == 1
    assert fake.stopped is True


def test_copilot_hosted_config_handles_unknown_profile_gracefully() -> None:
    cfg = hosted_config("copilot", {"profile": "custom-unknown", "language": "de"})
    assert cfg["hosted"] == "copilot"
    assert cfg["language"] == "de"
    assert cfg["decider"]["runtime"] == "ollama"


def test_copilot_strictifies_object_schema_and_retries_without_on_400() -> None:
    class _SchemaRejectingSession(_FakeSession):
        def __init__(self, reply_text: str, record: dict[str, Any]) -> None:
            super().__init__(reply_text, record)
            self.attempts: list[dict[str, Any]] = []

        async def send_and_wait(self, prompt: str, **kwargs: Any) -> Any:
            self.attempts.append(dict(kwargs))
            if "response_schema" in kwargs:
                raise RuntimeError("400 Invalid schema for response_format 'response'")
            return await super().send_and_wait(prompt, **kwargs)

    class _SchemaClient(_FakeClient):
        async def create_session(self, **kwargs: Any) -> _FakeSession:
            self.session_kwargs.append(kwargs)
            record: dict[str, Any] = {}
            self.records.append(record)
            sess = _SchemaRejectingSession('{"answer": "yes"}', record)
            self.last_session = sess
            return sess

    fake = _SchemaClient(authenticated=True)
    brain = CopilotBrain("auto", client_factory=lambda: fake)
    try:
        reply = brain.step(
            [{"role": "user", "content": "Confirm?"}],
            [],
            schema={"type": "object", "properties": {"answer": {"type": "string"}}},
        )
        assert reply.content == '{"answer": "yes"}'
        assert len(fake.last_session.attempts) == 2
        first_schema = fake.last_session.attempts[0]["response_schema"]
        assert first_schema["additionalProperties"] is False
        assert first_schema["required"] == ["answer"]
        assert "response_schema" not in fake.last_session.attempts[1]
    finally:
        brain.close()


def test_copilot_unavailable_model_error_suggests_auto() -> None:
    class _MissingModelClient(_FakeClient):
        async def create_session(self, **kwargs: Any) -> _FakeSession:
            del kwargs
            raise RuntimeError('Execution failed: Model "gpt-4.1" is not available.')

    brain = CopilotBrain("gpt-4.1", client_factory=lambda: _MissingModelClient())
    try:
        with pytest.raises(ProviderError) as exc:
            brain.step([{"role": "user", "content": "hi"}], [])
        assert exc.value.kind == "missing"
        assert 'model = "auto"' in exc.value.fix
    finally:
        brain.close()
