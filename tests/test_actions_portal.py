"""Input through the RemoteDesktop portal, with a D-Bus connection that plays the desktop."""

import sys
from collections import deque
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from jeepney import DBusAddress, HeaderFields, Message, new_error, new_method_return, new_signal

from localdive.actions import input as actions
from localdive.actions import portal
from localdive.actions.input import PynputActuator
from localdive.actions.portal import PortalBackend, missing
from localdive.agent.result import CommandFailed
from localdive.safety.killswitch import KillSwitch, StoppedError

linux_only = pytest.mark.skipif(
    not sys.platform.startswith("linux"), reason="needs Xlib or folder names of Linux"
)

SESSION = "/org/freedesktop/portal/desktop/session/1_42/s"
ONE = [(7, {"position": ("(ii)", (0, 0)), "size": ("(ii)", (1920, 1080))})]
TWO = [*ONE, (8, {"position": ("(ii)", (1920, 0)), "size": ("(ii)", (1280, 1024))})]


class Desktop:
    """Answers like a desktop. Every message is packed for real, so wrong types fail the test."""

    unique_name = ":1.42"

    def __init__(self, streams: list[Any] = ONE, *, code: int = 0, devices: int = 3) -> None:
        self.streams, self.code, self.devices = streams, code, devices
        self.silent = False
        self.gnome: tuple[list[tuple[int, int, float]], int] | None = None
        self.offers = {"AvailableDeviceTypes": 7, "AvailableSourceTypes": 7}
        self.calls: list[tuple[Any, ...]] = []
        self.filters: list[tuple[Any, deque[Any]]] = []
        self.ended = False
        self.pointer = (0.0, 0.0)
        self.kwin = ""

    def __enter__(self) -> "Desktop":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self.filters.clear()

    def filter(self, rule: Any, *, queue: deque[Any] | None = None) -> Any:
        found: deque[Any] = deque() if queue is None else queue
        self.filters.append((rule, found))

        class Handle:
            def __enter__(self) -> deque[Any]:
                return found

            def __exit__(self, *_: object) -> None:
                return None

        return Handle()

    def signal(self, path: str, interface: str, name: str, signature: str, *body: Any) -> None:
        message = new_signal(DBusAddress(path, interface=interface), name, signature, body)
        for rule, queue in self.filters:
            if rule.matches(message):
                queue.append(message)

    def end(self) -> None:
        self.ended = True
        self.signal(SESSION, "org.freedesktop.portal.Session", "Closed", "a{sv}", {})

    def send(self, message: Message) -> None:
        message.serialise(serial=1)
        self.calls.append((message.header.fields[HeaderFields.member], *message.body))

    def send_and_get_reply(self, message: Message, *, timeout: float) -> Message:
        message.serialise(serial=1)
        name = message.header.fields[HeaderFields.member]
        if name in {"AddMatch", "RemoveMatch", "Ping"}:
            return new_method_return(message)
        if name == "Get":
            if message.body[1] not in self.offers:
                return new_error(message, "org.freedesktop.DBus.Error.UnknownInterface")
            return new_method_return(message, "v", (("u", self.offers[message.body[1]]),))
        if name == "GetCurrentState":
            if self.gnome is None:
                return new_error(message, "org.freedesktop.DBus.Error.ServiceUnknown")
            places = [(x, y, scale, 0, True, [], {}) for x, y, scale in self.gnome[0]]
            state = (1, [], places, {"layout-mode": ("u", self.gnome[1])})
            return new_method_return(message, "uasa(iiduba(ssss)a{sv})a{sv}", state)
        if name == "supportInformation":
            if not self.kwin:
                return new_error(message, "org.freedesktop.DBus.Error.ServiceUnknown")
            return new_method_return(message, "s", (f"Version\nKWin version: {self.kwin}\nQt",))
        self.calls.append((name, *message.body))
        if name.startswith("Notify"):
            if self.ended:
                return new_error(message, "org.freedesktop.DBus.Error.AccessDenied")
            if not self.moved(name, *message.body[2:]):
                return new_error(message, "org.freedesktop.DBus.Error.Failed")
            return new_method_return(message)
        if name == "Close":
            return new_method_return(message)
        token = message.body[-1]["handle_token"][1]
        handle = f"/org/freedesktop/portal/desktop/request/1_42/{token}"
        data: dict[str, Any] = {}
        code = 0
        if name == "CreateSession":
            self.ended = False
            data = {"session_handle": ("s", SESSION)}
        if name == "Start":
            code = self.code
            data = {"devices": ("u", self.devices), "streams": ("a(ua{sv})", self.streams)}
        if not (name == "Start" and self.silent):
            request = "org.freedesktop.portal.Request"
            self.signal(handle, request, "Response", "ua{sv}", code, data)
        return new_method_return(message, "o", (handle,))

    def moved(self, name: str, *values: Any) -> bool:
        """Move the pointer like GNOME. False for a position that the portal refuses."""
        if name == "NotifyPointerMotion":
            self.pointer = (self.pointer[0] + values[0], self.pointer[1] + values[1])
        if name == "NotifyPointerMotionAbsolute":
            node, *place = values
            box = dict(self.streams)[node]
            if any(not 0 <= n < size for n, size in zip(place, box["size"][1], strict=True)):
                return False
            corner = box["position"][1]
            monitors, layout = self.gnome or ([], 1)
            scales = {(x, y): scale for x, y, scale in monitors} if layout == 1 else {}
            scale = scales.get(corner, 1.0)
            self.pointer = (corner[0] + place[0] / scale, corner[1] + place[1] / scale)
        return True

    def recv_until_filtered(self, queue: deque[Any], *, timeout: float) -> Any:
        if not queue:
            raise TimeoutError
        return queue.popleft()

    @property
    def events(self) -> list[tuple[Any, ...]]:
        """The input that arrived: its name and its values, without the session."""
        return [(c[0].removeprefix("Notify"), *c[3:]) for c in self.calls if "Notify" in c[0]]

    def count(self, name: str) -> int:
        return sum(call[0] == name for call in self.calls)


