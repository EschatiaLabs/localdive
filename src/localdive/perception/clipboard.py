"""Whether something was written to the clipboard. What is on it is never read or changed.

A copy changes nothing on the screen. Windows and macOS count every write and an X server
announces each new owner, also when the same text is copied again.
"""

import ctypes
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager

#: True once the clipboard was written to after the watch began.
Written = Callable[[], bool]


@contextmanager
def watch_clipboard() -> Iterator[Written | None]:
    """Watch the clipboard inside the block. None where this system cannot tell."""
    written, close = None, None
    try:
        if sys.platform in ("win32", "darwin"):
            written = _counted(_windows_count if sys.platform == "win32" else _macos_count)
        elif sys.platform.startswith("linux"):
            written, close = _x11_watch()
    except Exception:
        # Without an answer from the system the copy stays unproven.
        written = None
    try:
        yield written
    finally:
        if close is not None:
            close()


def _counted(count: Callable[[], int | None]) -> Written | None:
    before = count()
    if before is None:
        return None
    return lambda: count() not in (None, before)


def _windows_count() -> int | None:
    user32 = ctypes.WinDLL("user32")  # type: ignore[attr-defined]
    # 0 says that this process may not look at the clipboard.
    return user32.GetClipboardSequenceNumber() or None


def _macos_count() -> int:
    from AppKit import NSPasteboard  # type: ignore[import-untyped]

    return int(NSPasteboard.generalPasteboard().changeCount())


def _x11_watch() -> tuple[Written | None, Callable[[], None]]:
    """X has no counter, so ask XFIXES for an event each time a window takes the clipboard."""
    from Xlib import display  # type: ignore[import-untyped]
    from Xlib.ext import xfixes  # type: ignore[import-untyped]

    connection = display.Display()
    try:
        if not connection.has_extension("XFIXES"):
            return None, connection.close
        clipboard = connection.intern_atom("CLIPBOARD")
        connection.xfixes_query_version()
        connection.xfixes_select_selection_input(
            connection.screen().root, clipboard, xfixes.XFixesSetSelectionOwnerNotifyMask
        )
        connection.sync()
    except Exception:
        connection.close()
        raise

    def written() -> bool:
        try:
            connection.sync()
            while connection.pending_events():
                event = connection.next_event()
                kind = event.type, getattr(event, "sub_code", None)
                # Owner 0 means the clipboard was emptied, which is not a copy.
                if (
                    kind == connection.extension_event.SetSelectionOwnerNotify
                    and event.selection == clipboard
                    and event.owner
                ):
                    return True
        except Exception:
            return False
        return False

    return written, connection.close
