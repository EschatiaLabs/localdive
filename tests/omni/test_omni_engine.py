import asyncio
import contextlib
import json
import threading
import time

import numpy as np
import pytest
from fake_server import Call, FakeRealtimeServer, Say
from PIL import Image
from test_omni_tools import FakeApi

from localdive.interfaces import Shot
from localdive.omni.client import EventLog, OmniClient, UnitPacer
from localdive.omni.engine import (
    HELD_RESULT,
    PAUSED_RESULT,
    TAKEOVER_RESULT,
    WAIT_RESULT,
    OmniEngine,
    OmniSettings,
    init_payload,
)
from localdive.omni.tools import DesktopTools
from localdive.omni.units import FileSource, FrameSource, SpeechSink
from localdive.safety.killswitch import KillSwitch, StoppedError

SILENCE = np.zeros(16_000, np.float32)
#: One unit in which the user talks: well above the level of the speech detector.
VOICE = (0.1 * np.sin(2 * np.pi * 220 * np.arange(16_000) / 16_000)).astype(np.float32)
#: The user said "wait" in the first 0.3 s of a unit, then took the mouse before it ended.
STRADDLE = np.concatenate([VOICE[:4_800], SILENCE[4_800:]])


class Screen:
    def __init__(self):
        self.shot = Shot(Image.new("RGB", (1600, 1000), "white"), 1, (0, 0), 1.0)
        self.captures = 0

    def capture(self, monitor=None):
        self.captures += 1
        return self.shot


class Player:
    def __init__(self):
        self.calls = []

    def enqueue(self, samples, rate):
        self.calls.append("enqueue")

    def stop(self):
        self.calls.append("stop")

    def begin(self):
        self.calls.append("begin")

    def close(self):
        self.calls.append("close")


class LiveSource:
    """Silence for ever, as a microphone in a quiet room."""

    live = True

    def __init__(self):
        self.closed = False

    async def __aiter__(self):
        while True:
            await asyncio.sleep(0.01)
            yield SILENCE

    def close(self):
        self.closed = True


def _engine(server, units=4, *, tools="do", mode="omni", api=None, log=None, **extra):
    settings = OmniSettings(url=server.url, mode=mode, tools=tools, generate_audio=False)
    screen = Screen()
    stop = extra.pop("stop", None)
    if stop is None and not hasattr(api, "_get_runtime"):
        stop = KillSwitch()  # a fake api has no executor; the real one brings its own switch
    engine = OmniEngine(
        settings,
        extra.pop("source", None) or FileSource([SILENCE] * units),
        frames=FrameSource(screen) if mode == "omni" else None,
        tools=DesktopTools(api or FakeApi()),
        stop=stop,
        log=log,
        pacer=extra.pop("pacer", None) or UnitPacer(0.0),
        **extra,
    )
    return engine, screen


def run(coroutine):
    return asyncio.run(asyncio.wait_for(coroutine, 30))


def test_init_puts_tools_in_system_tools_only():
    payload = init_payload(OmniSettings(voice_base64="V", max_spoken_tokens=30))
    assert "tools" not in payload
    click = next(t for t in payload["system"]["tools"] if t["function"]["name"] == "click")
    assert "box" not in click["function"]["parameters"]["properties"]
    assert [tool["function"]["name"] for tool in payload["system"]["tools"]][0] == "annotate_screen"
    assert payload["system"]["segments"][0]["kind"] == "text"
    assert payload["fc_duplex"] is True
    assert payload["tts_prompt_audio"] == "V"
    assert payload["max_spoken_tokens"] == 30
    assert payload["max_slice_nums"] == 2
    audio = init_payload(
        OmniSettings(mode="audio", tools="observe", generate_audio=False, voice_base64="V")
    )
    assert "max_slice_nums" not in audio and "tts_prompt_audio" not in audio
    assert "tools" not in audio["system"]


def test_a_file_run_sends_every_unit_with_a_frame_and_logs_the_events(tmp_path):
    script = {1: [Say("Hello there", seconds=0.2)]}
    replies = []

    async def main():
        async with FakeRealtimeServer(script) as server:
            log = EventLog(tmp_path / "events.jsonl")
            engine, screen = _engine(server, 4, log=log, on_reply=replies.append)
            report = await engine.run()
            log.close()
            return server, report, screen

    server, report, screen = run(main())
    units = server.of_type("input.append")
    assert [unit["input"]["input_id"] for unit in units] == ["u0", "u1", "u2", "u3"]
    assert all(len(unit["input"]["video_frames"]) == 1 for unit in units)
    assert server.of_type("session.close")
    assert report.units_sent == 4 and report.sessions == 1
    assert report.reason == "end"
    assert replies == ["Hello there"]
    assert report.first_response is not None
    assert screen.captures >= 1
    lines = [json.loads(line) for line in (tmp_path / "events.jsonl").read_text().splitlines()]
    kinds = [line["type"] for line in lines]
    assert kinds.count("input.append") == 4
    assert "response.unit.committed" in kinds and "session.ready" in kinds
    assert kinds[-1] == "run.end"


