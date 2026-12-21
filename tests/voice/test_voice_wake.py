from __future__ import annotations

import os
import sys
import wave
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from localdive.voice import models, wake
from localdive.voice.listener import Sentences
from localdive.voice.wake import KeywordSpotter, WakeError, WakeGate, phones

BLOCK = 512
SECOND = 16_000 / BLOCK
"""Blocks in one second."""
WAKE = 0.9
"""A block with this value is the wake word."""


class FakeDetector:
    """A loud block is speech, except the wake word: the test says it between sentences."""

    def is_speech(self, block: np.ndarray) -> bool:
        return 0.05 < float(np.abs(block).max()) < 0.5

    def reset(self) -> None:
        pass


class FakeUtterance:
    """Hears a word in every block whose value is in WORDS."""

    WORDS = {0.1: "open", 0.2: "the", 0.3: "mail"}

    def __init__(self) -> None:
        self.heard: list[str] = []

    def feed(self, samples: np.ndarray) -> str:
        word = self.WORDS.get(round(float(samples[0]), 2))
        if word and (not self.heard or self.heard[-1] != word):
            self.heard.append(word)
        return " ".join(self.heard)

    def text(self) -> str:
        return " ".join(self.heard)


class FakeRecognizer:
    def __init__(self) -> None:
        self.utterances: list[FakeUtterance] = []

    def begin(self) -> FakeUtterance:
        self.utterances.append(FakeUtterance())
        return self.utterances[-1]


class FakeSpotter:
    def __init__(self) -> None:
        self.resets = 0

    def hears(self, block: np.ndarray) -> bool:
        return round(float(block[0]), 2) == WAKE

    def reset(self) -> None:
        self.resets += 1


class Ear:
    """Sentences behind a wake word, with a script of sounds as in test_voice_listener."""

    def __init__(self, **options: object) -> None:
        self.events: list[tuple[str, object]] = []
        self.spotter = FakeSpotter()
        self.gate = WakeGate(self.spotter, "hey computer", window=2.0)
        self.recognizer = FakeRecognizer()
        self.sentences = Sentences(
            self.recognizer,
            FakeDetector(),
            lambda kind, value: self.events.append((kind, value)),
            wake=self.gate,
            **options,
        )

    def say(self, value: float, seconds: float = 0.2) -> Ear:
        for _ in range(round(seconds * SECOND)):
            self.sentences.feed(np.full(BLOCK, value, dtype=np.float32))
        return self

    def quiet(self, seconds: float) -> Ear:
        return self.say(0.0, seconds)

    def of(self, kind: str) -> list[object]:
        return [value for name, value in self.events if name == kind]


def test_speech_is_ignored_until_the_wake_word() -> None:
    ear = Ear()
    ear.quiet(1).say(0.1).say(0.2).quiet(1)
    assert ear.of("start") == []
    assert ear.recognizer.utterances == []


def test_a_sentence_after_the_wake_word_is_reported_once() -> None:
    ear = Ear()
    ear.quiet(1).say(WAKE, 0.4).quiet(0.2).say(0.1).say(0.2).say(0.3).quiet(1)
    assert ear.of("wake") == ["hey computer"]
    assert ear.of("final") == ["open the mail"]
    assert len(ear.of("start")) == 1


def test_the_wake_word_is_not_part_of_the_sentence() -> None:
    ear = Ear()
    ear.quiet(1).say(WAKE, 0.4).say(0.1).quiet(1)
    assert ear.of("final") == ["open"]
    assert all(value != WAKE for value in ear.recognizer.utterances[0].heard)


def test_the_gate_closes_after_one_sentence() -> None:
    ear = Ear()
    ear.say(WAKE, 0.4).say(0.1).quiet(1).say(0.3).quiet(1)
    assert ear.of("final") == ["open"]
    assert ear.spotter.resets > 0


