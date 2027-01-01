"""GitHub Copilot SDK provider for brain and eyes (no built-in Copilot tools enabled)."""

from __future__ import annotations

import asyncio
import atexit
import importlib
import inspect
import json
import re
import sys
import threading
import time
import weakref
from collections.abc import Callable, Sequence
from contextlib import suppress
from typing import Any

from localdive.config import redact_text
from localdive.interfaces import BrainReply
from localdive.providers.openai_compat import (
    ModelEvent,
    ProviderError,
    json_text,
    strip_reasoning,
)

COPILOT_BASE_URL = "https://github.com/features/copilot"
COPILOT_INSTALL_FIX = (
    "Install the optional extra: pip install 'localdive[copilot]' "
    "(or uv sync --extra copilot), then run 'copilot login'."
)
COPILOT_LOGIN_FIX = "Sign in with 'copilot login' (or set GITHUB_TOKEN) and try again."
COPILOT_DECIDER_FIX = (
    "Keep [decider] on a local runtime such as ollama, "
    "or another provider that exposes token logprobs."
)

_DATA_URL_RE = re.compile(r"^data:([^;,\s]+);base64,(.+)$", re.DOTALL | re.IGNORECASE)
_EXT_BY_MIME = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/webp": "webp",
    "image/gif": "gif",
}
_DEFAULT_SYSTEM = (
    "You are localdive, a desktop assistant. Only answer the user's request directly. "
    "Do not attempt to access files, run shell commands, or invoke external tools."
)
_EXCLUDED_COPILOT_TOOLS = ["builtin:*", "mcp:*"]


def _import_sdk() -> Any:
    """Import the optional Microsoft/GitHub Copilot SDK on demand."""
    try:
        return importlib.import_module("copilot")
    except ImportError as exc:
        raise ProviderError(
            "The GitHub Copilot SDK is not installed.",
            "missing",
            COPILOT_INSTALL_FIX,
        ) from exc


def _build_deny_decision(sdk: Any | None = None) -> Any:
    """Build an explicit deny permission decision compatible with Copilot SDK 2.x."""
    feedback = "Built-in Copilot tools are disabled; only localdive acts on this computer."
    candidates: list[Any] = []
    if sdk is not None:
        candidates.append(sdk)
    with suppress(ImportError):
        candidates.append(importlib.import_module("copilot._generated.rpc"))
    with suppress(ImportError):
        candidates.append(importlib.import_module("copilot.session"))
    for module in candidates:
        reject_cls = getattr(module, "PermissionDecisionReject", None)
        if reject_cls is not None:
            return reject_cls(feedback=feedback)
    return {"kind": "denied-by-rules", "rules": []}


def _deny_all_permissions(
    _request: Any,
    _invocation: Any = None,
    *,
    sdk: Any | None = None,
) -> Any:
    """Unconditionally refuse any tool/file/shell permission request from Copilot CLI."""
    return _build_deny_decision(sdk)


def _format_tools_instruction(tools: Sequence[dict[str, Any]]) -> str:
    """Describe localdive's tool schemas so the model replies with one JSON action."""
    rendered: list[str] = []
    for entry in tools:
        fn = entry.get("function") if isinstance(entry, dict) else None
        if not isinstance(fn, dict):
            continue
        name = str(fn.get("name") or "").strip()
        if not name:
            continue
        desc = str(fn.get("description") or "").strip()
        params = fn.get("parameters") or {}
        rendered.append(
            f"- {name}: {desc} Parameters JSON schema: {json.dumps(params, separators=(',', ':'))}"
        )
    if not rendered:
        return ""
    catalog = "\n".join(rendered)
    return (
        "You have no built-in tools to execute directly. Do not invoke native function or tool "
        "calls. Instead, choose the next action from this list and reply directly in plain text "
        'with ONE JSON object and nothing else in the format {"action": "<name>", '
        '"arguments": {<parameters>}}:\n'
        f"{catalog}"
    )


