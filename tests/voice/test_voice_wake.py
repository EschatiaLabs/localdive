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
from localdive.voice.wake import KeywordSpotter, PhraseError, WakeGate, check_phrase, phones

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
    """Spots the phrase ``delay`` blocks after its last one, like the real model."""

    def __init__(self, delay: int = 0) -> None:
        self.resets = 0
        self.delay = delay
        self.since: int | None = None

    def hears(self, block: np.ndarray) -> float | None:
        if round(float(block[0]), 2) == WAKE:
            self.since = 0
        elif self.since is not None:
            self.since += 1
        if self.since != self.delay:
            return None
        self.since = None
        return self.delay * BLOCK / 16_000

    def reset(self) -> None:
        self.resets += 1


class Ear:
    """Sentences behind a wake word, with a script of sounds as in test_voice_listener."""

    def __init__(self, delay: int = 0, **options: object) -> None:
        self.events: list[tuple[str, object]] = []
        self.spotter = FakeSpotter(delay)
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


def test_only_noise_after_the_wake_word_is_a_misfire() -> None:
    ear = Ear()
    ear.say(WAKE, 0.4).say(0.45, 0.2).quiet(3)
    assert ear.of("final") == [""]
    assert [misfire.reason for misfire in ear.gate.misfires] == ["only noise followed it"]
    assert not ear.gate.open


def test_a_cough_does_not_use_up_the_wake_word() -> None:
    ear = Ear()
    ear.say(WAKE, 0.4).say(0.45, 0.1).quiet(1).say(0.1).say(0.2).quiet(1)
    assert ear.of("final") == ["", "open the"]
    assert not ear.gate.misfires
    assert not ear.gate.open


def test_noise_that_goes_on_does_not_keep_the_gate_open() -> None:
    ear = Ear()
    ear.say(WAKE, 0.4).say(0.45, 3).quiet(1).say(0.1).quiet(1)
    assert ear.of("final") == [""]
    assert not ear.gate.open


def test_a_misfire_is_logged_where_the_user_sees_it(caplog: pytest.LogCaptureFixture) -> None:
    Ear().say(WAKE, 0.4).quiet(2.5)
    assert [record.levelname for record in caplog.records] == ["WARNING"]
    assert "'hey computer' was heard, but nothing was said after it" in caplog.text


@pytest.mark.parametrize("noise", [0.0, 0.45])
def test_a_misfire_keeps_the_sound_of_the_wake_word(noise: float) -> None:
    ear = Ear()
    ear.gate = ear.sentences._wake = WakeGate(ear.spotter, "hey computer", window=8.0)
    ear.quiet(5).say(WAKE, BLOCK / 16_000).quiet(5).say(noise, 0.2).quiet(5)
    (misfire,) = ear.gate.misfires
    assert misfire.audio[-1] == np.float32(WAKE)
    assert wake.KEPT <= misfire.audio.size / 16_000 < wake.KEPT + 0.1


def test_a_request_without_a_pause_keeps_its_first_word() -> None:
    ear = Ear(delay=11)
    ear.quiet(1).say(WAKE, BLOCK / 16_000).say(0.1, 0.2).say(0.2).say(0.3).quiet(1)
    assert ear.of("final") == ["open the mail"]


@pytest.mark.parametrize("delay", [2, 11])
def test_the_end_of_the_phrase_is_not_the_request(delay: int) -> None:
    ear = Ear(delay=delay)
    ear.quiet(1).say(WAKE, BLOCK / 16_000).say(0.3, 0.2).quiet(1).say(0.1).quiet(1)
    assert ear.of("final") == ["open"]
    assert not ear.gate.misfires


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
    with pytest.raises(PhraseError, match=message):
        phones(phrase, lexicon, tokens)


def test_a_phrase_is_checked_with_the_files_of_the_model_alone(tmp_path: Path) -> None:
    # The folder holds the lexicon and the tokens, and none of the files that a model needs.
    _model(tmp_path)

    check_phrase(tmp_path, "hey computer")
    with pytest.raises(PhraseError, match="'zebra' of the wake word is not in the lexicon"):
        check_phrase(tmp_path, "hey zebra")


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

        def timestamps(self, stream: Stream) -> list[float]:
            return []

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
    assert spotter.hears(block) is None
    spotter._spotter.ready = 1
    assert spotter.hears(block) == wake.USUAL_DELAY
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
    return [
        i * BLOCK / 16_000
        for i in blocks
        if spotter.hears(samples[i * BLOCK :][:BLOCK]) is not None
    ]


@pytest.mark.skipif(_folder() is None, reason="the keyword model is not downloaded")
def test_the_real_model_hears_the_phrase_once_and_not_other_speech() -> None:
    folder = _folder()
    assert folder is not None
    heard = _times(KeywordSpotter(folder, "hey computer"), _samples("wake_hey_computer.wav"))
    assert len(heard) == 1
    assert 1.5 < heard[0] < 3.0, "after the phrase, before the sentence is over"
    assert _times(KeywordSpotter(folder, "hey computer"), _samples("wake_none.wav")) == []


@pytest.mark.skipif(_folder() is None, reason="the keyword model is not downloaded")
def test_the_real_model_tells_when_the_phrase_ended() -> None:
    folder = _folder()
    assert folder is not None
    spotter, samples = KeywordSpotter(folder, "hey computer"), _samples("wake_hey_computer.wav")
    for i in range(samples.size // BLOCK):
        late = spotter.hears(samples[i * BLOCK :][:BLOCK])
        if late is not None:
            break
    assert late is not None
    assert (i + 1) * BLOCK / 16_000 - late == pytest.approx(1.76, abs=0.15)