def test_a_second_wake_word_allows_a_second_sentence() -> None:
    ear = Ear()
    ear.say(WAKE, 0.4).say(0.1).quiet(1).say(WAKE, 0.4).say(0.3).quiet(1)
    assert ear.of("final") == ["open", "mail"]


def test_silence_after_the_wake_word_is_a_misfire_kept_in_memory() -> None:
    ear = Ear()
    ear.say(WAKE, 0.4).quiet(2.5).say(0.1).quiet(1)
    assert ear.of("start") == []
    assert [misfire.reason for misfire in ear.gate.misfires] == ["nothing was said after it"]
    assert ear.gate.misfires[0].audio.size > 0
    assert not ear.gate.open


def test_noise_after_the_wake_word_is_a_misfire() -> None:
    ear = Ear()
    ear.say(WAKE, 0.4).say(0.45, 0.2).quiet(1)
    assert ear.of("final") == [""]
    assert [misfire.reason for misfire in ear.gate.misfires] == ["only noise followed it"]


def test_a_misfire_keeps_a_few_seconds_of_sound_and_a_few_misfires() -> None:
    gate = WakeGate(FakeSpotter(), "hey computer", window=60)
    for _ in range(round(10 * SECOND)):
        gate.hears(np.zeros(BLOCK, np.float32))
    gate.misfire("test")
    assert gate.misfires[0].audio.size < (wake.KEPT + 1) * 16_000
    for _ in range(wake.MISFIRES + 3):
        gate.misfire("test")
    assert len(gate.misfires) == wake.MISFIRES


def test_nothing_is_written_to_disk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    ear = Ear()
    ear.say(WAKE, 0.4).quiet(2.5)
    assert ear.gate.misfires
    assert list(tmp_path.iterdir()) == []


def test_the_talk_key_needs_no_wake_word() -> None:
    ear = Ear()
    ear.sentences.hold(True)
    ear.say(0.1).say(0.2)
    ear.sentences.hold(False)
    ear.quiet(1)
    assert ear.of("final") == ["open the"]
    assert ear.of("wake") == []
    assert not ear.gate.misfires


def test_push_to_talk_mode_ignores_the_wake_word() -> None:
    ear = Ear(hands_free=False)
    ear.say(WAKE, 0.4).say(0.1).quiet(1)
    assert ear.of("wake") == [] and ear.of("start") == []


def test_reset_puts_the_gate_to_sleep() -> None:
    ear = Ear()
    ear.say(WAKE, 0.4)
    assert ear.gate.open
    ear.sentences.reset()
    assert not ear.gate.open


# ---------------------------------------------------------------- phrase


PHONES = ["HH", "EY1", "K", "AH0", "M", "P", "Y", "UW1", "T", "ER0"]


def _model(folder: Path) -> tuple[Path, Path]:
    lexicon, tokens = folder / "en.phone", folder / "tokens.txt"
    lexicon.write_text(
        "HEY HH EY1\nCOMPUTER K AH0 M P Y UW1 T ER0\nFOO F UW1 XX\n", encoding="utf-8"
    )
    known = PHONES + ["F"]
    tokens.write_text("\n".join(f"{p} {i}" for i, p in enumerate(known)), encoding="utf-8")
    return lexicon, tokens


def test_a_phrase_becomes_its_phones(tmp_path: Path) -> None:
    lexicon, tokens = _model(tmp_path)
    assert phones("Hey  computer", lexicon, tokens) == PHONES


@pytest.mark.parametrize(
    ("phrase", "message"),
    [
        ("", "is empty"),
        ("hey zebra", "'zebra' of the wake word is not in the lexicon"),
        ("foo", "does not know how to say 'foo'"),
    ],
)
def test_a_phrase_the_model_cannot_say_is_rejected(
    tmp_path: Path, phrase: str, message: str
) -> None:
    lexicon, tokens = _model(tmp_path)
    with pytest.raises(WakeError, match=message):
        phones(phrase, lexicon, tokens)


