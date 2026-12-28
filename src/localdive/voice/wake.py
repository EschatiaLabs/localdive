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
"""Seconds of sound, up to the wake word, that stay in memory when it was heard by mistake."""
MISFIRES = 5
"""How many of those are kept."""
REPLAY = 2.0
"""Seconds that are heard a second time to find out when the wake word ended."""
LAST_PHONE = 0.08
"""How long the last phone of the wake word sounds. The model only says when it began."""
USUAL_DELAY = 0.3
"""Seconds between the wake word and its detection, for when the second hearing misses it."""


class WakeError(RuntimeError):
    """The wake word phrase or its model cannot be used."""


class PhraseError(WakeError):
    """The wake word itself cannot be used. Another phrase helps, another download does not."""


class Spotter(Protocol):
    def hears(self, block: np.ndarray) -> float | None:
        """The seconds since the end of the phrase when it was just spotted, otherwise None."""

    def reset(self) -> None: ...


@dataclass(frozen=True)
class Misfire:
    """A wake word that no sentence followed. ``audio`` ends with it and stays in memory."""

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
        self._noise = False
        self._audio: deque[np.ndarray] = deque()

    @property
    def open(self) -> bool:
        return self._left > 0

    def hears(self, block: np.ndarray) -> float | None:
        """Offer a block while asleep. The seconds since the wake word when it was just said."""
        self._remember(block)
        late = self._spotter.hears(block)
        if late is not None:
            self._left = self._window
        return late

    def waits(self, block: np.ndarray) -> bool:
        """Offer a block while a sentence may start. False when the time ran out."""
        return self._pass(block.size / SAMPLE_RATE)

    def sentence(self, text: str, seconds: float) -> None:
        """A sentence of ``seconds`` ended. Sleep, or wait on for the rest when it was noise."""
        if text or not self.open:
            self.close()
        else:
            self._noise = True
            self._pass(seconds)

    def _pass(self, seconds: float) -> bool:
        self._left -= seconds
        if self.open:
            return True
        self.misfire("only noise followed it" if self._noise else "nothing was said after it")
        return False

    def close(self) -> None:
        self._left = 0.0
        self._noise = False
        self._audio.clear()
        self._spotter.reset()

    def misfire(self, reason: str) -> None:
        sound = np.concatenate(list(self._audio)) if self._audio else np.zeros(0, np.float32)
        self.misfires.append(Misfire(reason, sound))
        log.warning("the wake word %r was heard, but %s", self.phrase, reason)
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
        raise PhraseError("the wake word is empty")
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
            raise PhraseError(f"the word {word!r} of the wake word is not in the lexicon")
        if not set(spelling) <= known:
            raise PhraseError(f"the model does not know how to say {word!r}")
        result += spelling
    return result


def check_phrase(folder: Path, phrase: str) -> None:
    """Raise PhraseError when the model in ``folder`` cannot spot ``phrase``. Starts no model."""
    phones(phrase, folder / "en.phone", folder / "tokens.txt")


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
        self._recent: deque[np.ndarray] = deque()
        self._size = 0

    def hears(self, block: np.ndarray) -> float | None:
        self._recent.append(block)
        self._size += block.size
        while self._size - self._recent[0].size >= REPLAY * SAMPLE_RATE:
            self._size -= self._recent.popleft().size
        self._stream.accept_waveform(SAMPLE_RATE, block)
        heard = False
        while self._spotter.is_ready(self._stream):
            self._spotter.decode_stream(self._stream)
            if self._spotter.get_result(self._stream):
                heard = True
                self._spotter.reset_stream(self._stream)
        return self._late() if heard else None

    def _late(self) -> float:
        """The seconds since the end of the phrase.

        The times of a long-running stream have no fixed start, so the last sound is heard again
        by a new one. The silence behind it makes the model finish.
        """
        stream = self._spotter.create_stream()
        stream.accept_waveform(SAMPLE_RATE, np.concatenate(list(self._recent)))
        stream.accept_waveform(SAMPLE_RATE, np.zeros(SAMPLE_RATE, np.float32))
        while self._spotter.is_ready(stream):
            self._spotter.decode_stream(stream)
            times = self._spotter.timestamps(stream)
            if times:
                return max(0.0, self._size / SAMPLE_RATE - times[-1] - LAST_PHONE)
        return USUAL_DELAY

    def reset(self) -> None:
        self._spotter.reset_stream(self._stream)
        self._recent.clear()
        self._size = 0


def _find(folder: Path, role: str, suffix: str) -> str:
    """The file of one part of the model, in the chunk size that is small enough to be quick."""
    for path in sorted(folder.glob(f"{role}-*chunk-16-left-64{suffix}")):
        if suffix != ".onnx" or not path.name.endswith(".int8.onnx"):
            return str(path)
    raise WakeError(f"the keyword spotter in {folder} has no {role} file")
