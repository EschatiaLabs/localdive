"""Exercise the shared macOS graph on every OS without opening audio devices."""

from __future__ import annotations

import sys
from types import SimpleNamespace
from unittest.mock import Mock, call

import numpy as np
import pytest

from localdive import cli
from localdive.voice import audio, macos
from localdive.voice.agc import AutoGainControl
from localdive.voice.audio import BLOCK, AudioError
from localdive.voice.macos import MacVoicePlayer, echo_path
from localdive.voice.setup import VoiceSetup

OPT_IN = {"listen": {"macos_voice_processing": True}}


@pytest.fixture
def av(monkeypatch: pytest.MonkeyPatch) -> Mock:
    framework = Mock()
    engine = framework.AVAudioEngine.alloc().init()
    mic = engine.inputNode()
    mic.setVoiceProcessingEnabled_error_.return_value = True, None
    mic.outputFormatForBus_().sampleRate.return_value = 48_000
    engine.startAndReturnError_.return_value = True, None
    framework.AVAudioPlayerNode.alloc().init().isPlaying.return_value = False
    framework.reset_mock()
    converter = Mock()
    converter.ResampleStream.return_value.resample_chunk.side_effect = lambda data: data[::3]
    monkeypatch.setitem(sys.modules, "AVFoundation", framework)
    monkeypatch.setitem(sys.modules, "soxr", converter)
    monkeypatch.setattr(macos, "sys", SimpleNamespace(platform="darwin"))
    return framework


def pcm(samples: np.ndarray) -> Mock:
    buffer = Mock()
    channel = Mock()
    channel.as_buffer.return_value = memoryview(samples)
    buffer.floatChannelData.return_value = (channel,)
    buffer.frameLength.return_value = samples.size
    return buffer


