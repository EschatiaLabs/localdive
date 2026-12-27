"""The STT protocol pieces shared by the sherpa-onnx and speech-server STTs.

It lives in its own module so the speech-server STT can be imported without the
sherpa-onnx package.
"""

from __future__ import annotations

import time
from typing import Protocol

import numpy as np

SAMPLE_RATE = 16_000
PARTIAL_INTERVAL = 0.6


class STTError(RuntimeError):
    """A recognizer could not be built or decoding failed."""


class Utterance(Protocol):
    """One sentence of the user while it is spoken."""

    def feed(self, samples: np.ndarray) -> str:
        """Add 16 kHz audio and return the text so far, which may lag behind."""

    def text(self) -> str:
        """The text of all audio so far. More audio may follow."""


class _StreamingRecognizer(Protocol):
    """What the whole-utterance decoder needs from a recognizer."""

    sample_rate: int
    partial_interval: float

    def transcribe(self, audio: np.ndarray, sample_rate: int) -> str:
        """Turn audio at ``sample_rate`` into text."""


class _WholeUtterance:
    """Decodes all audio again for every new text, for models that cannot stream."""

    def __init__(self, recognizer: _StreamingRecognizer) -> None:
        self._recognizer = recognizer
        self._audio: list[np.ndarray] = []
        self._new = 0
        self._text = ""
        self._cost = 0.0

    def feed(self, samples: np.ndarray) -> str:
        self._audio.append(samples)
        self._new += samples.size
        # A slow computer shows fewer partial texts and spends at most a third of its time here.
        if self._new >= self._recognizer.sample_rate * max(
            self._recognizer.partial_interval, 2 * self._cost
        ):
            self._decode()
        return self._text

    def text(self) -> str:
        if self._new:
            self._decode()
        return self._text

    def _decode(self) -> None:
        self._new = 0
        started = time.monotonic()
        self._text = self._recognizer.transcribe(
            np.concatenate(self._audio), self._recognizer.sample_rate
        )
        self._cost = time.monotonic() - started
