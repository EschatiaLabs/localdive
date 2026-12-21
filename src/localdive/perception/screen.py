import base64
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from io import BytesIO
from typing import Any

import mss
from PIL import Image

from localdive.interfaces import Screen, Shot
from localdive.perception.windows import Window, make_windows


@dataclass(frozen=True)
class WindowInfo:
    title: str = ""
    app: str = ""


def enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    import ctypes

    with suppress(AttributeError, OSError):
        ctypes.windll.shcore.SetProcessDpiAwareness(2)


def _cursor_position() -> tuple[int, int]:
    if sys.platform == "darwin":
        import Quartz

        place = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
        return round(place.x), round(place.y)
    from pynput.mouse import Controller

    x, y = Controller().position
    return round(x), round(y)


def downscale(image: Image.Image, max_side: int = 1280) -> tuple[Image.Image, float]:
    if max_side < 1:
        raise ValueError("max_side must be positive")
    largest = max(image.size)
    factor = min(1.0, max_side / largest)
    if factor == 1.0:
        return image.copy(), factor
    size = tuple(max(1, round(side * factor)) for side in image.size)
    return image.resize(size, Image.Resampling.LANCZOS), factor


def png_bytes(image: Image.Image) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format="PNG", compress_level=1)
    return buffer.getvalue()


def png_base64(image: Image.Image) -> str:
    return base64.b64encode(png_bytes(image)).decode("ascii")


def _open_mss() -> Any:
    factory = getattr(mss, "MSS", None) or mss.mss
    return factory()


class MSSScreen:
    def __init__(
        self,
        backend: Any | None = None,
        cursor: Callable[[], tuple[int, int]] | None = None,
        monitor: int | None = None,
    ) -> None:
        if monitor is not None and monitor < 1:
            raise ValueError("Monitor must be >= 1")
        enable_dpi_awareness()
        self._backend = backend
        self._cursor = cursor or _cursor_position
        self.pinned_monitor: int | None = monitor

    @property
    def backend(self) -> Any:
        if self._backend is None:
            self._backend = _open_mss()
        return self._backend

    @contextmanager
    def _session(self) -> Iterator[Any]:
        if self._backend is not None:
            yield self._backend
            return
        with _open_mss() as backend:
            yield backend

    def capture(self, monitor: int | None = None) -> Shot:
        with self._session() as backend:
            monitors = backend.monitors
            if monitor is not None:
                selected = monitor
            elif self.pinned_monitor is not None:
                selected = self.pinned_monitor
            else:
                selected = self._monitor_under_cursor(monitors)
            return self._shot(backend, monitors, selected)

    def capture_at(self, place: tuple[int, int]) -> Shot:
        """Capture the monitor that contains a point, in one session."""
        with self._session() as backend:
            monitors = backend.monitors
            if self.pinned_monitor is not None:
                selected = self.pinned_monitor
            else:
                selected = self._monitor_at(place, monitors)
                if selected is None:
                    selected = self._monitor_under_cursor(monitors)
            return self._shot(backend, monitors, selected)

    def _shot(
        self, backend: Any, monitors: list[dict[str, int]], selected: int
    ) -> Shot:
        if len(monitors) < 2:
            raise RuntimeError("No monitor is available for capture")
        if selected < 1 or selected >= len(monitors):
            raise ValueError(f"Monitor must be between 1 and {len(monitors) - 1}")
        area = monitors[selected]
        captured = backend.grab(area)
        image = Image.frombytes(
            "RGB",
            (captured.width, captured.height),
            captured.rgb,
        )
        scale = captured.width / area["width"]
        origin = (round(area["left"] * scale), round(area["top"] * scale))
        return Shot(image=image, monitor=selected, origin=origin, scale=scale)

    def monitor_at(self, place: tuple[int, int]) -> int | None:
        """The monitor that contains a point on the desktop, or None when there are no monitors."""
        with self._session() as backend:
            return self._monitor_at(place, backend.monitors)

    @staticmethod
    def _monitor_at(place: tuple[int, int], monitors: list[dict[str, int]]) -> int | None:
        if len(monitors) < 2:
            return None
        x, y = place
        for index, area in enumerate(monitors[1:], start=1):
            if (
                area["left"] <= x < area["left"] + area["width"]
                and area["top"] <= y < area["top"] + area["height"]
            ):
                return index
        return None

    def _monitor_under_cursor(self, monitors: list[dict[str, int]]) -> int:
        try:
            x, y = self._cursor()
        except Exception:
            return 1
        for index, area in enumerate(monitors[1:], start=1):
            if (
                area["left"] <= x < area["left"] + area["width"]
                and area["top"] <= y < area["top"] + area["height"]
            ):
                return index
        return 1


_MONITORS = 16


def _desktop_box(shot: Shot) -> tuple[int, int, int, int]:
    x, y, width, height = (round(side / shot.scale) for side in (*shot.origin, *shot.image.size))
    return x, y, width, height


def _holds(box: tuple[int, int, int, int], place: tuple[int, int]) -> bool:
    x, y, width, height = box
    return x <= place[0] < x + width and y <= place[1] < y + height


def capture_place(screen: Screen, place: tuple[int, int] | None) -> Shot:
    """Capture the monitor that shows a place, for any Screen implementation."""
    pinned = getattr(screen, "pinned_monitor", None)
    if pinned is not None:
        return screen.capture(pinned)
    if place is not None:
        capture_at = getattr(screen, "capture_at", None)
        if callable(capture_at):
            try:
                shot = capture_at(place)
                if isinstance(shot, Shot):
                    return shot
            except (RuntimeError, ValueError):
                pass
        monitor_at = getattr(screen, "monitor_at", None)
        if callable(monitor_at):
            monitor = monitor_at(place)
            if isinstance(monitor, int):
                try:
                    return screen.capture(monitor)
                except (RuntimeError, ValueError):
                    pass
    shot = screen.capture()
    if place is None:
        return shot
    for monitor in range(1, _MONITORS):
        if _holds(_desktop_box(shot), place):
            break
        try:
            shot = screen.capture(monitor)
        except (RuntimeError, ValueError):
            break
    return shot


def capture_for(screen: Screen, window: Window | None) -> Shot:
    """Take a picture of the monitor that shows this window.

    The configured monitor still pins capture; without a pin the active window decides, not the
    pointer, so a task on another screen gets the right picture.
    """
    if window is None:
        return capture_place(screen, None)
    x, y, width, height = window.box
    return capture_place(screen, (x + width // 2, y + height // 2))


def active_window() -> WindowInfo:
    """Return the window to work in: the front one that is neither localdive nor its terminal."""
    try:
        window = make_windows().target()
    except Exception:
        window = None
    return WindowInfo() if window is None else WindowInfo(title=window.title, app=window.app)


enable_dpi_awareness()
