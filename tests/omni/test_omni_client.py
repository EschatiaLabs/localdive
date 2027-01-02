import asyncio
import base64
import io
import json
import wave

import numpy as np
import pytest
from fake_server import Call, FakeRealtimeServer, Say

from localdive.omni.client import EventLog, OmniClient, UnitPacer
from localdive.omni.protocol import (
    InitTimeout,
    InvalidRequest,
    OmniError,
    SessionClosed,
    Spoken,
    SpokenEnd,
    ToolCall,
    UnitCommitted,
    UnitStarted,
    WorkerBusy,
)

SILENCE = np.zeros(16_000, np.float32)
POINT_TOOL = {
    "type": "function",
    "function": {"name": "point", "description": "Point.", "parameters": {"type": "object"}},
}


def _png() -> str:
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (8, 6), "white").save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode()


def _voice() -> str:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(16_000)
        writer.writeframes(b"\0\0" * 1600)
    return base64.b64encode(buffer.getvalue()).decode()


def _payload(**extra):
    return {"fc_duplex": True, "generate_audio": False, "tools": [], **extra}


def run(coroutine):
    return asyncio.run(asyncio.wait_for(coroutine, 20))


def test_handshake_returns_the_session_and_times_each_step():
    async def main():
        async with FakeRealtimeServer() as server:
            client = OmniClient(server.url, mode="audio")
            created = await client.open(_payload())
            assert created.session_id == "fake-1"
            assert created.mode == "audio"
            assert set(client.timings) == {"connect", "queue_done", "created"}
            assert client.timings["connect"] <= client.timings["created"]
            assert await client.close() == "client_closed"
            assert not client.is_open
            assert server.of_type("session.init")[0]["payload"]["fc_duplex"] is True

    run(main())


def test_the_key_goes_in_the_bearer_header_and_never_in_the_log(tmp_path):
    async def main():
        async with FakeRealtimeServer(api_key="s3cret-key") as server:
            log = EventLog(tmp_path / "events.jsonl")
            client = OmniClient(server.url, mode="audio", api_key="s3cret-key", log=log)
            await client.open(_payload())
            await client.close()
            log.close()
            assert server.headers[0]["Authorization"] == "Bearer s3cret-key"
            # The key never goes in a subprotocol: websockets prints a refused one in its error.
            assert server.headers[0]["Sec-WebSocket-Protocol"] == "map.realtime"
            assert "s3cret-key" not in repr(client)
            assert "s3cret-key" not in (tmp_path / "events.jsonl").read_text()

    run(main())


def test_init_goes_out_when_a_server_sends_no_queue_done(tmp_path):
    async def main():
        async with FakeRealtimeServer() as server:
            server.queue_done = False
            log = EventLog(tmp_path / "events.jsonl")
            client = OmniClient(server.url, mode="audio", log=log, queue_grace=0.2)
            created = await client.open(_payload())
            await client.close()
            log.close()
            assert created.session_id == "fake-1"
            assert "queue_done" not in client.timings
            lines = (tmp_path / "events.jsonl").read_text().splitlines()
            kinds = [json.loads(line)["type"] for line in lines]
            assert kinds.index("queue_done.missing") < kinds.index("session.init")

    run(main())


def test_a_session_that_is_never_created_times_out():
    async def main():
        async with FakeRealtimeServer(init_timeout=30.0) as server:
            server.queue_done = False
            client = OmniClient(server.url, mode="audio", handshake_timeout=0.3, queue_grace=5.0)
            with pytest.raises(OmniError) as error:
                await client.open(_payload())
            assert error.value.code == "init_timeout"
            assert "omni check" in error.value.fix
            assert not client.is_open

    run(main())


KEY = "Zm9v/YmFy+cXV4=="


def test_a_base64_key_connects_through_the_bearer_header():
    async def main():
        async with FakeRealtimeServer(api_key=KEY) as server:
            client = OmniClient(server.url, mode="audio", api_key=KEY)
            created = await client.open(_payload())
            await client.close()
            assert created.session_id == "fake-1"
            assert server.headers[0]["Authorization"] == f"Bearer {KEY}"

    run(main())


def test_a_failed_connect_never_prints_the_key(monkeypatch):
    import websockets.asyncio.client as ws_client

    async def broken(*args, **kwargs):
        raise ValueError(f"invalid subprotocol: map-api-key.{KEY}")

    monkeypatch.setattr(ws_client, "connect", broken)

    async def main():
        with pytest.raises(OmniError) as error:
            await OmniClient("ws://127.0.0.1:9/v1/realtime", api_key=KEY).open(_payload())
        assert error.value.code == "unreachable"
        assert KEY not in str(error.value) and KEY not in str(error.value.fix)

    run(main())


def test_a_wrong_key_is_a_clear_error():
    async def main():
        async with FakeRealtimeServer(api_key="right") as server:
            with pytest.raises(OmniError) as error:
                await OmniClient(server.url, api_key="wrong").open(_payload())
            assert error.value.code == "unauthorized"
            assert "wrong" not in str(error.value)

    run(main())


def test_an_unreachable_server_is_a_clear_error():
    async def main():
        with pytest.raises(OmniError) as error:
            await OmniClient("ws://127.0.0.1:9/v1/realtime", open_timeout=2).open(_payload())
        assert error.value.code == "unreachable"
        assert error.value.fix

    run(main())