def test_audio_mode_sends_no_frames():
    async def main():
        async with FakeRealtimeServer({}) as server:
            engine, screen = _engine(server, 2, mode="audio")
            await engine.run()
            return server, screen

    server, screen = run(main())
    assert all("video_frames" not in unit["input"] for unit in server.of_type("input.append"))
    assert screen.captures == 0


def test_tool_calls_run_through_the_tools_and_are_answered_once():
    script = {
        1: [Call("click", {"target": "Send button"}, call_id="c1")],
        2: [Call("click", {"target": "Send button"}, call_id="c1")],  # a duplicate id
    }
    api = FakeApi()

    async def main():
        async with FakeRealtimeServer(script) as server:
            engine, _ = _engine(server, 5, api=api)
            report = await engine.run()
            return server, report

    server, report = run(main())
    results = server.of_type("input.tool_result")
    assert [result["tool_call_id"] for result in results] == ["c1"]
    assert json.loads(results[0]["content"])["status"] == "done"
    assert api.calls[0][0] == "click"
    assert report.tool_calls == 2


def test_a_call_the_server_failed_is_neither_run_nor_answered():
    class Broken(Call):
        def events(self, unit, tools):
            events = super().events(unit, tools)
            events[-2]["error"] = "could not parse the call"
            return events

    api = FakeApi()

    async def main():
        async with FakeRealtimeServer({1: [Broken("click", {"target": "x"})]}) as server:
            engine, _ = _engine(server, 3, api=api)
            await engine.run()
            return server

    server = run(main())
    assert server.of_type("input.tool_result") == []
    assert api.calls == []


def test_observe_offers_no_tools_and_refuses_calls():
    async def main():
        async with FakeRealtimeServer({1: [Call("click", {"target": "x"})]}) as server:
            engine, _ = _engine(server, 3, tools="observe")
            await engine.run()
            return server

    server = run(main())
    assert server.tools == [[]]
    assert server.of_type("input.tool_result") == []  # the fake model only calls offered tools


def test_a_takeover_cancels_the_running_action_pauses_and_tells_the_model():
    stop = KillSwitch()
    started = threading.Event()

    def slow_click(target=None, **kwargs):
        started.set()
        while not stop.stopped:
            threading.Event().wait(0.01)
        raise_stopped = StoppedError("Task stopped")
        return {"ok": False, "code": "stopped", "error": str(raise_stopped)}

    api = FakeApi(click=slow_click)
    script = {
        1: [Call("click", {"target": "Send"}, call_id="c1")],
        6: [Call("click", {"target": "Send"}, call_id="c2")],
        # The user asks to continue in unit 7.
        8: [Call("control_task", {"action": "resume"}, call_id="c3")],
        9: [Call("press_keys", {"keys": ["enter"]}, call_id="c4")],
    }
    voice = _Voice(12, spoken=(7,), wait_at=2)

    async def main():
        async with FakeRealtimeServer(script) as server:
            engine, _ = _engine(server, api=api, stop=stop, source=voice, on_notice=voice.notice)

            async def take_over():
                await asyncio.to_thread(started.wait, 10)
                engine.took_over(True)

            watcher = asyncio.create_task(take_over())
            await engine.run()
            await watcher
            return server

    server = run(main())
    results = {
        r["tool_call_id"]: json.loads(r["content"]) for r in server.of_type("input.tool_result")
    }
    assert results["c1"] == TAKEOVER_RESULT
    assert results["c2"] == PAUSED_RESULT
    assert results["c3"]["status"] == "done"
    assert results["c4"]["status"] == "done"
    events = [json.loads(e["content"]) for e in server.of_type("input.standalone_event")]
    assert [event["type"] for event in events] == ["user_took_over"]
    assert not stop.stopped  # ready for the next action


def test_control_task_cancel_drops_queued_actions():
    def slow(keys):
        threading.Event().wait(0.3)
        return {"ok": True}

    api = FakeApi(press_keys=slow)
    script = {
        1: [
            Call("press_keys", {"keys": ["a"]}, call_id="k1"),
            Call("press_keys", {"keys": ["b"]}, call_id="k2"),
            Call("control_task", {"action": "cancel"}, call_id="cancel"),
        ],
    }

    async def main():
        async with FakeRealtimeServer(script) as server:
            engine, _ = _engine(server, 4, api=api)
            await engine.run()
            return server

    server = run(main())
    results = {
        r["tool_call_id"]: json.loads(r["content"]) for r in server.of_type("input.tool_result")
    }
    assert results["cancel"]["status"] == "done"
    assert results["k2"]["status"] == "cancelled"
    assert set(results) == {"k1", "k2", "cancel"}


