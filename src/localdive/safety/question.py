"""A mark that a localdive process is waiting for the person to answer a question.

localdive mcp and localdive up run as separate processes. Each process keeps a locked file in
the user runtime folder while one of its questions is open, so the others can refuse input
until it is answered. The lock goes with the process, so a crash leaves nothing that blocks.
"""

import logging
import os
import sys
import threading
from contextlib import suppress
from pathlib import Path
from typing import IO

from platformdirs import user_runtime_dir

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

log = logging.getLogger(__name__)

_PREFIX = "question-"
_lock = threading.Lock()
_open = 0
_held: IO[bytes] | None = None


def folder() -> Path:
    return Path(user_runtime_dir("localdive"))


def _mark(path: Path) -> IO[bytes] | None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = path.open("a+b")
    except OSError as exc:
        log.warning("Could not mark the open question for other localdive processes: %s", exc)
        return None
    try:
        # Blocking: another process may hold the lock for a moment while it checks.
        if sys.platform == "win32":
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
    except OSError as exc:
        handle.close()
        log.warning("Could not mark the open question for other localdive processes: %s", exc)
        return None
    return handle


def _unmark(handle: IO[bytes], path: Path) -> None:
    with suppress(OSError):
        if sys.platform == "win32":
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    handle.close()
    with suppress(OSError):
        path.unlink()


def opened() -> bool:
    """Count one more open question and report whether other processes can see it."""
    global _open, _held
    with _lock:
        _open += 1
        if _open == 1:
            _held = _mark(folder() / f"{_PREFIX}{os.getpid()}")
            if _held is None:
                _open -= 1
                return False
        return _held is not None


def closed() -> None:
    global _open, _held
    with _lock:
        _open -= 1
        if _open == 0 and _held is not None:
            _unmark(_held, folder() / f"{_PREFIX}{os.getpid()}")
            _held = None


def _held_by_another(path: Path) -> bool:
    try:
        handle = path.open("rb")
    except OSError:
        return False
    try:
        if sys.platform == "win32":
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            fcntl.flock(handle.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    except OSError:
        return True
    finally:
        handle.close()
    # Nobody holds it: the process that wrote it ended without removing it.
    return False


def open_elsewhere() -> bool:
    """Tell whether another localdive process of this user waits for an answer."""
    own = f"{_PREFIX}{os.getpid()}"
    try:
        paths = [path for path in folder().glob(f"{_PREFIX}*") if path.name != own]
    except OSError:
        return False
    return any(_held_by_another(path) for path in paths)
