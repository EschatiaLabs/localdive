"""Mouse and keyboard on Wayland, sent through the RemoteDesktop portal of the desktop.

Wayland has no global input. The desktop offers it through this portal, after the user agreed in a
dialog of the desktop. localdive asks once, before its first input, and keeps that session until it
ends. The user can end the session from the desktop at any time, which stops the task.

An absolute position belongs to a monitor stream of the ScreenCast portal, so the dialog asks to
share the screen as well. localdive never opens the stream: no picture is read here.
"""

from __future__ import annotations

import os
import re
import secrets
import time
import unicodedata
from collections import deque
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from typing import Any, Protocol

from jeepney import DBusAddress, DBusErrorResponse, MatchRule, message_bus, new_method_call
from jeepney.io.blocking import open_dbus_connection
from jeepney.wrappers import unwrap_msg

from localdive.agent.result import CommandFailed
from localdive.safety.killswitch import StoppedError

Box = tuple[int, int, int, int]

_BUS = "org.freedesktop.portal.Desktop"
_PATH = "/org/freedesktop/portal/desktop"
_REMOTE = "org.freedesktop.portal.RemoteDesktop"
_CAST = "org.freedesktop.portal.ScreenCast"
_REQUEST = "org.freedesktop.portal.Request"
_SESSION = "org.freedesktop.portal.Session"
_GNOME = "org.gnome.Mutter.DisplayConfig"
_KWIN = "org.kde.KWin"
_KEYBOARD, _POINTER = 1, 2
_DEVICES = _KEYBOARD | _POINTER
_MONITOR = 1
#: GNOME places its monitors in scaled units, not in pixels.
_LOGICAL = 1
_CALL_S = 5.0
#: The time the user has to answer the dialog.
_CONSENT_S = 120.0
#: The dialog closes with an animation, and the window below it gets the keyboard back after that.
_SETTLE_S = 0.5

#: Button codes of the Linux kernel.
_BUTTONS = {"left": 0x110, "right": 0x111, "middle": 0x112}
_VERTICAL, _HORIZONTAL = 0, 1
#: The level of a key that takes Shift and AltGr together.
_SHIFT_ALT_GR = 3
#: Names of keys and their X key symbols, which the portal uses as well.
_KEYSYMS = {
    "ctrl": 0xFFE3,
    "alt": 0xFFE9,
    "alt_gr": 0xFE03,
    "shift": 0xFFE1,
    "cmd": 0xFFEB,
    "win": 0xFFEB,
    "enter": 0xFF0D,
    "esc": 0xFF1B,
    "tab": 0xFF09,
    "space": 0x20,
    "backspace": 0xFF08,
    "delete": 0xFFFF,
    "insert": 0xFF63,
    "page_up": 0xFF55,
    "page_down": 0xFF56,
    "up": 0xFF52,
    "down": 0xFF54,
    "left": 0xFF51,
    "right": 0xFF53,
    "home": 0xFF50,
    "end": 0xFF57,
    "caps_lock": 0xFFE5,
    "num_lock": 0xFF7F,
    "scroll_lock": 0xFF14,
    "print_screen": 0xFF61,
    "pause": 0xFF13,
    "menu": 0xFF67,
    "media_volume_up": 0x1008FF13,
    "media_volume_down": 0x1008FF11,
    "media_volume_mute": 0x1008FF12,
    "media_play_pause": 0x1008FF14,
    "media_next": 0x1008FF17,
    "media_previous": 0x1008FF16,
    **{f"f{number}": 0xFFBD + number for number in range(1, 25)},
}


@dataclass(frozen=True)
class Stream:
    """One shared monitor: its number in the session and its place in the units of the desktop.

    scale is the number by which the desktop divides an absolute pointer position.
    """

    node: int
    box: Box
    scale: float = 1.0


def missing(connect: Callable[[], Any] = open_dbus_connection) -> str:
    """Tell what this desktop lacks for input through the portal. Empty when nothing is missing."""
    try:
        with connect() as connection:
            devices = _property(connection, _REMOTE, "AvailableDeviceTypes")
            sources = _property(connection, _CAST, "AvailableSourceTypes")
    except (DBusErrorResponse, OSError, KeyError, TimeoutError):
        return "the desktop has no RemoteDesktop portal"
    if devices & _DEVICES != _DEVICES:
        return "the RemoteDesktop portal does not offer both a pointer and a keyboard"
    if not sources & _MONITOR:
        return "the ScreenCast portal does not offer monitors"
    return ""