def test_playback_stops_when_the_model_listens_and_when_the_user_talks(tmp_path):
    player = Player()
    sink = SpeechSink(player, tmp_path / "said.wav")
    script = {
        # A reply that goes on in the next unit, where the model listens instead: it is cut.
        0: [Say("One", seconds=2.0, reason="slot_eos")],
        2: [Say("Two", seconds=2.0)],
    }

    async def main():
        async with FakeRealtimeServer(script) as server:
            log = EventLog(tmp_path / "events.jsonl")
            engine, _ = _engine(server, 4, sink=sink, log=log)
            engine.settings.generate_audio = True
            task = asyncio.create_task(engine.run())
            while player.calls.count("enqueue") < 2:
                await asyncio.sleep(0.01)
            engine.user_spoke()
            await task
            log.close()

    run(main())
    assert player.calls[:3] == ["enqueue", "stop", "begin"]  # listen stops the first reply
    assert "stop" in player.calls[3:]  # the user talked over the second one
    lines = [json.loads(line) for line in (tmp_path / "events.jsonl").read_text().splitlines()]
    why = [line["why"] for line in lines if line["type"] == "playback.stopped"]
    assert why == ["listen", "barge_in"]
    assert sink.saved_seconds == 4.0


def test_a_session_the_server_ends_is_opened_again(tmp_path):
    async def main():
        async with FakeRealtimeServer({}) as server:
            server.close_after_units = 2
            log = EventLog(tmp_path / "events.jsonl")
            # Paced, so the server's close arrives before the next unit goes out.
            engine, _ = _engine(server, 5, log=log, pacer=UnitPacer(0.05))
            report = await engine.run()
            log.close()
            return server, report

    server, report = run(main())
    assert report.sessions == 3
    assert [u["input"]["input_id"] for u in server.of_type("input.append")] == [
        "u0",
        "u1",
        "u2",
        "u3",
        "u4",
    ]
    assert len(server.of_type("session.init")) == 3
    kinds = [
        json.loads(line)["type"] for line in (tmp_path / "events.jsonl").read_text().splitlines()
    ]
    assert kinds.count("session.reopen") == 2


def test_max_seconds_ends_a_live_run():
    source = LiveSource()

    async def main():
        async with FakeRealtimeServer({}) as server:
            engine, _ = _engine(server, source=source, mode="audio")
            engine.settings.max_seconds = 0.3
            report = await engine.run()
            return report

    report = run(main())
    assert report.reason == "limit"
    assert report.units_sent >= 2
    assert source.closed


def test_a_busy_server_ends_the_run_with_a_clear_error():
    from localdive.omni.protocol import WorkerBusy

    async def main():
        async with FakeRealtimeServer({}, max_sessions=0) as server:
            engine, _ = _engine(server, 2)
            try:
                await engine.run()
            except WorkerBusy as exc:
                return exc
        return None

    assert run(main()) is not None


def test_the_default_client_uses_the_settings():
    engine = OmniEngine(
        OmniSettings(url="ws://127.0.0.1:1/v1/realtime", mode="audio"), FileSource([])
    )
    client = engine._default_client(engine.settings)
    assert isinstance(client, OmniClient)
    assert "model=MiniCPM-o-5.5" in client.url and "mode=audio" in client.url


def test_cancelling_the_run_stops_the_running_action_and_the_session_tasks():
    stop = KillSwitch()
    started = threading.Event()
    saw_stop = threading.Event()

    def slow_click(target=None, **kwargs):
        started.set()
        for _ in range(500):
            if stop.stopped:
                saw_stop.set()
                return {"ok": False, "code": "stopped", "error": "Task stopped"}
            threading.Event().wait(0.01)
        return {"ok": True}

    script = {1: [Call("click", {"target": "Send"}, call_id="c1")]}

    async def main():
        async with FakeRealtimeServer(script) as server:
            api = FakeApi(click=slow_click)
            engine, _ = _engine(server, source=LiveSource(), api=api, stop=stop)
            task = asyncio.create_task(engine.run())
            await asyncio.to_thread(started.wait, 10)
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            return [
                t.get_coro().__qualname__
                for t in asyncio.all_tasks()
                if not t.done() and t.get_coro().__qualname__.startswith("OmniEngine.")
            ]

    left = run(main())
    assert saw_stop.wait(1.0)  # Ctrl+C trips the kill switch the action reads
    assert left == []


def test_a_file_run_closes_once_the_last_unit_is_committed():
    async def main():
        async with FakeRealtimeServer({}) as server:
            engine, _ = _engine(server, 2)
            begun = time.monotonic()
            report = await asyncio.wait_for(engine.run(), 10)
            return report, time.monotonic() - begun

    report, seconds = run(main())
    assert report.reason == "end"
    assert seconds < 5  # the commit names the unit index only, and that is enough


def _played(script, units, tmp_path, *, barge_in_after=0):
    player = Player()
    sink = SpeechSink(player, tmp_path / "said.wav")

    async def main():
        async with FakeRealtimeServer(script) as server:
            engine, _ = _engine(server, units, sink=sink, pacer=UnitPacer(0.05))
            task = asyncio.create_task(engine.run())
            if barge_in_after:
                while player.calls.count("enqueue") < barge_in_after:
                    await asyncio.sleep(0.01)
                engine.user_spoke()
            return await task

    return run(main()), player