def test_doctor_selects_echo_without_recording(av: Mock, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(VoiceSetup, "missing", lambda self: [])
    monkeypatch.setattr(audio, "list_devices", lambda: [audio.Device(0, "Mic", 1, 1, 48_000)])
    monkeypatch.setattr(audio, "measure_latency", lambda **kw: pytest.fail("opened microphone"))
    checks = list(cli._voice_checks(OPT_IN))
    assert "macOS voice processing" in next(
        c.detail for c in checks if c.name == "Echo cancellation"
    )
    av.AVAudioEngine.alloc.assert_not_called()
    assert not echo_path({})[0]
    assert echo_path(
        {
            "listen": {"macos_voice_processing": True, "input_device": ""},
            "reply": {"output_device": ""},
        }
    )[0]
    assert not echo_path(
        {"listen": {"macos_voice_processing": True, "echo_cancellation": False}}
    )[0]
    assert not echo_path({**OPT_IN, "reply": {"output_device": 0}})[0]
    assert not echo_path({"listen": {**OPT_IN["listen"], "input_device": "Mic"}})[0]
    monkeypatch.setitem(sys.modules, "AVFoundation", None)
    assert not echo_path(OPT_IN)[0]


@pytest.mark.parametrize("mode", ["auto", "always", "off"])
def test_setup_shares_engine_and_only_gates_auto(
    av: Mock, mode: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup = VoiceSetup(
        {
            "listen": {
                "macos_voice_processing": True,
                "barge_in": mode,
                "input_device": "",
                "agc": True,
                "input_gain_db": 6.0,
            },
            "reply": {"output_device": ""},
        }
    )
    monkeypatch.setattr(setup, "require", Mock())
    monkeypatch.setattr(setup, "_load_recognizer", lambda: (Mock(), Mock()))
    listen, speak, sentences = Mock(), Mock(), Mock()
    monkeypatch.setattr("localdive.voice.listener.Listener", listen)
    monkeypatch.setattr("localdive.voice.listener.Sentences", sentences)
    monkeypatch.setattr("localdive.voice.tts.make_tts", speak)
    setup.speaker()
    setup.listener(Mock())
    player = speak.call_args.kwargs["player"]
    assert isinstance(player, MacVoicePlayer)
    assert listen.call_args.kwargs["native"] is player
    assert isinstance(listen.call_args.kwargs["agc"], AutoGainControl)
    gate = sentences.call_args.kwargs["native_playing"]
    assert gate == (player.playing if mode == "auto" else None)


def test_tap_resamples_and_reblocks_without_retaining_native_storage(av: Mock) -> None:
    blocks = []
    player = MacVoicePlayer(Mock())
    assert player.open_input(blocks.append)
    engine = av.AVAudioEngine.alloc().init()
    mic = engine.inputNode()
    tap = mic.installTapOnBus_bufferSize_format_block_.call_args.args[-1]
    data = np.arange(BLOCK * 6, dtype=np.float32)
    tap(pcm(data[:600]), None)
    assert not blocks
    tap(pcm(data[600:]), None)
    data.fill(0)
    assert [block.size for block in blocks] == [BLOCK, BLOCK]
    np.testing.assert_array_equal(np.concatenate(blocks), np.arange(BLOCK * 6)[::3])
    player.close_input()
    player.close()
    mic.removeTapOnBus_.assert_called_once_with(0)
    engine.stop.assert_called_once()
    engine.detachNode_.assert_called_once_with(av.AVAudioPlayerNode.alloc().init())
    assert mic.setVoiceProcessingEnabled_error_.call_args_list == [
        call(True, None),
        call(False, None),
    ]


def test_failed_start_releases_graph_and_uses_software(
    av: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = av.AVAudioEngine.alloc().init()
    engine.startAndReturnError_.return_value = False, "no device"
    player = MacVoicePlayer(Mock())
    assert not player.open_input(Mock())
    engine.stop.assert_called_once()
    engine.inputNode().removeTapOnBus_.assert_called_once_with(0)
    engine.detachNode_.assert_called_once()
    engine.inputNode().setVoiceProcessingEnabled_error_.assert_called_with(False, None)
    fallback = Mock()
    monkeypatch.setattr(audio.AudioPlayer, "enqueue", fallback)
    player.enqueue(np.zeros(BLOCK), 16_000)
    fallback.assert_called_once()


def test_interrupt_and_late_playback_completion(av: Mock) -> None:
    player = MacVoicePlayer(Mock())
    assert player.open_input(Mock())
    node = av.AVAudioPlayerNode.alloc().init()
    schedule = node.scheduleBuffer_completionCallbackType_completionHandler_
    output = np.zeros(BLOCK, dtype=np.float32)
    av.AVAudioPCMBuffer.alloc().initWithPCMFormat_frameCapacity_.return_value = pcm(output)
    player.begin()
    player.enqueue(np.ones(BLOCK), 24_000)
    node.play.assert_called_once()
    assert output.all()
    old = schedule.call_args.args[-1]
    assert player.playing()
    player.stop()
    assert not player.playing()
    node.stop.assert_called_once()
    assert player._played.is_set()
    player.begin()
    player.enqueue(np.ones(BLOCK), 24_000)
    player.end()
    old(2)
    assert player.playing()
    assert not player._played.is_set()
    schedule.call_args.args[-1](2)
    assert not player.playing()
    assert player._played.is_set()
    player.close()


def test_schedule_failure_waits_for_speaker_to_report_error(av: Mock) -> None:
    player = MacVoicePlayer(Mock())
    assert player.open_input(Mock())
    node = av.AVAudioPlayerNode.alloc().init()
    node.scheduleBuffer_completionCallbackType_completionHandler_.side_effect = RuntimeError(
        "route lost"
    )
    data = np.ones(BLOCK, dtype=np.float32)
    av.AVAudioPCMBuffer.alloc().initWithPCMFormat_frameCapacity_.return_value = pcm(data)
    player.begin()
    with pytest.raises(AudioError, match="route lost"):
        player.enqueue(data, 24_000)
    assert not player.playing()
    assert not player._played.is_set()
    player.end()
    assert player._played.is_set()
    player.close()


def test_missing_completion_times_out_only_after_queued_audio(
    av: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = Mock()
    clock.monotonic.return_value = 10.0
    monkeypatch.setattr(macos, "time", clock)
    player = MacVoicePlayer(Mock())
    assert player.open_input(Mock())
    data = np.zeros(24_000, dtype=np.float32)
    av.AVAudioPCMBuffer.alloc().initWithPCMFormat_frameCapacity_.return_value = pcm(data)
    player.begin()
    player.enqueue(data, 24_000)
    player.enqueue(data, 24_000)
    player.end()
    clock.monotonic.return_value = 11.5
    assert not player._stalled(0.1)
    clock.monotonic.return_value = 12.5
    monkeypatch.setattr(audio, "_DEAD_SECONDS", 0.1)
    monkeypatch.setattr(audio, "_POLL", 0.01)
    with pytest.raises(AudioError, match="does not take any sound"):
        player.drain()
    av.AVAudioEngine.alloc().init().stop.assert_called_once()
    assert player._played.is_set()