class Keys:
    """A keyboard layout: its characters with their key symbols, and what Caps Lock swaps."""

    def __init__(self, special: dict[str, tuple[int, int]] | None = None) -> None:
        self.special = special or {}

    def has(self, character: str) -> bool:
        return character.isascii() or character in self.special

    def symbol(self, character: str, *, caps_lock: bool = False) -> tuple[int, int]:
        character = character.swapcase() if caps_lock else character
        return self.special.get(character) or (ord(character), int(character.isupper()))


def make(desktop: Desktop, **options: Any) -> PortalBackend:
    options.setdefault("monitors", lambda: [])
    options.setdefault("layout", Keys)
    options.setdefault("caps_lock", lambda: False)
    return PortalBackend(lambda: desktop, sleep=lambda seconds: None, **options)


def hands(backend: PortalBackend, **options: Any) -> PynputActuator:
    return PynputActuator(backend, sleep=lambda s: None, platform="linux", **options)


def test_one_consent_covers_every_event_of_the_session() -> None:
    desktop = Desktop()
    actuator = hands(make(desktop))

    actuator.prepare()
    assert desktop.events == []
    actuator.click(30, 40)
    actuator.right_click(50, 60)
    actuator.prepare()

    asked = [call for call in desktop.calls if "Notify" not in call[0]]
    names = ["CreateSession", "SelectDevices", "SelectSources", "Start"]
    assert [call[0] for call in asked] == names
    assert asked[1][-1]["types"] == ("u", 3)
    assert (asked[2][-1]["types"], asked[2][-1]["multiple"]) == (("u", 1), ("b", True))
    assert desktop.events == [
        ("PointerMotionAbsolute", 7, 30, 40),
        ("PointerButton", 0x110, 1),
        ("PointerButton", 0x110, 0),
        ("PointerMotionAbsolute", 7, 50, 60),
        ("PointerButton", 0x111, 1),
        ("PointerButton", 0x111, 0),
    ]


def test_the_first_event_asks_when_nobody_prepared_it() -> None:
    desktop = Desktop()
    hands(make(desktop)).press_keys(["enter"])
    assert desktop.count("Start") == 1
    assert desktop.events == [("KeyboardKeysym", 0xFF0D, 1), ("KeyboardKeysym", 0xFF0D, 0)]


def test_double_click_drag_and_scroll() -> None:
    desktop = Desktop()
    actuator = hands(make(desktop))

    actuator.click(5, 5, double=True)
    assert [event[-1] for event in desktop.events[1:]] == [1, 0, 1, 0]

    desktop.calls.clear()
    actuator.drag((10, 10), (100, 50))
    moves = [event for event in desktop.events if event[0] == "PointerMotionAbsolute"]
    assert desktop.events[1] == ("PointerButton", 0x110, 1)
    assert desktop.events[-1] == ("PointerButton", 0x110, 0)
    assert moves[-1] == ("PointerMotionAbsolute", 7, 100, 50)
    assert len(moves) > 5

    desktop.calls.clear()
    for direction in ("up", "down", "left", "right"):
        actuator.scroll(direction, 1)
    assert desktop.events == [
        ("PointerAxisDiscrete", 0, -1),
        ("PointerAxisDiscrete", 0, 1),
        ("PointerAxisDiscrete", 1, -1),
        ("PointerAxisDiscrete", 1, 1),
    ]