def test_a_reply_over_several_units_is_one_reply(tmp_path):
    script = {
        1: [Say("The download button is", reason="slot_eos")],
        2: [Say("at the top", reason="slot_eos")],
        3: [Say("right.", reason="turn_eos")],
    }
    report, _ = _played(script, 6, tmp_path)
    assert report.replies == ["The download button is at the top right."]


def test_the_listen_after_a_finished_reply_lets_its_end_play(tmp_path):
    report, player = _played({0: [Say("One", seconds=3.0)]}, 3, tmp_path)
    assert player.calls == ["enqueue", "close"]  # no stop: turn_eos had ended the reply


def test_after_a_barge_in_the_rest_of_the_reply_stays_quiet(tmp_path):
    script = {
        0: [Say("The download", seconds=2.0, reason="slot_eos")],
        1: [Say("button is", seconds=2.0, reason="slot_eos")],
        2: [Say("at the top.", seconds=2.0, reason="turn_eos")],
        4: [Say("Next reply.", seconds=0.5)],
    }
    report, player = _played(script, 6, tmp_path, barge_in_after=1)
    stop = player.calls.index("stop")
    # slot_eos does not turn the player back on: only the next reply is heard.
    assert player.calls[stop:].count("enqueue") == 1
    assert player.calls[-2:] == ["enqueue", "close"]


def test_calls_of_a_new_session_run_though_their_ids_start_again(monkeypatch):
    import localdive.omni.engine as engine_module

    # Two reopens give exactly three sessions; each ends after its unit-1 tool has answered.
    monkeypatch.setattr(engine_module, "_REOPEN", 2)

    # The tool outlives the closing unit: an immediate close at three units would close the
    # socket first and drop the result, testing scheduling speed instead of restarting ids.
    def press_keys(keys):
        time.sleep(0.15)
        return {"ok": True, "summary": f"pressed {keys}"}

    api = FakeApi(press_keys=press_keys)
    # Every session calls a tool in its second unit, and every call is tc_000001.
    script = {1: [Call("press_keys", {"keys": ["enter"]})]}

    async def main():
        async with FakeRealtimeServer(script) as server:
            server.close_after_units = 3
            server.close_after_tools_answered = True
            engine, _ = _engine(server, 9, api=api, source=LiveSource(), pacer=UnitPacer(0.05))
            report = await engine.run()
            return server, report

    server, report = run(main())
    assert report.sessions == 3
    ids = [r["tool_call_id"] for r in server.of_type("input.tool_result")]
    assert ids == ["tc_000001"] * 3
    assert [call[0] for call in api.calls] == ["press_keys"] * 3


class BrokenMicrophone(LiveSource):
    """A microphone that gives one unit and then fails, as a device that is unplugged."""

    async def __aiter__(self):
        yield SILENCE
        raise RuntimeError("the input device went away")


def _fails(engine):
    import pytest

    from localdive.omni.protocol import OmniError

    async def main():
        with pytest.raises(OmniError) as error:
            await asyncio.wait_for(engine.run(), 10)
        return error.value

    return main()


def test_a_screen_that_cannot_be_captured_ends_the_run_with_a_clear_error():
    async def main():
        async with FakeRealtimeServer({}) as server:
            engine, _ = _engine(server, source=LiveSource())
            engine.frames = None
            return await _fails(engine)

    error = run(main())
    assert error.code == "no_screen"


def test_a_microphone_that_fails_ends_the_run_with_a_clear_error():
    async def main():
        async with FakeRealtimeServer({}) as server:
            engine, _ = _engine(server, source=BrokenMicrophone(), mode="audio")
            return await _fails(engine)

    error = run(main())
    assert error.code == "no_microphone"
    assert "the input device went away" in str(error)


def _reopened(units=7, source=None, mode="omni", **server_settings):
    async def main():
        async with FakeRealtimeServer({}, max_sessions=server_settings.pop("slots", 1)) as server:
            server.close_after_units = 2
            for name, value in server_settings.items():
                setattr(server, name, value)
            log = []
            engine, _ = _engine(server, units, pacer=UnitPacer(0.05), source=source, mode=mode)
            engine.log.write = lambda direction, kind, data=None: log.append((kind, data))
            if source is not None:
                engine.settings.max_seconds = 1.5
            report = await engine.run()
            return server, report, log

    return run(main())


def test_the_old_socket_closes_before_a_new_session_opens():
    server, report, _ = _reopened(close_socket=False, slots=2)
    assert report.sessions == 4 and report.reason == "end"
    assert server.most_connections == 1


def test_the_reopen_count_starts_again_after_a_session_that_lived(monkeypatch):
    import localdive.omni.engine as engine_module

    monkeypatch.setattr(engine_module, "_REOPEN", 1)
    monkeypatch.setattr(engine_module, "_LIVED_SECONDS", 0.0)
    server, report, _ = _reopened(units=9)
    assert report.sessions == 5 and report.reason == "end"


class FedMicrophone:
    """A microphone the test speaks into: each put is one unit, None ends it."""

    live = True

    def __init__(self):
        self.queue = asyncio.Queue()
        self.closed = False

    async def __aiter__(self):
        while (unit := await self.queue.get()) is not None:
            yield unit

    def close(self):
        self.closed = True


