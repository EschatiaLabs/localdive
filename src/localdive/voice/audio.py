"""Microphone and speaker through sounddevice (PortAudio).

sounddevice opens PortAudio when it is imported, which fails without an audio server (headless
machines, CI, SSH). It is imported when audio is needed, so importing localdive never touches
the audio hardware. Every failure is an AudioError that says what went wrong.
"""

from __future__ import annotations

import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from types import ModuleType
from typing import Literal

import numpy as np

SAMPLE_RATE = 16_000
BLOCK = 512
_IDLE_SECONDS = 30.0
"""The output stays open for the next reply, because the echo filter learns its delay. An output
that never closes would keep laptops awake and headsets busy."""
_MAC_BLOCK_SECONDS = 0.02
"""Core Audio can ask for less than a millisecond at a time, and then the reply crackles as soon as
another thread is busy. Other systems choose the length of a block themselves."""
_DEAD_SECONDS = 3.0
_POLL = 0.2

_devices = threading.RLock()
"""Held while a device opens or the list of devices is read again."""
_outputs: set[AudioPlayer] = set()
"""Players with an open output stream."""


class AudioError(RuntimeError):
    """Audio I/O is unavailable on this machine."""


class SilentMicrophone(AudioError):
    """A microphone capture contains only zero samples."""


def _portaudio() -> ModuleType:
    try:
        import sounddevice
    except ImportError as exc:
        raise AudioError(
            "audio is unavailable: sounddevice is not installed. "
            "Install localdive[voice] from source: "
            "https://github.com/EschatiaLabs/localdive#install"
        ) from exc
    except Exception as exc:  # no PortAudio library or no audio server
        raise AudioError(f"audio is unavailable: {exc}") from exc
    return sounddevice


@dataclass(frozen=True)
class Device:
    index: int
    name: str
    inputs: int
    outputs: int
    sample_rate: float
    host_api: str = "unknown"
    default_input: bool = False
    default_output: bool = False
    rate_supported: bool | None = None


def _default_device_index(pa: ModuleType, kind: Literal["input", "output"]) -> int | None:
    pair = getattr(getattr(pa, "default", None), "device", None)
    if pair is None:
        return None
    if isinstance(pair, int) and not isinstance(pair, bool):
        return pair if pair >= 0 else None
    slot = 0 if kind == "input" else 1
    try:
        value = pair[slot]
    except (IndexError, TypeError, KeyError):
        return None
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def check_device_rate(
    idx: int,
    kind: Literal["input", "output"],
    samplerate: int | float,
    channels: int = 1,
) -> bool:
    """Return whether PortAudio accepts ``samplerate`` and ``channels`` on device ``idx``.

    Returns ``True`` when the PortAudio backend does not expose settings checks (for example,
    minimal test doubles), and ``False`` when PortAudio rejects the stream settings (such as
    Windows WASAPI returning ``PaErrorCode -9997`` for non-native sample rates).
    """
    try:
        pa = _portaudio()
    except AudioError:
        return False
    checker = getattr(
        pa,
        "check_input_settings" if kind == "input" else "check_output_settings",
        None,
    )
    if checker is None:
        return True
    try:
        checker(device=idx, channels=channels, samplerate=samplerate)
    except Exception:
        return False
    return True


def refresh_devices() -> None:
    """See devices that were plugged in since the start. PortAudio lists them only once.

    Nothing happens while a reply plays, because this would cut it off.
    """
    with _devices:
        if any(player._stream.active and not player._idle for player in _outputs):
            return
        for player in list(_outputs):
            player._close_stream()
        pa = _portaudio()
        pa._terminate()
        pa._initialize()


def list_devices(
    kind: Literal["input", "output"] | None = None,
    *,
    samplerate: int | float | None = None,
    channels: int = 1,
) -> list[Device]:
    """Every input and output PortAudio can see, optionally filtered by ``kind``.

    When both ``kind`` and ``samplerate`` are given, each returned ``Device`` also records
    whether PortAudio accepts ``(samplerate, channels)`` in ``rate_supported``.
    """
    pa = _portaudio()
    try:
        devices = pa.query_devices()
        host_apis = pa.query_hostapis()
        default_input = _default_device_index(pa, "input")
        default_output = _default_device_index(pa, "output")
    except Exception as exc:
        raise AudioError(f"audio is unavailable: {exc}") from exc
    result: list[Device] = []
    for index, info in enumerate(devices):
        inputs = int(info["max_input_channels"])
        outputs = int(info["max_output_channels"])
        if kind == "input" and inputs <= 0:
            continue
        if kind == "output" and outputs <= 0:
            continue
        rate_supported = (
            check_device_rate(index, kind, samplerate, channels=channels)
            if kind is not None and samplerate is not None
            else None
        )
        result.append(
            Device(
                index=index,
                name=str(info["name"]),
                inputs=inputs,
                outputs=outputs,
                sample_rate=float(info["default_samplerate"]),
                host_api=str(host_apis[info["hostapi"]]["name"]),
                default_input=index == default_input,
                default_output=index == default_output,
                rate_supported=rate_supported,
            )
        )
    return result