@pytest.mark.parametrize(
    ("desktop_name", "kwin", "step"),
    [
        ("KDE", "6.6.7", 10),
        ("KDE", "6.8.4", 10),
        ("KDE", "6.8.80", 1),
        ("KDE", "7.0.0", 1),
        ("KDE", "", 1),
        ("ubuntu:GNOME", "6.6.7", 1),
    ],
)
def test_plasma_up_to_6_8_needs_ten_units_for_a_step_of_the_wheel(
    monkeypatch: pytest.MonkeyPatch, desktop_name: str, kwin: str, step: int
) -> None:
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", desktop_name)
    desktop = Desktop()
    desktop.kwin = kwin
    hands(make(desktop)).scroll("down", 2)
    assert desktop.events == [("PointerAxisDiscrete", 0, step)] * 2


def test_keys_and_characters_are_sent_as_key_symbols() -> None:
    desktop = Desktop()
    actuator = hands(make(desktop))

    actuator.press_keys(["ctrl+shift+t"])
    pressed = [event[1:] for event in desktop.events]
    assert pressed == [(0xFFE3, 1), (0xFFE1, 1), (0x74, 1), (0x74, 0), (0xFFE1, 0), (0xFFE3, 0)]

    desktop.calls.clear()
    actuator.type_text("Ab\n")
    assert [event[1] for event in desktop.events[::2]] == [0x41, 0x62, 0xFF0D]


def test_a_letter_goes_by_the_name_that_the_layout_has_for_it() -> None:
    """GNOME looks for the key of exactly this symbol, and the Unicode one is on no key."""
    desktop = Desktop()
    cyrillic_a = 0x6C1
    make(desktop, layout=lambda: Keys({"а": (cyrillic_a, 0)})).type_character("а")
    assert desktop.events == [("KeyboardKeysym", cyrillic_a, 1), ("KeyboardKeysym", cyrillic_a, 0)]


def test_shift_and_alt_gr_together_are_held_by_localdive() -> None:
    """GNOME presses one of them for a symbol by itself, and neither when it takes both."""
    desktop = Desktop()
    make(desktop, layout=lambda: Keys({"Ą": (0x1A1, 3)})).type_character("Ą")
    shift, alt_gr = 0xFFE1, 0xFE03
    assert [event[1:] for event in desktop.events] == [
        (shift, 1),
        (alt_gr, 1),
        (0x1A1, 1),
        (0x1A1, 0),
        (alt_gr, 0),
        (shift, 0),
    ]


def test_caps_lock_does_not_change_the_text_and_counts_for_shortcuts() -> None:
    desktop = Desktop()
    actuator = hands(make(desktop, caps_lock=lambda: True))
    actuator.type_text("aB1")
    assert [event[1] for event in desktop.events[::2]] == [ord("A"), ord("b"), ord("1")]

    desktop.calls.clear()
    actuator.press_keys(["ctrl+a"])
    assert desktop.events[1] == ("KeyboardKeysym", ord("a"), 1)


@linux_only
def test_the_light_of_caps_lock_tells_its_state(tmp_path: Path) -> None:
    assert portal._caps_lock(tmp_path) is False
    for keyboard, light in (("input2", "0"), ("input9", "")):
        folder = tmp_path / f"{keyboard}::capslock"
        folder.mkdir()
        (folder / "brightness").write_text(light)
    assert portal._caps_lock(tmp_path) is False
    (tmp_path / "input2::capslock" / "brightness").write_text("1\n")
    assert portal._caps_lock(tmp_path) is True


