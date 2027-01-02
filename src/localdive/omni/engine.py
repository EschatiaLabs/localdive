"""The omni session: a unit goes out every second, events come in, tool calls run on the desktop.

The model takes turns itself. LocalDive only stops its voice at once when the model says it
listens or when the user talks over it, runs one tool call at a time through the executor, and
tells the model when the user takes over the mouse.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from localdive.omni.client import EventLog, OmniClient, UnitPacer
from localdive.omni.protocol import (
    DEFAULT_URL,
    INPUT_RATE,
    Event,
    OmniError,
    ServerError,
    SessionClosed,
    Spoken,
    SpokenEnd,
    ToolCall,
    UnitCommitted,
    UnitStarted,
    redact_url,
    server_error,
)
from localdive.omni.tools import DesktopTools, result_content, system_prompt, tool_schemas
from localdive.omni.units import Frame, FrameSource, SpeechDetector, SpeechSink
from localdive.safety.killswitch import KillSwitch

#: Errors after which the session cannot go on.
_FATAL = {"worker_busy", "init_timeout", "unauthorized"}
#: How often in a row a session that the server ended is opened again.
_REOPEN = 5
#: A session that lived this long starts the count of reopens again, as CPM DIVE does.
_LIVED_SECONDS = 10.0
#: Seconds to wait before each new try when a reopen finds the server's slot still taken.
_BUSY_DELAYS = (0.5, 1.0, 2.0)
#: The longest wait for the commit of the last unit at the end of a run.
_COMMIT_SECONDS = 30.0
#: Frames kept to find what the model saw when it calls a tool.
_FRAMES = 8
#: A capture that takes longer than this sends the last frame instead, so audio stays on time.
_CAPTURE_SECONDS = 0.5

TAKEOVER_RESULT = {
    "status": "cancelled",
    "paused_by_takeover": True,
    "message": "The user took over the mouse or keyboard. Desktop control is paused. Tell the "
    "user, and call control_task with action resume only after the user asks to continue.",
}
PAUSED_RESULT = {
    "status": "paused",
    "message": "Desktop control is paused. Call control_task with action resume when the user "
    "asks to continue.",
}
CANCELLED_RESULT = {"status": "cancelled", "reason": "control_task cancel"}
HELD_RESULT = {
    "status": "paused",
    "message": "This action did not run: control_task pause came before it. Call the tool again "
    "to run it.",
}
WAIT_RESULT = {"status": "failed", "reason": "wait until the user asks you to continue"}
#: The microphone's block: a sent unit is judged in the steps the live detector uses.
_VOICE_BLOCK = 512


def _after(unit: np.ndarray, ended: float, taken_at: float) -> np.ndarray:
    """The end of a unit whose sound came after a takeover at taken_at. ended: when it ended."""
    return unit[max(unit.size - round((ended - taken_at) * INPUT_RATE), 0) :]


@dataclass
class OmniSettings:
    url: str = DEFAULT_URL
    model: str = "MiniCPM-o-5.5"
    #: omni: audio and one frame per unit. audio: audio only.
    mode: str = "omni"
    #: do: every tool. show: tools that change nothing. observe: no tools.
    tools: str = "do"
    generate_audio: bool = True
    voice_base64: str | None = None
    max_spoken_tokens: int | None = None
    #: How many image slices the model reads of a frame. CPM DIVE sends 2.
    max_slice_nums: int | None = 2
    #: Seconds until the run ends. 0: no limit.
    max_seconds: float = 0.0
    reopen: bool = True
    #: Offer the model a box as the last fallback place for clicks. Off: raw boxes miss.
    click_boxes: bool = False


def init_payload(settings: OmniSettings) -> dict[str, Any]:
    """session.init. The tools go in system.tools only, the one place the hosted API reads."""
    system: dict[str, Any] = {"segments": [{"kind": "text", "text": system_prompt(settings.tools)}]}
    tools = tool_schemas(settings.tools, settings.click_boxes)
    if tools:
        system["tools"] = tools
    payload: dict[str, Any] = {
        "fc_duplex": True,
        "generate_audio": settings.generate_audio,
        "system": system,
    }
    if settings.generate_audio and settings.voice_base64:
        payload["tts_prompt_audio"] = settings.voice_base64
    if settings.max_spoken_tokens:
        payload["max_spoken_tokens"] = int(settings.max_spoken_tokens)
    if settings.mode == "omni" and settings.max_slice_nums:
        payload["max_slice_nums"] = int(settings.max_slice_nums)
    return payload


@dataclass
class RunReport:
    units_sent: int = 0
    events: int = 0
    tool_calls: int = 0
    replies: list[str] = field(default_factory=list)
    sessions: int = 0
    reason: str = ""
    #: Seconds from the first unit to the first event of the model that is not bookkeeping.
    first_response: float | None = None


@dataclass
class _Call:
    call: ToolCall
    generation: int
    session: int
    frame: Frame | None


class OmniEngine:
    def __init__(
        self,
        settings: OmniSettings,
        source: Any,
        *,
        client: Callable[[OmniSettings], OmniClient] | None = None,
        frames: FrameSource | None = None,
        sink: SpeechSink | None = None,
        tools: DesktopTools | None = None,
        stop: KillSwitch | None = None,
        log: EventLog | None = None,
        pacer: UnitPacer | None = None,
        on_text: Callable[[str], None] = lambda text: None,
        on_reply: Callable[[str], None] = lambda text: None,
        on_notice: Callable[[str], None] = lambda text: None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.settings = settings
        self.source = source
        self.log = log or EventLog()
        self._make_client = client or self._default_client
        self.frames = frames
        self.sink = sink
        self.tools = tools if settings.tools != "observe" else None
        if stop is None:
            # The switch the executor of the tools reads, so a cancel stops the action itself.
            # Without tools no action runs, and nothing needs to read it.
            stop = self.tools.kill_switch() if self.tools is not None else KillSwitch()
        self.stop = stop
        self.pacer = pacer or UnitPacer()
        self.on_text = on_text
        self.on_reply = on_reply
        self.on_notice = on_notice
        self._clock = clock
        self.report = RunReport()
        self._offered = {tool["function"]["name"] for tool in tool_schemas(settings.tools)}
        self._payload = init_payload(settings)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._client: OmniClient | None = None
        self._session = 0
        # Units of the source, None at its end, or the error that stopped it.
        # Each unit with the time it came from the source.
        self._units: asyncio.Queue[tuple[np.ndarray, float] | BaseException | None] = (
            asyncio.Queue()
        )
        # A unit taken from the queue that no session has got yet. The next session sends it.
        self._pending: np.ndarray | None = None
        self._index = 0
        self._paced = 0
        self._started: float | None = None
        self._frames: OrderedDict[str, Frame] = OrderedDict()
        self._last_frame: Frame | None = None
        self._capture: asyncio.Future[Frame] | None = None
        self._current_input = ""
        self._last_sent = ""
        self._committed_input = ""
        self._committed = asyncio.Event()
        # unit_index -> input_id of this session. response.unit.committed names only the index.
        self._unit_inputs: dict[int, str] = {}
        self._background: set[asyncio.Future[Any]] = set()
        self._reply = ""
        # True from the first words of a reply until turn_eos or listen ends it.
        self._in_reply = False
        self._calls: asyncio.Queue[_Call] = asyncio.Queue()
        self._seen: set[str] = set()
        self._running: _Call | None = None
        self._generation = 0
        self._paused = False
        self._taken_over = False
        # From a takeover until the user talks: hears the units sent since, as resume waits on it.
        self._voice: SpeechDetector | None = None
        self._taken_at = 0.0
        # When the sound of the pending unit ended, for a source that records as it goes.
        self._ended = 0.0
        self._stopped_running = False
        self._event_ids = 0
        # The session in which the terminal last heard why the eyes model did not answer.
        self._eyes_named = 0
        #: True once run() has ended. A question still open then must not lead to an action.
        self.ended = False

    def _default_client(self, settings: OmniSettings) -> OmniClient:
        return OmniClient(settings.url, model=settings.model, mode=settings.mode, log=self.log)

    # The run

    async def run(self) -> RunReport:
        if self._payload["generate_audio"] and "tts_prompt_audio" not in self._payload:
            # minicpmo-serve refuses tool calling with speech but without a reference voice.
            raise OmniError(
                "The model needs a reference voice to speak.",
                "no_voice",
                "Run 'localdive setup --omni local' to download the voices, set [omni] voice, "
                "or answer in text with --no-voice-out.",
            )
        self._loop = asyncio.get_running_loop()
        producer: asyncio.Task[None] | None = None
        worker = asyncio.create_task(self._work())
        finished = False
        reopens = 0
        try:
            while True:
                if producer is None:
                    client = await self._open()
                    # The microphone opens once the model listens, so no word is lost waiting.
                    producer = asyncio.create_task(self._produce())
                else:
                    client = await self._reopen()
                opened = self._clock()
                outcome = await self._run_session(client)
                if self._clock() - opened >= _LIVED_SECONDS:
                    reopens = 0
                ended_by_server = outcome not in {"end", "limit", "stopped", "client_closed"}
                if ended_by_server and self.settings.reopen and reopens < _REOPEN:
                    reopens += 1
                    # The old socket closes first, so its slot on the server is free.
                    await client.disconnect()
                    self.log.write("local", "session.reopen", {"after": outcome})
                    self.on_notice(f"The server ended the session ({outcome}). Opening a new one.")
                    continue
                self.report.reason = outcome
                finished = True
                return self.report
        finally:
            self.ended = True
            if not finished:
                # Ctrl+C or an error: the running action stops and so does the model's voice.
                self._cancel_actions()
                if self.sink is not None:
                    self.sink.interrupt()
            tasks = [task for task in (producer, worker) if task is not None]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            if self._client is not None:
                await self._client.disconnect()
            self.source.close()
            if self.sink is not None:
                await asyncio.to_thread(self.sink.finish)
            self.log.write("local", "run.end", {"reason": self.report.reason})

    async def _open(self) -> OmniClient:
        client = self._make_client(self.settings)
        self.on_notice(f"Connecting to {redact_url(self.settings.url)}.")
        created = await client.open(self._payload)
        self.on_notice(f"Connected in {client.timings.get('created', 0.0):.1f} s. Talk to it.")
        self._client = client
        self._unit_inputs.clear()
        # A unit that an ended session did not commit never will be, so nothing waits for it.
        self._last_sent = ""
        self._committed_input = ""
        # minicpmo-serve numbers the calls of every session from tc_000001 again.
        self._seen.clear()
        self._session += 1
        self.report.sessions = self._session
        self.log.write(
            "local",
            "session.ready",
            {"session": self._session, "session_id": created.session_id, **client.timings},
        )
        return client

    async def _reopen(self) -> OmniClient:
        """A new session after the server ended one. A slot not yet free is tried again."""
        for delay in (*_BUSY_DELAYS, None):
            try:
                client = await self._open()
                break
            except OmniError as exc:
                if exc.code != "worker_busy" or delay is None:
                    raise
                self.log.write("local", "session.busy", {"retry_in": delay})
                await asyncio.sleep(delay)
        if self.source.live:
            self._drop_stale_units()
        return client

    def _drop_stale_units(self) -> None:
        """Microphone units recorded before session.created are old, so they are not sent."""
        kept: list[BaseException | None] = []
        dropped = 0
        while not self._units.empty():
            unit = self._units.get_nowait()
            if isinstance(unit, tuple):
                dropped += 1
            else:
                kept.append(unit)
        for item in kept:
            self._units.put_nowait(item)
        if self._pending is not None:
            self._pending = None
            dropped += 1
        if dropped:
            self.log.write("local", "units.dropped", {"count": dropped})

    async def _run_session(self, client: OmniClient) -> str:
        receiver = asyncio.create_task(self._receive(client))
        sender = asyncio.create_task(self._send(client))
        try:
            return await self._session_outcome(client, receiver, sender)
        finally:
            for task in (receiver, sender):
                task.cancel()
            await asyncio.gather(receiver, sender, return_exceptions=True)

    async def _session_outcome(
        self, client: OmniClient, receiver: asyncio.Task[str], sender: asyncio.Task[str]
    ) -> str:
        done, _ = await asyncio.wait({receiver, sender}, return_when=asyncio.FIRST_COMPLETED)
        if receiver in done:
            return receiver.result()
        try:
            outcome = sender.result()
        except OmniError as exc:
            self.log.write("local", "send.failed", {"error": str(exc), "code": exc.code})
            if exc.code in {"closed", "policy"}:
                # The server closed while a unit went out. The receiver tells why.
                return await receiver
            # The screen or the microphone failed: the session cannot go on.
            with contextlib.suppress(OmniError):
                await client.request_close()
            raise
        await self._finish(client, receiver)
        try:
            await asyncio.wait_for(asyncio.shield(receiver), 10)
        except TimeoutError:
            receiver.cancel()
        with contextlib.suppress(asyncio.CancelledError, OmniError):
            await receiver
        return outcome

    async def _finish(self, client: OmniClient, receiver: asyncio.Task[str]) -> None:
        """No more units: let the model answer the last one and the tools end, then close.

        A session that the server closes commits nothing more, so its end ends the wait too. A
        wait that runs out is a normal end as well: it is logged and the session closes.
        """
        committed = asyncio.ensure_future(self._all_committed())
        try:
            done, _ = await asyncio.wait(
                {committed, receiver}, timeout=_COMMIT_SECONDS, return_when=asyncio.FIRST_COMPLETED
            )
        finally:
            committed.cancel()
        if not done:
            self.log.write(
                "local", "commit.timeout", {"input_id": self._last_sent, "seconds": _COMMIT_SECONDS}
            )
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._tools_idle(), 60)
        await client.request_close()

    async def _all_committed(self) -> None:
        while self._last_sent and self._committed_input != self._last_sent:
            self._committed.clear()
            await self._committed.wait()

    def _eyes_error(self, problem: dict[str, str]) -> None:
        """Why the eyes model did not answer: logged each time, printed once a session."""
        self.log.write("local", "eyes.error", problem)
        if self._eyes_named != self._session:
            self._eyes_named = self._session
            self.on_notice(f"The eyes model did not answer: {problem['error']} {problem['fix']}")

    async def _tools_idle(self) -> None:
        while self._running is not None or not self._calls.empty() or self._background:
            await asyncio.sleep(0.05)

    # Units out

    async def _produce(self) -> None:
        try:
            async for unit in self.source:
                # A microphone tells when the unit was recorded: its echo filter may hold it.
                ended = getattr(self.source, "ended", None)
                await self._units.put((unit, self._clock() if ended is None else ended))
        except Exception as exc:
            # The sender raises it, so the run ends with the reason instead of waiting.
            await self._units.put(exc)
            return
        await self._units.put(None)

    def _remaining(self) -> float | None:
        if not self.settings.max_seconds or self._started is None:
            return None
        return self.settings.max_seconds - (self._clock() - self._started)

    async def _send(self, client: OmniClient) -> str:
        while True:
            remaining = self._remaining()
            if remaining is not None and remaining <= 0:
                return "limit"
            if self._pending is None:
                try:
                    unit = await asyncio.wait_for(self._units.get(), remaining)
                except TimeoutError:
                    return "limit"
                if unit is None:
                    return "end"
                if isinstance(unit, OmniError):
                    raise unit
                if isinstance(unit, BaseException):
                    raise OmniError(
                        f"The microphone stopped: {unit}",
                        "no_microphone",
                        "Check the input device and the microphone permission of the terminal, "
                        "or send a file with --audio-file.",
                    )
                self._pending, self._ended = unit
            unit = self._pending
            if not self.source.live:
                await self.pacer.wait(self._paced)
            input_id = f"u{self._index}"
            frames = None
            if client.mode == "omni":
                frame = await self._frame()
                self._frames[input_id] = frame
                while len(self._frames) > _FRAMES:
                    self._frames.popitem(last=False)
                frames = [frame.image_base64]
            # Only sound from after the takeover counts. A microphone unit ended when it came;
            # one of a file ends when it is sent.
            ended = self._ended if self.source.live else self._clock()
            if self._voice is not None and self._spoke(
                self._voice, _after(unit, ended, self._taken_at)
            ):
                self._voice = None
                self.log.write("local", "takeover.user_spoke", {"input_id": input_id})
            await client.append(input_id, unit, frames)
            self._pending = None
            self._paced += 1
            if self._started is None:
                self._started = self._clock()
            self._index += 1
            self._last_sent = input_id
            self.report.units_sent += 1

    @staticmethod
    def _spoke(voice: SpeechDetector, unit: np.ndarray) -> bool:
        blocks = range(0, unit.size, _VOICE_BLOCK)
        return any(voice.feed(unit[start : start + _VOICE_BLOCK]) for start in blocks)

    async def _frame(self) -> Frame:
        """A fresh frame, or the last one when the capture is slow."""
        if self.frames is None:
            raise OmniError(
                "Omni mode needs the screen.", "no_screen", "Run with --mode audio instead."
            )
        if self._capture is None or self._capture.done():
            self._capture = asyncio.ensure_future(asyncio.to_thread(self.frames.grab))
        wait = _CAPTURE_SECONDS if self._last_frame is not None else 10.0
        try:
            self._last_frame = await asyncio.wait_for(asyncio.shield(self._capture), wait)
        except TimeoutError:
            if self._last_frame is None:
                raise OmniError("The screen capture does not answer.", "no_screen") from None
            self.log.write("local", "frame.reused", {})
        except Exception as exc:
            if self._last_frame is None:
                raise OmniError(
                    f"The screen cannot be captured: {exc}",
                    "no_screen",
                    "Run with --mode audio, or give the terminal the screen recording permission.",
                ) from None
            self.log.write("local", "frame.reused", {"error": str(exc)})
        return self._last_frame

    # Events in

    async def _receive(self, client: OmniClient) -> str:
        try:
            async for event in client.events():
                self.report.events += 1
                reason = self._handle(event)
                if reason is not None:
                    return reason
        except OmniError as exc:
            if exc.code not in {"closed", "policy"}:
                raise
            # The connection dropped without session.closed.
            return "disconnected"
        return "client_closed"

    def _handle(self, event: Event) -> str | None:
        first = self.report.first_response is None and self._started is not None
        if first and isinstance(event, (Spoken, ToolCall)):
            self.report.first_response = round(self._clock() - self._started, 3)
        if isinstance(event, UnitStarted):
            self._current_input = event.input_id
            self._unit_inputs[event.unit_index] = event.input_id
        elif isinstance(event, Spoken):
            self._in_reply = True
            if event.text:
                self._reply += event.text
                self.on_text(event.text)
            if event.audio is not None and self.sink is not None:
                self.sink.play(event.audio, event.sample_rate)
        elif isinstance(event, SpokenEnd):
            self._end_reply(event)
        elif isinstance(event, ToolCall):
            self._take_call(event)
        elif isinstance(event, UnitCommitted):
            self._committed_input = event.input_id or self._unit_inputs.get(event.unit_index, "")
            self._committed.set()
        elif isinstance(event, ServerError):
            self.on_notice(f"The omni server reported {event.code}: {event.message}")
            if event.code in _FATAL:
                raise server_error(event.code, event.message)
        elif isinstance(event, SessionClosed):
            return event.reason or "closed"
        return None

    def _end_reply(self, event: SpokenEnd) -> None:
        """Every unit ends its spoken part. Only turn_eos and listen end a reply.

        slot_eos ends one unit of a reply that goes on. listen in a unit after turn_eos is the
        normal quiet after a reply, so only a reply that listen cuts stops the speakers.
        """
        if event.reason not in {"turn_eos", "listen"}:
            return
        cut = event.reason == "listen" and self._in_reply
        if event.reason == "turn_eos":
            text = (event.full_text or self._reply).strip()
            if text:
                self.report.replies.append(text)
                self.on_reply(text)
        self._reply = ""
        self._in_reply = False
        if self.sink is not None:
            if cut and self.sink.speaking:
                self.sink.interrupt()
                self.log.write("local", "playback.stopped", {"why": "listen"})
            self.sink.reply_ended()

    def user_spoke(self) -> None:
        """The microphone heard the user talk. Their voice wins over the model's."""
        if self.sink is not None and self.sink.speaking:
            self.sink.interrupt()
            self.log.write("local", "playback.stopped", {"why": "barge_in"})

    # Tool calls

    def _take_call(self, call: ToolCall) -> None:
        self.report.tool_calls += 1
        if call.tool_call_id in self._seen:
            self.log.write("local", "tool.duplicate", {"tool_call_id": call.tool_call_id})
            return
        self._seen.add(call.tool_call_id)
        if call.reported:
            # The server answered this call itself, so it is neither run nor answered here.
            self.log.write("local", "tool.server_error", {"tool_call_id": call.tool_call_id})
            return
        if call.error:
            self._answer_soon(call, {"status": "failed", "reason": call.error}, self._session)
        elif self.tools is None:
            self._answer_soon(
                call,
                {"status": "failed", "reason": "actions are off in this session"},
                self._session,
            )
        elif call.name not in self._offered:
            self._answer_soon(
                call, {"status": "failed", "reason": f"unknown tool {call.name}"}, self._session
            )
        elif call.name == "control_task":
            self._answer_soon(call, self._control(str(call.arguments.get("action"))), self._session)
        elif self._taken_over:
            # The user's hand holds every action until the model calls resume.
            self._answer_soon(call, PAUSED_RESULT, self._session)
        else:
            if self._paused:
                # The model paused itself. A new action from it is a new instruction, so it runs.
                self._paused = False
                self.log.write("local", "pause.ended", {"tool_call_id": call.tool_call_id})
            frame = self._frames.get(self._current_input) or self._last_frame
            self._calls.put_nowait(_Call(call, self._generation, self._session, frame))

    def _control(self, action: str) -> dict[str, Any]:
        if self.tools is not None:
            # Typing after a click on a field looks the field up again.
            self.tools.forget_focus()
        if action == "cancel":
            dropped = self._calls.qsize() + (self._running is not None)
            self._cancel_actions()
            return {"status": "done", "note": f"cancelled {dropped} actions"}
        if action == "pause":
            self._paused = True
            # The pause holds the actions queued before it. They are answered now and never run.
            while not self._calls.empty():
                item = self._calls.get_nowait()
                held = self._cancelled() if item.generation != self._generation else HELD_RESULT
                self._answer_soon(item.call, held, item.session)
            return {"status": "done", "note": "paused"}
        if action == "resume":
            if self._taken_over and self._voice is not None:
                # The user took the mouse and has said nothing since: resuming is theirs to ask.
                self.log.write("local", "resume.refused", {})
                return WAIT_RESULT
            self._paused = self._taken_over = False
            self.stop.resume()
            return {"status": "done", "note": "resumed"}
        if action == "mute_speech":
            if self.sink is not None:
                self.sink.interrupt()
            return {"status": "done", "note": "muted"}
        return {"status": "failed", "reason": f"unknown action {action}"}

    def _cancel_actions(self) -> None:
        self._generation += 1
        if self._running is not None and not self._stopped_running:
            self._stopped_running = True
            self.stop.stop()

    def took_over(self, active: bool = True, **_: Any) -> None:
        """The takeover watcher saw the user move the mouse. Safe from any thread."""
        if self._loop is None:
            return
        with contextlib.suppress(RuntimeError):
            self._loop.call_soon_threadsafe(self._take_over, bool(active))

    def _take_over(self, active: bool) -> None:
        if not active or self._taken_over:
            return
        self._taken_over = self._paused = True
        self._voice, self._taken_at = SpeechDetector(), self._clock()
        if self.tools is not None:
            self.tools.forget_focus()
        self._cancel_actions()
        self.log.write("local", "takeover", {})
        self.on_notice("You took over the mouse. Pending actions were cancelled.")
        self._event_soon(
            {
                "type": "user_took_over",
                "message": "The user moved the mouse or pressed a key. LocalDive cancelled "
                "pending actions and paused desktop control.",
            }
        )

    def waiting_for_confirmation(self, prompt: str) -> None:
        """A risky action waits for the user's yes. Safe from any thread."""
        running = self._running
        content = {
            "type": "waiting_for_confirmation",
            "action": running.call.name if running else "",
            "target": str(running.call.arguments.get("target", "")) if running else "",
        }
        if self._loop is not None:
            with contextlib.suppress(RuntimeError):
                self._loop.call_soon_threadsafe(self._event_soon, content)

    async def _work(self) -> None:
        while True:
            item = await self._calls.get()
            if item.generation != self._generation:
                self._answer_soon(item.call, self._cancelled(), item.session)
                continue
            self._running = item
            begun = self._clock()
            self.log.write(
                "local",
                "tool.started",
                {"tool_call_id": item.call.tool_call_id, "name": item.call.name},
            )
            shot = item.frame.shot if item.frame is not None else None
            try:
                assert self.tools is not None
                result = await asyncio.to_thread(
                    self.tools.run, item.call.name, dict(item.call.arguments), shot
                )
            except Exception as exc:
                result = {"status": "failed", "reason": str(exc)}
            except asyncio.CancelledError:
                # The run ends. The kill switch stays tripped, so the action in its thread stops.
                self._running = None
                raise
            problem = result.pop("local", None)
            if problem is not None:
                self._eyes_error(problem)
            self._running = None
            if self._stopped_running:
                self._stopped_running = False
                self.stop.reset()
            if item.generation != self._generation:
                result = self._cancelled()
            self.log.write(
                "local",
                "tool.finished",
                {
                    "tool_call_id": item.call.tool_call_id,
                    "status": result.get("status"),
                    "seconds": round(self._clock() - begun, 3),
                },
            )
            await self._answer(item.call, result, item.session)

    def _cancelled(self) -> dict[str, Any]:
        return TAKEOVER_RESULT if self._taken_over else CANCELLED_RESULT

    def _soon(self, work: Any) -> None:
        task = asyncio.ensure_future(work)
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    def _answer_soon(self, call: ToolCall, result: dict[str, Any], session: int) -> None:
        self._soon(self._answer(call, result, session))

    async def _answer(self, call: ToolCall, result: dict[str, Any], session: int) -> None:
        client = self._client
        if client is None or session != self._session or not client.is_open:
            # The call belongs to a session that ended. Its id means nothing to a new one.
            self.log.write("local", "tool.result_dropped", {"tool_call_id": call.tool_call_id})
            return
        with contextlib.suppress(OmniError):
            await client.tool_result(call.tool_call_id, result_content(result))

    def _event_soon(self, content: dict[str, Any]) -> None:
        self._event_ids += 1
        self._soon(self._event(f"e{self._event_ids}", content))

    async def _event(self, event_id: str, content: dict[str, Any]) -> None:
        client = self._client
        if client is None or not client.is_open:
            return
        with contextlib.suppress(OmniError):
            await client.standalone_event(event_id, content)