_HOST_API_PRIORITY: tuple[str, ...] = (
    "windows wasapi",
    "core audio",
    "pipewire",
    "pulseaudio",
    "alsa",
    "windows directsound",
    "mme",
)

_MME_NAME_LIMIT = 31


def _host_api_rank(host_api: str) -> int:
    name = host_api.strip().lower()
    try:
        return _HOST_API_PRIORITY.index(name)
    except ValueError:
        return len(_HOST_API_PRIORITY)


def _clean_name(name: str) -> str:
    return " ".join(name.strip().lower().split())


def _strip_wave_suffix(name: str) -> str:
    """Strip Windows WDM-KS trailing ' Wave' suffix (plain or inside trailing parens)."""
    text = _clean_name(name)
    if text.endswith(" wave"):
        return text[:-5].rstrip()
    if text.endswith(" wave)"):
        return f"{text[:-6].rstrip()})"
    return text


def _logical_name(item: Device) -> str:
    text = _clean_name(item.name)
    if "wdm-ks" in item.host_api.strip().lower():
        return _strip_wave_suffix(text)
    return text


def _is_mme_truncation(item: Device, full_logical: str) -> bool:
    """Return whether ``item`` is an MME 31-character truncated prefix of ``full_logical``."""
    if item.host_api.strip().lower() != "mme" or len(item.name) != _MME_NAME_LIMIT:
        return False
    prefix = _clean_name(item.name)
    return bool(prefix) and len(full_logical) > len(prefix) and full_logical.startswith(prefix)


def _is_single_logical_device(matches: list[Device]) -> bool:
    """Return whether every endpoint in ``matches`` belongs to one logical audio device."""
    if not matches:
        return False
    names = {_logical_name(item) for item in matches}
    if len(names) == 1:
        return True
    longest = max(names, key=len)
    return all(
        _logical_name(item) == longest or _is_mme_truncation(item, longest) for item in matches
    )


def _same_device_siblings(target: Device, candidates: list[Device]) -> list[Device]:
    """Find every host-API endpoint in ``candidates`` representing the same logical device."""
    target_name = _logical_name(target)
    siblings = [
        item
        for item in candidates
        if _logical_name(item) == target_name or _is_mme_truncation(item, target_name)
    ]
    if target.host_api.strip().lower() == "mme" and len(target.name) == _MME_NAME_LIMIT:
        expanded = [
            item
            for item in candidates
            if item.index == target.index
            or _logical_name(item) == target_name
            or _is_mme_truncation(target, _logical_name(item))
        ]
        if _is_single_logical_device(expanded):
            return expanded
    return siblings


