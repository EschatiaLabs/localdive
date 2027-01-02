"""An asyncio client for one realtime session of MiniCPM-o 5.5, local or hosted."""

from __future__ import annotations

import asyncio
import json
import threading
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import suppress
from pathlib import Path
from typing import IO, Any

import numpy as np

from localdive.omni.protocol import (
    DEFAULT_MODEL,
    SUBPROTOCOL,
    Event,
    OmniError,
    QueueDone,
    ServerError,
    SessionClosed,
    SessionCreated,
    close_error,
    decode_event,
    input_append,
    redact_url,
    server_error,
    session_close,
    session_init,
    session_url,
    standalone_event,
    summary,
    tool_result,
)

#: Seconds the whole handshake may take. The first session after a server start took 40 s.
HANDSHAKE_SECONDS = 120.0
#: Seconds to wait for session.queue_done before session.init goes out anyway.
QUEUE_GRACE_SECONDS = 3.0
#: The subprotocol prefix that carries an API key.
KEY_SUBPROTOCOL = "map-api-key."


class EventLog:
    """One JSON line per sent message and per received event, timed with the monotonic clock.

    t counts seconds from the opening of the log, mono is the raw monotonic reading. Audio,
    frames and the reference voice are left out, only their sizes stay.
    """

    def __init__(self, path: Path | None = None, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._start = clock()
        self._lock = threading.Lock()
        self._handle: IO[str] | None = None
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            self._handle = path.open("w", encoding="utf-8")

    def write(self, direction: str, kind: str, fields: dict[str, Any] | None = None) -> None:
        if self._handle is None:
            return
        now = self._clock()
        record = {"t": round(now - self._start, 4), "mono": round(now, 4), "dir": direction}
        record.update(type=kind, **(fields or {}))
        line = json.dumps(record, ensure_ascii=False, default=str)
        with self._lock:
            if self._handle is not None:
                self._handle.write(line + "\n")
                self._handle.flush()

    def close(self) -> None:
        with self._lock:
            handle, self._handle = self._handle, None
        if handle is not None:
            handle.close()


class UnitPacer:
    """Holds input.append to one unit per unit_seconds, the pace of a live microphone."""

    def __init__(
        self,
        unit_seconds: float = 1.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
    ) -> None:
        self.unit_seconds = unit_seconds
        self._clock = clock
        self._sleep = sleep
        self._start: float | None = None

    async def wait(self, index: int) -> None:
        if self._start is None:
            self._start = self._clock()
        delay = self._start + index * self.unit_seconds - self._clock()
        if delay > 0:
            await self._sleep(delay)


class OmniClient:
    """One session: open() runs the handshake, then send units and read events.

    Only one task may read events at a time. The API key travels in the Authorization header
    and never reaches a log or a message.
    """

    def __init__(
        self,
        url: str,
        *,
        model: str = DEFAULT_MODEL,
        mode: str = "omni",
        api_key: str | None = None,
        log: EventLog | None = None,
        open_timeout: float = 20.0,
        handshake_timeout: float = HANDSHAKE_SECONDS,
        queue_grace: float = QUEUE_GRACE_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.url = session_url(url, model, mode)
        self.mode = mode
        self._api_key = (api_key or "").strip() or None
        self._log = log or EventLog()
        self._open_timeout = open_timeout
        self._handshake_timeout = handshake_timeout
        self._queue_grace = queue_grace
        self._clock = clock
        self._ws: Any = None
        self._close_sent = False
        self.session: SessionCreated | None = None
        #: Seconds from the start of open() to the socket, session.queue_done and session.created.
        self.timings: dict[str, float] = {}

    def __repr__(self) -> str:
        return f"OmniClient({redact_url(self.url)!r}, mode={self.mode!r})"

    @property
    def is_open(self) -> bool:
        return self._ws is not None

    async def open(self, payload: dict[str, Any]) -> SessionCreated:
        """Connect, wait for session.queue_done, send session.init, wait for session.created.

        minicpmo-serve sends session.queue_done first; the hosted API may not send it, so init
        goes out after queue_grace seconds without it. The first session after a server start
        can take a minute to be created.
        """
        try:
            from websockets.asyncio.client import connect
            from websockets.exceptions import InvalidHandshake, InvalidStatus
            from websockets.typing import Subprotocol
        except ImportError:
            raise OmniError(
                "The omni engine needs the websockets package.",
                "missing",
                "Install it with: pip install 'localdive[omni]'",
            ) from None
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        protocols = [Subprotocol(SUBPROTOCOL)]
        if self._api_key:
            # minicpmo-serve and browsers of the hosted API read the key from a subprotocol.
            protocols.append(Subprotocol(f"{KEY_SUBPROTOCOL}{self._api_key}"))
        begun = self._clock()
        self._log.write("send", "connect", {"url": redact_url(self.url)})
        try:
            self._ws = await connect(
                self.url,
                subprotocols=protocols,
                additional_headers=headers,
                max_size=None,
                open_timeout=self._open_timeout,
                compression=None,
            )
        except InvalidStatus as exc:
            status = exc.response.status_code
            if status in {401, 403}:
                raise OmniError(
                    f"The omni server refused the API key (HTTP {status}).",
                    "unauthorized",
                    "Set the variable that [omni] api_key_env names to a valid key.",
                ) from None
            raise OmniError(
                f"The omni server at {redact_url(self.url)} answered HTTP {status}.",
                "http",
                "Check [omni] url. minicpmo-serve takes sessions at /v1/realtime.",
            ) from None
        except (OSError, TimeoutError, InvalidHandshake) as exc:
            raise OmniError(
                f"Cannot reach the omni server at {redact_url(self.url)}: {exc}",
                "unreachable",
                "Start minicpmo-serve (see docs/omni.md), or set [omni] url.",
            ) from None
        self.timings["connect"] = self._clock() - begun
        chosen = str(self._ws.subprotocol or "")
        if chosen.startswith(KEY_SUBPROTOCOL):
            chosen = KEY_SUBPROTOCOL + "[redacted]"
        self._log.write("recv", "connected", {"subprotocol": chosen})
        try:
            async with asyncio.timeout(self._handshake_timeout):
                try:
                    await asyncio.wait_for(self._expect(QueueDone), self._queue_grace)
                    self.timings["queue_done"] = self._clock() - begun
                except TimeoutError:
                    self._log.write("local", "queue_done.missing", {})
                await self.send(session_init(payload))
                created = await self._expect(SessionCreated)
        except TimeoutError:
            await self.disconnect()
            raise OmniError(
                f"The omni server did not create the session within {self._handshake_timeout:g} "
                "seconds.",
                "init_timeout",
                "The first session after a server start is slow. Run localdive omni check once "
                "after starting the server, then try again.",
            ) from None
        except BaseException:
            await self.disconnect()
            raise
        self.timings["created"] = self._clock() - begun
        self.session = created
        return created  # type: ignore[return-value]

    async def _expect(self, kind: type[Event]) -> Event:
        while True:
            event = await self.recv()
            if isinstance(event, ServerError):
                raise server_error(event.code, event.message)
            if isinstance(event, SessionClosed):
                raise OmniError(
                    f"The omni server closed the session during the handshake ({event.reason}).",
                    "closed",
                )
            if isinstance(event, kind):
                return event

    def _socket(self) -> Any:
        if self._ws is None:
            raise OmniError("The omni session is not open.", "closed")
        return self._ws

    async def send(self, message: dict[str, Any]) -> None:
        from websockets.exceptions import ConnectionClosed

        socket = self._socket()
        self._log.write("send", str(message["type"]), summary(message))
        try:
            await socket.send(json.dumps(message, ensure_ascii=False))
        except ConnectionClosed as exc:
            raise self._closed(exc) from None

    async def recv(self) -> Event:
        from websockets.exceptions import ConnectionClosed

        socket = self._socket()
        try:
            message = await socket.recv()
        except ConnectionClosed as exc:
            raise self._closed(exc) from None
        event = decode_event(message)
        fields = summary(event.raw)
        audio = getattr(event, "audio", None)
        if audio is not None:
            fields["audio_samples"] = int(audio.size)
        self._log.write("recv", event.type, fields)
        return event

    def _closed(self, exc: Exception) -> OmniError:
        received = getattr(exc, "rcvd", None)
        code = getattr(received, "code", None)
        reason = str(getattr(received, "reason", "") or "")
        self._log.write("recv", "disconnected", {"code": code, "reason": reason})
        return close_error(code, reason)

    async def events(self) -> AsyncIterator[Event]:
        """Events until session.closed, or until the socket closes after session.close."""
        while True:
            try:
                event = await self.recv()
            except OmniError as exc:
                if exc.code == "closed" and self._close_sent:
                    return
                raise
            yield event
            if isinstance(event, SessionClosed):
                return

    async def append(
        self, input_id: str, audio: np.ndarray, frames: list[str] | None = None
    ) -> None:
        await self.send(input_append(input_id, audio, frames, mode=self.mode))

    async def tool_result(self, tool_call_id: str, content: str | dict[str, Any]) -> None:
        await self.send(tool_result(tool_call_id, content))

    async def standalone_event(self, event_id: str, content: str | dict[str, Any]) -> None:
        await self.send(standalone_event(event_id, content))

    async def request_close(self) -> None:
        """Send session.close once. The task that reads events sees session.closed."""
        if self._ws is None or self._close_sent:
            return
        self._close_sent = True
        with suppress(OmniError):
            await self.send(session_close())

    async def close(self, timeout: float = 5.0) -> str:
        """End the session when no other task reads events. Returns the reason of the server."""
        reason = ""
        if self._ws is None:
            return reason

        async def drain() -> str:
            async for event in self.events():
                if isinstance(event, SessionClosed):
                    return event.reason
            return ""

        try:
            await self.request_close()
            reason = await asyncio.wait_for(drain(), timeout)
        except (OmniError, TimeoutError):
            pass
        finally:
            await self.disconnect()
        return reason

    async def disconnect(self) -> None:
        socket, self._ws = self._ws, None
        if socket is not None:
            await socket.close()
