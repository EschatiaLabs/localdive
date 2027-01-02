"""The media of an omni session: audio units in, screen frames in, the model's voice out.

A unit is one second of 16 kHz mono float32 audio, the input of the model's own audio tokens. In
omni mode every unit goes with exactly one screen frame. The model answers with 24 kHz float32
speech, which plays on the speakers and can also go to a WAV file.
"""

from __future__ import annotations

import asyncio
import base64
import io
import math
import struct
import threading
import time
import wave
from collections import deque
from collections.abc import AsyncIterator, Callable, Iterable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from platformdirs import user_data_dir

from localdive.interfaces import Screen, Shot
from localdive.omni.protocol import INPUT_RATE, OUTPUT_RATE, UNIT_SAMPLES

#: Silent seconds after the end of an audio file, so the model can answer what it heard.
TAIL_UNITS = 8
#: CPM DIVE sends JPEG frames with a long side of 1024 pixels at quality 0.78 to MiniCPM-o 5.5.
FRAME_LONG_SIDE = 1024
FRAME_QUALITY = 0.78
#: The reference voices of the model repository (Apache-2.0). minicpmo-serve needs one to speak.
VOICE_URLS = {
    language: f"https://huggingface.co/openbmb/MiniCPM-o-5_5/resolve/main/assets/ref_audio_{language}.wav"
    for language in ("en", "zh")
}
#: Root mean square level and length of sound in the microphone that counts as the user talking.
SPEECH_LEVEL = 0.02
SPEECH_SECONDS = 0.15
_FILTER_TAPS = 129


# Sound files


def read_wav(source: Path | bytes) -> tuple[np.ndarray, int]:
    """A WAV file as mono float32 samples from -1 to 1 and its rate. PCM and float formats."""
    data = source if isinstance(source, bytes) else Path(source).read_bytes()
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError("This is not a WAV file.")
    position, form, payload = 12, b"", b""
    while position + 8 <= len(data):
        name = data[position : position + 4]
        size = int.from_bytes(data[position + 4 : position + 8], "little")
        body = data[position + 8 : position + 8 + size]
        if name == b"fmt ":
            form = body
        elif name == b"data":
            payload = body
        position += 8 + size + (size & 1)
    if len(form) < 16 or not payload:
        raise ValueError("The WAV file has no sound.")
    tag, channels, rate = struct.unpack("<HHI", form[:8])
    bits = struct.unpack("<H", form[14:16])[0]
    if tag == 0xFFFE and len(form) >= 26:
        tag = struct.unpack("<H", form[24:26])[0]
    width = bits // 8
    if channels < 1 or rate < 1 or width < 1:
        raise ValueError("The WAV file has a broken header.")
    payload = payload[: len(payload) - len(payload) % (width * channels)]
    if tag == 3 and bits in {32, 64}:
        samples = np.frombuffer(payload, f"<f{width}").astype(np.float64)
    elif tag == 1 and bits == 8:
        samples = (np.frombuffer(payload, np.uint8).astype(np.float64) - 128) / 128
    elif tag == 1 and bits in {16, 32}:
        samples = np.frombuffer(payload, f"<i{width}").astype(np.float64) / 2 ** (bits - 1)
    elif tag == 1 and bits == 24:
        raw = np.frombuffer(payload, np.uint8).reshape(-1, 3).astype(np.int32)
        joined = raw[:, 0] | (raw[:, 1] << 8) | (raw[:, 2] << 16)
        samples = np.where(joined >= 1 << 23, joined - (1 << 24), joined) / 2.0**23
    else:
        raise ValueError(f"WAV files of format {tag} with {bits} bits are not supported.")
    mono = samples.reshape(-1, channels).mean(axis=1)
    return np.clip(mono, -1.0, 1.0).astype(np.float32), int(rate)


def resample(samples: np.ndarray, rate: int, target: int) -> np.ndarray:
    """Change the sample rate. Going down, a low-pass filter keeps high sounds from folding back."""
    sound = np.asarray(samples, dtype=np.float64).reshape(-1)
    if rate == target or sound.size == 0:
        return sound.astype(np.float32)
    if target < rate:
        cutoff = 0.45 * target / rate
        middle = np.arange(_FILTER_TAPS) - (_FILTER_TAPS - 1) / 2
        kernel = 2 * cutoff * np.sinc(2 * cutoff * middle) * np.hanning(_FILTER_TAPS)
        sound = np.convolve(sound, kernel / kernel.sum(), mode="same")
    count = max(1, round(sound.size * target / rate))
    places = np.arange(count) * (rate / target)
    return np.interp(places, np.arange(sound.size), sound).astype(np.float32)


def wav_bytes(samples: np.ndarray, rate: int) -> bytes:
    """Mono 16-bit PCM WAV."""
    pcm = (np.clip(np.asarray(samples, dtype=np.float64), -1.0, 1.0) * 32767).astype("<i2")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(rate)
        writer.writeframes(pcm.tobytes())
    return buffer.getvalue()


