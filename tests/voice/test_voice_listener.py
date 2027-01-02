from __future__ import annotations

import queue
import time
from collections.abc import Callable
from unittest.mock import Mock

import numpy as np
import pytest

from localdive.voice import listener as listener_module
from localdive.voice.audio import AudioError
from localdive.voice.echo import EchoFilter
from localdive.voice.listener import Listener, Sentences
from localdive.voice.stt_base import STTError
from localdive.voice.wake import WakeGate

BLOCK = 512
SECOND = 16_000 / BLOCK
"""Blocks in one second."""


class FakeDetector:
    """A loud block is speech."""

    def __init__(self) -> None:
        self.resets = 0

    def is_speech(self, block: np.ndarray) -> bool:
        return float(np.abs(block).max()) > 0.05

    def reset(self) -> None:
        self.resets += 1


class FakeUtterance:
    """Hears a word in every block whose value is in WORDS."""

    WORDS = {0.1: "open", 0.2: "the", 0.3: "mail", 0.4: "stop"}

    def __init__(self) -> None:
        self.heard: list[str] = []
        self.blocks = 0

    def feed(self, samples: np.ndarray) -> str:
        self.blocks += 1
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


class Ear:
    """Sentences with a script of sounds: say(0.1, seconds) or quiet(seconds)."""

    def __init__(self, **options: object) -> None:
        self.events: list[tuple[str, object]] = []
        self.recognizer = FakeRecognizer()
        self.sentences = Sentences(
            self.recognizer,
            FakeDetector(),
            lambda kind, value: self.events.append((kind, value)),
            complete=lambda text: text == "stop",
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


def test_a_sentence_ends_after_a_pause_and_is_reported_once() -> None:
    ear = Ear()
    ear.quiet(1).say(0.1).say(0.2).say(0.3).quiet(0.7)
    assert ear.of("final") == []
    ear.quiet(1)
    assert ear.of("final") == ["open the mail"]
    assert ear.of("partial") == ["open", "open the", "open the mail"]
    assert ear.of("start") == [pytest.approx(0.1)]
    assert len(ear.recognizer.utterances) == 1


def test_a_short_pause_does_not_cut_a_sentence() -> None:
    ear = Ear()
    ear.say(0.1).quiet(0.6).say(0.3).quiet(1)
    assert ear.of("final") == ["open mail"]


def test_a_complete_command_does_not_wait_for_the_long_pause() -> None:
    ear = Ear()
    ear.say(0.4).quiet(0.4)
    assert ear.of("final") == ["stop"]


def test_the_beginning_of_the_first_word_is_kept() -> None:
    ear = Ear()
    # 0.04 is too quiet for the detector but belongs to the first word.
    ear.quiet(2).say(0.04, 0.3).say(0.1)
    utterance = ear.recognizer.utterances[0]
    assert utterance.blocks == pytest.approx((0.5 + 0.2) * SECOND, abs=2)


def test_two_sentences_do_not_share_audio() -> None:
    ear = Ear()
    ear.say(0.1).quiet(1).say(0.3).quiet(1)
    assert ear.of("final") == ["open", "mail"]


def test_talking_without_a_pause_is_cut_after_a_while(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(listener_module, "LONGEST", 2.0)
    ear = Ear()
    ear.say(0.1, 2.5)
    assert ear.of("final") == ["open"]


def test_push_to_talk_hears_only_while_the_key_is_down() -> None:
    ear = Ear(hands_free=False)
    ear.say(0.1, 1)
    assert ear.recognizer.utterances == []
    ear.sentences.hold(True)
    ear.say(0.2).quiet(2).say(0.3)  # a pause does not end it
    assert ear.of("final") == []
    ear.sentences.hold(False)
    ear.say(0.4, 0.1).quiet(0.3)  # the end of the last word comes after the key
    assert ear.of("final") == ["open the mail stop"]
    ear.say(0.1, 1)
    assert len(ear.recognizer.utterances) == 1


def test_the_rest_of_a_failed_sentence_is_not_a_request() -> None:
    ear = Ear()
    ear.say(0.1)
    ear.sentences.fail()
    ear.say(0.2).quiet(0.6).say(0.3).quiet(1)  # a short pause does not end it
    assert ear.of("final") == []
    assert len(ear.of("start")) == 1
    ear.say(0.4).quiet(1)
    assert ear.of("final") == ["stop"]


def test_a_failure_in_the_pause_after_a_sentence_does_not_hide_the_next_one() -> None:
    ear = Ear()
    ear.say(0.1).quiet(0.5)
    ear.sentences.fail()
    ear.quiet(0.4).say(0.3).quiet(1)
    assert ear.of("final") == ["mail"]


@pytest.mark.parametrize("hands_free", [True, False])
def test_after_a_failure_the_talk_key_has_to_be_pressed_again(hands_free: bool) -> None:
    ear = Ear(hands_free=hands_free)
    ear.sentences.hold(True)
    ear.say(0.1)
    ear.sentences.fail()
    ear.quiet(2).say(0.2)  # the key is still down
    ear.sentences.hold(False)
    ear.quiet(0.1)
    assert ear.of("final") == []
    ear.sentences.hold(True)  # no need to wait for a pause
    ear.say(0.3)
    ear.sentences.hold(False)
    ear.quiet(1)
    assert ear.of("final") == ["mail"]


def test_reset_forgets_the_running_sentence() -> None:
    ear = Ear()
    ear.say(0.1)
    ear.sentences.reset()
    ear.quiet(2)
    assert ear.of("final") == []


class FakeMicrophone:
    made: list[FakeMicrophone] = []
    error: AudioError | None = None

    def __init__(self, on_block: Callable[[np.ndarray], None], device: object = None) -> None:
        self.on_block = on_block
        self.device = device
        self.is_open = False
        self.opens = 0
        FakeMicrophone.made.append(self)

    def open(self) -> None:
        if FakeMicrophone.error is not None:
            raise FakeMicrophone.error
        self.is_open = True
        self.opens += 1

    def close(self) -> None:
        self.is_open = False


@pytest.fixture
def microphone(monkeypatch: pytest.MonkeyPatch) -> type[FakeMicrophone]:
    FakeMicrophone.made, FakeMicrophone.error = [], None
    monkeypatch.setattr(listener_module, "Microphone", FakeMicrophone)
    monkeypatch.setattr(listener_module, "refresh_devices", lambda: None)
    monkeypatch.setattr(listener_module, "_DEVICE_TIMEOUT", 0.05)
    return FakeMicrophone


def make_listener(events: queue.SimpleQueue, echo: EchoFilter | None = None) -> Listener:
    def on_event(kind: str, value: object) -> None:
        if kind != "level":
            events.put((kind, value))

    sentences = Sentences(FakeRecognizer(), FakeDetector(), on_event)
    return Listener(sentences, on_event, echo or EchoFilter(), device=2)


def test_listener_does_not_hear_what_the_speaker_plays(microphone: type[FakeMicrophone]) -> None:
    class FakeEcho(EchoFilter):
        def reference(self, count: int) -> np.ndarray:
            return np.full(count, 0.4, dtype=np.float32)

        def clean(self, heard: np.ndarray, reference: np.ndarray) -> list[np.ndarray]:
            return [heard - reference]

    events: queue.SimpleQueue = queue.SimpleQueue()
    listener = make_listener(events, FakeEcho())
    for value in [0.4] * 6 + [0.5] * 6 + [0.4] * 30:
        microphone.made[0].on_block(np.full(BLOCK, value, dtype=np.float32))
    assert events.get(timeout=1)[0] == "start"
    assert events.get(timeout=1) == ("partial", "open")
    assert events.get(timeout=1) == ("final", "open")
    listener.close()


def test_listener_hears_mutes_and_closes(microphone: type[FakeMicrophone]) -> None:
    events: queue.SimpleQueue = queue.SimpleQueue()
    listener = make_listener(events)
    device = microphone.made[0]
    assert device.device == 2
    for value in [0.1] * 6 + [0.0] * 30:
        device.on_block(np.full(BLOCK, value, dtype=np.float32))
    assert events.get(timeout=1)[0] == "start"
    assert events.get(timeout=1) == ("partial", "open")
    assert events.get(timeout=1) == ("final", "open")

    listener.mute(True)
    deadline = time.monotonic() + 1
    while device.is_open and time.monotonic() < deadline:
        time.sleep(0.005)
    assert not device.is_open
    time.sleep(0.15)
    assert not device.is_open  # silence is wanted now
    listener.mute(False)
    while not device.is_open and time.monotonic() < deadline:
        time.sleep(0.005)
    assert device.is_open
    listener.close()
    listener._thread.join(1)
    assert not listener._thread.is_alive()


def test_a_failed_sentence_is_reported_and_the_next_one_is_heard(
    microphone: type[FakeMicrophone], monkeypatch: pytest.MonkeyPatch
) -> None:
    events: queue.SimpleQueue = queue.SimpleQueue()
    feed = FakeUtterance.feed

    def broken(self: FakeUtterance, samples: np.ndarray) -> str:
        raise STTError("the server is gone")

    monkeypatch.setattr(FakeUtterance, "feed", broken)
    listener = make_listener(events)
    device = microphone.made[0]
    device.on_block(np.full(BLOCK, 0.1, dtype=np.float32))
    assert events.get(timeout=1)[0] == "start"
    assert events.get(timeout=1) == ("stt.failed", "the server is gone")

    monkeypatch.setattr(FakeUtterance, "feed", feed)
    # The rest of the failed sentence, a pause, and the next sentence.
    for value in [0.3] * 6 + [0.0] * 30 + [0.1] * 6 + [0.0] * 30:
        device.on_block(np.full(BLOCK, value, dtype=np.float32))
    assert events.get(timeout=1)[0] == "start"
    assert events.get(timeout=1) == ("partial", "open")
    assert events.get(timeout=1) == ("final", "open")
    listener.close()


def test_listener_without_a_microphone_says_so_at_once(microphone: type[FakeMicrophone]) -> None:
    microphone.error = AudioError("No input device")
    with pytest.raises(AudioError, match="No input device"):
        make_listener(queue.SimpleQueue())


def test_a_lost_microphone_is_reported_once_and_found_again(
    microphone: type[FakeMicrophone],
) -> None:
    events: queue.SimpleQueue = queue.SimpleQueue()
    listener = make_listener(events)
    try:
        microphone.error = AudioError("Device unavailable")
        assert events.get(timeout=1) == ("microphone", "Device unavailable")
        with pytest.raises(queue.Empty):
            events.get(timeout=0.2)
        microphone.error = None
        time.sleep(0.1)
        microphone.made[0].on_block(np.zeros(BLOCK, dtype=np.float32))
        assert events.get(timeout=1) == ("microphone", "")
    finally:
        listener.close()


def test_a_microphone_without_sound_is_reported(microphone: type[FakeMicrophone]) -> None:
    events: queue.SimpleQueue = queue.SimpleQueue()
    listener = make_listener(events)
    try:
        assert events.get(timeout=1) == ("microphone", "it delivers no sound")
        assert microphone.made[0].opens >= 2
    finally:
        listener.close()


def test_listener_reports_sustained_digital_silence_once_and_clears_on_audio(
    microphone: type[FakeMicrophone],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(listener_module, "_DEVICE_TIMEOUT", 5.0)
    events: queue.SimpleQueue = queue.SimpleQueue()
    listener = make_listener(events)
    device = microphone.made[0]
    try:
        # 110 blocks at 512 samples / 16 kHz = 3.52 s (> 3.0 s threshold).
        for _ in range(110):
            device.on_block(np.zeros(BLOCK, dtype=np.float32))
        assert events.get(timeout=1) == ("mic.silent", True)
        assert listener.silent_mic is True
        # Extra silent blocks must not emit duplicate warnings.
        for _ in range(40):
            device.on_block(np.zeros(BLOCK, dtype=np.float32))
        with pytest.raises(queue.Empty):
            events.get(timeout=0.05)

        # Normal low-level analog noise floor (above 1e-6, below speech) clears silent state once.
        device.on_block(np.full(BLOCK, 1e-4, dtype=np.float32))
        assert events.get(timeout=1) == ("mic.silent", False)
        assert listener.silent_mic is False
        device.on_block(np.full(BLOCK, 1e-4, dtype=np.float32))
        with pytest.raises(queue.Empty):
            events.get(timeout=0.05)
    finally:
        listener.close()


def test_listener_does_not_flag_ambient_noise_as_silent(
    microphone: type[FakeMicrophone],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(listener_module, "_DEVICE_TIMEOUT", 5.0)
    events: queue.SimpleQueue = queue.SimpleQueue()
    listener = make_listener(events)
    device = microphone.made[0]
    try:
        # 4.0 s of quiet analog noise floor (5e-5 > 1e-6) must never trigger mic.silent.
        for _ in range(130):
            device.on_block(np.full(BLOCK, 5e-5, dtype=np.float32))
        with pytest.raises(queue.Empty):
            events.get(timeout=0.05)
        assert listener.silent_mic is False
    finally:
        listener.close()


def test_listener_resets_silence_accumulator_on_mute_and_revive(
    microphone: type[FakeMicrophone],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(listener_module, "_DEVICE_TIMEOUT", 5.0)
    events: queue.SimpleQueue = queue.SimpleQueue()
    listener = make_listener(events)
    device = microphone.made[0]
    try:
        # 2.5 s of silence (< 3.0 s), then mute, then extra zeros while muted, then unmute.
        for _ in range(78):
            device.on_block(np.zeros(BLOCK, dtype=np.float32))
        listener.mute(True)
        deadline = time.monotonic() + 1
        while device.is_open and time.monotonic() < deadline:
            time.sleep(0.005)
        for _ in range(120):
            device.on_block(np.zeros(BLOCK, dtype=np.float32))
        listener.mute(False)
        while not device.is_open and time.monotonic() < deadline:
            time.sleep(0.005)
        # Only 2.0 s after unmuting must not carry over pre-mute silence.
        for _ in range(62):
            device.on_block(np.zeros(BLOCK, dtype=np.float32))
        with pytest.raises(queue.Empty):
            events.get(timeout=0.05)
        assert listener.silent_mic is False

        # Another 1.5 s crosses 3.0 s and fires mic.silent(True).
        for _ in range(48):
            device.on_block(np.zeros(BLOCK, dtype=np.float32))
        assert events.get(timeout=1) == ("mic.silent", True)

        # Lower timeout so _revive() runs, clears silent_mic, and resets the accumulator.
        monkeypatch.setattr(listener_module, "_DEVICE_TIMEOUT", 0.05)
        # Nudge queue so _run() picks up the shorter timeout immediately.
        device.on_block(np.zeros(BLOCK, dtype=np.float32))
        assert events.get(timeout=1) == ("mic.silent", False)
        assert listener.silent_mic is False
        # One zero block after revive must not immediately re-trigger.
        monkeypatch.setattr(listener_module, "_DEVICE_TIMEOUT", 5.0)
        device.on_block(np.zeros(BLOCK, dtype=np.float32))
        with pytest.raises(queue.Empty):
            events.get(timeout=0.05)
    finally:
        listener.close()


def test_native_input_reports_silence_and_recovery(
    microphone: type[FakeMicrophone],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(listener_module, "_DEVICE_TIMEOUT", 5.0)
    events: queue.SimpleQueue = queue.SimpleQueue()
    native = Mock()
    listener = Listener(
        Mock(), lambda kind, value: events.put((kind, value)), EchoFilter(), native=native
    )
    try:
        receive = native.open_input.call_args.args[0]
        for _ in range(int(listener_module.SILENT_SECONDS * SECOND) + 1):
            receive(np.zeros(BLOCK, dtype=np.float32))
        assert events.get(timeout=1) == ("mic.silent", True)
        receive(np.full(BLOCK, 0.1, dtype=np.float32))
        assert events.get(timeout=1) == ("mic.silent", False)
    finally:
        listener.close()


def test_native_input_bypasses_echo_and_recovers_on_device_loss(
    microphone: type[FakeMicrophone],
) -> None:
    events = queue.SimpleQueue()
    native = Mock()
    native.open_input.side_effect = [True, False]
    echo = Mock(wraps=EchoFilter())
    sentences = Mock()
    sentences.feed.side_effect = events.put
    listener = Listener(sentences, Mock(), echo, native=native)
    try:
        device = microphone.made[0]
        assert not device.is_open
        frame = np.full(BLOCK, 0.1, dtype=np.float32)
        native.open_input.call_args.args[0](frame)
        assert events.get(timeout=1) is frame
        echo.reference.assert_not_called()
        echo.clean.assert_not_called()
        # The tap goes quiet. Reopening it fails on the new device.
        deadline = time.monotonic() + 1
        while not device.is_open and time.monotonic() < deadline:
            time.sleep(0.005)
        assert device.is_open
        native.close_input.assert_called_once()
        device.on_block(frame)
        assert events.get(timeout=1) is frame
        echo.clean.assert_called_once()
    finally:
        listener.close()
    assert not device.is_open


def test_quiet_residual_cannot_start_speech_over_native_playback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    playing = True
    ear = Ear(native_playing=lambda: playing)
    # Replay a VAD false positive, including the loudest residual at about -58 dBFS.
    monkeypatch.setattr(FakeDetector, "is_speech", lambda self, block: True)
    ear.say(0.0013, 0.256)
    assert not ear.of("start")
    ear.say(0.4, 0.032)
    assert ear.of("partial") == ["stop"]
    assert ear.recognizer.utterances[0].blocks == 9

    ear.sentences.reset()
    playing = False
    ear.say(0.0013, 0.032)
    assert len(ear.of("start")) == 2


def test_native_playback_does_not_gate_the_talk_key() -> None:
    ear = Ear(native_playing=lambda: True, hands_free=False)
    ear.sentences.hold(True)
    assert len(ear.of("start")) == 1


@pytest.mark.parametrize("gap", [0.0, 60.0])
def test_a_microphone_that_was_gone_needs_the_wake_word_again(
    microphone: type[FakeMicrophone], monkeypatch: pytest.MonkeyPatch, gap: float
) -> None:
    class Spotter:
        def hears(self, block: np.ndarray) -> float | None:
            return 0.0 if block[0] > 0.8 else None

        def reset(self) -> None:
            pass

    # The device timeout never strikes: after sleep the sound may go on at once.
    monkeypatch.setattr(listener_module, "_DEVICE_TIMEOUT", 5.0)
    now = [1000.0]
    monkeypatch.setattr(listener_module.time, "time", lambda: now[0])
    events: queue.SimpleQueue = queue.SimpleQueue()

    def on_event(kind: str, value: object) -> None:
        if kind != "level":
            events.put((kind, value))

    gate = WakeGate(Spotter(), "hey computer")
    sentences = Sentences(FakeRecognizer(), FakeDetector(), on_event, wake=gate)
    listener = Listener(sentences, on_event, EchoFilter())
    device = microphone.made[0]
    device.on_block(np.full(BLOCK, 0.9, dtype=np.float32))
    assert events.get(timeout=1) == ("wake", "hey computer")
    now[0] += gap
    for value in [0.0] * 6 + [0.1] * 6 + [0.0] * 30:
        device.on_block(np.full(BLOCK, value, dtype=np.float32))
    listener.close()
    listener._thread.join(2)
    kinds = []
    while not events.empty():
        kinds.append(events.get()[0])
    assert ("final" in kinds) is (gap == 0.0)


def test_listener_without_echo_cancellation_and_with_agc_boost(
    microphone: type[FakeMicrophone],
) -> None:
    from localdive.voice.agc import AutoGainControl

    events: queue.SimpleQueue = queue.SimpleQueue()

    def on_event(kind: str, value: object) -> None:
        if kind != "level":
            events.put((kind, value))

    sentences = Sentences(FakeRecognizer(), FakeDetector(), on_event)
    agc = AutoGainControl(enabled=False, input_gain_db=12.0)  # ~4x gain: 0.025 -> ~0.10
    listener = Listener(sentences, on_event, None, device=0, agc=agc)
    try:
        device = microphone.made[0]
        assert device.device == 0
        for value in [0.025] * 6 + [0.0] * 30:
            device.on_block(np.full(BLOCK, value, dtype=np.float32))
        assert events.get(timeout=1)[0] == "start"
        assert events.get(timeout=1) == ("partial", "open")
        assert events.get(timeout=1) == ("final", "open")
    finally:
        listener.close()