def _extract_prompt_and_attachments(
    messages: Sequence[dict[str, Any]],
    tools: Sequence[dict[str, Any]],
    schema: dict[str, Any] | None,
) -> tuple[str, str, list[dict[str, Any]]]:
    """Translate OpenAI-style chat/vision messages into Copilot SDK prompt + blob attachments."""
    system_parts: list[str] = []
    turns: list[tuple[str, str]] = []
    attachments: list[dict[str, Any]] = []

    for message in messages:
        role = str(message.get("role") or "user").strip().lower()
        content = message.get("content")
        text_chunks: list[str] = []
        if isinstance(content, str):
            if content.strip():
                text_chunks.append(content.strip())
        elif isinstance(content, list):
            for part in content:
                if not isinstance(part, dict):
                    continue
                kind = str(part.get("type") or "")
                if kind == "text":
                    piece = str(part.get("text") or "").strip()
                    if piece:
                        text_chunks.append(piece)
                elif kind == "image_url":
                    img_obj = part.get("image_url")
                    url = (
                        str(img_obj.get("url") or "")
                        if isinstance(img_obj, dict)
                        else str(img_obj or "")
                    )
                    match = _DATA_URL_RE.match(url.strip())
                    if match:
                        mime = match.group(1).strip().lower()
                        b64_data = match.group(2).strip()
                        ext = _EXT_BY_MIME.get(mime, "png")
                        attachments.append(
                            {
                                "type": "blob",
                                "data": b64_data,
                                "mimeType": mime,
                                "displayName": f"screenshot-{len(attachments) + 1}.{ext}",
                            }
                        )
        combined = "\n".join(text_chunks).strip()
        if role == "system":
            if combined:
                system_parts.append(combined)
        elif combined:
            turns.append((role, combined))

    if tools:
        tool_note = _format_tools_instruction(tools)
        if tool_note:
            system_parts.append(tool_note)
    if schema is not None:
        system_parts.append(
            "Answer only with one JSON object that matches this schema: "
            f"{json.dumps(schema, separators=(',', ':'))}"
        )

    system_text = "\n\n".join(system_parts).strip() or _DEFAULT_SYSTEM
    if len(turns) == 1 and turns[0][0] == "user":
        prompt = turns[0][1]
    elif turns:
        prompt = "\n\n".join(f"{role.capitalize()}: {body}" for role, body in turns)
    elif attachments:
        prompt = "Inspect the attached screenshot and follow the system instructions."
    else:
        prompt = ""
    return system_text, prompt, attachments


