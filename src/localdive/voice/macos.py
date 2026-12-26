"""Optional macOS voice processing. Capture and playback must share one audio engine."""

from __future__ import annotations

import logging
import sys
import threading
import time
from collections.abc import Callable
from contextlib import ExitStack
from typing import Any

import numpy as np

from localdive.voice.audio import BLOCK, SAMPLE_RATE, AudioError, AudioPlayer

_LOG = logging.getLogger(__name__)
_PLAYBACK_RATE = 24_000


def echo_path(config: dict[str, Any]) -> tuple[bool, str]:
    """Choose the route without opening a device, including in doctor."""
    listen = config.get("listen", {})
    if not listen.get("echo_cancellation", True):
        return False, "Off"
    if not listen.get("macos_voice_processing", False):
        return False, "Software (EchoFilter)"
    if sys.platform != "darwin":
        return False, "Software (EchoFilter): native voice processing requires macOS"
    output = config.get("reply", {}).get("output_device")
    if listen.get("input_device") not in (None, "") or output not in (None, ""):
        return False, "Software (EchoFilter): explicit audio device selected"
    try:
        import AVFoundation as av
        import soxr  # noqa: F401

        if hasattr(av.AVAudioInputNode, "setVoiceProcessingEnabled_error_"):
            return True, "macOS voice processing (EchoFilter if the device cannot start)"
    except (ImportError, AttributeError, OSError):
        pass
    return False, "Software (EchoFilter): macOS voice processing unavailable"


def _samples(buffer: Any) -> np.ndarray:
    """A view valid only while AVAudioPCMBuffer owns its float data."""
    channel = buffer.floatChannelData()[0]
    return np.frombuffer(channel.as_buffer(buffer.frameLength()), dtype=np.float32)


def _tap(rate: float, receive: Callable[[np.ndarray], None]) -> Callable[[Any, Any], None]:
    import soxr

    converter = soxr.ResampleStream(rate, SAMPLE_RATE, 1)
    pending = np.empty(0, dtype=np.float32)

    def capture(buffer: Any, when: Any) -> None:
        nonlocal pending
        pending = np.concatenate((pending, converter.resample_chunk(_samples(buffer))))
        while pending.size >= BLOCK:
            receive(pending[:BLOCK])
            pending = pending[BLOCK:]

    return capture


def _start_engine(resources: ExitStack, receive: Callable[[np.ndarray], None]) -> tuple[Any, Any]:
    """Register teardown as each part starts, including on a partial start."""
    import AVFoundation as av

    engine = av.AVAudioEngine.alloc().init()
    mic = engine.inputNode()
    # Switching either I/O node enables voice processing on both.
    ok, error = mic.setVoiceProcessingEnabled_error_(True, None)
    if not ok:
        raise AudioError(str(error))
    resources.callback(mic.setVoiceProcessingEnabled_error_, False, None)
    node = av.AVAudioPlayerNode.alloc().init()
    engine.attachNode_(node)
    resources.callback(engine.detachNode_, node)
    fmt = av.AVAudioFormat.alloc().initStandardFormatWithSampleRate_channels_(_PLAYBACK_RATE, 1)
    engine.connect_to_format_(node, engine.mainMixerNode(), fmt)
    source = mic.outputFormatForBus_(0)
    capture = _tap(source.sampleRate(), receive)
    mic.installTapOnBus_bufferSize_format_block_(0, BLOCK, source, capture)
    resources.callback(mic.removeTapOnBus_, 0)
    resources.callback(engine.stop)
    ok, error = engine.startAndReturnError_(None)
    if not ok:
        raise AudioError(str(error))
    return node, fmt


class MacVoicePlayer(AudioPlayer):
    """Use PortAudio for speaker-only sessions and when the native microphone fails."""

    def __init__(self, on_play: Callable[[np.ndarray, int], None]) -> None:
        super().__init__(on_play=on_play)
        self._route = threading.RLock()
        self._resources = ExitStack()
        self._node: Any = None
        self._format: Any = None
        self._last: object | None = None
        self._expected_end = 0.0

    def playing(self) -> bool:
        """True while the native player has audio queued or playing."""
        with self._lock:
            return self._last is not None

    def open_input(self, receive: Callable[[np.ndarray], None]) -> bool:
        with self._route, ExitStack() as resources:
            if self._stream is not None:
                super().close()
            try:
                self._node, self._format = _start_engine(resources, receive)
            except Exception as error:
                _LOG.warning("macOS voice processing failed, using EchoFilter: %s", error)
                return False
            self._resources = resources.pop_all()
            return True

    def close_input(self) -> None:
        with self._route:
            if self._node is not None:
                self.close()

    def enqueue(self, samples: np.ndarray, sample_rate: int) -> None:
        with self._route:
            if self._node is None:
                return super().enqueue(samples, sample_rate)
            if self._stopped.is_set() or not samples.size:
                return
            import AVFoundation as av
            import soxr

            data = np.asarray(samples, dtype=np.float32).reshape(-1)
            if sample_rate != _PLAYBACK_RATE:
                data = soxr.resample(data, sample_rate, _PLAYBACK_RATE)
            buffer = av.AVAudioPCMBuffer.alloc().initWithPCMFormat_frameCapacity_(
                self._format, data.size
            )
            buffer.setFrameLength_(data.size)
            _samples(buffer)[:] = data
            token = object()

            def played(kind: int) -> None:
                # stop() can deliver old completions after another reply has started.
                with self._lock:
                    if self._last is token:
                        self._last = None
                        if self._ended:
                            self._played.set()

            with self._lock:
                # AVAudioPlayerNode can lose its completion on a route change. Allow
                # time for all queued buffers to play before declaring it stalled.
                now = time.monotonic()
                start = max(now, self._expected_end) if self._last is not None else now
                self._expected_end = start + data.size / _PLAYBACK_RATE
                self._last = token
            try:
                self._node.scheduleBuffer_completionCallbackType_completionHandler_(
                    buffer, av.AVAudioPlayerNodeCompletionDataPlayedBack, played
                )
                if not self._node.isPlaying():
                    self._node.play()
            except Exception as error:
                # Speaker records the error before end() releases drain().
                self._stop_node()
                raise AudioError(str(error)) from error

    def _stalled(self, timeout: float) -> bool:
        with self._lock:
            if self._last is not None:
                return time.monotonic() - self._expected_end > timeout
            return super()._stalled(timeout)

    def end(self) -> None:
        with self._lock:
            self._ended = True
            if self._last is None and not self._chunks:
                self._played.set()

    def stop(self) -> None:
        with self._route:
            super().stop()
            if self._node is not None:
                self._stop_node()

    def _stop_node(self) -> None:
        with self._lock:
            self._last = None
        self._node.stop()

    def close(self) -> None:
        with self._route, self._resources:
            try:
                super().close()
            finally:
                self._node = self._format = None
