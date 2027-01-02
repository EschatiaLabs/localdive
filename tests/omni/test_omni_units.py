import asyncio
import base64
import io
import struct
import threading
import wave

import numpy as np
import pytest
from PIL import Image

from localdive.interfaces import Shot
from localdive.omni import units
from localdive.omni.units import (
    FileSource,
    FrameSource,
    MicrophoneSource,
    SpeechDetector,
    SpeechSink,
    UnitCutter,
    file_units,
    read_wav,
    resample,
    voice_base64,
    wav_bytes,
)


def _pcm_wav(samples: np.ndarray, rate: int, channels: int = 1, width: int = 2) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(channels)
        writer.setsampwidth(width)
        writer.setframerate(rate)
        if width == 2:
            writer.writeframes((samples * 32767).astype("<i2").tobytes())
        elif width == 3:
            ints = (samples * (2**23 - 1)).astype("<i4")
            writer.writeframes(b"".join(struct.pack("<i", int(v))[:3] for v in ints))
        else:
            writer.writeframes(((samples * 127) + 128).astype(np.uint8).tobytes())
    return buffer.getvalue()


def _float_wav(samples: np.ndarray, rate: int) -> bytes:
    payload = samples.astype("<f4").tobytes()
    form = struct.pack("<HHIIHH", 3, 1, rate, rate * 4, 4, 32)
    body = b"WAVE" + b"fmt " + struct.pack("<I", len(form)) + form
    body += b"data" + struct.pack("<I", len(payload)) + payload
    return b"RIFF" + struct.pack("<I", len(body)) + body


def _tone(rate: int, seconds: float, frequency: float = 440.0) -> np.ndarray:
    return (0.5 * np.sin(np.arange(int(rate * seconds)) * 2 * np.pi * frequency / rate)).astype(
        np.float32
    )


def _peak(samples: np.ndarray, rate: int) -> float:
    spectrum = np.abs(np.fft.rfft(samples))
    return float(np.fft.rfftfreq(samples.size, 1 / rate)[np.argmax(spectrum)])


@pytest.mark.parametrize("width", [1, 2, 3])
def test_read_wav_reads_pcm_files(width):
    tone = _tone(8000, 0.1)
    samples, rate = read_wav(_pcm_wav(tone, 8000, width=width))
    assert rate == 8000
    np.testing.assert_allclose(samples, tone, atol=0.02)


def test_read_wav_reads_float_files_and_mixes_stereo_to_mono():
    tone = _tone(16000, 0.1)
    samples, _ = read_wav(_float_wav(tone, 16000))
    np.testing.assert_allclose(samples, tone, atol=1e-6)
    stereo = np.stack([tone, np.zeros_like(tone)], axis=1).reshape(-1)
    mixed, _ = read_wav(_pcm_wav(stereo, 16000, channels=2))
    np.testing.assert_allclose(mixed, tone / 2, atol=1e-3)


def test_read_wav_refuses_other_files():
    with pytest.raises(ValueError):
        read_wav(b"not a wav file at all")


def test_resample_keeps_the_pitch_and_the_length():
    tone = _tone(48000, 1.0)
    down = resample(tone, 48000, 16000)
    assert down.size == 16000
    assert abs(_peak(down, 16000) - 440) <= 2
    up = resample(_tone(8000, 1.0), 8000, 16000)
    assert up.size == 16000
    assert abs(_peak(up, 16000) - 440) <= 2


def test_resample_filters_sounds_above_the_new_limit():
    high = _tone(48000, 1.0, frequency=12000)  # folds back to 4 kHz without a filter
    assert np.sqrt(np.mean(resample(high, 48000, 16000) ** 2)) < 0.05


def test_the_cutter_makes_exact_units_and_pads_the_last():
    cutter = UnitCutter()
    made = []
    for _ in range(70):
        made += cutter.feed(np.ones(512, np.float32))
    assert [unit.size for unit in made] == [16000, 16000]
    last = cutter.flush()
    assert last.size == 16000
    assert last[: 70 * 512 - 32000].all() and not last[70 * 512 - 32000 :].any()
    assert cutter.flush() is None


def test_file_units_resample_pad_and_add_silence(tmp_path):
    path = tmp_path / "ask.wav"
    path.write_bytes(_pcm_wav(_tone(44100, 2.5), 44100, channels=1))
    made = file_units(path, tail_units=3)
    assert len(made) == 3 + 3
    assert all(unit.size == 16000 and unit.dtype == np.float32 for unit in made)
    assert not any(unit.any() for unit in made[3:])

    async def collect():
        return [unit async for unit in FileSource(made)]

    assert len(asyncio.run(collect())) == 6


class _Screen:
    def __init__(self, size=(2560, 1600), scale=2.0):
        self.shot = Shot(Image.new("RGB", size, "navy"), 1, (0, 0), scale)

    def capture(self, monitor=None):
        return self.shot


def test_frames_are_downscaled_jpegs_that_keep_their_capture():
    screen = _Screen()
    frame = FrameSource(screen, long_side=1024, quality=0.78).grab()
    assert frame.size == (1024, 640)
    assert frame.shot is screen.shot
    image = Image.open(io.BytesIO(base64.b64decode(frame.image_base64)))
    assert image.format == "JPEG" and image.size == (1024, 640)


