"""An in-process stand-in for minicpmo-serve that speaks its realtime wire protocol.

It follows the "Realtime Server" part of the MiniCPM-o 5.5 model card: subprotocol map.realtime,
session.queue_done first, session.init within the init timeout (else init_timeout and close
1008), one session slot (worker_busy and close 1013), checks of session.init and input.append
(16000 float32 samples, exactly one frame in omni mode, none in audio mode), the FC events of
every unit, tool results and standalone events echoed in the next response.unit.started.

What the model says and calls comes from a script: unit index -> actions. Run it from a shell:

    python tests/omni/fake_server.py --port 18765
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import http
import io
import json
import wave
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, urlsplit

import numpy as np
from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.datastructures import Headers
from websockets.http11 import Request, Response

UNIT_BYTES = 16_000 * 4
OUTPUT_RATE = 24_000


@dataclass
class Say:
    """The model speaks text with seconds of a tone as its voice, in one unit.

    As minicpmo-serve does, a reply that goes on into the next unit ends its unit with
    slot_eos, and only turn_eos carries full_text, the text of the whole reply.
    """

    text: str
    seconds: float = 0.5
    reason: str = "turn_eos"

    def events(
        self, unit: int, tools: list[str], reply: list[str] | None = None
    ) -> list[dict[str, Any]]:
        samples = int(OUTPUT_RATE * self.seconds)
        tone = (0.1 * np.sin(np.arange(samples) * 2 * np.pi * 440 / OUTPUT_RATE)).astype("<f4")
        said = reply if reply is not None else []
        said.append(self.text)
        end: dict[str, Any] = {"type": "response.spoken.end", "unit_index": unit}
        end["reason"] = self.reason
        if self.reason == "turn_eos":
            end["full_text"] = " ".join(said)
        if self.reason in {"turn_eos", "listen"}:
            said.clear()
        return [
            {
                "type": "response.spoken.delta",
                "unit_index": unit,
                "steps": [{"kind": "text", "text": self.text}],
                "audio": base64.b64encode(tone.tobytes()).decode(),
                "sample_rate": OUTPUT_RATE,
            },
            end,
        ]


@dataclass
class Call:
    """The model calls a tool it was offered. Calls of tools it was not given are left out."""

    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    call_id: str = ""

    def events(
        self, unit: int, tools: list[str], reply: Any = None, number: int = 1
    ) -> list[dict[str, Any]]:
        if self.name not in tools:
            return []
        # minicpmo-serve numbers the calls of every session from tc_000001.
        call_id = self.call_id or f"tc_{number:06d}"
        arguments = json.dumps(self.arguments)
        return [
            {"type": "response.think.begin", "unit_index": unit},
            {"type": "response.think.end", "unit_index": unit},
            {"type": "response.tool_call.begin", "tool_call_id": call_id, "name": self.name},
            {
                "type": "response.tool_call.delta",
                "tool_call_id": call_id,
                "call": {"name": self.name, "arguments": arguments},
            },
            {
                "type": "response.tool_call.done",
                "tool_call_id": call_id,
                "call": {"name": self.name, "arguments": arguments},
                "error": "",
            },
            {"type": "response.non_spoken.end", "unit_index": unit, "reason": "tool_call"},
        ]


@dataclass
class Fail:
    """An error event that keeps the session open."""

    code: str
    message: str = ""

    def events(self, unit: int, tools: list[str], reply: Any = None) -> list[dict[str, Any]]:
        return [{"type": "error", "error": {"code": self.code, "message": self.message}}]


def default_script() -> dict[int, list[Any]]:
    middle = {"target": "the middle of the screen", "box": [450, 450, 550, 550]}
    return {
        1: [Say("I can hear you and I see the screen.")],
        2: [Call("annotate_screen", {"action": "show", "items": [middle]})],
        3: [Say("That is the middle of the screen.", reason="turn_eos")],
    }


def _wav_format(data: bytes) -> tuple[int, int, int] | None:
    try:
        with wave.open(io.BytesIO(data)) as reader:
            return reader.getframerate(), reader.getnchannels(), reader.getnframes()
    except (wave.Error, EOFError):
        return None


class FakeRealtimeServer:
    def __init__(
        self,
        script: dict[int, list[Any]] | None = None,
        *,
        api_key: str | None = None,
        max_sessions: int = 1,
        init_timeout: float = 30.0,
        unit_delay: float = 0.0,
        model: str = "minicpm-o5-5-realtime",
        port: int = 0,
    ) -> None:
        self.script = default_script() if script is None else script
        self.api_key = api_key
        self.max_sessions = max_sessions
        self.init_timeout = init_timeout
        self.unit_delay = unit_delay
        self.model = model
        self.port = port
        #: Every message of every client, in order.
        self.received: list[dict[str, Any]] = []
        #: Request headers of every accepted connection.
        self.headers: list[Headers] = []
        #: The tool names of every session.
        self.tools: list[list[str]] = []
        #: Close every session after this many units, as --max-session-seconds does. 0: never.
        self.close_after_units = 0
        #: With close_after_units, first let the session's unanswered tool calls come back.
        self.close_after_tools_answered = False
        #: minicpmo-serve sends session.queue_done first. The hosted API may not.
        self.queue_done = True
        #: Close the socket after session.closed. Off: wait for the client to close it.
        self.close_socket = True
        #: Awaited before the slot of an ended session is free again, as a slow server.
        #: The socket still closes at once.
        self.before_release: Callable[[], Awaitable[None]] | None = None
        self._releases: set[asyncio.Task[None]] = set()
        #: Connections turned away with worker_busy.
        self.rejected = 0
        #: Awaited with the number of the session before its session.created goes out.
        self.before_created: Callable[[int], Awaitable[None]] | None = None
        #: Send response.unit.committed. Off: a server that never commits a unit.
        self.commit = True
        #: The most connections that were open at one time.
        self.most_connections = 0
        self.connections = 0
        self.active = 0
        self.sessions = 0
        self._server: Server | None = None

    @property
    def url(self) -> str:
        return f"ws://127.0.0.1:{self.port}/v1/realtime"

    def of_type(self, kind: str) -> list[dict[str, Any]]:
        return [message for message in self.received if message.get("type") == kind]

    async def start(self) -> FakeRealtimeServer:
        self._server = await serve(
            self._session,
            "127.0.0.1",
            self.port,
            subprotocols=["map.realtime"],
            process_request=self._check_request,
            max_size=None,
            compression=None,
        )
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()

    async def __aenter__(self) -> FakeRealtimeServer:
        return await self.start()

    async def __aexit__(self, *args: object) -> None:
        await self.stop()

    def _check_request(self, connection: ServerConnection, request: Request) -> Response | None:
        parts = urlsplit(request.path)
        if parts.path != "/v1/realtime":
            return connection.respond(http.HTTPStatus.NOT_FOUND, "not found\n")
        query = parse_qs(parts.query)
        if "model" not in query:
            return connection.respond(http.HTTPStatus.BAD_REQUEST, "model is required\n")
        if query.get("mode", ["omni"])[0] not in {"omni", "audio"}:
            return connection.respond(http.HTTPStatus.BAD_REQUEST, "mode is omni or audio\n")
        if self.api_key is not None:
            offered = request.headers.get("Sec-WebSocket-Protocol", "")
            accepted = (
                request.headers.get("Authorization", "") == f"Bearer {self.api_key}",
                query.get("api_key", [""])[0] == self.api_key,
                f"map-api-key.{self.api_key}" in [item.strip() for item in offered.split(",")],
            )
            if not any(accepted):
                return connection.respond(http.HTTPStatus.UNAUTHORIZED, "invalid api key\n")
        return None

    async def _send(self, ws: ServerConnection, message: dict[str, Any]) -> None:
        await ws.send(json.dumps(message))

    async def _fail(self, ws: ServerConnection, code: str, message: str) -> None:
        await self._send(ws, {"type": "error", "error": {"code": code, "message": message}})

    async def _session(self, ws: ServerConnection) -> None:
        self.connections += 1
        self.most_connections = max(self.most_connections, self.connections)
        try:
            await self._slot(ws)
        finally:
            self.connections -= 1

    async def _slot(self, ws: ServerConnection) -> None:
        mode = parse_qs(urlsplit(ws.request.path).query).get("mode", ["omni"])[0]
        if self.active >= self.max_sessions:
            self.rejected += 1
            await self._fail(ws, "worker_busy", "all session slots are in use")
            await ws.close(1013, "worker_busy")
            return
        self.active += 1
        self.sessions += 1
        self.headers.append(ws.request.headers)
        try:
            if self.queue_done:
                await self._send(ws, {"type": "session.queue_done"})
            try:
                first = json.loads(await asyncio.wait_for(ws.recv(), self.init_timeout))
            except TimeoutError:
                await self._fail(ws, "init_timeout", "no session.init in time")
                await ws.close(1008, "init_timeout")
                return
            self.received.append(first)
            problem = self._init_problem(first)
            if problem:
                await self._fail(ws, "invalid_request", problem)
                await ws.close(1008, "invalid_request")
                return
            payload = first["payload"]
            # minicpmo-serve reads payload.tools and falls back to payload.system.tools.
            declared = payload.get("tools") or (payload.get("system") or {}).get("tools") or []
            tools = [str(tool["function"]["name"]) for tool in declared]
            self.tools.append(tools)
            if self.before_created is not None:
                await self.before_created(self.sessions)
            await self._send(
                ws,
                {
                    "type": "session.created",
                    "session_id": f"fake-{self.sessions}",
                    "mode": mode,
                    "model": self.model,
                    "session_config": {
                        "fc_duplex": bool(payload.get("fc_duplex")),
                        "generate_audio": bool(payload.get("generate_audio")),
                    },
                    "system_prefill": {"tokens": 0},
                },
            )
            await self._units(ws, mode, tools)
        finally:
            if self.before_release is None:
                self.active -= 1
            else:
                release = asyncio.ensure_future(self._release_later())
                self._releases.add(release)
                release.add_done_callback(self._releases.discard)

    async def _release_later(self) -> None:
        assert self.before_release is not None
        await self.before_release()
        self.active -= 1

    async def _units(self, ws: ServerConnection, mode: str, tools: list[str]) -> None:
        unit = 0
        tool_events: list[dict[str, Any]] = []
        standalone_events: list[dict[str, Any]] = []
        reply: list[str] = []
        calls = 0
        pending_calls: set[str] = set()

        async def close_after_limit() -> bool:
            if not self.close_after_units or unit < self.close_after_units:
                return False
            if self.close_after_tools_answered and pending_calls:
                return False
            await self._send(ws, {"type": "session.closed", "reason": "timeout"})
            if self.close_socket:
                await ws.close(1000, "timeout")
            else:
                await ws.wait_closed()
            return True

        async for text in ws:
            message = json.loads(text)
            self.received.append(message)
            kind = message.get("type")
            if kind == "input.append":
                data = message.get("input") or {}
                problem = self._unit_problem(data, mode)
                if problem:
                    await self._fail(ws, "invalid_request", problem)
                    continue
                if self.unit_delay:
                    await asyncio.sleep(self.unit_delay)
                started = {
                    "type": "response.unit.started",
                    "unit_index": unit,
                    "input_id": data.get("input_id"),
                    "tool_events": tool_events,
                    "standalone_events": standalone_events,
                }
                tool_events, standalone_events = [], []
                await self._send(ws, started)
                actions = self.script.get(unit, [])
                if not any(isinstance(action, Say) for action in actions):
                    # A unit in which the model says nothing ends its spoken part with listen.
                    listen = {"type": "response.spoken.end", "unit_index": unit, "reason": "listen"}
                    await self._send(ws, listen)
                    reply.clear()
                for action in actions:
                    if isinstance(action, Call) and action.name in tools:
                        calls += 1
                        events = action.events(unit, tools, reply, calls)
                    else:
                        events = action.events(unit, tools, reply)
                    for event in events:
                        await self._send(ws, event)
                        if event["type"] == "response.tool_call.done" and not event.get("error"):
                            pending_calls.add(str(event["tool_call_id"]))
                # minicpmo-serve names only the unit index here. input_id is in unit.started.
                if self.commit:
                    await self._send(ws, {"type": "response.unit.committed", "unit_index": unit})
                unit += 1
                if await close_after_limit():
                    return
            elif kind == "input.tool_result":
                pending_calls.discard(str(message.get("tool_call_id")))
                tool_events.append(
                    {"tool_call_id": message.get("tool_call_id"), "content": message.get("content")}
                )
                if await close_after_limit():
                    return
            elif kind == "input.standalone_event":
                standalone_events.append(
                    {"event_id": message.get("event_id"), "content": message.get("content")}
                )
            elif kind == "session.close":
                await self._send(ws, {"type": "session.closed", "reason": "client_closed"})
                await ws.close(1000)
                return
            else:
                await self._fail(ws, "invalid_request", f"unknown message type {kind}")

    @staticmethod
    def _init_problem(message: dict[str, Any]) -> str:
        if message.get("type") != "session.init":
            return "the first message must be session.init"
        payload = message.get("payload")
        if not isinstance(payload, dict):
            return "session.init needs a payload"
        for name in ("tts_prompt_audio_path", "ref_audio_path"):
            if name in payload:
                return f"{name} is not accepted on /v1/realtime, send base64"
        voice = payload.get("tts_prompt_audio")
        segments = (payload.get("system") or {}).get("segments") or []
        has_voice_segment = any(segment.get("kind") == "audio" for segment in segments)
        speaks = payload.get("fc_duplex") and payload.get("generate_audio")
        if speaks and not voice and not has_voice_segment:
            return "tts_prompt_audio is required when fc_duplex and generate_audio"
        if voice:
            found = _wav_format(base64.b64decode(voice))
            if found is None or found[:2] != (16_000, 1):
                return "tts_prompt_audio must be a 16 kHz mono WAV"
        return ""

    @staticmethod
    def _unit_problem(data: dict[str, Any], mode: str) -> str:
        audio = data.get("audio_base64")
        if not audio:
            return "audio_base64 is required in FC mode"
        raw = base64.b64decode(audio)
        if raw[:4] == b"RIFF":
            found = _wav_format(raw)
            if found != (16_000, 1, 16_000):
                return "a WAV unit must hold 16000 samples of 16 kHz mono audio"
        elif len(raw) != UNIT_BYTES:
            return f"a unit holds {UNIT_BYTES} bytes of float32 audio, not {len(raw)}"
        frames = data.get("video_frames") or []
        if mode == "omni":
            if len(frames) != 1:
                return "omni mode needs exactly one video frame per unit"
            image = base64.b64decode(frames[0])
            if not image.startswith((b"\xff\xd8\xff", b"\x89PNG")):
                return "the video frame is not a JPEG or PNG image"
        elif frames:
            return "audio mode takes no video frames"
        return ""


async def _main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=18765)
    parser.add_argument("--api-key", default=None)
    arguments = parser.parse_args()
    server = await FakeRealtimeServer(api_key=arguments.api_key, port=arguments.port).start()
    print(f"listening on {server.url}", flush=True)
    await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(_main())