def resolve_device(
    device: int | str | None,
    kind: Literal["input", "output"],
    *,
    samplerate: int | float | None = None,
    channels: int = 1,
) -> int | str | None:
    """Resolve a configured device across host APIs without guessing between different devices.

    On Windows, PortAudio often exposes the same physical microphone or speaker under multiple host
    APIs (MME, DirectSound, WASAPI, WDM-KS), causing ``sounddevice`` to raise
    ``Multiple ... devices found`` for an unambiguous name. When all matching endpoints share the
    same logical device name, prefer the highest-priority host API (e.g. WASAPI). When
    ``samplerate`` is supplied, prefer the highest-priority host API that accepts ``samplerate``
    and ``channels`` so incompatible WASAPI endpoints (``PaErrorCode -9997``) fall back cleanly to
    DirectSound or MME. Explicit ``"Name, Host API"`` strings always win.
    """
    rate_cache: dict[int, bool] = {}

    def rate_ok(item: Device) -> bool:
        if samplerate is None:
            return True
        if item.index not in rate_cache:
            rate_cache[item.index] = check_device_rate(
                item.index, kind, samplerate, channels=channels
            )
        return rate_cache[item.index]

    def pick(matches: list[Device]) -> int:
        best = min(
            matches,
            key=lambda item: (
                not rate_ok(item),
                _host_api_rank(item.host_api),
                not (kind == "input" and item.default_input),
                not (kind == "output" and item.default_output),
                item.index,
            ),
        )
        return best.index

    def load_candidates() -> list[Device]:
        return [
            item
            for item in list_devices()
            if (item.inputs > 0 if kind == "input" else item.outputs > 0)
        ]

    def compatible_sibling(idx: int) -> int | None:
        try:
            candidates = load_candidates()
        except AudioError:
            return None
        target = next((item for item in candidates if item.index == idx), None)
        if target is None:
            return None
        siblings = _same_device_siblings(target, candidates)
        compatible = [item for item in siblings if rate_ok(item)]
        return pick(compatible) if compatible else None

    if device is None:
        if samplerate is None:
            return None
        try:
            default_idx = _default_device_index(_portaudio(), kind)
        except AudioError:
            return None
        if default_idx is None:
            return None
        if check_device_rate(default_idx, kind, samplerate, channels=channels):
            return None
        rate_cache[default_idx] = False
        return compatible_sibling(default_idx)

    if isinstance(device, int) and not isinstance(device, bool):
        if samplerate is None or check_device_rate(device, kind, samplerate, channels=channels):
            return device
        rate_cache[device] = False
        fallback = compatible_sibling(device)
        return fallback if fallback is not None else device

    needle = _clean_name(device)
    if not needle:
        return resolve_device(None, kind, samplerate=samplerate, channels=channels)
    try:
        candidates = load_candidates()
    except AudioError:
        return device
    if not candidates:
        return device

    explicit = [
        item for item in candidates if _clean_name(f"{item.name}, {item.host_api}") == needle
    ]
    if len(explicit) == 1:
        return explicit[0].index

    exact = [
        item
        for item in candidates
        if _clean_name(item.name) == needle
        or _logical_name(item) == needle
        or _is_mme_truncation(item, needle)
    ]
    if exact:
        if len({_logical_name(item) for item in exact}) == 1:
            base = _logical_name(exact[0])
            if base != needle:
                exact = [
                    item
                    for item in candidates
                    if _logical_name(item) == base or _is_mme_truncation(item, base)
                ]
        return pick(exact)

    partial = [
        item
        for item in candidates
        if needle in _clean_name(item.name)
        or needle in _logical_name(item)
        or needle in _clean_name(f"{item.name}, {item.host_api}")
    ]
    if partial and _is_single_logical_device(partial):
        return pick(partial)

    return device


def measure_latency(device: int | str | None = None) -> float:
    """Round-trip milliseconds of a short capture, for ``localdive doctor --audio-latency``."""
    pa = _portaudio()
    resolved = resolve_device(device, kind="input", samplerate=SAMPLE_RATE, channels=1)
    started = time.monotonic()
    try:
        samples = pa.rec(800, samplerate=SAMPLE_RATE, channels=1, dtype="float32", device=resolved)
        pa.wait()
    except Exception as exc:
        raise AudioError(f"audio is unavailable: {exc}") from exc
    if not np.any(samples):
        raise SilentMicrophone("The microphone recorded only silence.")
    return (time.monotonic() - started) * 1000.0


class Microphone:
    """Hands mono float32 blocks at 16 kHz to ``on_block`` while it is open.

    ``on_block`` runs on the audio thread and must return at once.
    """

    def __init__(
        self,
        on_block: Callable[[np.ndarray], None],
        device: int | str | None = None,
        *,
        rate: int = SAMPLE_RATE,
        channels: int = 1,
    ) -> None:
        self.on_block = on_block
        self.device = device
        self.rate = rate
        self.channels = channels
        self._stream: object | None = None

    def open(self) -> None:
        with _devices:
            if self._stream is not None:
                return
            try:
                resolved = resolve_device(
                    self.device,
                    kind="input",
                    samplerate=self.rate,
                    channels=self.channels,
                )
                self._stream = _portaudio().InputStream(
                    samplerate=self.rate,
                    channels=self.channels,
                    dtype="float32",
                    blocksize=BLOCK,
                    device=resolved,
                    callback=self._on_data,
                )
                self._stream.start()
            except Exception as exc:
                self.close()
                raise AudioError(str(exc)) from exc

    def close(self) -> None:
        with _devices:
            stream, self._stream = self._stream, None
            if stream is not None:
                stream.close()

    def _on_data(self, indata: np.ndarray, frames: int, time_info: object, status: object) -> None:
        self.on_block(np.array(indata[:, 0], dtype=np.float32))


