"""Turns the microphone into the sentences of the user."""

from __future__ import annotations

import queue
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, Protocol

import numpy as np

from localdive import ledger
from localdive.voice.audio import SAMPLE_RATE, AudioError, Microphone, refresh_devices
from localdive.voice.echo import EchoFilter
from localdive.voice.stt_base import STTError

if TYPE_CHECKING:
    from localdive.voice.macos import MacVoicePlayer
    from localdive.voice.stt_base import Utterance
    from localdive.voice.wake import WakeGate

BEFORE = 0.5
"""Seconds from before the first detected sound that belong to a sentence."""
BEFORE_KEY = 0.3
"""The same for push to talk: people start to speak while they press the key."""
AFTER_KEY = 0.25
"""Seconds that are still heard after the talk key is released."""
PAUSE = 0.35
"""Silence that ends a sentence which is known to be complete, such as "stop"."""
LONG_PAUSE = 0.8
"""Silence that ends every other sentence."""
WAKE_TAIL = 0.35
"""Speech that goes on this long after the wake word is a request, not the end of the phrase."""
LONGEST = 30.0
"""A longer sentence is cut."""
SILENT_RMS = 1e-6
"""RMS at or below this level counts as digital silence (dead or idle virtual microphone)."""
SILENT_SECONDS = 3.0
"""Continuous seconds of digital silence before warning that the microphone is silent."""
_DEVICE_TIMEOUT = 2.0
_BARGE_IN_RMS = 10 ** (-50 / 20)
"""Minimum level to start hands-free speech over native playback, in linear RMS."""

OnEvent = Callable[[str, Any], None]


class Detector(Protocol):
    def is_speech(self, block: np.ndarray) -> bool: ...

    def reset(self) -> None: ...


class Recognizer(Protocol):
    def begin(self) -> Utterance: ...


class GainProcessor(Protocol):
    def process(self, block: np.ndarray) -> np.ndarray: ...

    def reset(self) -> None: ...