def _extract_tool_calls(text: str, tools: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Parse JSON action replies into OpenAI-style tool_calls for doctor and AgentLoop."""
    if not tools or not text:
        return []
    allowed = {
        str(entry["function"].get("name") or "").strip()
        for entry in tools
        if isinstance(entry, dict) and isinstance(entry.get("function"), dict)
    }
    allowed.discard("")
    starts = [idx for idx in (text.find("{"), text.find("[")) if idx >= 0]
    if not starts:
        return []
    try:
        value, _ = json.JSONDecoder().raw_decode(text[min(starts) :])
    except ValueError:
        return []
    if isinstance(value, dict) and "actions" in value:
        value = value["actions"]
    items = value if isinstance(value, list) else [value]
    calls: list[dict[str, Any]] = []
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            continue
        name = item.get("action", item.get("name", item.get("tool")))
        if not isinstance(name, str) or not name.strip():
            continue
        name = name.strip()
        if allowed and name not in allowed:
            continue
        arguments = item.get("arguments", item.get("args"))
        if arguments is None:
            arguments = {
                k: v for k, v in item.items() if k not in {"action", "name", "tool", "id"}
            }
        if not isinstance(arguments, dict):
            continue
        call_id = str(item.get("id") or f"copilot_call_{index}")
        calls.append(
            {
                "id": call_id,
                "type": "function",
                "function": {"name": name, "arguments": arguments},
            }
        )
    return calls


def _strictify_schema(node: Any) -> Any:
    """Recursively enforce OpenAI strict JSON Schema rules on object nodes."""
    if isinstance(node, list):
        return [_strictify_schema(item) for item in node]
    if not isinstance(node, dict):
        return node
    out = {key: _strictify_schema(value) for key, value in node.items()}
    if out.get("type") == "object" or "properties" in out:
        out.setdefault("type", "object")
        out["additionalProperties"] = False
        props = out.get("properties")
        if isinstance(props, dict):
            out["required"] = list(props.keys())
    return out


def _normalize_response_schema(schema: dict[str, Any] | None) -> dict[str, Any] | None:
    """Return a strict root-object JSON schema for Copilot SDK, or None if unsupported.

    Copilot's OpenAI-backed response_format rejects schemas whose root is not type='object'
    (such as top-level anyOf unions used by grounding adapters). Returning None falls back
    to the prompt-level schema instruction.
    """
    if not isinstance(schema, dict):
        return None
    if schema.get("type") != "object" and "properties" not in schema:
        return None
    if any(union in schema for union in ("anyOf", "oneOf")):
        return None
    normalized = _strictify_schema(schema)
    return normalized if isinstance(normalized, dict) else None


def _extract_reply_text(response: Any) -> str:
    """Pull text content from a Copilot SDK SessionEvent or response object."""
    if response is None:
        return ""
    if isinstance(response, str):
        return response
    data = getattr(response, "data", None)
    if data is not None:
        content = getattr(data, "content", None)
        if isinstance(content, str):
            return content
        if isinstance(data, dict) and isinstance(data.get("content"), str):
            return str(data["content"])
    content = getattr(response, "content", None)
    if isinstance(content, str):
        return content
    if isinstance(response, dict):
        if isinstance(response.get("content"), str):
            return str(response["content"])
        nested = response.get("data")
        if isinstance(nested, dict) and isinstance(nested.get("content"), str):
            return str(nested["content"])
    return ""


def _build_session_options(
    *,
    model: str,
    system_text: str,
    token: str | None,
    permission_handler: Callable[..., Any],
) -> dict[str, Any]:
    """Create locked-down Copilot session kwargs with every built-in file/shell tool disabled."""
    github_opts: dict[str, Any] = {"telemetry_enabled": False}
    if token:
        github_opts["token"] = token
    return {
        "model": model,
        "system_message": {"mode": "replace", "content": system_text},
        "tools": {
            "available_tools": [],
            "excluded_tools": list(_EXCLUDED_COPILOT_TOOLS),
            "manage_schedule_enabled": False,
        },
        "permissions": {"on_request": permission_handler},
        "instructions": {
            "skip_custom_instructions": True,
            "on_demand_discovery": False,
        },
        "git": {
            "coauthor_enabled": False,
            "enable_host_git_operations": False,
        },
        "skills": {
            "enabled": False,
            "included_builtin_skills": [],
        },
        "hooks": {
            "enable_repository_hooks": False,
            "enable_host_hooks": False,
        },
        "agents": {
            "included_builtin_agents": [],
            "local_discovery_only": True,
        },
        "mcp": {
            "servers": {},
            "oauth_token_storage": "in-memory",
            "enable_apps": False,
        },
        "filesystem": {
            "track_file_changes": False,
        },
        "state": {
            "enable_cross_session_store": False,
            "skip_embedding_retrieval": True,
            "embedding_cache_storage": "in-memory",
            "memory": {"enabled": False},
        },
        "execution": {"max_tool_turns": 1},
        "github": github_opts,
    }


def _close_instance(ref: weakref.ReferenceType[CopilotBrain]) -> None:
    brain = ref()
    if brain is not None:
        with suppress(Exception):
            brain.close(_shutting_down=True)


class CopilotBrain:
    """Sync Brain backed by the official Microsoft/GitHub Copilot SDK."""

    def __init__(
        self,
        model: str,
        *,
        role: str = "brain",
        vision: bool = True,
        timeout: float = 60.0,
        load_timeout: float = 60.0,
        api_key: str | None = None,
        secrets: Sequence[str] = (),
        on_event: ModelEvent | None = None,
        client_factory: Callable[[], Any] | None = None,
    ) -> None:
        self.model = model
        self.role = role
        self.vision = vision
        self.timeout = timeout
        self.load_timeout = load_timeout
        self.base_url = COPILOT_BASE_URL
        self._api_key = api_key
        self._secrets = list(secrets)
        if api_key and api_key not in self._secrets:
            self._secrets.append(api_key)
        self._on_event = on_event
        self._client_factory = client_factory
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._client: Any | None = None
        self._sdk: Any | None = None
        self._ready = False
        atexit.register(_close_instance, weakref.ref(self))

    def _safe(self, text: str) -> str:
        return redact_text(text, self._secrets) if self._secrets else text

    def _emit(self, phase: str, **details: Any) -> None:
        if self._on_event is not None:
            self._on_event({"role": self.role, "model": self.model, "phase": phase, **details})

    def _ensure_loop(self) -> asyncio.AbstractEventLoop:
        if self._loop is not None and self._loop.is_running():
            return self._loop
        ready = threading.Event()
        holder: list[asyncio.AbstractEventLoop] = []

        def run_loop() -> None:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            holder.append(loop)
            ready.set()
            loop.run_forever()
            loop.close()

        thread = threading.Thread(target=run_loop, name="localdive-copilot-sdk", daemon=True)
        thread.start()
        ready.wait(5.0)
        self._thread = thread
        self._loop = holder[0]
        return self._loop

    def _run(self, coro: Any, *, timeout: float) -> Any:
        loop = self._ensure_loop()
        future = asyncio.run_coroutine_threadsafe(coro, loop)
        try:
            return future.result(timeout=timeout)
        except TimeoutError as exc:
            future.cancel()
            raise ProviderError(
                f"Waited longer than {timeout:g} seconds for GitHub Copilot ({self.model}).",
                "timeout",
                "Check your network connection and GitHub Copilot status, then try again.",
            ) from exc

    async def _ensure_client(self) -> Any:
        if self._client is not None:
            return self._client
        if self._client_factory is not None:
            client = self._client_factory()
        else:
            sdk = _import_sdk()
            self._sdk = sdk
            client_cls = getattr(sdk, "CopilotClient", None)
            if client_cls is None:
                raise ProviderError(
                    "The installed copilot package does not expose CopilotClient.",
                    "missing",
                    COPILOT_INSTALL_FIX,
                )
            kwargs: dict[str, Any] = {}
            sig = inspect.signature(client_cls)
            if "mode" in sig.parameters:
                kwargs["mode"] = "coding-agent"
            if self._api_key and "github" in sig.parameters:
                kwargs["github"] = {"token": self._api_key}
            client = client_cls(**kwargs)
        start = getattr(client, "start", None)
        if callable(start):
            res = start()
            if inspect.isawaitable(res):
                await res
        self._client = client
        return client

    async def _check_auth(self, client: Any) -> None:
        get_auth = getattr(client, "get_auth_status", None)
        if not callable(get_auth):
            return
        status = get_auth()
        if inspect.isawaitable(status):
            status = await status
        authenticated = (
            status.get("isAuthenticated", status.get("is_authenticated", False))
            if isinstance(status, dict)
            else getattr(status, "is_authenticated", None)
        )
        if authenticated is False:
            detail = (
                status.get("statusMessage") or status.get("status_message") or ""
                if isinstance(status, dict)
                else getattr(status, "status_message", "") or ""
            )
            suffix = f" ({self._safe(str(detail))})" if detail else ""
            raise ProviderError(
                f"Not signed in to GitHub Copilot{suffix}.",
                "missing",
                COPILOT_LOGIN_FIX,
            )

    def _translate_error(self, exc: Exception, *, doing: str) -> ProviderError:
        if isinstance(exc, ProviderError):
            return exc
        message = self._safe(str(exc) or type(exc).__name__)
        lowered = message.lower()
        if any(
            hint in lowered
            for hint in ("not authenticated", "not logged in", "unauthorized", "login", "auth")
        ):
            return ProviderError(
                f"GitHub Copilot authentication failed while {doing}: {message}",
                "missing",
                COPILOT_LOGIN_FIX,
            )
        if any(hint in lowered for hint in ("quota", "rate limit", "allowance", "402")):
            return ProviderError(
                f"GitHub Copilot quota exceeded while {doing}: {message}",
                "error",
                "Wait for your GitHub Copilot monthly allowance to reset or check your plan.",
            )
        if "model" in lowered and ("not available" in lowered or "not found" in lowered):
            return ProviderError(
                f"GitHub Copilot model is unavailable while {doing}: {message}",
                "missing",
                'Set model = "auto" in config.toml, or pick a model enabled for your Copilot plan.',
            )
        if any(hint in lowered for hint in ("copilot cli", "executable", "not found", "enoent")):
            return ProviderError(
                f"GitHub Copilot CLI is unavailable while {doing}: {message}",
                "missing",
                COPILOT_INSTALL_FIX,
            )
        return ProviderError(
            f"GitHub Copilot failed while {doing}: {message}",
            "error",
            "Check your GitHub Copilot plan/quota and run 'copilot login' if needed.",
        )

    def load(self) -> float:
        """Start the Copilot SDK client and verify authentication."""
        with self._lock:
            if self._ready:
                return 0.0
            started = time.perf_counter()
            self._emit("loading")
            try:

                async def _connect() -> None:
                    client = await self._ensure_client()
                    await self._check_auth(client)

                self._run(_connect(), timeout=self.load_timeout)
            except Exception as exc:
                self._emit("failed")
                raise self._translate_error(exc, doing=f"starting {self.model}") from exc
            elapsed = time.perf_counter() - started
            self._ready = True
            self._emit("ready", seconds=round(elapsed, 2))
            return elapsed

    def first_token(self, prompt_or_messages: Any) -> dict[str, float]:
        raise ProviderError(
            "The GitHub Copilot runtime does not provide token logprobs for the decider.",
            "unsupported",
            COPILOT_DECIDER_FIX,
        )

    def step(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        *,
        schema: dict[str, Any] | None = None,
        max_tokens: int | None = None,
    ) -> BrainReply:
        """Run one isolated, tool-free Copilot turn and return its reply."""
        del max_tokens  # Copilot SDK sessions do not expose a per-turn max_tokens cap.
        if not self._ready:
            self.load()
        system_text, prompt, attachments = _extract_prompt_and_attachments(messages, tools, schema)
        sdk_ref = self._sdk

        def deny_handler(request: Any, invocation: Any = None) -> Any:
            return _deny_all_permissions(request, invocation, sdk=sdk_ref)

        session_options = _build_session_options(
            model=self.model,
            system_text=system_text,
            token=self._api_key,
            permission_handler=deny_handler,
        )

        wire_schema = _normalize_response_schema(schema)

        async def _send() -> tuple[str, str | None]:
            client = await self._ensure_client()
            session = await client.create_session(**session_options)
            collected: list[str] = []
            seen_model: list[str] = []
            on_fn = getattr(session, "on", None)
            if callable(on_fn):

                def _capture(event: Any) -> None:
                    ev_type = str(getattr(event, "type", "") or "").lower()
                    data = getattr(event, "data", None)
                    model_id = getattr(data, "model", None) if data is not None else None
                    if isinstance(model_id, str) and model_id:
                        seen_model.append(model_id)
                    if "assistant_message" in ev_type or ev_type.endswith("assistant.message"):
                        text = _extract_reply_text(event)
                        if text:
                            collected.append(text)

                with suppress(Exception):
                    on_fn(_capture)
            try:
                send_kwargs: dict[str, Any] = {"timeout": self.timeout}
                if attachments:
                    send_kwargs["attachments"] = attachments
                if wire_schema is not None:
                    send_kwargs["response_schema"] = wire_schema
                send_kwargs["max_tool_turns"] = 1
                try:
                    response = await session.send_and_wait(prompt, **send_kwargs)
                except Exception as exc:
                    err_text = str(exc).lower()
                    if "response_schema" in send_kwargs and (
                        "response_format" in err_text or "invalid schema" in err_text
                    ):
                        send_kwargs.pop("response_schema", None)
                        response = await session.send_and_wait(prompt, **send_kwargs)
                    else:
                        raise
                text = _extract_reply_text(response) or ("\n".join(collected).strip())
                data = getattr(response, "data", None)
                actual_model = getattr(data, "model", None) if data is not None else None
                if not isinstance(actual_model, str) or not actual_model:
                    actual_model = seen_model[-1] if seen_model else None
                return text, actual_model
            finally:
                for method_name in ("disconnect", "destroy", "close"):
                    closer = getattr(session, method_name, None)
                    if callable(closer):
                        with suppress(Exception):
                            res = closer()
                            if inspect.isawaitable(res):
                                await res
                        break

        started = time.monotonic()
        with self._lock:
            try:
                raw_content, actual_model = self._run(_send(), timeout=self.timeout + 5.0)
            except Exception as exc:
                raise self._translate_error(exc, doing=f"calling {self.model}") from exc
        self._emit("call", seconds=round(time.monotonic() - started, 3))

        cleaned = strip_reasoning(raw_content) if raw_content else ""
        if schema is not None and cleaned:
            with suppress(ValueError):
                cleaned = json_text(cleaned)
        tool_calls = _extract_tool_calls(cleaned, tools)
        raw: dict[str, Any] = {"content": raw_content}
        if actual_model:
            raw["model"] = actual_model
        return BrainReply(
            content=cleaned or None,
            tool_calls=tool_calls,
            raw=raw,
        )

    def close(self, *, _shutting_down: bool = False) -> None:
        """Stop the Copilot SDK client and background event loop cleanly."""
        with self._lock:
            client = self._client
            self._client = None
            self._ready = False
            loop = self._loop
            self._loop = None
            thread = self._thread
            self._thread = None
        if (
            not _shutting_down
            and not sys.is_finalizing()
            and client is not None
            and loop is not None
            and loop.is_running()
        ):
            stop = getattr(client, "stop", None)
            if callable(stop):

                async def _stop() -> None:
                    res = stop()
                    if inspect.isawaitable(res):
                        await res

                with suppress(Exception):
                    asyncio.run_coroutine_threadsafe(_stop(), loop).result(timeout=5.0)
        if loop is not None and loop.is_running():
            loop.call_soon_threadsafe(loop.stop)
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
