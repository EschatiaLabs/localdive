"""Finds the face in a picture and cuts out the mouth the way the model saw it when it was trained.

The steps are those of Auto-AVSR (Pingchuan Ma and others, Apache-2.0) as Lipflow does them (Amy
Zhou, MIT). The face finder is YuNet (Shiqi Yu, MIT), which OpenCV can run.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

SIDE = 96
"""Width and height of a mouth picture."""
RATE = 25
"""Mouth pictures in a second."""
_ALIGNED = 256
_SMOOTH = 6
"""Frames before and after that steady the points of a frame."""

_WIDTH = 640
"""Of the pictures that the face finder gets. More makes it slower and not better."""
_NOSE = 0.3
"""YuNet knows the tip of the nose. The spot below it is this far on the way to the mouth."""

# An average face: the eye on the left of the picture, the other eye, below the nose, the mouth.
_AVERAGE = np.array(
    [
        [102.07394306, 94.27230352],
        [156.36130542, 93.57815605],
        [129.00373787, 135.90343029],
        [129.31337323, 157.82299635],
    ],
    dtype=np.float32,
)


@dataclass(frozen=True)
class Frame:
    """A grey picture, or the part of it around the face, and four points in the whole one."""

    time: float
    picture: np.ndarray
    corner: tuple[int, int]
    centers: np.ndarray | None


class FaceFinder:
    def __init__(self) -> None:
        # Errors only: it warns about a setting that nobody made.
        cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
        # From memory: OpenCV cannot open every path on Windows.
        data = np.fromfile(Path(__file__).parent / "data" / "yunet.onnx", np.uint8)
        self._finder = cv2.FaceDetectorYN.create("onnx", data, np.empty(0, np.uint8), (0, 0), 0.6)

    def look(self, picture: np.ndarray, time: float) -> Frame:
        """The largest face in a picture from the camera."""
        grey = cv2.cvtColor(picture, cv2.COLOR_BGR2GRAY)
        height, width = grey.shape
        scale = min(1.0, _WIDTH / width)
        small = cv2.resize(picture, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        self._finder.setInputSize((small.shape[1], small.shape[0]))
        _, faces = self._finder.detect(small)
        if faces is None or not len(faces):
            return Frame(time, grey, (0, 0), None)
        face = max(faces, key=lambda found: float(found[2] * found[3])) / scale
        eye, other_eye, nose, corner, other_corner = face[4:14].reshape(5, 2)
        mouth = (corner + other_corner) / 2
        centers = np.stack([eye, other_eye, nose + _NOSE * (mouth - nose), mouth])
        # Ten seconds of whole pictures would take a quarter of a gigabyte.
        x, y, w, h = face[:4]
        left, right = np.clip((x - w / 2, x + 1.5 * w), 0, width).astype(int)
        top, bottom = np.clip((y - h / 2, y + 1.5 * h), 0, height).astype(int)
        part = grey[top:bottom, left:right].copy()
        return Frame(time, part, (int(left), int(top)), centers.astype(np.float32))


def _filled(centers: Sequence[np.ndarray | None]) -> np.ndarray:
    """The centers of every frame. Those without a face get what lies between their neighbours."""
    seen = [i for i, center in enumerate(centers) if center is not None]
    known = np.stack([center for center in centers if center is not None]).reshape(len(seen), 8)
    every = np.arange(len(centers))
    filled = np.stack([np.interp(every, seen, column) for column in known.T], axis=1)
    return filled.reshape(-1, 4, 2)


def _steady_rate(frames: Sequence[Frame]) -> list[Frame]:
    """For every 25th of a second the frame that is nearest to it."""
    times = np.array([frame.time for frame in frames])
    wanted = np.arange(int((times[-1] - times[0]) * RATE + 1e-6) + 1) / RATE + times[0]
    return [frames[int(np.abs(times - time).argmin())] for time in wanted]


def mouths(frames: Sequence[Frame]) -> tuple[np.ndarray, int]:
    """The mouth pictures (T, 96, 96) and in how many of them a face was seen."""
    frames = _steady_rate(frames) if frames else []
    faces = sum(frame.centers is not None for frame in frames)
    if not faces:
        return np.zeros((0, SIDE, SIDE), np.uint8), 0
    centers = _filled([frame.centers for frame in frames])
    cut = np.empty((len(frames), SIDE, SIDE), np.uint8)
    for i, frame in enumerate(frames):
        near = min(_SMOOTH, i, len(frames) - 1 - i)
        steady = centers[i - near : i + near + 1].mean(0)
        steady += centers[i].mean(0) - steady.mean(0)
        steady = steady.astype(np.float32)
        turn, _ = cv2.estimateAffinePartial2D(steady, _AVERAGE, method=cv2.LMEDS)
        if turn is None:
            cut[i] = cut[i - 1] if i else 0
            continue
        x, y = turn[:, :2] @ steady[3] + turn[:, 2]
        turn[:, 2] += turn[:, :2] @ np.array(frame.corner, float)
        aligned = cv2.warpAffine(frame.picture, turn, (_ALIGNED, _ALIGNED))
        half = SIDE // 2
        column = round(float(np.clip(x, half, _ALIGNED - half))) - half
        row = round(float(np.clip(y, half, _ALIGNED - half))) - half
        cut[i] = aligned[row : row + SIDE, column : column + SIDE]
    return cut, faces
