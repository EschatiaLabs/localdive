"""An opt-in wake word: the microphone is ignored until the user says a chosen phrase.

The phrase is spotted on the machine by the sherpa-onnx keyword spotter. After it, one sentence
may start within WINDOW seconds, and then localdive goes back to sleep. Audio is never written
anywhere: a wake word that was heard by mistake leaves a line in the log and its sound in memory.
"""

from __future__ import annotations

import logging
import tempfile
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from localdive.voice.audio import SAMPLE_RATE

log = logging.getLogger(__name__)

WINDOW = 8.0
"""Seconds after the wake word in which a sentence may start."""
KEPT = 4.0
"""Seconds of sound that stay in memory for a wake word that was heard by mistake."""
MISFIRES = 5
"""How many of those are kept."""


class WakeError(RuntimeError):
    """The wake word phrase or its model cannot be used."""


class Spotter(Protocol):
    def hears(self, block: np.ndarray) -> bool: ...

    def reset(self) -> None: ...


@dataclass(frozen=True)
class Misfire:
    """A wake word that no sentence followed. ``audio`` is the sound around it, in memory only."""

    reason: str
    audio: np.ndarray


class WakeGate:
    """Tells Sentences whether a sentence may start. All times are measured in audio."""

    def __init__(self, spotter: Spotter, phrase: str, *, window: float = WINDOW) -> None:
        self.phrase = phrase
        self.misfires: deque[Misfire] = deque(maxlen=MISFIRES)
        self._spotter = spotter
        self._window = window
        self._left = 0.0
        self._audio: deque[np.ndarray] = deque()

    @property
    def open(self) -> bool:
        return self._left > 0

    def hears(self, block: np.ndarray) -> bool:
        """Offer a block while asleep. True when the wake word was just said."""
        self._remember(block)
        if not self._spotter.hears(block):
            return False
        self._left = self._window
        return True

    def waits(self, block: np.ndarray) -> bool:
        """Offer a block while a sentence may start. False when the time ran out."""
        self._remember(block)
        self._left -= block.size / SAMPLE_RATE
        if self._left > 0:
            return True
        self.misfire("nothing was said after it")
        return False

    def sentence(self, text: str) -> None:
        """A sentence began and ended. Sleep until the next wake word."""
        if self.open and not text:
            self.misfire("only noise followed it")
        else:
            self.close()

    def close(self) -> None:
        self._left = 0.0
        self._audio.clear()
        self._spotter.reset()

    def misfire(self, reason: str) -> None:
        sound = np.concatenate(list(self._audio)) if self._audio else np.zeros(0, np.float32)
        self.misfires.append(Misfire(reason, sound))
        log.info("the wake word %r was heard, but %s", self.phrase, reason)
        self.close()

    def _remember(self, block: np.ndarray) -> None:
        self._audio.append(block)
        total = sum(part.size for part in self._audio)
        while len(self._audio) > 1 and total - self._audio[0].size >= KEPT * SAMPLE_RATE:
            total -= self._audio.popleft().size


def phones(phrase: str, lexicon: Path, tokens: Path) -> list[str]:
    """The phones of ``phrase``, looked up word by word in the lexicon of the model."""
    words = phrase.split()
    if not words:
        raise WakeError("the wake word is empty")
    table: dict[str, list[str]] = {}
    for line in lexicon.read_text(encoding="utf-8").splitlines():
        word, *spelling = line.split()
        if spelling:
            table.setdefault(word.casefold(), spelling)
    known = {line.split()[0] for line in tokens.read_text(encoding="utf-8").splitlines() if line}
    result: list[str] = []
    for word in words:
        spelling = table.get(word.casefold())
        if spelling is None:
            raise WakeError(f"the word {word!r} of the wake word is not in the lexicon")
        if not set(spelling) <= known:
            raise WakeError(f"the model does not know how to say {word!r}")
        result += spelling
    return result


class KeywordSpotter:
    """The sherpa-onnx keyword spotter, listening for one phrase."""

    def __init__(self, folder: Path, phrase: str, *, threshold: float = 0.25) -> None:
        import sherpa_onnx

        tokens = folder / "tokens.txt"
        with tempfile.TemporaryDirectory() as scratch:
            keywords = Path(scratch) / "keywords.txt"
            keywords.write_text(
                " ".join(phones(phrase, folder / "en.phone", tokens)) + "\n", encoding="utf-8"
            )
            try:
                self._spotter = sherpa_onnx.KeywordSpotter(
                    tokens=str(tokens),
                    encoder=_find(folder, "encoder", ".int8.onnx"),
                    decoder=_find(folder, "decoder", ".onnx"),
                    joiner=_find(folder, "joiner", ".int8.onnx"),
                    keywords_file=str(keywords),
                    keywords_threshold=threshold,
                    num_threads=1,
                )
            except Exception as exc:
                raise WakeError(f"cannot load the keyword spotter {folder}: {exc}") from exc
        self._stream = self._spotter.create_stream()

    def hears(self, block: np.ndarray) -> bool:
        self._stream.accept_waveform(SAMPLE_RATE, block)
        heard = False
        while self._spotter.is_ready(self._stream):
            self._spotter.decode_stream(self._stream)
            if self._spotter.get_result(self._stream):
                heard = True
                self._spotter.reset_stream(self._stream)
        return heard

    def reset(self) -> None:
        self._spotter.reset_stream(self._stream)


def _find(folder: Path, role: str, suffix: str) -> str:
    """The file of one part of the model, in the chunk size that is small enough to be quick."""
    for path in sorted(folder.glob(f"{role}-*chunk-16-left-64{suffix}")):
        if suffix != ".onnx" or not path.name.endswith(".int8.onnx"):
            return str(path)
    raise WakeError(f"the keyword spotter in {folder} has no {role} file")
