import atexit
import ctypes
import os
import re
import sys
import time
import unicodedata
from collections.abc import Callable, Collection, Iterator
from contextlib import AbstractContextManager, ExitStack, contextmanager, nullcontext
from typing import TYPE_CHECKING, Any, Protocol

from localdive.perception.screen import enable_dpi_awareness
from localdive.safety.killswitch import KillSwitch, StoppedError

if TYPE_CHECKING:
    from localdive.actions.x11 import X11Keyboard

#: Pauses in seconds. Some apps miss a press that is over at once.
_HOLD_S, _SCROLL_S, _DRAG_S = 0.03, 0.015, 0.3
#: Characters between two pauses. Without any, a stop would come after a long queue of them.
#: A pause that is too short can lose what follows: 10 ms after every tenth character cut long
#: texts off in Notepad on Windows 11, while 80 ms kept all of them whole.
_TYPE_GROUP, _TYPE_S = 10, 0.08
_TYPED_KEYS = {"\n": "enter", "\t": "tab"}
#: The values of input_backend in the configuration.
INPUT_BACKENDS = ("auto", "x11", "portal")
#: What separates the keys of one shortcut. A separator after another, as in ctrl++, is a key.
_PLUS = re.compile(r"(?<=[^\s+])\s*\+\s*")
_DASH_OR_SPACE = re.compile(r"(?<=[^\s-])\s*[\s-]\s*")
#: How people and models spell keys, without spaces, dashes and underscores.
KEY_NAMES = {
    spelling: name
    for name, spellings in {
        "ctrl": "control ctl ctrll leftctrl lctrl ctrlleft leftcontrol controlleft ctrlr rightctrl "
        "rctrl ctrlright rightcontrol controlright ⌃",
        "alt": "option opt altl leftalt lalt altleft altr rightalt ralt altright ⌥",
        "alt_gr": "altgr altgraph",
        "shift": "shiftl leftshift lshift shiftleft shiftr rightshift rshift shiftright ⇧",
        "cmd": "command cmdl leftcmd cmdr rightcmd leftcommand rightcommand ⌘",
        "win": "windows super meta winkey windowskey superl superr leftwin rightwin lwin rwin "
        "metaleft metaright start ⊞",
        "enter": "return ret kpenter numpadenter ↵ ⏎",
        "esc": "escape ⎋",
        "tab": "tabulator ⇥",
        "space": "spacebar spacekey",
        "backspace": "bksp bs ⌫",
        "delete": "del forwarddelete ⌦",
        "insert": "ins",
        "page_up": "pageup pgup prior ⇞",
        "page_down": "pagedown pgdn pgdown next ⇟",
        "up": "arrowup uparrow ↑",
        "down": "arrowdown downarrow ↓",
        "left": "arrowleft leftarrow ←",
        "right": "arrowright rightarrow →",
        "home": "pos1",
        "caps_lock": "capslock caps ⇪",
        "num_lock": "numlock",
        "scroll_lock": "scrolllock",
        "print_screen": "printscreen prtsc prtscn prtscr printscr print snapshot sysrq",
        "pause": "break pausebreak",
        "menu": "apps contextmenu application",
        "media_volume_up": "volumeup volup audiovolumeup mediavolumeup",
        "media_volume_down": "volumedown voldown audiovolumedown mediavolumedown",
        "media_volume_mute": "volumemute mute audiovolumemute mediavolumemute",
        "media_play_pause": "playpause play mediaplaypause",
        "media_next": "nexttrack mediatracknext medianext",
        "media_previous": "previoustrack prevtrack mediatrackprevious mediaprevious",
        "+": "plus",
        "-": "minus dash hyphen",
        "=": "equal equals",
        ",": "comma",
        ".": "period dot",
        "/": "slash",
        "\\": "backslash",
        ";": "semicolon",
        "'": "quote apostrophe",
        "`": "backtick backquote grave",
        "[": "bracketleft leftbracket",
        "]": "bracketright rightbracket",
    }.items()
    for spelling in spellings.split()
}


class InputBackend(Protocol):
    #: Names that key_down knows. Every single character works as well.
    keys: Collection[str]

    def position(self) -> tuple[int, int] | None:
        """Return where the pointer is, or None where the system does not tell."""
        ...

    def move_to(self, x: int, y: int) -> None: ...

    def mouse_down(self, button: str, clicks: int = 1) -> None: ...

    def mouse_up(self, button: str, clicks: int = 1) -> None: ...

    def scroll_by(self, dx: int, dy: int) -> None: ...

    def key_down(self, key: str) -> None: ...

    def key_up(self, key: str) -> None: ...

    def type_character(self, character: str) -> None: ...