class AudioPlayer:
    """Plays chunks in order and without gaps on an output device.

    ``stop()`` is heard within one audio block. ``on_play`` gets every block that the device
    takes and its sample rate, also the silent ones. It runs on the audio thread.
    """

    def __init__(
        self,
        device: int | str | None = None,
        on_play: Callable[[np.ndarray, int], None] = lambda block, rate: None,
        *,
        channels: int = 1,
    ) -> None:
        self.device = device
        self.channels = channels
        self._on_play = on_play
        self._chunks: deque[np.ndarray] = deque()
        self._lock = threading.Lock()
        self._ended = False
        self._played = threading.Event()
        self._stopped = threading.Event()
        self._stream: object | None = None
        self._rate = 0
        self._idle = 0
        self._beat = 0.0

    def begin(self) -> None:
        """Prepare a new utterance."""
        with self._lock:
            self._chunks.clear()
            self._ended = False
        self._played.clear()
        self._stopped.clear()

    def enqueue(self, samples: np.ndarray, sample_rate: int) -> None:
        if self._stopped.is_set():
            return
        with self._lock:
            self._chunks.append(np.asarray(samples, dtype=np.float32).reshape(-1))
        self._open(int(sample_rate))

    def end(self) -> None:
        """No more chunks follow, so drain() returns once everything has played."""
        with self._lock:
            self._ended = True
            if not self._chunks:
                self._played.set()

    def stop(self) -> None:
        """Interrupt playback. Safe from any thread."""
        self._stopped.set()
        with self._lock:
            self._chunks.clear()
        self._played.set()

    def drain(self) -> None:
        """Block until the user has heard everything or stop() was called."""
        while not self._played.wait(_POLL):
            if self._stalled(_DEAD_SECONDS):
                self.close()
                raise AudioError("the speaker does not take any sound")
        # The device still holds what was handed over last.
        self._stopped.wait(getattr(self._stream, "latency", 0.0))

    def _stalled(self, timeout: float) -> bool:
        return bool(self._chunks) and time.monotonic() - self._beat > timeout

    def close(self) -> None:
        self.stop()
        self._close_stream()

    def _close_stream(self) -> None:
        with _devices:
            stream, self._stream = self._stream, None
            if stream is not None:
                _outputs.discard(self)
                stream.close()

    def _open(self, sample_rate: int) -> None:
        with _devices:
            if self._stream is not None and self._stream.active and sample_rate == self._rate:
                return
            self._close_stream()
            self._rate, self._idle, self._beat = sample_rate, 0, time.monotonic()
            try:
                resolved = resolve_device(
                    self.device,
                    kind="output",
                    samplerate=sample_rate,
                    channels=self.channels,
                )
                mac = sys.platform == "darwin"
                blocksize = round(sample_rate * _MAC_BLOCK_SECONDS) if mac else 0
                self._stream = _portaudio().OutputStream(
                    samplerate=sample_rate,
                    channels=self.channels,
                    dtype="float32",
                    blocksize=blocksize,
                    device=resolved,
                    callback=self._fill,
                )
                _outputs.add(self)
                self._stream.start()
            except Exception as exc:
                self.close()
                raise AudioError(str(exc)) from exc

    def _fill(self, outdata: np.ndarray, frames: int, time_info: object, status: object) -> None:
        self._beat = time.monotonic()
        outdata.fill(0)
        filled = 0
        with self._lock:
            while filled < frames and self._chunks:
                chunk = self._chunks[0]
                part = chunk[: frames - filled]
                outdata[filled : filled + part.size, 0] = part
                filled += part.size
                if part.size == chunk.size:
                    self._chunks.popleft()
                else:
                    self._chunks[0] = chunk[part.size :]
            if self._ended and not self._chunks:
                self._played.set()
        self._on_play(outdata[:, 0].copy(), self._rate)
        self._idle = 0 if filled else self._idle + frames
        if self._idle > _IDLE_SECONDS * self._rate:
            raise _portaudio().CallbackStop