class _Player:
    def __init__(self):
        self.calls = []

    def enqueue(self, samples, rate):
        self.calls.append(("enqueue", samples.size, rate))

    def stop(self):
        self.calls.append(("stop",))

    def begin(self):
        self.calls.append(("begin",))

    def close(self):
        self.calls.append(("close",))


def test_the_sink_stops_at_once_and_keeps_everything_for_the_file(tmp_path):
    player = _Player()
    sink = SpeechSink(player, tmp_path / "said.wav")
    sink.play(np.full(2400, 0.1, np.float32), 24000)
    assert sink.speaking
    sink.interrupt()
    assert not sink.speaking
    sink.play(np.full(2400, 0.1, np.float32), 24000)  # the rest of the interrupted reply
    sink.reply_ended()
    sink.play(np.full(1200, 0.1, np.float32), 24000)
    assert player.calls == [
        ("enqueue", 2400, 24000),
        ("stop",),
        ("begin",),
        ("enqueue", 1200, 24000),
    ]
    assert sink.interruptions == 1
    sink.finish(timeout=0)
    samples, rate = read_wav(tmp_path / "said.wav")
    assert rate == 24000 and samples.size == 6000


def test_the_sink_writes_a_file_without_speakers(tmp_path):
    sink = SpeechSink(None, tmp_path / "out" / "said.wav")
    sink.play(np.zeros(4800, np.float32), 24000)
    sink.play(np.zeros(800, np.float32), 16000)  # another rate is stored at 24 kHz
    assert sink.saved_seconds == pytest.approx(0.25)
    sink.finish()
    assert read_wav(tmp_path / "out" / "said.wav")[0].size == 6000


def test_speech_detector_needs_a_loud_stretch():
    detector = SpeechDetector(level=0.02, seconds=0.1)
    quiet = np.full(512, 0.001, np.float32)
    loud = np.full(512, 0.1, np.float32)
    assert not any(detector.feed(quiet) for _ in range(10))
    started = [detector.feed(loud) for _ in range(6)]
    assert started == [False, False, False, True, False, False]


class _Microphone:
    def __init__(self, on_block, device=None, *, rate=16000):
        self.on_block = on_block
        self.rate = rate
        self.opened = threading.Event()
        self.closed = False

    def open(self):
        self.opened.set()

        def feed():
            for index in range(40):
                level = 0.2 if index >= 20 else 0.0
                self.on_block(np.full(800, level, np.float32))

        threading.Thread(target=feed, daemon=True).start()

    def close(self):
        self.closed = True


class _Echo:
    def __init__(self):
        self.references = 0

    def reference(self, count):
        self.references += 1
        return np.zeros(count, np.float32)

    def clean(self, heard, reference):
        return [heard * 0.5]


def test_the_microphone_gives_units_without_echo_and_tells_when_the_user_talks():
    spoke = []
    made = {}

    def microphone(on_block, device=None, *, rate=16000):
        made["mic"] = _Microphone(on_block, device, rate=rate)
        return made["mic"]

    echo = _Echo()
    source = MicrophoneSource(
        echo=echo, on_speech=lambda: spoke.append(True), microphone=microphone
    )

    async def main():
        collected = []
        async for unit in source:
            collected.append(unit)
            if len(collected) == 2:
                break
        return collected

    collected = asyncio.run(asyncio.wait_for(main(), 10))
    assert made["mic"].rate == 16000
    assert [unit.size for unit in collected] == [16000, 16000]
    assert collected[1].max() == pytest.approx(0.1)  # cleaned by the echo filter
    assert echo.references == 40
    assert spoke == [True]
    assert made["mic"].closed


def test_voice_base64_is_a_16_khz_mono_wav(tmp_path):
    path = tmp_path / "voice.wav"
    stereo = np.stack([_tone(44100, 0.5), _tone(44100, 0.5)], axis=1).reshape(-1)
    path.write_bytes(_pcm_wav(stereo, 44100, channels=2))
    with wave.open(io.BytesIO(base64.b64decode(voice_base64(path)))) as reader:
        assert (reader.getframerate(), reader.getnchannels()) == (16000, 1)
        assert reader.getnframes() == 8000


def test_fetch_voices_downloads_both_voices_once(tmp_path, monkeypatch):
    import httpx

    calls = []

    class Response:
        content = wav_bytes(np.zeros(160, np.float32), 16000)

        def raise_for_status(self):
            pass

    monkeypatch.setattr(httpx, "get", lambda url, **kwargs: calls.append(url) or Response())
    monkeypatch.setattr(units, "user_data_dir", lambda name: str(tmp_path))
    first = units.fetch_voices()
    assert units.fetch_voices() == first
    assert [path.name for path in first] == ["ref_audio_en.wav", "ref_audio_zh.wav"]
    assert calls == [units.VOICE_URLS["en"], units.VOICE_URLS["zh"]]
    assert read_wav(first[0])[1] == 16000


@pytest.mark.parametrize(
    ("language", "voice"), [("zh-CN", "zh"), ("zh_TW", "zh"), ("", "en"), ("tr", "en")]
)
def test_the_voice_follows_a_chinese_interface(language, voice):
    assert units.voice_language(language) == voice
    assert units.default_voice_path(language).name == f"ref_audio_{voice}.wav"