def linux_backend(wanted: str = "auto") -> tuple[str, str]:
    """Return which way input takes on Linux, "x11" or "portal", and why."""
    if wanted not in INPUT_BACKENDS:
        raise ValueError(f"input_backend must be one of {', '.join(INPUT_BACKENDS)}")
    if wanted != "auto":
        return wanted, f'input_backend = "{wanted}" in the configuration'
    if not os.environ.get("WAYLAND_DISPLAY"):
        return "x11", "this is not a Wayland session"
    from localdive.actions import portal

    if reason := portal.missing():
        return "x11", f"this is a Wayland session, but {reason}"
    return "portal", "this is a Wayland session, and the desktop offers the RemoteDesktop portal"


def needs_consent(wanted: str = "auto") -> bool:
    """Tell whether the desktop asks the user before the first input."""
    return sys.platform.startswith("linux") and linux_backend(wanted)[0] == "portal"


def make_backend(wanted: str = "auto") -> InputBackend:
    """Create the mouse and keyboard for this platform. wanted chooses between those of Linux."""
    if sys.platform == "darwin":
        from localdive.actions.macos import MacBackend

        return MacBackend()
    if needs_consent(wanted):
        from localdive.actions.portal import PortalBackend

        return PortalBackend()
    return PynputBackend()


#: A pointer move sent through Windows' input queue instead of SetCursorPos. Some apps, Paint
#: among them, only take the move to be real when it arrives as an input event, not as a call
#: that just rewrites the cursor position.
_MOUSE_MOVE, _MOUSE_ABSOLUTE, _MOUSE_VIRTUAL_DESKTOP, _EVENT_MOUSE = 0x0001, 0x8000, 0x4000, 0


class _MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_ulong),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


class _InputEvent(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("mi", _MouseInput)]


def _send_move(x: int, y: int) -> bool:
    """Move the pointer through the Windows input queue. The position is absolute over the whole
    virtual desktop, scaled to 0..65535 as SendInput wants. Returns False wherever SendInput is
    missing or says no, so the caller can fall back to the plain position."""
    try:
        user32 = ctypes.windll.user32
    except (AttributeError, OSError):
        return False
    left, top = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
    width, height = user32.GetSystemMetrics(78), user32.GetSystemMetrics(79)
    if width < 2 or height < 2:
        return False
    event = _InputEvent()
    event.type = _EVENT_MOUSE
    event.mi.dx = round((x - left) * 65535 / (width - 1))
    event.mi.dy = round((y - top) * 65535 / (height - 1))
    event.mi.dwFlags = _MOUSE_MOVE | _MOUSE_ABSOLUTE | _MOUSE_VIRTUAL_DESKTOP
    try:
        sent = user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(event))
    except OSError:
        return False
    return sent == 1


class PynputBackend:
    def __init__(self) -> None:
        from pynput import keyboard, mouse

        self._keyboard = keyboard.Controller()
        self._mouse = mouse.Controller()
        self._key_enum = keyboard.Key
        self._key_code = keyboard.KeyCode
        self._button_enum = mouse.Button
        self.keys = {key.name for key in keyboard.Key} | {"win"}
        self._x11 = _x11_keyboard()

    def position(self) -> tuple[int, int]:
        x, y = self._mouse.position
        return round(x), round(y)

    def move_to(self, x: int, y: int) -> None:
        # On Windows prefer the input queue, which apps that follow the pointer with drags
        # actually see; the plain position stays as the fallback when that path is unavailable.
        if sys.platform == "win32" and _send_move(x, y) and self.position() == (x, y):
            return
        self._mouse.position = (x, y)

    def mouse_down(self, button: str, clicks: int = 1) -> None:
        self._mouse.press(self._button_enum[button])

    def mouse_up(self, button: str, clicks: int = 1) -> None:
        self._mouse.release(self._button_enum[button])

    def scroll_by(self, dx: int, dy: int) -> None:
        self._mouse.scroll(dx, dy)

    def _key(self, key: str) -> Any:
        if len(key) == 1:
            return self._key_code.from_char(key)
        return self._key_enum["cmd" if key == "win" else key]

    def key_down(self, key: str) -> None:
        if self._x11 is not None and self._x11.has(key):
            self._x11.press(key)
            return
        self._keyboard.press(self._key(key))

    def key_up(self, key: str) -> None:
        if self._x11 is None or not self._x11.release(key):
            self._keyboard.release(self._key(key))

    def type_character(self, character: str) -> None:
        if self._x11 is not None and self._x11.has(character):
            self._x11.press(character, typing=True)
            self._x11.release(character)
            return
        self._keyboard.type(character)