def test_a_second_session_gets_worker_busy():
    async def main():
        async with FakeRealtimeServer(max_sessions=1) as server:
            first = OmniClient(server.url, mode="audio")
            await first.open(_payload())
            with pytest.raises(WorkerBusy) as error:
                await OmniClient(server.url, mode="audio").open(_payload())
            assert error.value.code == "worker_busy"
            await first.close()

    run(main())


def test_a_late_init_gets_init_timeout():
    async def main():
        async with FakeRealtimeServer(init_timeout=0.0) as server:
            with pytest.raises(InitTimeout):
                await OmniClient(server.url, mode="audio").open(_payload())

    run(main())


def test_the_fake_server_closes_late_sessions_with_1008():
    async def main():
        from websockets.asyncio.client import connect
        from websockets.exceptions import ConnectionClosed

        async with FakeRealtimeServer(init_timeout=0.1) as server:
            url = server.url + "?model=minicpm-o5-5-realtime&mode=audio"
            async with connect(url, subprotocols=["map.realtime"]) as ws:
                assert ws.subprotocol == "map.realtime"
                assert json.loads(await ws.recv()) == {"type": "session.queue_done"}
                error = json.loads(await ws.recv())
                assert error["error"]["code"] == "init_timeout"
                with pytest.raises(ConnectionClosed) as closed:
                    await ws.recv()
                assert closed.value.rcvd.code == 1008

    run(main())


def test_speech_without_a_voice_is_an_invalid_request():
    async def main():
        async with FakeRealtimeServer() as server:
            with pytest.raises(InvalidRequest):
                await OmniClient(server.url).open(_payload(generate_audio=True))

    run(main())


def test_units_events_tool_results_and_standalone_events():
    script = {
        0: [Say("Hello", seconds=0.1)],
        1: [Call("point", {"x": 1, "y": 2})],
    }

    async def main():
        async with FakeRealtimeServer(script) as server:
            client = OmniClient(server.url, mode="omni")
            await client.open(
                _payload(generate_audio=True, tts_prompt_audio=_voice(), tools=[POINT_TOOL])
            )
            frame = _png()
            seen = []
            for index in range(2):
                await client.append(f"u{index}", SILENCE, [frame])
                while True:
                    event = await client.recv()
                    seen.append(event)
                    if isinstance(event, UnitCommitted):
                        break
            call = next(event for event in seen if isinstance(event, ToolCall))
            assert (call.name, call.arguments) == ("point", {"x": 1, "y": 2})
            spoken = next(event for event in seen if isinstance(event, Spoken))
            assert spoken.text == "Hello" and spoken.audio.size == 2400
            assert any(isinstance(event, SpokenEnd) for event in seen)
            await client.tool_result(call.tool_call_id, {"ok": True})
            await client.standalone_event("e1", {"type": "user_took_over"})
            await client.append("u2", SILENCE, [frame])
            started = await client.recv()
            assert isinstance(started, UnitStarted) and started.input_id == "u2"
            assert started.raw["tool_events"][0]["tool_call_id"] == call.tool_call_id
            assert json.loads(started.raw["standalone_events"][0]["content"]) == {
                "type": "user_took_over"
            }
            await client.request_close()
            last = [event async for event in client.events()]
            assert isinstance(last[-1], SessionClosed) and last[-1].reason == "client_closed"
            await client.disconnect()

    run(main())


def test_the_server_rejects_a_unit_without_its_frame():
    async def main():
        async with FakeRealtimeServer() as server:
            client = OmniClient(server.url, mode="omni")
            await client.open(_payload())
            # The client itself refuses such a unit, so send the raw message.
            await client.send(
                {
                    "type": "input.append",
                    "input": {
                        "input_id": "u0",
                        "audio_base64": base64.b64encode(SILENCE.tobytes()).decode(),
                    },
                }
            )
            error = await client.recv()
            assert error.code == "invalid_request"
            await client.close()

    run(main())


def test_the_event_log_times_every_message_and_keeps_out_the_audio(tmp_path):
    async def main():
        async with FakeRealtimeServer({0: [Say("Hi", seconds=0.5)]}) as server:
            log = EventLog(tmp_path / "events.jsonl")
            client = OmniClient(server.url, mode="audio", log=log)
            await client.open(_payload())
            await client.append("u0", SILENCE)
            async for event in client.events():
                if isinstance(event, UnitCommitted):
                    break
            await client.close()
            log.close()

    run(main())
    lines = [json.loads(line) for line in (tmp_path / "events.jsonl").read_text().splitlines()]
    kinds = [(line["dir"], line["type"]) for line in lines]
    assert ("send", "session.init") in kinds
    assert ("send", "input.append") in kinds
    assert ("recv", "response.spoken.delta") in kinds
    assert ("recv", "session.closed") in kinds
    times = [line["t"] for line in lines]
    assert times == sorted(times)
    spoken = next(line for line in lines if line["type"] == "response.spoken.delta")
    assert spoken["audio_samples"] == 12_000
    assert max(len(json.dumps(line)) for line in lines) < 1000


def test_the_pacer_holds_units_to_one_per_second():
    now = [100.0]
    waits = []

    async def sleep(seconds):
        waits.append(round(seconds, 3))
        now[0] += seconds

    async def main():
        pacer = UnitPacer(1.0, clock=lambda: now[0], sleep=sleep)
        for index in range(3):
            await pacer.wait(index)
            now[0] += 0.25  # sending takes a quarter second

    asyncio.run(main())
    assert waits == [0.75, 0.75]