def _fed_run(server_settings, speak, seconds=10, script=None, api=None):
    """A run with FedMicrophone. speak(microphone, engine, log, server) feeds it on events."""
    microphone = FedMicrophone()

    async def main():
        async with FakeRealtimeServer(script or {}) as server:
            log = []
            engine, _ = _engine(server, 0, source=microphone, mode="audio", api=api)
            engine.log.write = lambda direction, kind, data=None: log.append((kind, data))
            for name, value in server_settings(microphone, engine, server).items():
                setattr(server, name, value)
            speaker = asyncio.create_task(speak(microphone, engine, log, server))
            report = await engine.run()
            await speaker
            return server, report, log

    # Shorter than the wait for a commit, so a run that waits on a lost unit fails here.
    return asyncio.run(asyncio.wait_for(main(), seconds))


async def _until(check):
    while not check():
        await asyncio.sleep(0)


def _sessions_ready(log):
    return sum(1 for kind, _ in log if kind == "session.ready")


def test_microphone_units_from_before_a_new_session_are_dropped():
    def settings(microphone, engine, server):
        async def before_created(number):
            if number == 2:
                # The user talks while the new session opens. At session.created that is old.
                for _ in range(3):
                    microphone.queue.put_nowait(SILENCE)
                await _until(lambda: engine._units.qsize() == 3)

        return {"close_after_units": 2, "before_created": before_created}

    async def speak(microphone, engine, log, server):
        for _ in range(2):
            microphone.queue.put_nowait(SILENCE)
        await _until(lambda: any(kind == "units.dropped" for kind, _ in log))
        microphone.queue.put_nowait(SILENCE)
        microphone.queue.put_nowait(None)

    server, report, log = _fed_run(settings, speak)
    assert [data["count"] for kind, data in log if kind == "units.dropped"] == [3]
    assert report.sessions == 2 and report.reason == "end"
    assert [m["input"]["input_id"] for m in server.of_type("input.append")] == ["u0", "u1", "u2"]


def test_a_unit_the_old_session_never_committed_does_not_hold_the_end():
    def settings(microphone, engine, server):
        async def before_created(number):
            if number == 2:
                # The microphone stops while the new session opens, so the new one sends nothing.
                microphone.queue.put_nowait(None)
                await _until(lambda: engine._units.qsize() == 1)

        # The server closes after two units and never commits the second.
        return {"close_after_units": 2, "before_created": before_created, "commit": False}

    async def speak(microphone, engine, log, server):
        for _ in range(2):
            microphone.queue.put_nowait(SILENCE)

    server, report, log = _fed_run(settings, speak)
    assert report.sessions == 2 and report.reason == "end"
    assert not any(kind == "commit.timeout" for kind, _ in log)


def test_a_session_closed_before_its_last_commit_ends_the_wait():
    def settings(microphone, engine, server):
        return {"close_after_units": 1, "commit": False}

    async def speak(microphone, engine, log, server):
        microphone.queue.put_nowait(SILENCE)
        microphone.queue.put_nowait(None)

    server, report, log = _fed_run(settings, speak)
    assert report.reason == "end"
    assert not any(kind == "commit.timeout" for kind, _ in log)


def test_a_commit_that_never_comes_ends_the_run_as_usual(monkeypatch):
    import localdive.omni.engine as engine_module

    monkeypatch.setattr(engine_module, "_COMMIT_SECONDS", 0.2)

    def settings(microphone, engine, server):
        return {"commit": False}

    async def speak(microphone, engine, log, server):
        microphone.queue.put_nowait(SILENCE)
        microphone.queue.put_nowait(None)

    server, report, log = _fed_run(settings, speak)
    assert report.reason == "end" and report.sessions == 1
    assert [kind for kind, _ in log].count("commit.timeout") == 1
    assert server.of_type("session.close")


def test_pause_holds_the_calls_already_waiting():
    def slow(target=None, **kwargs):
        threading.Event().wait(0.3)
        return {"ok": True}

    api = FakeApi(click=slow)
    script = {
        1: [
            Call("click", {"target": "A"}, call_id="c1"),
            Call("click", {"target": "B"}, call_id="c2"),
            Call("control_task", {"action": "pause"}, call_id="pause"),
        ],
    }

    async def main():
        async with FakeRealtimeServer(script) as server:
            engine, _ = _engine(server, 4, api=api)
            await engine.run()
            return server

    server = run(main())
    results = {
        r["tool_call_id"]: json.loads(r["content"]) for r in server.of_type("input.tool_result")
    }
    assert results["pause"]["status"] == "done"
    assert results["c2"] == HELD_RESULT
    assert len(api.calls) <= 1


def test_a_takeover_stops_a_real_localdive_action(tmp_path, monkeypatch):
    results, events = _real_click(tmp_path, monkeypatch, take_over=True)
    assert results["c1"] == TAKEOVER_RESULT
    assert events == []  # the click never reached the mouse


