"""Messages of the MiniCPM-o 5.5 realtime protocol, as the "Realtime Server" part of the model card
(https://huggingface.co/openbmb/MiniCPM-o-5_5) describes them.

The client sends session.init, then one input.append per second: 16000 samples of 16 kHz mono
float32 audio and, in omni mode, exactly one screen frame. The server answers with typed events,
among them the model's own speech as 24 kHz float32 audio.
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import numpy as np

SUBPROTOCOL = "map.realtime"
DEFAULT_URL = "ws://127.0.0.1:8000/v1/realtime"
# The hosted API requires this name. minicpmo-serve accepts any name that is not empty.
DEFAULT_MODEL = "MiniCPM-o-5.5"
MODES = ("omni", "audio")
INPUT_RATE = 16_000
#: One unit is one second of audio.
UNIT_SAMPLES = INPUT_RATE
OUTPUT_RATE = 24_000
#: minicpmo-serve closes with these codes when the session slot is taken or init came too late.
CLOSE_BUSY = 1013
CLOSE_POLICY = 1008
_SECRET_NAMES = frozenset({"api_key", "apikey", "key", "token", "access_token"})


class OmniError(RuntimeError):
    """The realtime server refused or ended the session. code is the server's error code."""

    def __init__(self, message: str, code: str = "error", fix: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.fix = fix


class WorkerBusy(OmniError):
    """Another session holds the only slot of the server."""


class InitTimeout(OmniError):
    """session.init did not reach the server in time."""


class InvalidRequest(OmniError):
    """The server rejected a message of the client."""


class ProtocolError(OmniError):
    """The server sent something this client cannot read."""


def server_error(code: str, message: str = "") -> OmniError:
    """The exception for an error event or a close code of the server."""
    detail = f": {message}" if message else ""
    if code == "worker_busy":
        return WorkerBusy(
            f"The omni server is busy with another session (worker_busy){detail}.",
            code,
            "Close the other session, or start minicpmo-serve with --max-active-sessions 2.",
        )
    if code == "init_timeout":
        return InitTimeout(
            f"The omni server closed the session before session.init arrived "
            f"(init_timeout){detail}.",
            code,
            "Check the connection, or raise --init-timeout-seconds of minicpmo-serve.",
        )
    if code == "invalid_request":
        return InvalidRequest(
            f"The omni server rejected a request (invalid_request){detail}.",
            code,
            "Update localdive, or report the message with the events log.",
        )
    return OmniError(f"The omni server reported {code}{detail}.", code)


def close_error(close_code: int | None, reason: str = "") -> OmniError:
    """The exception for a connection that the server closed without an error event."""
    if close_code == CLOSE_BUSY:
        return server_error("worker_busy")
    if close_code == CLOSE_POLICY and reason in {"init_timeout", "invalid_request"}:
        return server_error(reason)
    detail = f" ({close_code} {reason}".rstrip() + ")" if close_code else ""
    code = "closed" if close_code in {None, 1000, 1001} else "policy"
    return OmniError(f"The omni server closed the connection{detail}.", code)


def session_url(url: str, model: str = DEFAULT_MODEL, mode: str = "omni") -> str:
    """The realtime URL with model and mode set. Other query parameters stay."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {', '.join(MODES)}")
    parts = urlsplit(url.strip())
    if parts.scheme not in {"ws", "wss"} or not parts.hostname:
        raise ValueError("The omni URL must start with ws:// or wss:// and name a host")
    query = [
        (name, value)
        for name, value in parse_qsl(parts.query, keep_blank_values=True)
        if name not in {"model", "mode"}
    ]
    query += [("model", model), ("mode", mode)]
    return urlunsplit(parts._replace(query=urlencode(query)))


def redact_url(url: str) -> str:
    """The URL without a key in its query or its user part, for logs and messages."""
    parts = urlsplit(url)
    query = [
        (name, "***" if name.lower() in _SECRET_NAMES else value)
        for name, value in parse_qsl(parts.query, keep_blank_values=True)
    ]
    netloc = parts.netloc
    if "@" in netloc:
        netloc = "***@" + netloc.rsplit("@", 1)[1]
    return urlunsplit(parts._replace(netloc=netloc, query=urlencode(query, safe="*")))


def is_local_url(url: str) -> bool:
    """Whether the server runs on this computer, so nothing leaves it."""
    host = (urlsplit(url).hostname or "").lower()
    return host in {"127.0.0.1", "localhost", "::1"}


def encode_audio(samples: np.ndarray) -> str:
    """One unit as base64 of raw little-endian float32, a form the server takes."""
    unit = np.asarray(samples, dtype="<f4").reshape(-1)
    if unit.size != UNIT_SAMPLES:
        raise ValueError(f"A unit holds {UNIT_SAMPLES} samples, not {unit.size}")
    return base64.b64encode(unit.tobytes()).decode("ascii")


def decode_audio(data: str) -> np.ndarray:
    """Base64 of little-endian float32 samples, as the server sends its speech."""
    raw = base64.b64decode(data)
    usable = len(raw) - len(raw) % 4
    return np.frombuffer(raw[:usable], dtype="<f4").astype(np.float32)


# What the client sends


def session_init(payload: dict[str, Any]) -> dict[str, Any]:
    return {"type": "session.init", "payload": payload}


def input_append(
    input_id: str, audio: np.ndarray, frames: list[str] | None = None, *, mode: str = "omni"
) -> dict[str, Any]:
    unit: dict[str, Any] = {"input_id": input_id, "audio_base64": encode_audio(audio)}
    if mode == "omni":
        if not frames or len(frames) != 1:
            raise ValueError("omni mode sends exactly one screen frame with every unit")
        unit["video_frames"] = list(frames)
    elif frames:
        raise ValueError("audio mode sends no screen frames")
    return {"type": "input.append", "input": unit}


def _text(content: str | dict[str, Any] | list[Any]) -> str:
    return content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)


def tool_result(tool_call_id: str, content: str | dict[str, Any]) -> dict[str, Any]:
    return {"type": "input.tool_result", "tool_call_id": tool_call_id, "content": _text(content)}


def standalone_event(event_id: str, content: str | dict[str, Any]) -> dict[str, Any]:
    return {"type": "input.standalone_event", "event_id": event_id, "content": _text(content)}


def session_close() -> dict[str, Any]:
    return {"type": "session.close"}


# What the server sends


@dataclass(frozen=True)
class Event:
    """An event of the server. raw holds the whole message."""

    type: str
    raw: dict[str, Any] = field(default_factory=dict, repr=False, compare=False)


@dataclass(frozen=True)
class QueueDone(Event):
    pass


@dataclass(frozen=True)
class SessionCreated(Event):
    session_id: str = ""
    mode: str = ""
    model: str = ""


@dataclass(frozen=True)
class UnitStarted(Event):
    unit_index: int = -1
    input_id: str = ""


@dataclass(frozen=True)
class ToolCall(Event):
    """response.tool_call.done.

    reported is an error of the server: it answered the call itself, so the client must neither
    run nor answer it. error is a problem this client found, such as arguments that are no JSON.
    """

    tool_call_id: str = ""
    name: str = ""
    arguments: dict[str, Any] = field(default_factory=dict)
    error: str = ""
    reported: str = ""


@dataclass(frozen=True)
class Spoken(Event):
    """response.spoken.delta, or response.output.delta outside function calling mode."""

    text: str = ""
    audio: np.ndarray | None = field(default=None, repr=False, compare=False)
    sample_rate: int = OUTPUT_RATE


@dataclass(frozen=True)
class SpokenEnd(Event):
    """reason is listen, turn_eos, tts_pad, slot_eos or slot_end."""

    reason: str = ""
    full_text: str = ""


@dataclass(frozen=True)
class UnitCommitted(Event):
    unit_index: int = -1
    input_id: str = ""


@dataclass(frozen=True)
class ServerError(Event):
    code: str = ""
    message: str = ""


@dataclass(frozen=True)
class SessionClosed(Event):
    reason: str = ""


def _index(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return -1


def _rate(value: Any) -> int:
    try:
        rate = int(value)
    except (TypeError, ValueError):
        return OUTPUT_RATE
    return rate if rate > 0 else OUTPUT_RATE


def _steps_text(steps: Any) -> str:
    if not isinstance(steps, list):
        return ""
    return "".join(
        str(step.get("text", ""))
        for step in steps
        if isinstance(step, dict) and step.get("kind", "text") == "text"
    )


def _tool_call(message: dict[str, Any]) -> ToolCall:
    call = message.get("call") if isinstance(message.get("call"), dict) else {}
    name = str(call.get("name") or message.get("name") or "")
    raw = call.get("arguments", message.get("arguments"))
    arguments: dict[str, Any] = {}
    error = ""
    if isinstance(raw, dict):
        arguments = raw
    elif isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
        except ValueError:
            error = "The arguments are not valid JSON."
        else:
            if isinstance(parsed, dict):
                arguments = parsed
            else:
                error = "The arguments are not a JSON object."
    server = message.get("error")
    reported = ""
    if server:
        detail = server.get("message") if isinstance(server, dict) else None
        reported = str(detail or (json.dumps(server) if isinstance(server, dict) else server))
    if not name and not error:
        error = "The call names no tool."
    return ToolCall(
        message["type"],
        message,
        tool_call_id=str(message.get("tool_call_id") or message.get("id") or ""),
        name=name,
        arguments=arguments,
        error=error,
        reported=reported,
    )


def decode_event(text: str | bytes) -> Event:
    """One message of the server as a typed event. Unknown types come back as Event."""
    try:
        message = json.loads(text)
    except ValueError as exc:
        raise ProtocolError(f"The omni server sent a message that is not JSON: {exc}") from exc
    if not isinstance(message, dict) or not isinstance(message.get("type"), str):
        raise ProtocolError("The omni server sent a message without a type.")
    kind = message["type"]
    if kind == "session.queue_done":
        return QueueDone(kind, message)
    if kind == "session.created":
        return SessionCreated(
            kind,
            message,
            session_id=str(message.get("session_id", "")),
            mode=str(message.get("mode", "")),
            model=str(message.get("model", "")),
        )
    if kind == "response.unit.started":
        return UnitStarted(
            kind,
            message,
            unit_index=_index(message.get("unit_index")),
            input_id=str(message.get("input_id") or ""),
        )
    if kind == "response.tool_call.done":
        return _tool_call(message)
    if kind == "response.spoken.delta":
        audio = message.get("audio")
        return Spoken(
            kind,
            message,
            text=_steps_text(message.get("steps")) or str(message.get("text") or ""),
            audio=decode_audio(audio) if isinstance(audio, str) and audio else None,
            sample_rate=_rate(message.get("sample_rate")),
        )
    if kind == "response.output.delta":
        audio = message.get("audio") if message.get("kind") == "audio" else None
        return Spoken(
            kind,
            message,
            text=str(message.get("text") or "") if message.get("kind") == "text" else "",
            audio=decode_audio(audio) if isinstance(audio, str) and audio else None,
            sample_rate=_rate(message.get("sample_rate")),
        )
    if kind == "response.spoken.end":
        return SpokenEnd(
            kind,
            message,
            reason=str(message.get("reason") or ""),
            full_text=str(message.get("full_text") or ""),
        )
    if kind == "response.unit.committed":
        return UnitCommitted(
            kind,
            message,
            unit_index=_index(message.get("unit_index")),
            input_id=str(message.get("input_id") or ""),
        )
    if kind == "error":
        nested = message.get("error") if isinstance(message.get("error"), dict) else {}
        return ServerError(
            kind,
            message,
            code=str(nested.get("code") or message.get("code") or "error"),
            message=str(nested.get("message") or message.get("message") or ""),
        )
    if kind == "session.closed":
        return SessionClosed(kind, message, reason=str(message.get("reason") or ""))
    return Event(kind, message)


def summary(message: dict[str, Any]) -> dict[str, Any]:
    """A message for the events log: no audio, frames, voice or other long base64 fields."""
    kind = str(message.get("type", ""))
    if kind == "session.init":
        payload = message.get("payload") or {}
        tools = payload.get("tools") or (payload.get("system") or {}).get("tools") or []
        return {
            "fc_duplex": payload.get("fc_duplex"),
            "generate_audio": payload.get("generate_audio"),
            "voice": bool(payload.get("tts_prompt_audio")),
            "tools": [str((tool.get("function") or {}).get("name")) for tool in tools],
            "max_spoken_tokens": payload.get("max_spoken_tokens"),
        }
    if kind == "input.append":
        unit = message.get("input") or {}
        frames = unit.get("video_frames") or []
        return {
            "input_id": unit.get("input_id"),
            "audio_bytes": len(base64.b64decode(unit.get("audio_base64") or "")),
            "frames": len(frames),
            "frame_chars": sum(len(frame) for frame in frames),
        }
    return {key: _short(value) for key, value in message.items() if key != "type"}


def _short(value: Any) -> Any:
    if isinstance(value, str):
        return value if len(value) <= 400 else f"[{len(value)} characters]"
    if isinstance(value, dict):
        return {key: _short(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_short(item) for item in value[:20]]
    return value