@linux_only
def test_without_xwayland_the_layout_is_taken_to_have_ascii(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(*_: Any) -> Any:
        raise OSError("no display")

    monkeypatch.setattr("localdive.actions.x11.X11Keyboard", broken)
    layout = portal._layout()
    assert layout.has("~") and not layout.has("é")
    assert layout.symbol("a") == (ord("a"), 0)
    assert layout.symbol("a", caps_lock=True) == (ord("A"), 0)


def test_every_key_name_is_known_to_the_actuator() -> None:
    for name in {*actions.KEY_NAMES.values()} - set("+-=,./\\;'`[]"):
        assert name in PortalBackend.keys


@pytest.mark.parametrize("code", [1, 2])
def test_no_consent_ends_the_task_before_any_input(code: int) -> None:
    desktop = Desktop(code=code)
    actuator = hands(make(desktop))

    with pytest.raises(CommandFailed, match="may not use the mouse") as failed:
        actuator.click(1, 1)
    assert failed.value.code == "needs_user"
    assert desktop.events == []

    desktop.code = 0
    actuator.click(1, 1)
    assert desktop.count("Start") == 2


def test_a_shared_screen_without_remote_interaction_is_no_consent() -> None:
    desktop = Desktop(devices=0)
    with pytest.raises(CommandFailed) as failed:
        hands(make(desktop)).prepare()
    assert "remote interaction" in failed.value.fix


def test_a_dialog_without_an_answer_is_taken_away() -> None:
    desktop = Desktop()
    desktop.silent = True
    seconds = iter(range(0, 100_000, 50))
    with pytest.raises(CommandFailed, match="may not use the mouse") as failed:
        hands(make(desktop, clock=lambda: next(seconds))).prepare()
    assert "no answer" in failed.value.reason
    assert desktop.count("Close") == 1


def test_stop_works_while_the_dialog_is_open() -> None:
    desktop = Desktop()
    desktop.silent = True
    stop = KillSwitch()
    stop.stop()
    with pytest.raises(StoppedError):
        hands(make(desktop), stop=stop).prepare()
    assert desktop.count("Close") == 1
    assert desktop.events == []


def test_ending_the_session_on_the_desktop_stops_the_task() -> None:
    desktop = Desktop()
    actuator = hands(make(desktop))
    actuator.click(1, 1)

    desktop.calls.clear()
    desktop.end()
    with pytest.raises(StoppedError):
        actuator.type_text("more")
    assert desktop.count("Start") == 0

    actuator.prepare()
    assert desktop.count("Start") == 1


def test_a_release_after_the_end_does_not_ask_again() -> None:
    desktop = Desktop()
    backend = make(desktop)
    backend.mouse_down("left")
    desktop.end()
    with pytest.raises(StoppedError):
        backend.move_to(5, 5)

    desktop.calls.clear()
    backend.mouse_up("left")
    backend.key_up("ctrl")
    assert desktop.calls == []


def test_a_place_belongs_to_the_monitor_that_shows_it() -> None:
    desktop = Desktop(TWO)
    backend = make(desktop)
    backend.move_to(1919, 5)
    backend.move_to(1920, 5)
    assert [event[1:] for event in desktop.events] == [(7, 1919, 5), (8, 0, 5)]
    with pytest.raises(CommandFailed, match="not shared"):
        backend.move_to(100, 1080)


@pytest.mark.parametrize(
    ("monitors", "place", "sent"),
    [
        ([(0, 0, 1920, 1080), (1920, 0, 1280, 1024)], (1930, 20), (8, 10, 20)),
        # XWayland counts a display with the scale 2 in finer units than the desktop.
        ([(0, 0, 3840, 2160), (3840, 0, 2560, 2048)], (3860, 40), (8, 10, 20)),
    ],
)
def test_x_units_become_units_of_the_desktop(
    monitors: list[portal.Box], place: tuple[int, int], sent: tuple[int, int, int]
) -> None:
    desktop = Desktop(TWO)
    make(desktop, monitors=lambda: monitors).move_to(*place)
    assert desktop.events == [("PointerMotionAbsolute", *sent)]


@pytest.mark.parametrize("layout", [1, 2])
def test_every_place_on_scaled_gnome_monitors_is_reached(layout: int) -> None:
    """GNOME divides an absolute position, and the portal refuses a larger one."""
    desktop = Desktop(TWO)
    desktop.gnome = ([(0, 0, 2.0), (1920, 0, 1.5)], layout)
    backend = make(desktop, monitors=lambda: [(0, 0, 3840, 2160), (3840, 0, 2560, 2048)])
    for x, y in ((100, 60), (3838, 60), (100, 2158), (3838, 2158), (3860, 40), (6398, 2046)):
        backend.move_to(x, y)
        assert desktop.pointer == pytest.approx((x / 2, y / 2))
    relative = desktop.count("NotifyPointerMotion")
    assert relative == (4 if layout == 1 else 0)  # Only where the absolute position ends.


def test_a_drag_on_a_scaled_gnome_monitor_never_leaves_its_way() -> None:
    desktop = Desktop()
    desktop.gnome = ([(0, 0, 2.0)], 1)
    actuator = hands(make(desktop))
    seen: list[tuple[float, float]] = []
    moved = desktop.moved

    def watch(name: str, *values: Any) -> bool:
        done = moved(name, *values)
        seen.append(desktop.pointer)
        return done

    actuator.move(1800, 1000)
    desktop.moved = watch  # type: ignore[method-assign]
    actuator.drag((1800, 1000), (1200, 700))
    pressed = desktop.events.index(("PointerButton", 0x110, 1))
    assert len(desktop.events) - pressed > 5
    way = seen[seen.index((1800, 1000)) :]
    assert way == sorted(way, reverse=True)
    assert way[-1] == pytest.approx((1200, 700))

    actuator.move(1800, 1000)  # The pointer may have been moved by hand since.
    assert desktop.events[-2][0] == "PointerMotionAbsolute"


def test_monitors_that_do_not_fit_are_refused_instead_of_missed() -> None:
    desktop = Desktop()
    with pytest.raises(CommandFailed) as failed:
        make(desktop, monitors=lambda: [(0, 0, 1000, 900)]).open()
    assert "do not fit" in failed.value.reason
    assert desktop.events == []


def test_text_that_the_desktop_would_lose_is_not_typed_at_all(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "ubuntu:GNOME")
    desktop = Desktop()
    actuator = hands(make(desktop))
    actuator.type_text("plain\ttext\n")

    desktop.calls.clear()
    with pytest.raises(CommandFailed, match="no key for é 👍"):
        actuator.type_text("a café 👍 é")
    assert desktop.events == []

    with pytest.raises(CommandFailed, match="no key for é"):
        actuator.press_keys(["ctrl+é"])
    assert desktop.events == []

    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    actuator.type_text("é€")
    assert [event[1] for event in desktop.events[::2]] == [0xE9, 0x010020AC]


def test_the_pointer_glides_from_the_last_place_that_was_sent() -> None:
    desktop = Desktop()
    actuator = hands(make(desktop), cursor_speed=0.1)
    actuator.move(600, 600)
    assert len(desktop.events) == 1
    actuator.move(0, 0)
    places = [event[2] for event in desktop.events[1:]]
    assert len(places) == 6
    assert places == sorted(places, reverse=True)


def connecting(desktop: Desktop) -> Callable[[], Any]:
    return lambda: desktop


def test_what_a_desktop_lacks_is_named() -> None:
    desktop = Desktop()
    assert missing(connecting(desktop)) == ""
    desktop.offers["AvailableDeviceTypes"] = 2
    assert "keyboard" in missing(connecting(desktop))
    del desktop.offers["AvailableDeviceTypes"]
    assert "no RemoteDesktop portal" in missing(connecting(desktop))

    def no_bus() -> Any:
        raise KeyError("DBUS_SESSION_BUS_ADDRESS")

    assert "no RemoteDesktop portal" in missing(no_bus)
    with pytest.raises(CommandFailed) as failed:
        PortalBackend(no_bus).open()
    assert "input_backend" in failed.value.fix


@pytest.mark.parametrize(
    ("wanted", "wayland", "lacks", "way", "why"),
    [
        ("auto", False, "", "x11", "not a Wayland session"),
        ("auto", True, "", "portal", "offers the RemoteDesktop portal"),
        ("auto", True, "the desktop has no portal", "x11", "but the desktop has no portal"),
        ("x11", True, "", "x11", "in the configuration"),
        ("portal", False, "", "portal", "in the configuration"),
    ],
)
def test_the_way_of_the_input_and_its_reason(
    monkeypatch: pytest.MonkeyPatch, wanted: str, wayland: bool, lacks: str, way: str, why: str
) -> None:
    monkeypatch.setattr(portal, "missing", lambda: lacks)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    if wayland:
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    chosen, reason = actions.linux_backend(wanted)
    assert chosen == way
    assert why in reason


def test_an_unknown_backend_is_refused() -> None:
    with pytest.raises(ValueError, match="auto, x11, portal"):
        actions.linux_backend("ydotool")


def test_xwayland_without_monitors_leaves_the_units_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken() -> Any:
        raise OSError("no display")

    monkeypatch.setattr("localdive.perception.screen._open_mss", broken)
    assert portal._x_monitors() == []
    areas = [{}, {"left": 1, "top": 2, "width": 3, "height": 4}]

    class Screen(SimpleNamespace):
        def __enter__(self) -> "Screen":
            return self

        def __exit__(self, *_: object) -> None:
            return None

    monkeypatch.setattr("localdive.perception.screen._open_mss", lambda: Screen(monitors=areas))
    assert portal._x_monitors() == [(1, 2, 3, 4)]