def test_without_a_takeover_the_same_click_reaches_the_mouse(tmp_path, monkeypatch):
    results, events = _real_click(tmp_path, monkeypatch, take_over=False)
    # The fake screen never changes, so the executor reports the click as unverified.
    assert results["c1"]["status"] == "failed"
    assert ("click", 25, 50) in events


def _real_click(tmp_path, monkeypatch, take_over):
    from localdive import api as real_api
    from localdive.a11y.types import Snapshot
    from localdive.interfaces import Point
    from localdive.perception.windows import NoWindows

    started = threading.Event()

    class SlowGrounder:
        def locate(self, shot, target, window=None):
            started.set()
            threading.Event().wait(0.5)
            return Point(25, 50, note=target)

    class Actuator:
        def __init__(self):
            self.events = []

        def move(self, x, y, **kwargs):
            self.events.append(("move", x, y))

        def click(self, x, y, button="left", double=False):
            self.events.append(("click", x, y))

    class Elements:
        def snapshot(self, max_elements=200, timeout_s=1.5, window=None):
            return Snapshot("TestApp", "Editor", (), "fake")

    actuator = Actuator()
    runtime = real_api.Runtime(
        {"action_log": str(tmp_path / "actions.jsonl"), "takeover": False},
        screen=Screen(),
        actuator=actuator,
        grounder=SlowGrounder(),
        elements=Elements(),
        windows=NoWindows("no desktop in tests"),
    )
    monkeypatch.setattr(real_api, "_runtime", runtime)
    # A target that asks for no confirmation, so the click goes through when nobody takes over.
    script = {1: [Call("click", {"target": "Download"}, call_id="c1")]}

    async def main():
        async with FakeRealtimeServer(script) as server:
            engine, _ = _engine(server, 8, api=real_api)
            assert engine.stop is runtime.stop  # one switch, the one the executor reads

            async def watch():
                await asyncio.to_thread(started.wait, 10)
                if take_over:
                    engine.took_over(True)

            watcher = asyncio.create_task(watch())
            await engine.run()
            await watcher
            return server

    server = run(main())
    results = {
        r["tool_call_id"]: json.loads(r["content"]) for r in server.of_type("input.tool_result")
    }
    return results, actuator.events


def test_speech_without_a_voice_fails_before_it_connects():
    import pytest

    from localdive.omni.protocol import OmniError

    async def main():
        async with FakeRealtimeServer({}) as server:
            settings = OmniSettings(url=server.url, mode="audio", generate_audio=True)
            engine = OmniEngine(settings, FileSource([SILENCE]), stop=KillSwitch())
            with pytest.raises(OmniError) as error:
                await engine.run()
            return server, error.value

    server, error = run(main())
    assert error.code == "no_voice"
    assert server.sessions == 0  # no session.init that the server would refuse


def test_a_reopen_waits_out_a_busy_slot(monkeypatch):
    import localdive.omni.engine as engine_module

    monkeypatch.setattr(engine_module, "_BUSY_DELAYS", (0.01, 0.01, 0.01))

    def settings(microphone, engine, server):
        async def before_release():
            # The ended session keeps its slot until the server turned the new client away once.
            await _until(lambda: server.rejected >= 1)

        return {"close_after_units": 2, "before_release": before_release}

    async def speak(microphone, engine, log, server):
        for _ in range(2):
            microphone.queue.put_nowait(SILENCE)
        await _until(lambda: _sessions_ready(log) == 2)
        microphone.queue.put_nowait(SILENCE)
        microphone.queue.put_nowait(None)

    server, report, log = _fed_run(settings, speak)
    assert report.sessions == 2 and report.reason == "end"
    assert server.rejected >= 1
    assert any(kind == "session.busy" for kind, _ in log)


def test_an_eyes_model_that_does_not_answer_is_named_once_a_session():
    from test_omni_tools import EYES_DOWN

    notices = []
    script = {0: [Call("click", {"target": "Download"})], 1: [Call("click", {"target": "Save"})]}

    def settings(microphone, engine, server):
        engine.on_notice = notices.append
        return {"close_after_units": 3}

    async def speak(microphone, engine, log, server):
        def answered():
            return len(server.of_type("input.tool_result"))

        for count in (1, 2):
            microphone.queue.put_nowait(SILENCE)
            await _until(lambda count=count: answered() == count)
        microphone.queue.put_nowait(SILENCE)  # the third unit: the server ends the session
        await _until(lambda: _sessions_ready(log) == 2)
        microphone.queue.put_nowait(SILENCE)
        await _until(lambda: answered() == 3)
        microphone.queue.put_nowait(None)

    server, report, log = _fed_run(settings, speak, script=script, api=FakeApi(click=EYES_DOWN))
    contents = [r["content"] for r in server.of_type("input.tool_result")]
    assert len(contents) == 3 and all("or ask the user" in c for c in contents)
    assert not any("Ollama" in c for c in contents)
    named = [n for n in notices if "Cannot connect to Ollama" in n]
    assert report.sessions == 2 and len(named) == 2  # once in each session
    assert all("Run 'localdive doctor'" in n for n in named)
    targets = [data["target"] for kind, data in log if kind == "eyes.error"]
    assert targets == ["Download", "Save", "Download"]