class Sentences:
    """Cuts a stream of audio blocks into sentences and reports them with ``on_event``:

    ``level`` (loudness of a block), ``wake`` (the wake word was said), ``start`` (loudness,
    somebody speaks), ``partial`` (text so far) and ``final`` (text, empty when it was noise). All
    times are measured in audio, so a busy computer cuts a sentence at the same place as a fast
    one. With a wake ``gate`` hands-free listening starts a sentence only after the wake word.
    """

    def __init__(
        self,
        recognizer: Recognizer,
        detector: Detector,
        on_event: OnEvent,
        *,
        hands_free: bool = True,
        complete: Callable[[str], bool] = lambda text: False,
        native_playing: Callable[[], bool] | None = None,
        wake: WakeGate | None = None,
    ) -> None:
        self._wake = wake
        self._recognizer = recognizer
        self._detector = detector
        self._on_event = on_event
        self._hands_free = hands_free
        self._complete = complete
        self._native_playing = native_playing
        self._before: deque[np.ndarray] = deque()
        self._held = False
        self._failed = False
        self._utterance: Utterance | None = None
        self._partial = ""
        self._text: str | None = None
        self._quiet = 0.0
        self._zero = 0.0
        self._length = 0.0
        self._stt_began = 0.0
        self._stt_seconds = 0.0
        self._voiced = 0.0
        self._since_wake = 0.0
        self._phrase_over = False

    def feed(self, block: np.ndarray) -> None:
        loudness = _rms(block)
        self._on_event("level", loudness)
        speech = self._detector.is_speech(block)
        self._voiced = self._voiced + block.size / SAMPLE_RATE if speech else 0.0
        if self._failed:
            # The key is still down or somebody still speaks: this belongs to the lost sentence.
            self._quiet = 0.0 if speech or self._held else self._quiet + block.size / SAMPLE_RATE
            self._failed = self._quiet < LONG_PAUSE
            return
        if self._utterance is None:
            self._before.append(block)
            _keep(self._before, BEFORE)
            if self._hands_free and self._wake is not None and not self._held:
                self._wait_for_wake(block, speech)
            elif self._hands_free and speech:
                # Silero can label a near-silent echo as speech. Keep the lead-in
                # for recognition, but do not start an interruption on it alone.
                if loudness < _BARGE_IN_RMS and self._native_playing and self._native_playing():
                    return
                self._begin()
            return
        self._listen(block)
        seconds = block.size / SAMPLE_RATE
        self._length += seconds
        if self._length >= LONGEST:
            self._end()
        elif self._held:
            self._quiet = 0.0
        elif not self._hands_free:
            self._quiet += seconds
            if self._quiet >= AFTER_KEY:
                self._end()
        elif speech:
            self._quiet, self._text = 0.0, None
        else:
            self._quiet += seconds
            if self._text is None and self._quiet >= PAUSE:
                self._zero = self._speech_end()
                self._text = self._timed_text()
                if self._complete(self._text):
                    self._end()
            elif self._quiet >= LONG_PAUSE:
                self._end()

    def hold(self, active: bool) -> None:
        """The talk key went down or up."""
        self._held = active
        if active and self._utterance is None:
            self._failed = False
            _keep(self._before, BEFORE_KEY)
            self._begin()

    def fail(self) -> None:
        """The recognizer lost this sentence. What is left of it must not become a request of its
        own: "do not delete it" would end up as "delete it"."""
        self._failed = True
        self._utterance = None
        self._before.clear()
        self.sleep()

    def reset(self) -> None:
        """Forget what was heard, for example because the microphone was muted."""
        self._held = self._failed = False
        self._utterance = None
        self._before.clear()
        self._detector.reset()
        self.sleep()

    def sleep(self) -> None:
        """Wait for the wake word again, for example because the microphone was gone."""
        if self._wake is not None:
            self._wake.close()

    def _wait_for_wake(self, block: np.ndarray, speech: bool) -> None:
        assert self._wake is not None
        if not self._wake.open:
            late = self._wake.hears(block)
            if late is None:
                return
            # The wake word is spotted a little late. What was said since then is the request.
            _keep(self._before, late)
            self._since_wake = late
            self._phrase_over = not speech or self._voiced < late
            self._on_event("wake", self._wake.phrase)
        elif not self._wake.waits(block):
            return
        else:
            self._since_wake += block.size / SAMPLE_RATE
            if not speech and not self._phrase_over:
                self._phrase_over = True
                self._before.clear()
        if speech and (self._phrase_over or self._since_wake >= WAKE_TAIL):
            self._phrase_over = True
            self._begin()

    def _begin(self) -> None:
        self._utterance = self._recognizer.begin()
        self._partial, self._text = "", None
        self._quiet = self._length = 0.0
        before = list(self._before)
        self._before.clear()
        self._on_event("start", max((_rms(block) for block in before), default=0.0))
        for block in before:
            self._listen(block)

    def _listen(self, block: np.ndarray) -> None:
        assert self._utterance is not None
        text = self._utterance.feed(block)
        if text and text != self._partial:
            self._partial = text
            self._on_event("partial", text)

    def _speech_end(self) -> float:
        # The quiet time is counted in audio, so the end of the speech is that long ago. It is
        # taken before the recognizer runs, because that blocks this thread.
        return time.monotonic() - self._quiet

    def _timed_text(self) -> str:
        assert self._utterance is not None
        self._stt_began = time.monotonic()
        text = self._utterance.text()
        self._stt_seconds = time.monotonic() - self._stt_began
        return text

    def _end(self) -> None:
        assert self._utterance is not None
        if self._text is None:
            zero = self._speech_end()
            text = self._timed_text()
        else:
            zero, text = self._zero, self._text
        origin = ledger.Origin(zero, "spoken", self._quiet, self._stt_seconds, self._stt_began)
        ledger.default.heard(origin)
        self._utterance = None
        if self._wake is not None and self._hands_free:
            self._wake.sentence(text, self._length)
        self._on_event("final", text)


