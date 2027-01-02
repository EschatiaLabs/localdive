import asyncio
import base64
import json
import threading
import wave

import numpy as np
import pytest
from fake_server import FakeRealtimeServer
from typer.testing import CliRunner

from localdive import cli
from localdive.config import load_config, save_config
from localdive.omni import cli as omni_cli
from localdive.omni import engine as omni_engine
from localdive.omni import units
from localdive.omni.client import UnitPacer
from localdive.omni.protocol import OmniError

runner = CliRunner()


def _wav(path, seconds=0.5, rate=16_000):
    samples = (np.zeros(int(seconds * rate))).astype("<i2")
    with wave.open(str(path), "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(rate)
        writer.writeframes(samples.tobytes())
    return path


@pytest.fixture
def server():
    """The fake server on a loop of its own, as a server in another process would be."""
    loop = asyncio.new_event_loop()
    fake = FakeRealtimeServer()
    started = threading.Event()

    def serve():
        asyncio.set_event_loop(loop)
        loop.run_until_complete(fake.start())
        started.set()
        loop.run_forever()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    assert started.wait(10)
    yield fake
    asyncio.run_coroutine_threadsafe(fake.stop(), loop).result(10)
    loop.call_soon_threadsafe(loop.stop)
    thread.join(10)


@pytest.fixture
def voice(tmp_path, monkeypatch):
    path = _wav(tmp_path / "voice.wav", 0.1)
    encoded = base64.b64encode(path.read_bytes()).decode()
    monkeypatch.setattr(omni_cli, "voice", lambda config: encoded)
    return encoded


@pytest.fixture
def fast(monkeypatch):
    """Units go out without waiting a second each, and a file ends with one silent unit."""
    monkeypatch.setattr(omni_engine, "UnitPacer", lambda: UnitPacer(0.0))
    real = units.file_units
    monkeypatch.setattr(units, "file_units", lambda path: real(path, tail_units=1))


@pytest.mark.parametrize("mode", ["audio", "omni"])
def test_check_prints_the_handshake_and_exits_0(server, voice, mode):
    result = runner.invoke(cli.app, ["omni", "check", "--url", server.url, "--mode", mode])
    assert result.exit_code == 0, result.output
    assert "Handshake: socket" in result.output
    assert "session.created" in result.output
    assert "First event after the unit: response.unit.started" in result.output
    assert "Closed: client_closed" in result.output
    init = server.of_type("session.init")[0]["payload"]
    assert init["tts_prompt_audio"] == voice
    assert "annotate_screen" in [tool["function"]["name"] for tool in init["system"]["tools"]]
    unit = server.of_type("input.append")[0]["input"]
    assert len(unit.get("video_frames") or []) == (1 if mode == "omni" else 0)


def test_check_of_a_server_that_is_not_there_exits_1(voice):
    result = runner.invoke(cli.app, ["omni", "check", "--url", "ws://127.0.0.1:9/v1/realtime"])
    assert result.exit_code == 1
    assert "Cannot reach the omni server" in result.output
    assert "Fix:" in result.output


def test_a_server_off_this_computer_needs_consent(monkeypatch):
    monkeypatch.delenv(omni_cli.CONSENT_ENV, raising=False)
    with pytest.raises(OmniError) as error:
        omni_cli.require_consent("wss://api.example.org/v1/realtime", {"consent": ""})
    assert error.value.code == "consent"
    with pytest.raises(OmniError):
        omni_cli.require_consent("wss://api.example.org/v1/realtime", {"consent": "other.org"})
    omni_cli.require_consent("wss://api.example.org/v1/realtime", {"consent": "api.example.org"})
    omni_cli.require_consent("ws://127.0.0.1:8000/v1/realtime", {"consent": ""})
    monkeypatch.setenv(omni_cli.CONSENT_ENV, "1")
    omni_cli.require_consent("wss://api.example.org/v1/realtime", {"consent": ""})


def test_check_refuses_a_remote_server_without_consent(monkeypatch):
    monkeypatch.delenv(omni_cli.CONSENT_ENV, raising=False)
    result = runner.invoke(cli.app, ["omni", "check", "--url", "wss://api.example.org/v1/realtime"])
    assert result.exit_code == 1
    assert "not on this computer" in result.output


def test_a_file_session_in_observe_mode_logs_every_unit_and_event(server, fast, tmp_path):
    audio = _wav(tmp_path / "ask.wav", 2.5, 44_100)
    events = tmp_path / "events.jsonl"
    arguments = ["omni", "--url", server.url, "--mode", "audio", "--audio-file", str(audio)]
    arguments += ["--observe", "--events-jsonl", str(events), "--no-voice-out"]
    result = runner.invoke(cli.app, arguments)
    assert result.exit_code == 0, result.output
    assert "I can hear you and I see the screen." in result.output
    assert "Session ended (end): 4 units" in result.output
    lines = [json.loads(line) for line in events.read_text().splitlines()]
    sent = [line for line in lines if line["type"] == "input.append"]
    assert [line["input_id"] for line in sent] == ["u0", "u1", "u2", "u3"]
    assert [line["t"] for line in lines] == sorted(line["t"] for line in lines)
    kinds = {line["type"] for line in lines}
    assert {"session.created", "response.unit.committed", "response.spoken.end"} <= kinds
    init = server.of_type("session.init")[0]["payload"]
    assert "tools" not in init["system"] and init["generate_audio"] is False


def test_a_file_session_saves_the_voice(server, fast, voice, tmp_path):
    audio = _wav(tmp_path / "ask.wav", 1.0)
    said = tmp_path / "said.wav"
    arguments = ["omni", "--url", server.url, "--mode", "audio", "--audio-file", str(audio)]
    arguments += ["--observe", "--no-voice-out", "--save-audio", str(said)]
    result = runner.invoke(cli.app, arguments)
    assert result.exit_code == 0, result.output
    assert units.read_wav(said)[1] == 24_000
    assert "Saved 0.5 s of the model's voice" in result.output


def test_setup_omni_hosted_saves_the_host_it_may_send_to(monkeypatch):
    monkeypatch.setattr(units, "fetch_voices", lambda: [units.default_voice_path("en")])
    monkeypatch.delenv(omni_cli.HOSTED_KEY_ENV, raising=False)
    result = runner.invoke(cli.app, ["setup", "--omni", "hosted", "--yes"])
    assert result.exit_code == 0, result.output
    saved = load_config()["omni"]
    assert saved["url"] == "wss://api.modelbest.ai/v1/realtime"
    assert saved["consent"] == "api.modelbest.ai"
    assert saved["api_key_env"] == "MODELBEST_API_KEY"
    assert saved["model"] == "MiniCPM-o-5.5"
    assert "MODELBEST_API_KEY, which is not set yet" in result.output


def test_setup_omni_hosted_stores_the_name_of_the_key_and_never_the_key(monkeypatch):
    from localdive.config import config_path

    monkeypatch.setattr(units, "fetch_voices", lambda: [units.default_voice_path("en")])
    monkeypatch.setenv(omni_cli.HOSTED_KEY_ENV, "Zm9v/YmFy+cXV4==")
    result = runner.invoke(cli.app, ["setup", "--omni", "hosted"], input="y\n")
    assert result.exit_code == 0, result.output
    assert "the results of localdive's actions to api.modelbest.ai" in result.output
    assert "MODELBEST_API_KEY, which is set" in result.output
    stored = config_path().read_text()
    assert 'api_key_env = "MODELBEST_API_KEY"' in stored
    assert "Zm9v" not in stored and "Zm9v" not in result.output


def test_setup_omni_hosted_changes_nothing_without_a_yes(monkeypatch):
    monkeypatch.setattr(units, "fetch_voices", lambda: [])
    result = runner.invoke(cli.app, ["setup", "--omni", "hosted"], input="n\n")
    assert result.exit_code == 1
    assert "sends your microphone audio, one screen frame per second" in result.output
    assert "Nothing was changed." in result.output
    assert load_config()["omni"]["consent"] == ""


def test_setup_omni_local_points_to_the_server_and_its_command(monkeypatch):
    monkeypatch.setattr(units, "fetch_voices", lambda: [units.default_voice_path("en")])
    config = load_config()
    config["omni"].update(url="wss://api.modelbest.ai/v1/realtime", consent="api.modelbest.ai")
    save_config(config)
    result = runner.invoke(cli.app, ["setup", "--omni", "local"])
    assert result.exit_code == 0, result.output
    saved = load_config()["omni"]
    assert saved["url"] == "ws://127.0.0.1:8000/v1/realtime" and saved["consent"] == ""
    assert "minicpmo-serve --model-path openbmb/MiniCPM-o-5_5 " in result.output
    assert "localdive omni check" in result.output


def test_setup_omni_refuses_other_kinds():
    result = runner.invoke(cli.app, ["setup", "--omni", "cloud"])
    assert result.exit_code == 2


def test_the_doctor_row(monkeypatch):
    config = load_config()
    assert omni_cli.omni_check_row(config).status == "note"
    config["omni"].update(url="wss://api.example.org/v1/realtime", consent="")
    assert omni_cli.omni_check_row(config).status == "fix"
    config["omni"].update(consent="api.example.org", api_key_env="LOCALDIVE_TEST_OMNI_KEY")
    monkeypatch.delenv("LOCALDIVE_TEST_OMNI_KEY", raising=False)
    row = omni_cli.omni_check_row(config)
    assert row.status == "fix" and "LOCALDIVE_TEST_OMNI_KEY" in row.detail
    monkeypatch.setenv("LOCALDIVE_TEST_OMNI_KEY", "secret-value")
    row = omni_cli.omni_check_row(config)
    assert row.status == "note" and "secret-value" not in row.detail


def test_the_api_key_comes_from_the_named_variable(monkeypatch):
    monkeypatch.setenv("LOCALDIVE_TEST_OMNI_KEY", " k3y ")
    assert omni_cli.api_key({"api_key_env": "LOCALDIVE_TEST_OMNI_KEY"}) == "k3y"
    assert omni_cli.api_key({"api_key_env": ""}) is None


def test_overlay_calls_of_a_worker_run_on_the_thread_of_the_loop():
    from localdive.interfaces import Point

    class Overlay:
        def __init__(self):
            self.calls = []

        def show_point(self, point, label=""):
            self.calls.append(("show_point", point.x, label, threading.current_thread()))

        def clear(self):
            self.calls.append(("clear", threading.current_thread()))

    async def main():
        overlay = Overlay()
        proxy = omni_cli.MainThreadOverlay(overlay, asyncio.get_running_loop())
        await asyncio.to_thread(proxy.show_point, Point(5, 6), "here")
        await asyncio.to_thread(proxy.clear)
        return overlay.calls, threading.current_thread()

    calls, loop_thread = asyncio.run(main())
    assert calls == [("show_point", 5, "here", loop_thread), ("clear", loop_thread)]


def _asked(monkeypatch, answer_after, end_after):
    import types

    import localdive.cli as main_cli

    def slow_answer(prompt):
        threading.Event().wait(answer_after)
        return True

    monkeypatch.setattr(main_cli, "_ask_terminal", slow_answer)
    engine = types.SimpleNamespace(ended=False)
    result = {}
    thread = threading.Thread(
        target=lambda: result.update(answer=omni_cli._ask_until_ended("Send it?", engine))
    )
    thread.start()
    threading.Event().wait(end_after)
    engine.ended = True
    thread.join(3)
    return result


def test_a_question_still_open_when_the_session_ends_is_a_no(monkeypatch):
    assert _asked(monkeypatch, answer_after=2.0, end_after=0.2) == {"answer": False}


def test_a_yes_before_the_session_ends_counts(monkeypatch):
    assert _asked(monkeypatch, answer_after=0.05, end_after=0.5) == {"answer": True}


def test_the_pointer_glide_leaves_the_event_loop_free():
    from localdive.interfaces import Point

    class Signal:
        def __init__(self):
            self.slots = []

        def connect(self, slot, kind=None):
            self.slots.append(slot)

    class Layer:
        def __init__(self):
            self._glide = object()
            self.glide_finished = Signal()

    class Pointer:
        """Qt's pointer: the glide ends when the test says so, on the main thread."""

        def __init__(self):
            self.layers = []

        def glide_to(self, x, y):
            self.layers.append(Layer())
            return self.layers[-1]

    class Overlay:
        def __init__(self, pointer):
            self._pointer = pointer

    async def main():
        loop = asyncio.get_running_loop()
        pointer = Pointer()
        proxy = omni_cli.MainThreadOverlay(Overlay(pointer), loop)
        worker = asyncio.ensure_future(asyncio.to_thread(proxy.glide_to, Point(5, 6)))
        while not pointer.layers:
            await asyncio.sleep(0)
        # The glide runs and the loop still runs this code: nothing holds it.
        waiting = not worker.done()
        for slot in pointer.layers[0].glide_finished.slots:
            slot()
        await worker
        return waiting

    assert asyncio.run(asyncio.wait_for(main(), 5))  # the action waited for the pointer


def test_the_tools_know_where_the_monitors_are():
    from types import SimpleNamespace

    class Screen:
        def monitor_at(self, place):
            return 1 if place[1] < 1080 else None

    check = omni_cli._on_screen(SimpleNamespace(screen=Screen()))
    assert check(10, 10) and not check(10, 1504)
    assert omni_cli._on_screen(SimpleNamespace(screen=object())) is None


def _refused(address, timeout):
    raise ConnectionRefusedError(111, "Connection refused")


def _answers(address, timeout):
    class Connection:
        def close(self):
            pass

    return Connection()


def test_a_session_without_an_eyes_model_says_so_with_the_fix():
    line = omni_cli.eyes_problem({}, connect=_refused)
    assert line is not None and "\n" not in line
    assert "no eyes model is configured" in line and "localdive setup" in line


def test_an_eyes_model_that_refuses_the_connection_is_named_with_the_fix():
    config = {"eyes": {"runtime": "ollama", "model": "qwen3-vl:8b"}}
    line = omni_cli.eyes_problem(config, connect=_refused)
    assert line is not None and "\n" not in line
    assert "http://127.0.0.1:11434 refuses the connection" in line
    assert "Start it, or set base_url" in line


@pytest.mark.parametrize("url", ["http://127.0.0.1:99999", "http://localhost:11434x"])
def test_an_eyes_model_address_with_a_bad_port_is_named_with_the_fix(url):
    config = {"eyes": {"runtime": "ollama", "model": "qwen3-vl:8b", "base_url": url}}
    line = omni_cli.eyes_problem(config, connect=_answers)
    assert line is not None and "\n" not in line
    assert url in line and "is not valid" in line
    assert "Set base_url to a valid address, such as http://127.0.0.1:11434." in line


def test_an_eyes_model_that_answers_or_runs_elsewhere_is_not_mentioned():
    config = {"eyes": {"runtime": "ollama", "model": "qwen3-vl:8b"}}
    assert omni_cli.eyes_problem(config, connect=_answers) is None
    tried = []
    remote = {"brain": {"model": "m", "base_url": "https://api.example.org/v1"}}
    assert omni_cli.eyes_problem(remote, connect=lambda *a, **k: tried.append(a)) is None
    assert tried == []  # a server off this computer is not probed


@pytest.mark.parametrize("observe", [False, True])
def test_the_eyes_line_comes_once_at_the_start_of_a_session_that_can_act(
    tmp_path, monkeypatch, observe
):
    from types import SimpleNamespace

    checked, started = [], []

    def eyes_problem(config):
        checked.append(config)
        return "Note: no eyes model is configured."

    async def session(engine, runtime, overlay=None):
        # No session runs: the tools of a real one would act on this computer.
        started.append(len(checked))
        return SimpleNamespace(
            reason="end", units_sent=0, sessions=1, replies=[], tool_calls=0, first_response=None
        )

    monkeypatch.setattr(omni_cli, "eyes_problem", eyes_problem)
    monkeypatch.setattr(omni_cli, "_confirmed", session)
    monkeypatch.setattr(omni_cli, "_qt_can_draw", lambda: False)
    monkeypatch.setattr(omni_cli, "_on_screen", lambda runtime: None)
    audio = _wav(tmp_path / "ask.wav", 0.5)
    arguments = ["omni", "--url", "ws://127.0.0.1:9/v1/realtime", "--mode", "audio"]
    arguments += ["--audio-file", str(audio), "--no-voice-out"] + (["--observe"] if observe else [])
    result = runner.invoke(cli.app, arguments)
    assert result.exit_code == 0, result.output
    assert result.output.count("Note: no eyes model is configured.") == (0 if observe else 1)
    assert started == [0 if observe else 1]  # said before the session starts