def _property(connection: Any, interface: str, name: str) -> int:
    address = DBusAddress(_PATH, _BUS, "org.freedesktop.DBus.Properties")
    message = new_method_call(address, "Get", "ss", (interface, name))
    return int(unwrap_msg(connection.send_and_get_reply(message, timeout=_CALL_S))[0][1])


def _x_monitors() -> list[Box]:
    """The monitors in the units of X, which the rest of localdive uses. Empty without XWayland."""
    import mss

    from localdive.perception.screen import _open_mss

    try:
        with _open_mss() as screen:
            areas = screen.monitors[1:]
    except (mss.ScreenShotError, OSError):
        return []
    return [(area["left"], area["top"], area["width"], area["height"]) for area in areas]


class Layout(Protocol):
    """The active keyboard layout: its characters and the key symbols that type them."""

    def has(self, character: str) -> bool: ...

    def symbol(self, character: str, *, caps_lock: bool = False) -> tuple[int, int]: ...


class _AsciiLayout:
    """What nearly every layout has, for a desktop without XWayland."""

    def has(self, character: str) -> bool:
        return " " <= character <= "~"

    def symbol(self, character: str, *, caps_lock: bool = False) -> tuple[int, int]:
        return _keysym(character.swapcase() if caps_lock else character), 0


def _layout() -> Layout:
    """Read the active keyboard layout from XWayland, which has it from the desktop."""
    try:
        from Xlib import display

        from localdive.actions.x11 import X11Keyboard

        return X11Keyboard(display.Display())
    except Exception:
        return _AsciiLayout()


def _caps_lock(lights: Path = Path("/sys/class/leds")) -> bool:
    """Tell whether Caps Lock is on, from its light, which every program may read.

    Wayland tells a program about the keyboard only while a window of its own has the focus.
    """
    for light in lights.glob("*::capslock/brightness"):
        with suppress(OSError, ValueError):
            if int(light.read_text()):
                return True
    return False


def _on_kde() -> bool:
    """KDE types every character. GNOME types what the active layout has and drops the rest."""
    return "kde" in os.environ.get("XDG_CURRENT_DESKTOP", "").casefold().split(":")


