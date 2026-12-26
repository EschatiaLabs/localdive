"""Software input gain and adaptive automatic gain control (AGC) for mono float32 audio.

Designed for 16 kHz microphone blocks (typically 512 samples / 32 ms) after echo cancellation and
before voice activity detection (VAD) and speech recognition.
"""

from __future__ import annotations

import math

import numpy as np

MIN_GAIN_DB = -12.0
MAX_GAIN_DB = 24.0
DEFAULT_TARGET_RMS = 0.08
DEFAULT_NOISE_FLOOR_RMS = 0.002
DEFAULT_MAX_AUTO_BOOST_DB = 18.0
DEFAULT_MAX_AUTO_CUT_DB = 12.0
DEFAULT_ATTACK = 0.35
DEFAULT_RELEASE = 0.15
DEFAULT_SILENCE_DECAY = 0.05
_LIMITER_KNEE = 0.85


def clamp_gain_db(value: object, default: float = 0.0) -> float:
    """Clamp a gain value in decibels to ``[MIN_GAIN_DB, MAX_GAIN_DB]``."""
    if isinstance(value, bool):
        return default
    try:
        numeric = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    if not math.isfinite(numeric):
        return default
    return max(MIN_GAIN_DB, min(MAX_GAIN_DB, numeric))


def _soft_limit(samples: np.ndarray) -> np.ndarray:
    """Keep samples inside [-1.0, 1.0] with a linear core and smooth tanh ceiling."""
    peak = float(np.max(np.abs(samples)))
    if peak <= _LIMITER_KNEE:
        return samples
    headroom = 1.0 - _LIMITER_KNEE
    magnitude = np.abs(samples)
    excess = np.maximum(magnitude - _LIMITER_KNEE, 0.0)
    limited = np.where(
        magnitude > _LIMITER_KNEE,
        np.sign(samples) * (_LIMITER_KNEE + headroom * np.tanh(excess / headroom)),
        samples,
    )
    return np.clip(limited, -1.0, 1.0).astype(np.float32, copy=False)


class AutoGainControl:
    """Fast NumPy input gain, adaptive AGC envelope, noise-floor gate, and soft limiter.

    When ``enabled`` is ``False`` and ``input_gain_db == 0.0``, ``process()`` returns the input
    array directly with zero allocations.
    """

    def __init__(
        self,
        *,
        enabled: bool = False,
        input_gain_db: float = 0.0,
        target_rms: float = DEFAULT_TARGET_RMS,
        noise_floor_rms: float = DEFAULT_NOISE_FLOOR_RMS,
        max_boost_db: float = DEFAULT_MAX_AUTO_BOOST_DB,
        max_cut_db: float = DEFAULT_MAX_AUTO_CUT_DB,
        attack: float = DEFAULT_ATTACK,
        release: float = DEFAULT_RELEASE,
        silence_decay: float = DEFAULT_SILENCE_DECAY,
    ) -> None:
        self.enabled = bool(enabled)
        self.input_gain_db = clamp_gain_db(input_gain_db)
        self.target_rms = max(1e-4, float(target_rms))
        self.noise_floor_rms = max(0.0, float(noise_floor_rms))
        self.max_boost_db = max(0.0, float(max_boost_db))
        self.max_cut_db = max(0.0, float(max_cut_db))
        self._attack = min(1.0, max(0.01, float(attack)))
        self._release = min(1.0, max(0.005, float(release)))
        self._silence_decay = min(1.0, max(0.005, float(silence_decay)))
        self._static_gain = float(10.0 ** (self.input_gain_db / 20.0))
        self._max_auto_gain = float(10.0 ** (self.max_boost_db / 20.0))
        self._min_auto_gain = float(10.0 ** (-self.max_cut_db / 20.0))
        self._auto_gain = 1.0

    @property
    def active(self) -> bool:
        """Whether processing will modify incoming frames."""
        return self.enabled or self.input_gain_db != 0.0

    @property
    def current_gain(self) -> float:
        """Effective linear multiplier currently applied to incoming samples."""
        return self._static_gain * (self._auto_gain if self.enabled else 1.0)

    def reset(self) -> None:
        """Reset adaptive envelope state back to unity gain."""
        self._auto_gain = 1.0

    def process(self, block: np.ndarray) -> np.ndarray:
        """Apply static gain, optional adaptive AGC with noise-floor gate, and soft limiting."""
        if block.size == 0 or not self.active:
            return block

        samples = np.asarray(block, dtype=np.float32)
        gained = samples * np.float32(self._static_gain) if self._static_gain != 1.0 else samples

        if not self.enabled:
            return _soft_limit(gained)

        rms = float(np.sqrt(np.mean(np.square(gained, dtype=np.float32))))
        previous = self._auto_gain
        if rms < self.noise_floor_rms:
            # Below noise floor: do not boost hiss or digital silence; gently relax to unity.
            self._auto_gain += self._silence_decay * (1.0 - self._auto_gain)
        else:
            desired = self.target_rms / rms
            desired = max(self._min_auto_gain, min(self._max_auto_gain, desired))
            rate = self._attack if desired < self._auto_gain else self._release
            self._auto_gain += rate * (desired - self._auto_gain)

        if abs(self._auto_gain - previous) > 1e-4 and gained.size > 1:
            envelope = np.linspace(previous, self._auto_gain, gained.size, dtype=np.float32)
            output = gained * envelope
        elif self._auto_gain != 1.0:
            output = gained * np.float32(self._auto_gain)
        else:
            output = gained

        return _soft_limit(output)