# Audio units


class UnitCutter:
    """Cuts a stream of blocks into units of exactly UNIT_SAMPLES samples."""

    def __init__(self, size: int = UNIT_SAMPLES) -> None:
        self.size = size
        self._parts: list[np.ndarray] = []
        self._count = 0

    def feed(self, block: np.ndarray) -> list[np.ndarray]:
        part = np.asarray(block, dtype=np.float32).reshape(-1)
        if part.size:
            self._parts.append(part)
            self._count += part.size
        units: list[np.ndarray] = []
        while self._count >= self.size:
            joined = np.concatenate(self._parts)
            units.append(joined[: self.size])
            rest = joined[self.size :]
            self._parts = [rest] if rest.size else []
            self._count = rest.size
        return units

    @property
    def waiting(self) -> int:
        """Samples after the last whole unit, the start of the next one."""
        return self._count

    def flush(self) -> np.ndarray | None:
        """The last samples, padded with silence to a whole unit, or None when there are none."""
        if not self._count:
            return None
        joined = np.concatenate(self._parts)
        self._parts, self._count = [], 0
        return np.concatenate([joined, np.zeros(self.size - joined.size, np.float32)])


def file_units(path: Path, tail_units: int = TAIL_UNITS) -> list[np.ndarray]:
    """A WAV file of any rate as units, then tail_units of silence for the answer."""
    samples, rate = read_wav(path)
    cutter = UnitCutter()
    units = cutter.feed(resample(samples, rate, INPUT_RATE))
    last = cutter.flush()
    if last is not None:
        units.append(last)
    units.extend(np.zeros(UNIT_SAMPLES, np.float32) for _ in range(tail_units))
    return units


class FileSource:
    """The units of a file, sent at the pace of a live microphone by the engine."""

    live = False

    def __init__(self, units: Iterable[np.ndarray]) -> None:
        self._units = list(units)

    def __len__(self) -> int:
        return len(self._units)

    async def __aiter__(self) -> AsyncIterator[np.ndarray]:
        for unit in self._units:
            yield unit

    def close(self) -> None:
        pass


class SpeechDetector:
    """Tells when the user starts to talk: SPEECH_SECONDS of sound above SPEECH_LEVEL."""

    def __init__(self, level: float = SPEECH_LEVEL, seconds: float = SPEECH_SECONDS) -> None:
        self.level = level
        self.needed = round(seconds * INPUT_RATE)
        self._loud = 0

    def feed(self, block: np.ndarray) -> bool:
        if block.size == 0:
            return False
        loud = math.sqrt(float(np.mean(np.square(block, dtype=np.float64)))) >= self.level
        before = self._loud
        self._loud = self._loud + block.size if loud else 0
        return before < self.needed <= self._loud