class PortalBackend:
    """An input backend that asks the user once and then sends every event through the portal."""

    keys = frozenset(_KEYSYMS)

    def __init__(
        self,
        connect: Callable[[], Any] = open_dbus_connection,
        *,
        monitors: Callable[[], list[Box]] = _x_monitors,
        layout: Callable[[], Layout] = _layout,
        caps_lock: Callable[[], bool] = _caps_lock,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._connect = connect
        self._monitors = monitors
        self._read_layout = layout
        self._known_layout: Layout | None = None
        self._caps_lock = caps_lock
        self._sleep = sleep
        self._clock = clock
        # The task, the stop key and the end of the program send from threads of their own.
        self._lock = RLock()
        self._connection: Any = None
        self._session = ""
        self._ended: deque[Any] = deque()
        self._streams: list[Stream] = []
        self._scale = 1.0
        self._wheel_step = 1
        # The last place that was sent, in units of the desktop, and whether a button is down.
        self._place: tuple[float, float] | None = None
        self._held = False

    # The session

    def open(self, check: Callable[[], None] = lambda: None) -> None:
        """Ask the user for the mouse and the keyboard, unless this session already has them.

        check runs while the dialog is open and may raise to give up.
        """
        with self._lock:
            if self._session and self._alive():
                return
            self.close()
            try:
                self._open(check)
            except BaseException:
                self.close()
                raise

    def close(self) -> None:
        """End the session. The desktop also ends it when localdive exits."""
        with self._lock:
            connection, session = self._connection, self._session
            self._connection, self._session, self._streams = None, "", []
            self._place, self._held = None, False
            self._ended.clear()
            if connection is None:
                return
            with suppress(Exception):
                if session:
                    connection.send(new_method_call(DBusAddress(session, _BUS, _SESSION), "Close"))
                connection.close()

    def _open(self, check: Callable[[], None]) -> None:
        try:
            self._connection = self._connect()
        except (OSError, KeyError) as error:
            raise _unavailable(str(error)) from error
        token = f"localdive{secrets.token_hex(8)}"
        answer = self._ask(_REMOTE, "CreateSession", "", session_handle_token=("s", token))
        session = answer["session_handle"][1]
        self._watch(session)
        self._ask(_REMOTE, "SelectDevices", "o", session, types=("u", _DEVICES))
        self._ask(_CAST, "SelectSources", "o", session, types=("u", _MONITOR), multiple=("b", True))
        answer = self._ask(_REMOTE, "Start", "os", session, "", check=check, wait=_CONSENT_S)
        if answer.get("devices", ("u", 0))[1] & _DEVICES != _DEVICES:
            raise CommandFailed(
                "localdive may not use the mouse and the keyboard, so nothing was done.",
                "needs_user",
                "The screen was shared without remote interaction.",
                "Try again and switch on remote interaction in the dialog of the desktop.",
            )
        self._streams = _streams(answer.get("streams", ("", []))[1], self._gnome_scales())
        self._scale = _scale(self._streams, self._monitors())
        self._wheel_step = self._kde_wheel_step() if _on_kde() else 1
        self._session = session
        self._sleep(_SETTLE_S)

    def _gnome_scales(self) -> dict[tuple[int, int], float]:
        """Return the scale of every monitor by its place. Empty on other desktops.

        The portal takes a position in the units of the desktop. GNOME takes it in pixels of the
        monitor instead: it divides an absolute position by the scale, but not a relative one.
        """
        address = DBusAddress("/org/gnome/Mutter/DisplayConfig", _GNOME, _GNOME)
        try:
            _, _, monitors, options = self._call(new_method_call(address, "GetCurrentState"))
        except DBusErrorResponse:
            return {}
        if options.get("layout-mode", ("u", _LOGICAL))[1] != _LOGICAL:
            return {}
        return {(x, y): scale for x, y, scale, *_ in monitors}

    def _kde_wheel_step(self) -> int:
        """Return the number that KDE needs for one step of the wheel.

        The portal of Plasma up to 6.8 takes a step for a unit of scrolling, and programs take ten
        of these for a step.
        """
        address = DBusAddress("/KWin", _KWIN, _KWIN)
        try:
            (text,) = self._call(new_method_call(address, "supportInformation"))
        except (DBusErrorResponse, TimeoutError):
            return 1
        version = re.search(r"KWin version: (\d+)\.(\d+)\.(\d+)", text)
        # 6.8.80 is the first number of the development of 6.9.
        old = version is not None and tuple(map(int, version.groups())) < (6, 8, 80)
        return 10 if old else 1

    def _watch(self, session: str) -> None:
        """Notice when the desktop or the user ends the session."""
        rule = MatchRule(type="signal", interface=_SESSION, member="Closed", path=session)
        self._connection.filter(rule, queue=self._ended)
        self._call(message_bus.AddMatch(rule))

    def _alive(self) -> bool:
        address = DBusAddress(_PATH, _BUS, "org.freedesktop.DBus.Peer")
        try:
            # The answer brings along every signal that came before it.
            self._call(new_method_call(address, "Ping"))
        except (DBusErrorResponse, OSError, TimeoutError):
            return False
        return not self._ended

    def _call(self, message: Any) -> tuple[Any, ...]:
        body: tuple[Any, ...] = unwrap_msg(
            self._connection.send_and_get_reply(message, timeout=_CALL_S)
        )
        return body

    def _ask(
        self,
        interface: str,
        method: str,
        signature: str,
        *values: Any,
        check: Callable[[], None] = lambda: None,
        wait: float = _CALL_S,
        **options: tuple[str, Any],
    ) -> dict[str, tuple[str, Any]]:
        """Call a method that answers with a signal, and return what the signal brought."""
        token = f"localdive{secrets.token_hex(8)}"
        sender = self._connection.unique_name.removeprefix(":").replace(".", "_")
        handle = f"{_PATH}/request/{sender}/{token}"
        rule = MatchRule(type="signal", interface=_REQUEST, member="Response", path=handle)
        # Listen first: the answer may come before the reply to the call.
        with self._connection.filter(rule) as answers:
            try:
                self._call(message_bus.AddMatch(rule))
                body = (*values, {**options, "handle_token": ("s", token)})
                address = DBusAddress(_PATH, _BUS, interface)
                self._call(new_method_call(address, method, f"{signature}a{{sv}}", body))
            except (DBusErrorResponse, OSError, TimeoutError) as error:
                raise _unavailable(str(error)) from error
            code, data = self._answer(answers, handle, check, wait)
            with suppress(DBusErrorResponse):
                self._call(message_bus.RemoveMatch(rule))
        if code:
            raise CommandFailed(
                "localdive may not use the mouse and the keyboard, so nothing was done.",
                "needs_user",
                "The dialog of the desktop was closed without consent.",
                "Try again and allow remote interaction in the dialog of the desktop.",
            )
        return data

    def _answer(
        self, answers: deque[Any], handle: str, check: Callable[[], None], wait: float
    ) -> tuple[int, dict[str, tuple[str, Any]]]:
        deadline = self._clock() + wait
        try:
            while self._clock() < deadline:
                check()
                with suppress(TimeoutError):
                    code, data = self._connection.recv_until_filtered(answers, timeout=0.1).body
                    return code, data
        except OSError as error:
            raise _unavailable(str(error)) from error
        except BaseException:
            self._withdraw(handle)
            raise
        self._withdraw(handle)
        raise CommandFailed(
            "localdive may not use the mouse and the keyboard, so nothing was done.",
            "needs_user",
            f"The desktop gave no answer within {wait:g} seconds.",
            "Try again and answer the dialog of the desktop.",
        )

    def _withdraw(self, handle: str) -> None:
        """Take the dialog away again."""
        with suppress(DBusErrorResponse, OSError, TimeoutError):
            self._call(new_method_call(DBusAddress(handle, _BUS, _REQUEST), "Close"))

    # Events

    def _notify(self, method: str, signature: str, *values: Any) -> None:
        with self._lock:
            if not self._session:
                self.open()
            address = DBusAddress(_PATH, _BUS, _REMOTE)
            body = (self._session, {}, *values)
            message = new_method_call(address, f"Notify{method}", f"oa{{sv}}{signature}", body)
            try:
                self._call(message)
            except (DBusErrorResponse, OSError, TimeoutError) as error:
                ended = bool(self._ended) or not self._alive()
                self.close()
                if ended:
                    raise StoppedError("The desktop ended the control of the computer") from error
                raise _unavailable(str(error)) from error
            if self._ended:
                self.close()
                raise StoppedError("The desktop ended the control of the computer")

    def _let_go(self, method: str, signature: str, *values: Any) -> None:
        """Send a release. The desktop lets go of everything by itself when the session ends."""
        with self._lock:
            if self._session:
                self._notify(method, signature, *values)

    def position(self) -> None:
        """Wayland does not tell where the pointer is."""
        return None

    def move_to(self, x: int, y: int) -> None:
        with self._lock:
            if not self._session:
                self.open()
            left, top = x / self._scale, y / self._scale
            for stream in self._streams:
                stream_x, stream_y, width, height = stream.box
                if 0 <= left - stream_x < width and 0 <= top - stream_y < height:
                    self._move_on(stream, (left, top))
                    return
        raise CommandFailed(
            f"The place {x},{y} is on a monitor that is not shared with localdive.",
            "needs_user",
            "The portal moves the pointer only on the monitors that the user shared.",
            "Restart localdive and share every monitor in the dialog of the desktop.",
        )

    def _move_on(self, stream: Stream, target: tuple[float, float]) -> None:
        sent, start = [], []
        for place, corner, size in zip(target, stream.box[:2], stream.box[2:], strict=True):
            number = (place - corner) * stream.scale
            # The portal refuses a number beyond the size, also where GNOME divides it. A relative
            # move is not divided, so it goes the rest of the way from the nearest place.
            reached = number < size
            sent.append(number if reached else size - 1)
            start.append(place if reached else corner + (size - 1) / stream.scale)
        if self._held and self._place and tuple(start) != target:
            # A program would see a drag jump to the nearest place and back.
            start = [*self._place]
        else:
            self._notify("PointerMotionAbsolute", "udd", stream.node, *sent)
        if tuple(start) != target:
            self._notify("PointerMotion", "dd", target[0] - start[0], target[1] - start[1])
        self._place = target

    def mouse_down(self, button: str, clicks: int = 1) -> None:
        self._notify("PointerButton", "iu", _BUTTONS[button], 1)
        self._held = True

    def mouse_up(self, button: str, clicks: int = 1) -> None:
        self._held = False
        self._let_go("PointerButton", "iu", _BUTTONS[button], 0)

    def scroll_by(self, dx: int, dy: int) -> None:
        with self._lock:
            if not self._session:
                self.open()  # It tells the size of a step.
            # The portal counts down and right as positive, localdive up and right.
            for axis, steps in ((_VERTICAL, -dy), (_HORIZONTAL, dx)):
                if steps:
                    self._notify("PointerAxisDiscrete", "ui", axis, steps * self._wheel_step)

    def key_down(self, key: str) -> None:
        self._notify("KeyboardKeysym", "iu", self._symbol(key)[0], 1)

    def key_up(self, key: str) -> None:
        self._let_go("KeyboardKeysym", "iu", self._symbol(key)[0], 0)

    @property
    def _layout(self) -> Layout:
        if self._known_layout is None:
            self._known_layout = self._read_layout()
        return self._known_layout

    def _symbol(self, key: str, *, caps_lock: bool = False) -> tuple[int, int]:
        """Return the key symbol of a named key or of a character, and its level on the key."""
        if len(key) != 1:
            return _KEYSYMS[key], 0
        if _on_kde() or not self._layout.has(key):
            return _keysym(key), 0
        return self._layout.symbol(key, caps_lock=caps_lock)

    def check_text(self, text: str) -> None:
        """Refuse a text with characters that the desktop would leave out without a word."""
        if _on_kde():
            return
        lost = [
            character
            for character in dict.fromkeys(text)
            if unicodedata.category(character) not in {"Cc", "Cs"}
            and not self._layout.has(character)
        ]
        if lost:
            raise CommandFailed(
                f"The keyboard layout has no key for {' '.join(lost[:10])}, so nothing was typed.",
                "unavailable",
                "On Wayland, this desktop types only the characters of the active layout.",
                "Switch to a keyboard layout with these characters, or paste the text yourself.",
            )

    def type_character(self, character: str) -> None:
        symbol, level = self._symbol(character, caps_lock=self._caps_lock())
        # GNOME presses Shift or AltGr for a symbol by itself, but not both of them.
        held = ("shift", "alt_gr") if level == _SHIFT_ALT_GR else ()
        try:
            for key in held:
                self.key_down(key)
            self._notify("KeyboardKeysym", "iu", symbol, 1)
        finally:
            self._let_go("KeyboardKeysym", "iu", symbol, 0)
            for key in reversed(held):
                self.key_up(key)


def _unavailable(reason: str) -> CommandFailed:
    return CommandFailed(
        "The RemoteDesktop portal of the desktop does not work, so nothing was done.",
        "unavailable",
        reason,
        'Run localdive doctor, or set input_backend = "x11" in the configuration.',
    )


def _keysym(character: str) -> int:
    """Return the general key symbol of a character."""
    code = ord(character)
    # Latin-1 characters are their own symbols. All others have one in the range of Unicode.
    return code if 0x20 <= code <= 0x7E or 0xA0 <= code <= 0xFF else 0x01000000 | code


def _streams(
    found: list[tuple[int, dict[str, tuple[str, Any]]]], scales: dict[tuple[int, int], float]
) -> list[Stream]:
    streams = []
    for node, properties in found:
        x, y = properties.get("position", ("(ii)", (0, 0)))[1]
        width, height = properties.get("size", ("(ii)", (0, 0)))[1]
        if width > 0 and height > 0:
            streams.append(Stream(node, (x, y, width, height), scales.get((x, y), 1.0)))
    if not streams:
        raise _unavailable("The desktop did not tell the size of the shared monitors.")
    return streams


def _scale(streams: list[Stream], monitors: list[Box]) -> float:
    """Return how many X units make one unit of the desktop.

    Windows, controls and pictures are measured in X units, also under XWayland. With a scaled
    display they can be finer than the units of the portal. A wrong factor clicks in the wrong
    place, so every shared monitor has to fit one that X knows.
    """
    if not monitors:
        return 1.0

    def fits(stream: Stream, factor: float) -> bool:
        place = [side * factor for side in stream.box]
        return any(
            all(abs(side - other) <= 2 for side, other in zip(place, monitor, strict=True))
            for monitor in monitors
        )

    for factor in [1.0, *(monitor[2] / streams[0].box[2] for monitor in monitors)]:
        if all(fits(stream, factor) for stream in streams):
            return factor
    raise _unavailable(
        f"The shared monitors {[stream.box for stream in streams]} do not fit the monitors that "
        f"localdive sees {monitors}."
    )