def _x11_keyboard() -> "X11Keyboard | None":
    """Return the keys of the X server where it can press them, else None."""
    if not sys.platform.startswith("linux"):
        return None
    try:
        from Xlib import display

        from localdive.actions.x11 import X11Keyboard

        connection = display.Display()
        if not connection.has_extension("XTEST"):
            connection.close()
            return None
        return X11Keyboard(connection)
    except Exception:
        # Without a display or the extension pynput's way stays the only one.
        return None


class PynputActuator:
    """Moves the pointer, clicks and types. Nothing stays pressed after an error or a stop.

    cursor_speed is the time in seconds the pointer takes to its target, 0 is at once.
    last_input is the time.monotonic() of the last event, pointer the last place it was moved to,
    moves how many times pointer changed.
    allowed holds every press: it may raise to refuse it, and nothing else can start meanwhile.
    """

    def __init__(
        self,
        backend: InputBackend | None = None,
        *,
        stop: KillSwitch | None = None,
        platform: str | None = None,
        sleep: Callable[[float], None] = time.sleep,
        cursor_speed: float = 0.0,
        allowed: Callable[[], AbstractContextManager[None]] = nullcontext,
        input_backend: str = "auto",
    ) -> None:
        enable_dpi_awareness()
        self.backend = backend or make_backend(input_backend)
        self.stop = stop or KillSwitch()
        self.platform = platform or sys.platform
        self.cursor_speed = cursor_speed
        self.last_input = 0.0
        self.pointer: tuple[int, int] | None = None
        # Where the last glide started. The pointer is on the line from here to pointer.
        self.glide_from: tuple[int, int] | None = None
        # How many times pointer changed. Timestamps can be equal: on Windows before Python 3.13,
        # time.monotonic() ticks every 15.6 ms.
        self.moves = 0
        self._sleep = sleep
        self._allowed = allowed
        self._pressed: list[tuple[Callable[..., None], tuple[Any, ...]]] = []
        # A thread that is cut off at exit does not get to release anything itself.
        atexit.register(self._release)

    def prepare(self) -> None:
        """Ask the user for the mouse and the keyboard where the desktop wants that.

        Call it before the screen is read, as the dialog of the desktop covers a part of it.
        """
        opening = getattr(self.backend, "open", None)
        if opening is not None:
            opening(self._check_while_pressed)

    def _check(self) -> None:
        self.stop.check()

    def _check_while_pressed(self) -> None:
        """Like _check, but never waits for a pause with a button or key held down."""
        if self.stop.stopped:
            raise StoppedError("Task stopped")

    def _send(self, event: Callable[..., None], *values: Any) -> None:
        event(*values)
        self.last_input = time.monotonic()

    def _press(self, event: Callable[..., None], *values: Any) -> None:
        with self._allowed():
            self._send(event, *values)

    @contextmanager
    def _holding(
        self, down: Callable[..., None], up: Callable[..., None], *values: Any
    ) -> Iterator[None]:
        pressing = False
        self._pressed.append((up, values))
        try:
            with self._allowed():
                pressing = True
                self._send(down, *values)
            yield
        finally:
            if (up, values) in self._pressed:
                self._pressed.remove((up, values))
                # A refused press was never sent, so there is nothing to let go of.
                if pressing:
                    self._send(up, *values)

    def _release(self) -> None:
        while self._pressed:
            up, values = self._pressed.pop()
            up(*values)

    @staticmethod
    def _button(button: str) -> str:
        normalized = button.lower()
        if normalized not in {"left", "right", "middle"}:
            raise ValueError(f"Unknown mouse button: {button}")
        return normalized

    def move(self, x: int, y: int, glide: float | None = None) -> None:
        self._check()
        self._move(x, y, self.cursor_speed if glide is None else glide, self._check)

    def _move(self, x: int, y: int, seconds: float, check: Callable[[], None]) -> None:
        # Where the system does not tell the place, the last one that was sent has to do.
        start_x, start_y = self.backend.position() or self.pointer or (x, y)
        steps = max(1, round(seconds * 60)) if (start_x, start_y) != (x, y) else 1
        begun = time.monotonic()
        self.glide_from = (start_x, start_y)
        for step in range(1, steps + 1):
            check()
            place = (
                round(start_x + (x - start_x) * step / steps),
                round(start_y + (y - start_y) * step / steps),
            )
            # The takeover watcher reads the pointer on its own thread. It learns where the pointer
            # goes before it gets there, so no moment of the glide looks like the user's hand.
            self.pointer, self.last_input = place, time.monotonic()
            self.moves += 1
            self._send(self.backend.move_to, *place)
            if step < steps:
                # Sleeps last longer than asked on some systems, so aim at the time that is due.
                self._sleep(max(0.0, begun + seconds * step / steps - time.monotonic()))

    def click(self, x: int, y: int, button: str = "left", double: bool = False) -> None:
        selected = self._button(button)
        self.move(x, y)
        for clicks in (1, 2) if double else (1,):
            self._check()
            with self._holding(self.backend.mouse_down, self.backend.mouse_up, selected, clicks):
                self._sleep(_HOLD_S)
                self._check_while_pressed()
            self._sleep(_HOLD_S)

    def double_click(self, x: int, y: int, button: str = "left") -> None:
        self.click(x, y, button=button, double=True)

    def right_click(self, x: int, y: int) -> None:
        self.click(x, y, button="right")

    def drag(self, start: tuple[int, int], end: tuple[int, int]) -> None:
        self.move(*start)
        self._check()
        with self._holding(self.backend.mouse_down, self.backend.mouse_up, "left"):
            self._sleep(_HOLD_S)
            self._move(*end, _DRAG_S, self._check_while_pressed)
            # Some apps only see the place to drop on when the pointer rests there.
            self._sleep(_HOLD_S)
            self._check_while_pressed()

    def type_text(self, text: str) -> None:
        lines = text.replace("\r\n", "\n").replace("\r", "\n")
        # Half a text is worse than none, so ask before the first character.
        self._check_text(lines)
        for count, character in enumerate(lines, start=1):
            self._check()
            if character in _TYPED_KEYS:
                self._tap(_TYPED_KEYS[character])
            elif unicodedata.category(character) not in {"Cc", "Cs"}:
                self._press(self.backend.type_character, character)
            if count % _TYPE_GROUP == 0:
                self._sleep(_TYPE_S)

    def press_keys(self, keys: list[str]) -> None:
        names = self._names(keys)
        self._check_text("".join(name for name in names if len(name) == 1))
        self._check()
        with ExitStack() as held:
            for name in names:
                self._check_while_pressed()
                held.enter_context(self._holding(self.backend.key_down, self.backend.key_up, name))
                self._sleep(_TYPE_S)

    def _check_text(self, text: str) -> None:
        """Fail when the backend knows that it cannot type a character of the text."""
        check_text = getattr(self.backend, "check_text", None)
        if check_text is not None:
            check_text(text)

    def _tap(self, name: str) -> None:
        with self._holding(self.backend.key_down, self.backend.key_up, name):
            pass

    def _names(self, keys: list[str]) -> list[str]:
        """Return the keys under the names the backend uses. Nothing is pressed for a wrong one."""
        names = []
        for spelled in keys:
            for part in [spelled] if len(spelled) == 1 else _PLUS.split(spelled.strip()):
                # "page down" and "page-down" are one key, "ctrl-c" and "ctrl shift t" are more.
                name = self._name(part)
                names.extend([name] if name else map(self._name, _DASH_OR_SPACE.split(part)))
                if None in names:
                    raise ValueError(
                        f"There is no key named {part!r} on this keyboard. Use a single character "
                        "or a name such as enter, esc, tab, space, up, page_down, f5, ctrl or alt."
                    )
        return names

    def _name(self, key: str) -> str | None:
        name = re.sub(r"(?<=\w)[\s_-]+(?=\w)|_", "", key.lower()) if len(key) > 1 else key
        name = KEY_NAMES.get(name, name)
        mac = self.platform == "darwin"
        if name in {"mod", "cmd"}:
            return "cmd" if mac else "ctrl"
        if name in {"win", "alt_gr"}:
            return {"win": "cmd", "alt_gr": "alt"}[name] if mac else name
        if len(name) == 1:
            # Some capital letters have no single small one.
            return name.lower() if len(name.lower()) == 1 else name
        return name if name in self.backend.keys else None

    def scroll(
        self,
        direction: str,
        amount: int = 5,
        x: int | None = None,
        y: int | None = None,
    ) -> None:
        steps = {"up": (0, 1), "down": (0, -1), "left": (-1, 0), "right": (1, 0)}
        step = steps.get(direction.strip().lower())
        if step is None:
            raise ValueError(f"Unknown scroll direction: {direction}. Use up, down, left or right.")
        if x is not None and y is not None:
            self.move(x, y)
        for _ in range(amount):
            self._check()
            self._press(self.backend.scroll_by, *step)
            self._sleep(_SCROLL_S)


enable_dpi_awareness()