def test_the_spotter_gets_the_phones_and_the_small_quick_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _model(tmp_path)
    for name in (
        "encoder-epoch-13-avg-2-chunk-16-left-64.onnx",
        "encoder-epoch-13-avg-2-chunk-16-left-64.int8.onnx",
        "encoder-epoch-13-avg-2-chunk-8-left-64.int8.onnx",
        "decoder-epoch-13-avg-2-chunk-16-left-64.onnx",
        "joiner-epoch-13-avg-2-chunk-16-left-64.onnx",
        "joiner-epoch-13-avg-2-chunk-16-left-64.int8.onnx",
    ):
        (tmp_path / name).touch()
    seen: dict[str, object] = {}

    class Stream:
        def __init__(self) -> None:
            self.fed = 0

        def accept_waveform(self, rate: int, block: np.ndarray) -> None:
            self.fed += 1

    class Spotter:
        def __init__(self, **options: str) -> None:
            seen.update(options)
            seen["keywords"] = Path(options["keywords_file"]).read_text(encoding="utf-8")
            self.ready, self.found = 0, ""

        def create_stream(self) -> Stream:
            return Stream()

        def is_ready(self, stream: Stream) -> bool:
            ready, self.ready = self.ready, 0
            return bool(ready)

        def decode_stream(self, stream: Stream) -> None:
            self.found = "hey computer"

        def get_result(self, stream: Stream) -> str:
            found, self.found = self.found, ""
            return found

        def reset_stream(self, stream: Stream) -> None:
            seen["reset"] = True

    monkeypatch.setitem(sys.modules, "sherpa_onnx", SimpleNamespace(KeywordSpotter=Spotter))
    spotter = KeywordSpotter(tmp_path, "hey computer")

    assert seen["keywords"] == "HH EY1 K AH0 M P Y UW1 T ER0\n"
    assert str(seen["encoder"]).endswith("chunk-16-left-64.int8.onnx")
    assert str(seen["decoder"]).endswith("chunk-16-left-64.onnx")
    assert str(seen["joiner"]).endswith("chunk-16-left-64.int8.onnx")
    assert not Path(str(seen["keywords_file"])).exists()
    block = np.zeros(BLOCK, np.float32)
    assert spotter.hears(block) is False
    spotter._spotter.ready = 1
    assert spotter.hears(block) is True
    assert seen["reset"]


# ---------------------------------------------------------------- real model


def _folder() -> Path | None:
    chosen = os.environ.get("LOCALDIVE_WAKE_MODEL")
    return Path(chosen) if chosen else models.model_path(models.DEFAULT_KWS)


def _samples(name: str) -> np.ndarray:
    """Speech made with the macOS voice Samantha: 16 kHz, mono. 'hey computer. open the mail'."""
    with wave.open(str(Path(__file__).parent / "fixtures" / name)) as audio:
        pcm = np.frombuffer(audio.readframes(audio.getnframes()), np.int16)
    quiet = np.zeros(16_000, np.float32)
    return np.concatenate([quiet, pcm.astype(np.float32) / 32768, quiet])


def _times(spotter: KeywordSpotter, samples: np.ndarray) -> list[float]:
    blocks = range(samples.size // BLOCK)
    return [i * BLOCK / 16_000 for i in blocks if spotter.hears(samples[i * BLOCK :][:BLOCK])]


@pytest.mark.skipif(_folder() is None, reason="the keyword model is not downloaded")
def test_the_real_model_hears_the_phrase_once_and_not_other_speech() -> None:
    folder = _folder()
    assert folder is not None
    heard = _times(KeywordSpotter(folder, "hey computer"), _samples("wake_hey_computer.wav"))
    assert len(heard) == 1
    assert 1.5 < heard[0] < 3.0, "after the phrase, before the sentence is over"
    assert _times(KeywordSpotter(folder, "hey computer"), _samples("wake_none.wav")) == []