class MicrophoneSource:
    """The live microphone as units. The echo of the model's voice is taken out first.

    on_speech runs on the event loop when the user starts to talk.
    """

    live = True

    def __init__(
        self,
        device: int | str | None = None,
        *,
        echo: Any | None = None,
        on_speech: Callable[[], None] = lambda: None,
        microphone: Callable[..., Any] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if microphone is None:
            from localdive.voice.audio import Microphone

            microphone = Microphone
        self._echo = echo
        self._on_speech = on_speech
        self._clock = clock
        self._detector = SpeechDetector()
        self._cutter = UnitCutter()
        self._ready: list[tuple[np.ndarray, float]] = []
        self._recorded: deque[float] = deque()
        #: When the last sample of the unit handed on last was recorded.
        self.ended = 0.0
        self._loop: asyncio.AbstractEventLoop | None = None
        self._queue: asyncio.Queue[tuple[np.ndarray, np.ndarray | None, float]] | None = None
        self._microphone = microphone(self._on_block, device, rate=INPUT_RATE)

    def _on_block(self, block: np.ndarray) -> None:
        # The audio thread: ask the echo filter what the speaker played meanwhile, hand on.
        loop, queue = self._loop, self._queue
        if loop is None or queue is None:
            return
        recorded = self._clock()
        reference = self._echo.reference(block.size) if self._echo is not None else None
        with suppress(RuntimeError):  # The loop has closed.
            loop.call_soon_threadsafe(queue.put_nowait, (block, reference, recorded))

    async def __aiter__(self) -> AsyncIterator[np.ndarray]:
        self._loop = asyncio.get_running_loop()
        self._queue = asyncio.Queue()
        await asyncio.to_thread(self._microphone.open)
        try:
            while True:
                while self._ready:
                    unit, self.ended = self._ready.pop(0)
                    yield unit
                heard, reference, recorded = await self._queue.get()
                self._recorded.append(recorded)
                blocks = (
                    self._echo.clean(heard, reference)
                    if self._echo is not None and reference is not None
                    else [heard]
                )
                # The echo filter holds the first blocks of a reply and lets them go together,
                # in the order they came: each keeps the time it was recorded.
                for block in blocks:
                    recorded = self._recorded.popleft()
                    if self._detector.feed(block):
                        self._on_speech()
                    units = self._cutter.feed(block)
                    for index, unit in enumerate(units):
                        later = self._cutter.waiting + (len(units) - 1 - index) * unit.size
                        self._ready.append((unit, recorded - later / INPUT_RATE))
        finally:
            self.close()

    def close(self) -> None:
        self._microphone.close()


# Screen frames


@dataclass(frozen=True)
class Frame:
    """A JPEG frame as the model gets it, and the capture it came from, to find its points again."""

    image_base64: str
    shot: Shot
    size: tuple[int, int]


class FrameSource:
    def __init__(
        self, screen: Screen, long_side: int = FRAME_LONG_SIDE, quality: float = FRAME_QUALITY
    ) -> None:
        self._screen = screen
        self.long_side = long_side
        self.quality = min(1.0, max(0.1, float(quality)))

    def grab(self) -> Frame:
        from localdive.perception.screen import downscale

        shot = self._screen.capture()
        image, _ = downscale(shot.image, self.long_side)
        buffer = io.BytesIO()
        image.convert("RGB").save(buffer, format="JPEG", quality=round(self.quality * 100))
        return Frame(base64.b64encode(buffer.getvalue()).decode("ascii"), shot, image.size)


# The model's voice


class SpeechSink:
    """Plays the model's voice without gaps, stops it at once, keeps a copy for --save-audio."""

    def __init__(self, player: Any | None = None, save_to: Path | None = None) -> None:
        self._player = player
        self._save_to = save_to
        self._saved: list[np.ndarray] = []
        self._lock = threading.Lock()
        self._audible_until = 0.0
        self._stopped = False
        self.interruptions = 0
        self.speaker_error = ""

    @property
    def speaking(self) -> bool:
        """Whether the speakers still play a reply."""
        return time.monotonic() < self._audible_until

    def play(self, samples: np.ndarray, rate: int) -> None:
        sound = np.asarray(samples, dtype=np.float32).reshape(-1)
        if sound.size == 0:
            return
        if self._save_to is not None:
            with self._lock:
                self._saved.append(resample(sound, rate, OUTPUT_RATE))
        if self._player is None or self._stopped:
            return
        try:
            self._player.enqueue(sound, rate)
        except Exception as error:
            # The speakers went away. The session goes on and the reply stays text.
            self.speaker_error = str(error) or type(error).__name__
            self._player = None
            return
        now = time.monotonic()
        self._audible_until = max(now, self._audible_until) + sound.size / rate

    def interrupt(self) -> None:
        """Stop the reply that plays now and drop the rest of it."""
        self._audible_until = 0.0
        if self._player is not None and not self._stopped:
            self._stopped = True
            self.interruptions += 1
            self._player.stop()

    def reply_ended(self) -> None:
        """The model finished this reply, so the next one plays again."""
        if self._stopped and self._player is not None:
            self._player.begin()
        self._stopped = False

    def finish(self, timeout: float = 30.0) -> None:
        """Let the last reply play out, then close the speakers and write the file."""
        if self._player is not None:
            waited = time.monotonic() + timeout
            while self.speaking and time.monotonic() < waited:
                time.sleep(0.05)
            self._player.close()
        self.save()

    def save(self) -> Path | None:
        if self._save_to is None:
            return None
        with self._lock:
            sound = np.concatenate(self._saved) if self._saved else np.zeros(0, np.float32)
        self._save_to.parent.mkdir(parents=True, exist_ok=True)
        self._save_to.write_bytes(wav_bytes(sound, OUTPUT_RATE))
        return self._save_to

    @property
    def saved_seconds(self) -> float:
        with self._lock:
            return sum(part.size for part in self._saved) / OUTPUT_RATE


# The reference voice


def voice_language(language: str) -> str:
    """zh for a Chinese interface, en for every other one."""
    return "zh" if language.strip().lower().replace("_", "-").startswith("zh") else "en"


def default_voice_path(language: str = "en") -> Path:
    return Path(user_data_dir("localdive")) / "omni" / f"ref_audio_{voice_language(language)}.wav"


def fetch_voices() -> list[Path]:
    """Download the English and the Chinese reference voice once."""
    return [fetch_voice(default_voice_path(language), url) for language, url in VOICE_URLS.items()]


def fetch_voice(path: Path, url: str) -> Path:
    """Download one reference voice of the model repository, unless it is there already."""
    import httpx

    target = path
    if target.exists():
        return target
    response = httpx.get(url, follow_redirects=True, timeout=120)
    response.raise_for_status()
    read_wav(response.content)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".part")
    temporary.write_bytes(response.content)
    temporary.replace(target)
    return target


def voice_base64(path: Path) -> str:
    """A voice file as the base64 of a 16 kHz mono WAV, the form tts_prompt_audio needs."""
    samples, rate = read_wav(path)
    return base64.b64encode(wav_bytes(resample(samples, rate, INPUT_RATE), INPUT_RATE)).decode()