class _Voice:
    """Silent units, with the user's voice, or sound, in the spoken ones.

    The engine sends units as fast as it gets them, so the units from wait_at on wait until the
    engine tells of the takeover: no test races the thread that takes over. The unit at wait_at
    ends right after the takeover. A spoken unit after it comes one unit's length later, so all
    of its sound is from after the takeover.
    """

    live = False

    def __init__(self, count, spoken=(), wait_at=None, sound=None):
        self.count, self.spoken, self.wait_at = count, spoken, wait_at
        self.sound = VOICE if sound is None else sound
        self.taken = False

    def notice(self, text):
        self.taken = self.taken or text.startswith("You took over")

    async def __aiter__(self):
        for index in range(self.count):
            while self.wait_at is not None and index >= self.wait_at and not self.taken:
                await asyncio.sleep(0.01)
            if self.wait_at is not None and index > self.wait_at and index in self.spoken:
                await asyncio.sleep(1.0)
            yield self.sound if index in self.spoken else SILENCE

    def close(self):
        pass


def _paused_run(script, units, take_over_at=None, spoken=(), sound=None):
    """Run a script on a slow click; take_over_at starts the user's takeover at that click.

    The click is in unit 1, and spoken holds the indexes of the units in which the user talks.
    """
    stop = KillSwitch()
    clicked = []

    def slow_click(target=None, **kwargs):
        clicked.append(target)
        if target == take_over_at:
            engine.took_over(True)
            while not stop.stopped:
                threading.Event().wait(0.01)
            return {"ok": False, "code": "stopped", "error": "Task stopped"}
        threading.Event().wait(0.3)
        return {"ok": True}

    api = FakeApi(click=slow_click)

    async def main():
        nonlocal engine
        async with FakeRealtimeServer(script) as server:
            voice = _Voice(units, spoken, 2 if take_over_at else None, sound)
            engine, _ = _engine(server, api=api, stop=stop, source=voice, on_notice=voice.notice)
            await engine.run()
            return server

    engine = None
    server = run(main())
    results = {
        r["tool_call_id"]: json.loads(r["content"]) for r in server.of_type("input.tool_result")
    }
    return results, clicked, [call[0] for call in api.calls]


def test_the_models_own_pause_holds_only_the_calls_queued_before_it():
    script = {
        1: [Call("click", {"target": "A"}, call_id="c1")],
        2: [
            Call("click", {"target": "B"}, call_id="c2"),
            Call("control_task", {"action": "pause"}, call_id="pause"),
        ],
        # Take C: the model paused itself, then asked to scroll. Its next call resumes and runs.
        5: [Call("scroll", {"direction": "down"}, call_id="c3")],
        6: [Call("click", {"target": "D"}, call_id="c4")],
    }
    results, clicked, done = _paused_run(script, 9)
    assert results["c1"]["status"] == "done"  # it was running, so the pause let it finish
    assert results["c2"] == HELD_RESULT
    assert results["c3"]["status"] == "done"
    assert results["c4"]["status"] == "done"
    assert clicked == ["A", "D"] and "scroll" in done


def test_a_takeover_still_holds_until_the_model_calls_resume():
    script = {
        1: [Call("click", {"target": "A"}, call_id="c1")],
        # A pause of its own and a new action do not end the user's takeover.
        5: [Call("control_task", {"action": "pause"}, call_id="pause")],
        6: [Call("scroll", {"direction": "down"}, call_id="c2")],
        # The user asks to continue in unit 7.
        8: [Call("control_task", {"action": "resume"}, call_id="resume")],
        9: [Call("scroll", {"direction": "down"}, call_id="c3")],
    }
    results, clicked, done = _paused_run(script, 12, take_over_at="A", spoken=(7,))
    assert results["c1"] == TAKEOVER_RESULT
    assert results["c2"] == PAUSED_RESULT
    assert results["c3"]["status"] == "done"
    assert done.count("scroll") == 1


def test_a_resume_before_the_user_speaks_after_a_takeover_is_refused():
    script = {
        1: [Call("click", {"target": "A"}, call_id="c1")],
        # In the A/B the model resumed by itself 2.2 s after the user took the mouse.
        4: [Call("control_task", {"action": "resume"}, call_id="early")],
        5: [Call("scroll", {"direction": "down"}, call_id="c2")],
        # The user talks in unit 6, then the model resumes.
        7: [Call("control_task", {"action": "resume"}, call_id="asked")],
        8: [Call("scroll", {"direction": "down"}, call_id="c3")],
    }
    results, clicked, done = _paused_run(script, 11, take_over_at="A", spoken=(6,))
    assert results["early"] == WAIT_RESULT
    assert WAIT_RESULT["reason"] == "wait until the user asks you to continue"
    assert results["c2"] == PAUSED_RESULT
    assert results["asked"]["status"] == "done"
    assert results["c3"]["status"] == "done"
    assert done.count("scroll") == 1


