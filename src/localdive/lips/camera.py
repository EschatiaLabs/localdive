"""The camera for one clip. It is on between ``start`` and ``stop``, and never for long."""

from __future__ import annotations

import os
import sys
import threading
import time
from collections.abc import Callable
from typing import Any

import cv2
import numpy as np

from localdive.lips.face import FaceFinder, Frame, mouths

LONGEST = 10.0
"""Seconds until the camera turns itself off."""
_WAIT = 15.0


class CameraError(RuntimeError):
    """The camera cannot be used, or what it saw cannot be read."""


def _allowed() -> bool:
    """On macOS, ask the user once. OpenCV can ask only on the main thread."""
    if sys.platform != "darwin":
        return True
    import AVFoundation as av  # type: ignore[import-untyped]

    answered = threading.Event()
    given: list[bool] = []

    def answer(yes: bool) -> None:
        given.append(yes)
        answered.set()

    av.AVCaptureDevice.requestAccessForMediaType_completionHandler_(av.AVMediaTypeVideo, answer)
    return answered.wait(60) and given[0]


def open_camera() -> Any:
    if not _allowed():
        raise CameraError(
            "the camera is not allowed. Switch on the app that runs localdive in System Settings > "
            "Privacy & Security > Camera"
        )
    os.environ["OPENCV_AVFOUNDATION_SKIP_AUTH"] = "1"
    # The default on Windows, Media Foundation, takes many seconds to open some cameras.
    camera = cv2.VideoCapture(0, cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY)
    camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    return camera


class Clip:
    """One recording. The pictures stay in memory and only the mouth is handed on."""

    def __init__(
        self,
        finder: FaceFinder,
        opener: Callable[[], Any] = open_camera,
        longest: float = LONGEST,
    ) -> None:
        self._finder = finder
        self._opener = opener
        self._longest = longest
        self._frames: list[Frame] = []
        self._error: Exception | None = None
        self._sees = threading.Event()
        self._end = threading.Event()
        self._thread = threading.Thread(target=self._record, name="localdive-camera", daemon=True)

    def start(self) -> None:
        """Return when the first picture is there."""
        self._thread.start()
        if not self._sees.wait(_WAIT + 60):
            self.close()
            raise CameraError("the camera gives no picture")
        if self._error is not None:
            raise CameraError(str(self._error)) from self._error

    def stop(self) -> np.ndarray:
        """The mouth pictures. Raises when there is nothing in them to read."""
        self.close()
        self._thread.join(_WAIT)
        if self._thread.is_alive():
            raise CameraError("the camera does not stop")
        if self._error is not None:
            raise CameraError(str(self._error)) from self._error
        cut, faces = mouths(self._frames)
        self._frames.clear()
        if not faces:
            raise CameraError("no face was seen. Look at the camera and try again")
        if len(cut) < 12:
            raise CameraError("that was too short. Hold on for the whole sentence")
        if faces < 0.8 * len(cut):
            raise CameraError("your face was out of view for part of it")
        return cut

    def close(self) -> None:
        self._end.set()

    def _record(self) -> None:
        camera = None
        try:
            camera = self._opener()
            self._watch(camera)
        except Exception as error:
            self._error = error
        finally:
            if camera is not None:
                camera.release()
            self._sees.set()

    def _watch(self, camera: Any) -> None:
        opened = time.monotonic()
        while not self._end.is_set():
            there, picture = camera.read()
            now = time.monotonic()
            if not there:
                if self._sees.is_set() or now - opened > _WAIT or not camera.isOpened():
                    raise CameraError("the camera gives no picture. Is another app using it?")
                time.sleep(0.02)
                continue
            self._frames.append(self._finder.look(picture, now))
            self._sees.set()
            if now - self._frames[0].time > self._longest:
                raise CameraError(f"it stops after {self._longest:.0f} seconds. Use fewer words")
