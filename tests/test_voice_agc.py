from __future__ import annotations

import math
import sys
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from localdive.voice import models
from localdive.voice import setup as voice_setup
from localdive.voice.agc import AutoGainControl, clamp_gain_db
from localdive.voice.setup import VoiceSetup


def _sine(amplitude: float, length: int = 512, freq: float = 440.0) -> np.ndarray:
    t = np.arange(length, dtype=np.float32) / 16_000.0
    return (amplitude * np.sin(2.0 * np.pi * freq * t)).astype(np.float32)


def _rms(samples: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(samples, dtype=np.float32))))


def test_agc_bypass_returns_input_unchanged_without_copy() -> None:
    agc = AutoGainControl(enabled=False, input_gain_db=0.0)
    block = _sine(0.05)

    assert agc.active is False
    assert agc.current_gain == pytest.approx(1.0)
    out = agc.process(block)
    assert out is block


def test_agc_static_gain_applies_exact_db_and_clamps_bounds() -> None:
    boost = AutoGainControl(enabled=False, input_gain_db=6.0)
    cut = AutoGainControl(enabled=False, input_gain_db=-6.0)
    block = _sine(0.1)

    boosted = boost.process(block)
    attenuated = cut.process(block)

    expected_boost = 10.0 ** (6.0 / 20.0)
    expected_cut = 10.0 ** (-6.0 / 20.0)
    assert np.allclose(boosted, block * expected_boost, atol=1e-5)
    assert np.allclose(attenuated, block * expected_cut, atol=1e-5)
    assert clamp_gain_db(-99.0) == -12.0
    assert clamp_gain_db(99.0) == 24.0
    assert clamp_gain_db(math.nan) == 0.0
    assert clamp_gain_db(math.inf) == 0.0
    assert clamp_gain_db("invalid") == 0.0


def test_agc_adaptive_boosts_quiet_sine_wave_toward_target() -> None:
    agc = AutoGainControl(enabled=True, input_gain_db=0.0, target_rms=0.08)
    quiet = _sine(0.015)  # RMS ~0.0106, well above 0.002 noise floor
    initial_rms = _rms(quiet)

    output = quiet
    for _ in range(30):
        output = agc.process(quiet)

    boosted_rms = _rms(output)
    assert boosted_rms > initial_rms * 4.0
    assert boosted_rms == pytest.approx(0.08, rel=0.15)
    assert agc.current_gain > 1.0


def test_agc_adaptive_attenuates_hot_signal_toward_target() -> None:
    agc = AutoGainControl(enabled=True, input_gain_db=0.0, target_rms=0.08)
    loud = _sine(0.5)  # RMS ~0.354

    output = loud
    for _ in range(25):
        output = agc.process(loud)

    assert _rms(output) < _rms(loud) * 0.5
    assert agc.current_gain < 1.0


def test_agc_noise_floor_gate_preserves_silence_and_low_hiss() -> None:
    agc = AutoGainControl(enabled=True, input_gain_db=0.0, noise_floor_rms=0.002)
    zeros = np.zeros(512, dtype=np.float32)
    rng = np.random.default_rng(7)
    hiss = (rng.standard_normal(512) * 0.0004).astype(np.float32)
    hiss_rms = _rms(hiss)
    assert hiss_rms < 0.002

    for _ in range(30):
        assert np.all(agc.process(zeros) == 0.0)
    for _ in range(30):
        out = agc.process(hiss)
        assert _rms(out) == pytest.approx(hiss_rms, rel=1e-4)
    assert agc.current_gain == pytest.approx(1.0)


def test_agc_soft_limiter_bounds_extreme_overdrive_within_unit_range() -> None:
    agc = AutoGainControl(enabled=False, input_gain_db=24.0)
    hot = _sine(1.0)

    out = agc.process(hot)

    assert out.dtype == np.float32
    assert np.all(np.isfinite(out))
    assert float(np.max(np.abs(out))) <= 1.0
    assert float(np.max(np.abs(out))) > 0.9


