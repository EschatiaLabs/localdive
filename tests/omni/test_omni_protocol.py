import base64
import json

import numpy as np
import pytest

from localdive.omni import protocol
from localdive.omni.protocol import (
    Event,
    InitTimeout,
    InvalidRequest,
    ServerError,
    Spoken,
    SpokenEnd,
    ToolCall,
    WorkerBusy,
    close_error,
    decode_event,
    server_error,
)


def test_session_url_sets_model_and_mode_and_keeps_other_parameters():
    url = protocol.session_url(
        "ws://127.0.0.1:8000/v1/realtime?ref_audio_lang=en&mode=x", "m", "audio"
    )
    assert url == "ws://127.0.0.1:8000/v1/realtime?ref_audio_lang=en&model=m&mode=audio"


@pytest.mark.parametrize("url", ["http://127.0.0.1:8000/v1/realtime", "ws:///v1/realtime"])
def test_session_url_needs_a_websocket_address(url):
    with pytest.raises(ValueError):
        protocol.session_url(url)


def test_session_url_checks_the_mode():
    with pytest.raises(ValueError):
        protocol.session_url(protocol.DEFAULT_URL, mode="video")


def test_redact_url_hides_keys_in_the_query_and_the_user_part():
    url = "wss://user:secret@api.example.com/v1/realtime?api_key=secret&model=m"
    shown = protocol.redact_url(url)
    assert "secret" not in shown
    assert "model=m" in shown


def test_is_local_url():
    assert protocol.is_local_url("ws://127.0.0.1:8000/v1/realtime")
    assert protocol.is_local_url("ws://localhost:8000/v1/realtime")
    assert not protocol.is_local_url("wss://api.modelbest.cn/v1/realtime")


def test_audio_units_are_16000_little_endian_float32_samples():
    unit = np.linspace(-1, 1, protocol.UNIT_SAMPLES, dtype=np.float32)
    encoded = protocol.encode_audio(unit)
    assert len(base64.b64decode(encoded)) == 64_000
    np.testing.assert_array_equal(protocol.decode_audio(encoded), unit)
    with pytest.raises(ValueError):
        protocol.encode_audio(np.zeros(15_999, np.float32))


def test_omni_units_carry_exactly_one_frame_and_audio_units_none():
    silence = np.zeros(protocol.UNIT_SAMPLES, np.float32)
    message = protocol.input_append("u0", silence, ["frame"], mode="omni")
    assert message["type"] == "input.append"
    assert message["input"]["input_id"] == "u0"
    assert message["input"]["video_frames"] == ["frame"]
    with pytest.raises(ValueError):
        protocol.input_append("u0", silence, None, mode="omni")
    with pytest.raises(ValueError):
        protocol.input_append("u0", silence, ["a", "b"], mode="omni")
    with pytest.raises(ValueError):
        protocol.input_append("u0", silence, ["frame"], mode="audio")
    assert "video_frames" not in protocol.input_append("u0", silence, mode="audio")["input"]


def test_tool_results_and_standalone_events_carry_text_content():
    result = protocol.tool_result("call_1", {"ok": True})
    assert result == {
        "type": "input.tool_result",
        "tool_call_id": "call_1",
        "content": '{"ok": true}',
    }
    event = protocol.standalone_event("e1", "hello")
    assert event == {"type": "input.standalone_event", "event_id": "e1", "content": "hello"}
    assert protocol.session_close() == {"type": "session.close"}


def test_decode_tool_call_with_json_arguments():
    event = decode_event(
        json.dumps(
            {
                "type": "response.tool_call.done",
                "tool_call_id": "c1",
                "call": {"name": "click", "arguments": '{"x": 10, "y": 20}'},
                "error": "",
            }
        )
    )
    assert isinstance(event, ToolCall)
    assert (event.tool_call_id, event.name, event.arguments, event.error) == (
        "c1",
        "click",
        {"x": 10, "y": 20},
        "",
    )


