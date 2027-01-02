"""Lip reading, for asking without a sound. Off until the user turns it on.

The camera, the model (FLARE) and what it learns stay on this computer. The packages are the extra
``lips`` and are only imported when they are used.
"""

from __future__ import annotations

import importlib.util
import logging
import platform
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from platformdirs import user_data_dir

from localdive.lips.check import Check, Guess, choose

if TYPE_CHECKING:
    from localdive.lips.camera import Clip
    from localdive.lips.reader import Reader

DEFAULT_HOTKEY = "ctrl+alt+m"
INSTALL = 'uv tool install "localdive[all,lips] @ git+https://github.com/EschatiaLabs/localdive"'
IDLE_SECONDS = 600.0
"""The model leaves the memory after this long without a clip."""

log = logging.getLogger(__name__)


class LipError(RuntimeError):
    """What the user can read."""


def available() -> bool:
    """Whether PyTorch exists for this computer. It does not for Intel Macs."""
    return not (sys.platform == "darwin" and platform.machine() == "x86_64")


def installed() -> bool:
    return all(importlib.util.find_spec(name) for name in ("torch", "cv2", "sentencepiece"))


def home() -> Path:
    """What belongs to the user: the practice clips and what was learnt from them."""
    return Path(user_data_dir("localdive")) / "lips"


def model_path() -> Path:
    from localdive.voice.models import cache_root

    return cache_root() / "lips" / "flare-large.safetensors"


def learnt_path() -> Path:
    return home() / "learnt.npz"


def problem() -> str:
    """What is missing before it can read, with the command that helps. Empty when it is ready."""
    if not available():
        return "Lip reading does not work on Intel Macs"
    if not installed():
        return f"The packages for lip reading are not installed. Run: {INSTALL}"
    if not model_path().is_file():
        return "The lip reading model is missing. Run 'localdive models pull lips'"
    return ""


def download(progress: Callable[[int, int], None] = lambda done, total: None) -> None:
    """Get the model. A download that was stopped goes on where it was."""
    from localdive.lips import weights

    if not model_path().is_file():
        weights.download(model_path(), progress)


class Lips:
    """The model in memory, shared by all clips. It loads for the first one."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._reader: Reader | None = None
        self._learnt: float | None = None
        self._finder: Any = None
        self._idle: threading.Timer | None = None

    def reader(self) -> Reader:
        with self._lock:
            return self._load()

    def _load(self) -> Reader:
        path = learnt_path()
        learnt = path.stat().st_mtime if path.is_file() else None
        if self._reader is None or learnt != self._learnt:  # Practiced in another process.
            from localdive.lips.reader import Reader

            self._reader = None
            self._reader = Reader(model_path(), path)
            self._learnt = learnt
        if self._idle is not None:
            self._idle.cancel()
        self._idle = threading.Timer(IDLE_SECONDS, self.unload)
        self._idle.daemon = True
        self._idle.start()
        return self._reader

    def read(self, mouth: Any) -> list[Guess]:
        with self._lock:
            return self._load().read(mouth)

    def unload(self) -> None:
        with self._lock:
            self._reader = None

    def clip(self) -> Clip:
        from localdive.lips.camera import Clip
        from localdive.lips.face import FaceFinder

        if self._finder is None:
            self._finder = FaceFinder()
        return Clip(self._finder)


class LipCall:
    """One request: the camera from ``start`` to ``stop``, then the reading."""

    def __init__(self, lips: Lips) -> None:
        self._lips = lips
        self._lock = threading.Lock()
        self._clip: Clip | None = None
        self._closed = False

    def start(self) -> None:
        """Return when the camera sees."""
        if missing := problem():
            raise LipError(missing)
        clip = self._lips.clip()
        with self._lock:
            if self._closed:
                raise LipError("cancelled")
            self._clip = clip
        # It loads while the user is still mouthing.
        threading.Thread(target=self._warm, name="localdive-lips-load", daemon=True).start()
        clip.start()

    def _warm(self) -> None:
        try:
            self._lips.reader()
        except Exception:
            log.debug("the model did not load, reading will say why", exc_info=True)

    def stop(self) -> list[Guess]:
        """What it read, best first."""
        assert self._clip is not None
        return self._lips.read(self._clip.stop())

    def close(self) -> None:
        with self._lock:
            self._closed = True
            if self._clip is not None:
                self._clip.close()


class LipHold:
    """The camera records while the key is down. Letting go gives the reading to ``tell``.

    ``tell`` gets ("starting" | "recording" | "reading" | "text" | "doubt" | "problem" | "idle",
    text) on a thread of the hold. The text is a guess: show it to the user, never run it by itself.
    "doubt" is a text that makes little sense to the decider.
    """

    def __init__(
        self,
        tell: Callable[[str, str], None],
        call: Callable[[], LipCall] | None = None,
        check: Check | None = None,
    ) -> None:
        self._tell = tell
        self._check = check
        lips = Lips()
        self._call = call or (lambda: LipCall(lips))
        self._lock = threading.Lock()
        self._current: LipCall | None = None
        self._released = threading.Event()

    def press(self) -> None:
        with self._lock:
            if self._current is not None:
                return
            call = self._current = self._call()
            released = self._released = threading.Event()
        threading.Thread(
            target=self._run, args=(call, released), name="localdive-lips", daemon=True
        ).start()

    def release(self) -> None:
        self._released.set()

    def cancel(self) -> None:
        with self._lock:
            call, self._current = self._current, None
        self._released.set()
        if call is not None:
            call.close()

    def _run(self, call: LipCall, released: threading.Event) -> None:
        recording = threading.Event()

        def let_go_early() -> None:
            released.wait()
            if not recording.is_set():
                call.close()  # Before the camera sees there is nothing to read.

        threading.Thread(target=let_go_early, name="localdive-lips-key", daemon=True).start()
        try:
            self._tell("starting", "")
            call.start()
            recording.set()
            if self._check is not None:
                self._check.warm()
            if not released.is_set():
                self._tell("recording", "")
                released.wait()
                self._tell("reading", "")
                if guesses := call.stop():
                    text, sure = choose(guesses, self._check)
                    if self._is_current(call):
                        self._tell("text" if sure else "doubt", text)
        except Exception as error:  # The camera and the model have errors of their own.
            if self._is_current(call) and (recording.is_set() or not released.is_set()):
                log.warning("lip reading: %s", error)
                text = str(error) or type(error).__name__
                self._tell("problem", text[:1].upper() + text[1:])
        finally:
            recording.set()
            call.close()
            with self._lock:
                if self._current is call:
                    self._current = None
            self._tell("idle", "")

    def _is_current(self, call: LipCall) -> bool:
        with self._lock:
            return self._current is call