class Listener:
    """Runs Sentences on the microphone, on a thread of its own.

    ``on_event`` is called on that thread. Besides the events of Sentences it gets
    ``microphone`` with the reason when the device stops (and "" when it is back), and
    ``mic.silent`` with True when active input stays digitally silent and False when audio resumes,
    and ``stt.failed`` with the reason when a sentence could not be turned into text.
    """

    def __init__(
        self,
        sentences: Sentences,
        on_event: OnEvent,
        echo: EchoFilter | None = None,
        *,
        device: int | str | None = None,
        native: MacVoicePlayer | None = None,
        agc: GainProcessor | None = None,
    ) -> None:
        self._sentences = sentences
        self._on_event = on_event
        self._echo = echo
        self._agc = agc
        self._inbox: queue.SimpleQueue[
            Callable[[], None] | tuple[np.ndarray, np.ndarray | None] | None
        ] = queue.SimpleQueue()
        self._native = native
        self._closed = False
        self._device_lock = threading.Lock()
        self._microphone = Microphone(self._on_block, device)
        self._muted = False
        self._waited = False
        self._lost = False
        self._silent_seconds = 0.0
        self._silent_mic = False
        self._block_at = 0.0
        self._open()
        self._thread = threading.Thread(target=self._run, name="localdive-listener", daemon=True)
        self._thread.start()

    @property
    def silent_mic(self) -> bool:
        """Whether the active microphone stream is currently flagged as digitally silent."""
        return self._silent_mic

    def hold(self, active: bool) -> None:
        """Push to talk: the key went down or up."""
        self._inbox.put(lambda: self._sentences.hold(active))

    def mute(self, muted: bool) -> None:
        """Close the microphone, or open it again."""
        self._inbox.put(lambda: self._mute(muted))

    def close(self) -> None:
        with self._device_lock:
            self._closed = True
            self._close_input()
        self._inbox.put(None)

    def _open(self, *, retry: bool = False) -> None:
        # After a second timeout try PortAudio even if the engine claimed to start.
        if (
            self._native is not None
            and not self._waited
            and self._native.open_input(self._on_native_block)
        ):
            return
        if retry:
            refresh_devices()
        self._microphone.open()

    def _close_input(self) -> None:
        if self._native is not None:
            self._native.close_input()
        self._microphone.close()

    def _on_block(self, block: np.ndarray) -> None:
        reference = self._echo.reference(block.size) if self._echo is not None else None
        self._queue_block(block, reference)

    def _on_native_block(self, block: np.ndarray) -> None:
        self._queue_block(block, None)

    def _queue_block(self, block: np.ndarray, reference: np.ndarray | None) -> None:
        # The wall clock also counts while the computer sleeps.
        now = time.time()
        if now - self._block_at > _DEVICE_TIMEOUT:
            self._inbox.put(self._sentences.sleep)
        self._block_at = now
        self._inbox.put((block, reference))

    def _reset_silence(self, *, notify: bool = False) -> None:
        self._silent_seconds = 0.0
        if self._silent_mic:
            self._silent_mic = False
            if notify:
                self._on_event("mic.silent", False)

    def _track_silence(self, block: np.ndarray) -> None:
        if block.size == 0:
            return
        if _rms(block) <= SILENT_RMS:
            self._silent_seconds += block.size / SAMPLE_RATE
            if self._silent_seconds >= SILENT_SECONDS and not self._silent_mic:
                self._silent_mic = True
                self._on_event("mic.silent", True)
        else:
            self._reset_silence(notify=True)

    def _mute(self, muted: bool) -> None:
        self._muted = muted
        self._reset_silence(notify=True)
        self._sentences.reset()
        if self._agc is not None:
            self._agc.reset()
        if muted:
            with self._device_lock:
                self._close_input()
        else:
            self._waited = False
            self._revive()

    def _run(self) -> None:
        while True:
            try:
                item = self._inbox.get(timeout=_DEVICE_TIMEOUT)
            except queue.Empty:
                if not self._muted:
                    self._revive()
                continue
            if item is None:
                return
            if callable(item):
                item()
            elif not self._muted:
                self._waited = False
                if self._lost:
                    self._lost = False
                    self._on_event("microphone", "")
                heard, reference = item
                self._track_silence(heard)
                blocks = (
                    self._echo.clean(heard, reference)
                    if self._echo is not None and reference is not None
                    else [heard]
                )
                try:
                    for block in blocks:
                        if self._agc is not None:
                            block = self._agc.process(block)
                        self._sentences.feed(block)
                except STTError as error:
                    # That sentence is lost, for example because the speech server stopped. The
                    # next one gets a new try.
                    self._sentences.fail()
                    self._on_event("stt.failed", str(error))

    def _revive(self) -> None:
        """No sound arrives: the device was unplugged or the computer slept. Open it again."""
        self._reset_silence(notify=True)
        reason = "it delivers no sound" if self._waited else ""
        with self._device_lock:
            if self._closed:
                return
            self._close_input()
            try:
                self._open(retry=True)
            except AudioError as error:
                reason = str(error)
            self._waited = True
        if reason and not self._lost:
            self._lost = True
            self._on_event("microphone", reason)


def _rms(block: np.ndarray) -> float:
    if block.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(block))))


def _keep(blocks: deque[np.ndarray], seconds: float) -> None:
    """Drop the oldest blocks until at most ``seconds`` of audio are left."""
    total = sum(block.size for block in blocks)
    while blocks and total - blocks[0].size >= seconds * SAMPLE_RATE:
        total -= blocks.popleft().size