def test_agc_handles_zero_length_frames_and_reset() -> None:
    empty = np.zeros(0, dtype=np.float32)
    for agc in (
        AutoGainControl(enabled=False, input_gain_db=0.0),
        AutoGainControl(enabled=False, input_gain_db=12.0),
        AutoGainControl(enabled=True, input_gain_db=6.0),
    ):
        out = agc.process(empty)
        assert out.size == 0

    adaptive = AutoGainControl(enabled=True, input_gain_db=0.0)
    quiet = _sine(0.015)
    for _ in range(15):
        adaptive.process(quiet)
    assert adaptive.current_gain > 2.0
    adaptive.reset()
    assert adaptive.current_gain == pytest.approx(1.0)


def test_voice_setup_wires_vad_threshold_aec_agc_and_devices(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(voice_setup.importlib.util, "find_spec", lambda name: object())
    monkeypatch.setattr(models, "model_path", lambda key, cache=None: "cached")
    monkeypatch.setattr(models, "ensure_model", lambda key, **_: f"/models/{key}")

    vad_calls: list[dict[str, Any]] = []
    listener_calls: list[dict[str, Any]] = []
    player_calls: list[dict[str, Any]] = []

    class FakeDetector:
        def __init__(self, path: str, *, threshold: float = 0.5) -> None:
            vad_calls.append({"path": path, "threshold": threshold})

        def reset(self) -> None:
            pass

    class FakeListener:
        def __init__(
            self,
            sentences: Any,
            on_event: Any,
            echo: Any,
            *,
            device: Any = None,
                native: Any = None,
            agc: Any = None,
        ) -> None:
            listener_calls.append({"echo": echo, "device": device, "agc": agc})

    class FakePlayer:
        def __init__(self, device: Any = None, on_play: Any = None) -> None:
            player_calls.append({"device": device, "on_play": on_play})

    monkeypatch.setitem(
        sys.modules,
        "localdive.voice.stt",
        SimpleNamespace(load_stt=lambda key, **opts: object()),
    )
    monkeypatch.setitem(
        sys.modules,
        "localdive.voice.vad",
        SimpleNamespace(SpeechDetector=FakeDetector),
    )
    monkeypatch.setitem(
        sys.modules,
        "localdive.voice.audio",
        SimpleNamespace(AudioError=RuntimeError, AudioPlayer=FakePlayer),
    )
    monkeypatch.setitem(
        sys.modules,
        "localdive.voice.listener",
        SimpleNamespace(
            Listener=FakeListener,
            Sentences=lambda *args, **kwargs: object(),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "localdive.voice.tts",
        SimpleNamespace(make_tts=lambda settings, **opts: opts["player"]),
    )

    # Disabled AEC + enabled AGC + custom VAD threshold + empty devices -> None.
    custom = VoiceSetup(
        {
            "listen": {
                "input_device": "",
                "agc": True,
                "input_gain_db": 9.0,
                "vad_threshold": 0.3,
                "echo_cancellation": False,
            },
            "reply": {"output_device": ""},
        }
    )
    custom.listener(lambda *_: None)
    custom.speaker()

    assert vad_calls[-1]["threshold"] == pytest.approx(0.3)
    assert listener_calls[-1]["echo"] is None
    assert listener_calls[-1]["device"] is None
    assert isinstance(listener_calls[-1]["agc"], AutoGainControl)
    assert listener_calls[-1]["agc"].enabled is True
    assert listener_calls[-1]["agc"].input_gain_db == pytest.approx(9.0)
    assert player_calls[-1]["device"] is None
    assert player_calls[-1]["on_play"] is None

    # Default AEC enabled, AGC off, gain 0, integer device 0 kept, and high VAD clamped.
    defaults = VoiceSetup(
        {
            "listen": {
                "input_device": 0,
                "agc": False,
                "input_gain_db": 0.0,
                "vad_threshold": 2.0,
                "echo_cancellation": True,
            },
            "reply": {"output_device": 0},
        }
    )
    defaults.listener(lambda *_: None)
    defaults.speaker()

    assert vad_calls[-1]["threshold"] == pytest.approx(0.95)
    assert listener_calls[-1]["echo"] is not None
    assert listener_calls[-1]["device"] == 0
    assert listener_calls[-1]["agc"] is None
    assert player_calls[-1]["device"] == 0
    assert player_calls[-1]["on_play"] is not None