@pytest.mark.parametrize(
    ("call", "error"),
    [
        ({"name": "click", "arguments": "{x"}, "not valid JSON"),
        ({"name": "click", "arguments": "[1]"}, "not a JSON object"),
        ({"arguments": "{}"}, "names no tool"),
    ],
)
def test_decode_tool_call_reports_unusable_calls(call, error):
    event = decode_event(
        json.dumps({"type": "response.tool_call.done", "tool_call_id": "c", "call": call})
    )
    assert isinstance(event, ToolCall)
    assert error in event.error


def test_decode_tool_call_keeps_an_error_of_the_server():
    message = {"type": "response.tool_call.done", "tool_call_id": "c", "call": {"name": "x"}}
    event = decode_event(json.dumps({**message, "error": {"message": "bad call"}}))
    assert event.reported == "bad call"
    assert event.error == ""
    assert decode_event(json.dumps({**message, "error": 500})).reported == "500"
    assert decode_event(json.dumps({**message, "error": ""})).reported == ""


def test_decode_spoken_delta_joins_text_steps_and_reads_the_audio():
    audio = np.arange(4, dtype="<f4")
    event = decode_event(
        json.dumps(
            {
                "type": "response.spoken.delta",
                "steps": [
                    {"kind": "text", "text": "Hel"},
                    {"kind": "pad"},
                    {"kind": "text", "text": "lo"},
                ],
                "audio": base64.b64encode(audio.tobytes()).decode(),
                "sample_rate": 24000,
            }
        )
    )
    assert isinstance(event, Spoken)
    assert event.text == "Hello"
    assert event.sample_rate == 24000
    np.testing.assert_array_equal(event.audio, audio)


def test_decode_output_delta_of_the_mode_without_function_calls():
    text = decode_event(json.dumps({"type": "response.output.delta", "kind": "text", "text": "hi"}))
    assert isinstance(text, Spoken) and text.text == "hi" and text.audio is None


def test_decode_spoken_end_and_errors_and_unknown_types():
    end = decode_event('{"type": "response.spoken.end", "reason": "listen", "full_text": "ok"}')
    assert isinstance(end, SpokenEnd) and (end.reason, end.full_text) == ("listen", "ok")
    nested = decode_event('{"type": "error", "error": {"code": "worker_busy", "message": "m"}}')
    assert isinstance(nested, ServerError) and (nested.code, nested.message) == ("worker_busy", "m")
    flat = decode_event('{"type": "error", "code": "x"}')
    assert flat.code == "x"
    other = decode_event('{"type": "response.think.delta", "delta": "hm"}')
    assert type(other) is Event and other.raw["delta"] == "hm"


@pytest.mark.parametrize("text", ["not json", "[]", '{"no": "type"}'])
def test_decode_rejects_messages_without_a_type(text):
    with pytest.raises(protocol.ProtocolError):
        decode_event(text)


def test_error_codes_and_close_codes_become_clear_exceptions():
    assert isinstance(server_error("worker_busy"), WorkerBusy)
    assert isinstance(server_error("init_timeout"), InitTimeout)
    assert isinstance(server_error("invalid_request", "bad"), InvalidRequest)
    assert "--max-active-sessions" in server_error("worker_busy").fix
    assert isinstance(close_error(1013), WorkerBusy)
    assert isinstance(close_error(1008, "init_timeout"), InitTimeout)
    assert close_error(1000).code == "closed"
    assert close_error(1008, "other").code == "policy"


def test_summary_leaves_audio_frames_and_voice_out():
    unit = protocol.input_append(
        "u1", np.zeros(protocol.UNIT_SAMPLES, np.float32), ["x" * 5000], mode="omni"
    )
    assert protocol.summary(unit) == {
        "input_id": "u1",
        "audio_bytes": 64_000,
        "frames": 1,
        "frame_chars": 5000,
    }
    init = protocol.session_init(
        {"fc_duplex": True, "generate_audio": True, "tts_prompt_audio": "A" * 9000, "tools": []}
    )
    assert "A" * 100 not in json.dumps(protocol.summary(init))
    spoken = {"type": "response.spoken.delta", "audio": "B" * 5000, "steps": []}
    assert protocol.summary(spoken)["audio"] == "[5000 characters]"