def test_speech_from_before_the_takeover_does_not_let_the_model_resume():
    script = {
        # The user asked for the click in units 0 and 1, then took the mouse while it ran.
        1: [Call("click", {"target": "A"}, call_id="c1")],
        8: [Call("control_task", {"action": "resume"}, call_id="resume")],
        9: [Call("scroll", {"direction": "down"}, call_id="c2")],
    }
    results, clicked, done = _paused_run(script, 12, take_over_at="A", spoken=(0, 1))
    assert results["resume"] == WAIT_RESULT
    assert results["c2"] == PAUSED_RESULT
    assert "scroll" not in done


def test_the_models_own_pause_resumes_without_the_users_voice():
    script = {
        1: [Call("control_task", {"action": "pause"}, call_id="pause")],
        3: [Call("control_task", {"action": "resume"}, call_id="resume")],
        4: [Call("scroll", {"direction": "down"}, call_id="c1")],
    }
    results, clicked, done = _paused_run(script, 7)
    assert results["resume"]["status"] == "done"
    assert results["c1"]["status"] == "done"


def test_the_control_task_tool_says_the_next_action_resumes_a_pause():
    from localdive.omni import tools

    schema = next(tool for tool in tools.TOOLS if tool["function"]["name"] == "control_task")
    assert "your next action resumes" in schema["function"]["description"]


def test_a_takeover_and_a_pause_end_typing_into_the_clicked_field(monkeypatch):
    forgot = []
    monkeypatch.setattr(
        DesktopTools, "forget_focus", lambda self: forgot.append(True), raising=False
    )
    _paused_run({1: [Call("click", {"target": "A"}, call_id="c1")]}, 5, take_over_at="A")
    taken = len(forgot)
    _paused_run({1: [Call("control_task", {"action": "pause"}, call_id="pause")]}, 4)
    assert (taken, len(forgot)) == (1, 2)


def test_speech_in_the_unit_in_flight_at_the_takeover_does_not_let_the_model_resume():
    script = {
        1: [Call("click", {"target": "A"}, call_id="c1")],
        # Unit 2 holds the user's "wait" from before the takeover. Then the model resumes.
        5: [Call("control_task", {"action": "resume"}, call_id="resume")],
        6: [Call("scroll", {"direction": "down"}, call_id="c2")],
    }
    results, clicked, done = _paused_run(script, 10, take_over_at="A", spoken=(2,), sound=STRADDLE)
    assert results["resume"] == WAIT_RESULT
    assert results["c2"] == PAUSED_RESULT


@pytest.mark.parametrize(
    "ended, heard",
    [(99.0, 0), (100.0, 0), (100.5, 8_000), (101.0, 16_000), (103.0, 16_000)],
)
def test_only_the_sound_after_the_takeover_is_heard(ended, heard):
    from localdive.omni.engine import _after

    # A takeover at 100.0 s, and a unit of one second whose sound ended at ended.
    assert _after(VOICE, ended, 100.0).size == heard


def test_speech_the_echo_filter_held_counts_from_when_it_was_recorded():
    """The echo filter holds the microphone for the first 0.64 s of a reply.

    The user talks from 0.51 to 1.02 s, the reply plays from 0.9 s and the user takes the mouse at
    1.12 s. The unit that ends at 1.0 s comes out of the filter at 1.57 s: all of it is from
    before the takeover, so it lets no resume through.
    """
    from localdive.omni.units import MicrophoneSource
    from localdive.voice.echo import EchoFilter

    now = [0.0]

    class Device:
        feed = None

        def __init__(self, on_block, device=None, rate=16_000):
            Device.feed = on_block

        def open(self):
            pass

        def close(self):
            pass

    echo = EchoFilter()
    source = MicrophoneSource(echo=echo, microphone=Device, clock=lambda: now[0])
    reply = (0.02 * np.sin(2 * np.pi * 1_000 * np.arange(512) / 16_000)).astype(np.float32)
    said = np.concatenate([SILENCE[:8_192], VOICE[:8_192], SILENCE, SILENCE])

    async def main():
        async with FakeRealtimeServer({}) as server:
            log = []
            engine, _ = _engine(server, source=source, mode="audio", clock=lambda: now[0])
            engine.log.write = lambda direction, kind, data=None: log.append((kind, data))
            running = asyncio.create_task(engine.run())
            await _until(lambda: Device.feed is not None and source._queue is not None)
            for index in range(56):  # blocks of 32 ms
                now[0] = (index + 1) * 512 / 16_000
                if index >= 28:
                    echo.played(reply, 16_000)
                Device.feed(said[index * 512 : (index + 1) * 512])
                if index == 34:
                    engine.took_over(True)
                for _ in range(30):
                    await asyncio.sleep(0)
            await _until(lambda: engine.report.units_sent == 1)
            running.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await running
            return log, engine

    log, engine = run(main())
    kinds = [kind for kind, _ in log]
    assert "takeover" in kinds and "takeover.user_spoke" not in kinds
    assert engine._ended == 1.0
