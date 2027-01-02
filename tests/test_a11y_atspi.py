"""The Linux reader, answered by a fake accessibility bus."""

from __future__ import annotations

import itertools
import os
from collections import deque
from types import SimpleNamespace
from typing import Any

import pytest
from jeepney import HeaderFields, Parser, new_error, new_method_return

from localdive.a11y import atspi
from localdive.a11y.types import Snapshot
from localdive.perception.windows import Window

ROOT = "/org/a11y/atspi/accessible/root"
REGISTRY = "org.a11y.atspi.Registry"
DAEMON = "org.freedesktop.DBus"
ACCESSIBLE = "org.a11y.atspi.Accessible"
ACTION = "org.a11y.atspi.Action"
EDITABLE_TEXT = "org.a11y.atspi.EditableText"
PROPERTIES = "org.freedesktop.DBus.Properties"
COMPONENT = "org.a11y.atspi.Component"
TEXT = "org.a11y.atspi.Text"
VALUE = "org.a11y.atspi.Value"
WINDOW = Window(11, " Files ", "pcmanfm", 4242, (100, 100, 800, 600), focused=True)


def states(*names: str) -> int:
    return sum(1 << getattr(atspi, f"_{name.upper()}") for name in names)


SHOWN = ("enabled", "sensitive", "showing", "visible")


class Item:
    """One accessible object of the fake bus."""

    def __init__(
        self,
        path: str,
        role: str = "",
        name: str = "",
        *,
        state: int = 0,
        box: tuple[int, int, int, int] = (0, 0, 0, 0),
        inside: tuple[int, int, int, int] | None = None,
        text: str | None = None,
        value: float | None = None,
        description: str = "",
        attributes: dict[str, str] | None = None,
        labels: list[str] | None = None,
        actions: list[str] | None = None,
        caret: int | None = None,
    ) -> None:
        self.path, self.role, self.name = path, role, name
        self.state, self.box, self.inside = state, box, inside
        self.text, self.value, self.description = text, value, description
        self.attributes, self.labels = attributes or {}, labels or []
        self.actions = list(actions or ())
        self.caret = caret
        self.invoked: list[int] = []
        self.grabbed_focus = 0
        self.children: list[Item] = []
        #: A hung app answers nothing at all.
        self.hangs = False
        self.hangs_on_action = False
        self.no_get_actions = False
        self.no_insert_text = False
        self.empty_first_time = False


def tree(bus: str = ":1.7", pid: int = 4242) -> Item:
    """An app with a window: a label, a check box, two fields, a list, a slider and a menu bar."""
    app = Item(ROOT, "application", "pcmanfm", state=states(*SHOWN), box=(100, 100, 800, 600))
    app.bus, app.pid = bus, pid
    frame = Item(
        f"{ROOT}/frame",
        "frame",
        " Files ",
        state=states("active", *SHOWN),
        box=(100, 100, 800, 600),
        inside=(100, 100, 800, 600),
    )
    app.children = [frame]
    label = Item(
        f"{ROOT}/frame/1", "label", "Dark mode", state=states(*SHOWN), box=(150, 150, 90, 24)
    )
    check = Item(
        f"{ROOT}/frame/2",
        "check box",
        "Dark mode",
        state=states("checkable", "checked", *SHOWN),
        box=(150, 180, 20, 20),
    )
    search = Item(
        f"{ROOT}/frame/3",
        "entry",
        "Search",
        state=states("editable", "focused", *SHOWN),
        box=(150, 220, 200, 26),
        text="hello",
    )
    user = Item(
        f"{ROOT}/frame/4",
        "entry",
        "",
        state=states("editable", *SHOWN),
        box=(150, 260, 200, 26),
        text="",
        labels=[f"{ROOT}/frame/5"],
    )
    user_label = Item(
        f"{ROOT}/frame/5", "label", "User name :", state=states(*SHOWN), box=(60, 260, 80, 26)
    )
    password = Item(
        f"{ROOT}/frame/6",
        "password text",
        "Password",
        state=states("editable", *SHOWN),
        box=(150, 300, 200, 26),
        text="secret",
    )
    size = Item(
        f"{ROOT}/frame/7", "combo box", "Large", state=states(*SHOWN), box=(150, 340, 120, 26)
    )
    sync = Item(
        f"{ROOT}/frame/8",
        "push button",
        "Sync now",
        state=states("showing", "visible"),
        box=(150, 380, 90, 28),
    )
    panel = Item(f"{ROOT}/frame/9", "panel", "", state=states(*SHOWN), box=(140, 420, 300, 100))
    save = Item(
        f"{ROOT}/frame/9/1", "push button", "Save", state=states(*SHOWN), box=(150, 430, 80, 30)
    )
    volume = Item(
        f"{ROOT}/frame/10",
        "slider",
        "Volume",
        state=states(*SHOWN),
        box=(150, 480, 100, 20),
        value=0.5,
    )
    archive = Item(
        f"{ROOT}/frame/11",
        "push button",
        "Archive 35",
        state=states("enabled", "sensitive", "visible"),
        box=(150, 900, 90, 28),
    )
    bar = Item(f"{ROOT}/frame/12", "menu bar", "", state=states(*SHOWN), box=(100, 100, 800, 28))
    file = Item(
        f"{ROOT}/frame/12/1",
        "menu",
        "File",
        state=states("expandable", *SHOWN),
        box=(102, 102, 40, 24),
    )
    sheet = Item(
        f"{ROOT}/frame/13",
        "canvas",
        "Sheet",
        state=states("focused", *SHOWN),
        box=(450, 150, 300, 300),
    )
    panel.children = [save]
    bar.children = [file]
    frame.children = [
        bar,
        label,
        check,
        search,
        user_label,
        user,
        password,
        size,
        sync,
        panel,
        volume,
        archive,
        sheet,
    ]
    return app


class FakeBus:
    """Answers the questions of the reader from a list of apps."""

    def __init__(self, apps: list[Item], pids: dict[str, int] | None = None) -> None:
        self.apps = apps
        self.pids = {app.bus: getattr(app, "pid", 0) for app in apps} | (pids or {})
        self.items = {item.path: item for app in apps for item in walk(app)}
        for app in apps:
            for item in walk(app):
                item.bus = app.bus
        self.sock = SimpleNamespace(sendall=self._take)
        self.outgoing_serial = itertools.count(1)
        self.replies: deque[Any] = deque()
        self.parser = Parser()
        self.calls: list[Any] = []
        self.fail_next = False

    def _take(self, data: bytes) -> None:
        self.parser.add_data(data)
        while (message := self.parser.get_next_message()) is not None:
            self.calls.append(message)
            reply = self._answer(message)
            if reply is not None:
                self.replies.append(reply)

    def receive(self, timeout: float | None = None) -> Any:
        if self.fail_next:
            self.fail_next = False
            raise ConnectionResetError("bus went away")
        if not self.replies:
            raise TimeoutError
        return self.replies.popleft()

    def _answer(self, message: Any) -> Any:
        fields = message.header.fields
        member = fields.get(HeaderFields.member)
        path, bus, body = (
            fields.get(HeaderFields.path),
            fields.get(HeaderFields.destination),
            message.body,
        )
        if bus == DAEMON and member == "GetConnectionUnixProcessID":
            return new_method_return(message, "u", (self.pids.get(body[0], 0),))
        if bus == REGISTRY:
            return new_method_return(
                message, "a(so)", ([(app.bus, app.path) for app in self.apps],)
            )
        item = self.items.get(path)
        if item is None:
            return new_error(message, "org.freedesktop.DBus.Error.UnknownObject", "gone")
        if item.hangs:
            return None
        if fields.get(HeaderFields.interface) == PROPERTIES:
            if member == "Set":
                if body[0] == VALUE and body[1] == "CurrentValue":
                    if item.value is None:
                        return new_error(
                            message, "org.freedesktop.DBus.Error.InvalidArgs", "no value"
                        )
                    item.value = float(body[2][1])
                    return new_method_return(message, None, ())
                return new_error(message, "org.freedesktop.DBus.Error.UnknownProperty", str(body))
            if body[1] == "CharacterCount":
                return new_method_return(message, "v", (("i", len(item.text or "")),))
            if body[1] == "CaretOffset":
                pos = len(item.text or "") if item.caret is None else item.caret
                return new_method_return(message, "v", (("i", pos),))
            if body[1] == "NActions":
                return new_method_return(message, "v", (("i", len(item.actions)),))
            if body[1] == "CurrentValue":
                return new_method_return(message, "v", (("d", item.value),))
            if body[1] == "Description":
                return new_method_return(message, "v", (("s", item.description),))
            if body[1] == "ChildCount":
                empty = item.empty_first_time
                item.empty_first_time = False
                return new_method_return(message, "v", (("i", 0 if empty else len(item.children)),))
            return new_method_return(message, "v", (("s", item.name),))
        if fields.get(HeaderFields.interface) == ACTION:
            if member == "GetActions":
                if item.no_get_actions:
                    return new_error(message, "org.freedesktop.DBus.Error.UnknownMethod", member)
                return new_method_return(
                    message, "a(sss)", ([(name, "", "") for name in item.actions],)
                )
            if member == "GetName":
                idx = int(body[0])
                name = item.actions[idx] if 0 <= idx < len(item.actions) else ""
                return new_method_return(message, "s", (name,))
            if member == "DoAction":
                if item.hangs_on_action:
                    return None
                idx = int(body[0])
                if 0 <= idx < len(item.actions):
                    item.invoked.append(idx)
                    return new_method_return(message, "b", (True,))
                return new_method_return(message, "b", (False,))
        if fields.get(HeaderFields.interface) == EDITABLE_TEXT:
            if member == "SetTextContents":
                if item.text is None:
                    return new_error(message, "org.freedesktop.DBus.Error.UnknownMethod", member)
                item.text = str(body[0])
                item.caret = len(item.text)
                return new_method_return(message, "b", (True,))
            if member == "InsertText":
                if item.text is None or item.no_insert_text:
                    return new_error(message, "org.freedesktop.DBus.Error.UnknownMethod", member)
                pos, chunk, length = int(body[0]), str(body[1]), int(body[2])
                # GTK3 reads the length as bytes of UTF-8 and inserts only what fits.
                chunk = chunk.encode()[:length].decode("utf-8", "ignore")
                item.text = item.text[:pos] + chunk + item.text[pos:]
                item.caret = pos + len(chunk)
                return new_method_return(message, "b", (True,))
        if member == "GetChildren":
            if item.empty_first_time:
                item.empty_first_time = False
                return new_method_return(message, "a(so)", ([],))
            return new_method_return(
                message, "a(so)", ([(child.bus, child.path) for child in item.children],)
            )
        if member == "GetState":
            return new_method_return(message, "au", ([item.state & 0xFFFFFFFF, item.state >> 32],))
        if member == "GetRoleName":
            return new_method_return(message, "s", (item.role,))
        if member == "GrabFocus":
            item.grabbed_focus += 1
            return new_method_return(message, "b", (True,))
        if member == "GetExtents":
            return new_method_return(
                message,
                "(iiii)",
                (item.inside if body[0] == 1 and item.inside is not None else item.box,),
            )
        if member == "GetAttributes":
            return new_method_return(message, "a{ss}", (item.attributes,))
        if member == "GetRelationSet":
            relations = [(2, [(item.bus, path) for path in item.labels])] if item.labels else []
            return new_method_return(message, "a(ua(so))", (relations,))
        if member == "GetText":
            return new_method_return(message, "s", ((item.text or "")[body[0] : body[1]],))
        if member == "GetRangeExtents" and hasattr(item, "range_box"):
            box = item.range_box(body[0], body[1])
            if item.range_wire == "iiii":
                # at-spi2-atk sends x, y, width and height as four int32 values.
                return new_method_return(message, "iiii", box)
            return new_method_return(message, "(iiii)", (box,))
        return new_error(message, "org.freedesktop.DBus.Error.UnknownMethod", member)


def walk(item: Item) -> list[Item]:
    return [item, *(child for children in item.children for child in walk(children))]


class FakeWindows:
    def __init__(
        self, window: Window | None = WINDOW, client: tuple[int, int, int, int] | None = None
    ) -> None:
        self.window = window
        self.client = client

    def target(self) -> Window | None:
        return self.window

    def client_box(self, window: Window) -> tuple[int, int, int, int]:
        return window.box if self.client is None else self.client


class Buses:
    """Every new connection of the reader gets the next fake."""

    def __init__(self) -> None:
        self.fakes: list[FakeBus] = []
        self.made: list[FakeBus] = []

    def use(self, *apps: Item, pids: dict[str, int] | None = None) -> FakeBus:
        self.fakes.append(FakeBus(list(apps), pids))
        return self.fakes[-1]

    def connect(self, address: str) -> FakeBus:
        index = min(len(self.fakes), len(self.made) + 1) - 1
        self.made.append(self.fakes[index])
        return self.made[-1]


@pytest.fixture
def buses(monkeypatch: pytest.MonkeyPatch) -> Buses:
    made = Buses()
    monkeypatch.setattr(atspi, "open_dbus_connection", made.connect)
    monkeypatch.setattr(atspi, "_bus_address", lambda: "unix:path=/run/user/1000/at-spi/bus")
    monkeypatch.setattr(atspi.time, "sleep", lambda seconds: None)
    return made


def names(snapshot: Snapshot) -> list[str]:
    return [element.name for element in snapshot.elements]


def test_the_controls_of_a_window_with_names_states_and_values(buses: Buses) -> None:
    buses.use(tree())

    snapshot = atspi.AtspiSource(FakeWindows()).snapshot()

    assert (snapshot.app, snapshot.window, snapshot.source) == ("pcmanfm", "Files", "atspi")
    assert snapshot.note == ""
    assert [(e.role, e.name) for e in snapshot.elements] == [
        ("menuitem", "File"),
        ("text", "Dark mode"),
        ("checkbox", "Dark mode"),
        ("textbox", "Search"),
        ("text", "User name :"),
        ("textbox", "User name"),
        ("textbox", "Password"),
        ("combobox", ""),
        ("button", "Save"),
        ("slider", "Volume"),
        ("other", "Sheet"),
        ("button", "Sync now"),
        ("button", "Archive 35"),
    ]
    file, label, check, search, _, user, password, size, save, volume, sheet, sync, archive = (
        snapshot.elements
    )
    assert label.box == (150, 150, 90, 24)
    assert check.checked is True and check.center == (160, 190)
    assert search.value == "hello" and search.focused
    assert user.value == "" and user.box == (150, 260, 200, 26)
    assert password.value is None
    assert size.value == "Large" and size.name == ""
    assert sync.enabled is False
    assert save.box == (150, 430, 80, 30)
    assert volume.value == "0.5"
    assert sheet.focused and sheet.visible
    assert archive.visible is False and archive.enabled
    assert [e.id for e in snapshot.elements] == list(range(13))
    assert all(element.box[2] > 0 for element in snapshot.elements)


def test_sidebar_rows_of_a_focusable_list_are_listed(buses: Buses) -> None:
    """KDE System Settings marks only the list focusable, not its sidebar rows."""
    app = tree()
    frame = app.children[0]
    sidebar = Item(
        f"{ROOT}/frame/20", "list", "", state=states("focusable", *SHOWN), box=(100, 128, 200, 400)
    )
    sidebar.children = [
        Item(
            f"{ROOT}/frame/20/1",
            "list item",
            "Keyboard",
            state=states(*SHOWN),
            box=(110, 140, 180, 32),
            actions=["click"],
        ),
        Item(
            f"{ROOT}/frame/20/2",
            "heading",
            "Input & Output",
            state=states(*SHOWN),
            box=(110, 180, 180, 24),
        ),
        Item(
            f"{ROOT}/frame/20/3",
            "list item",
            "Display & Monitor",
            state=states(*SHOWN),
            box=(110, 210, 180, 32),
            actions=["click"],
        ),
        Item(
            f"{ROOT}/frame/20/4", "table cell", "Cell", state=states(*SHOWN), box=(110, 250, 80, 24)
        ),
        Item(
            f"{ROOT}/frame/20/5",
            "list item",
            "Bluetooth",
            state=states("enabled", "sensitive", "visible"),
            box=(110, 690, 180, 32),
            actions=["click"],
        ),
    ]
    page = Item(
        f"{ROOT}/frame/21", "document web", "", state=states(*SHOWN), box=(320, 128, 500, 400)
    )
    web_list = Item(
        f"{ROOT}/frame/21/1",
        "list",
        "",
        state=states("focusable", *SHOWN),
        box=(330, 140, 200, 100),
    )
    web_list.children = [
        Item(
            f"{ROOT}/frame/21/1/1",
            "list item",
            "Web row",
            state=states(*SHOWN),
            box=(340, 150, 180, 32),
        ),
        Item(
            f"{ROOT}/frame/21/1/2",
            "list item",
            "Offscreen web row",
            state=states("enabled", "sensitive", "visible"),
            box=(340, 690, 180, 32),
        ),
    ]
    page.children = [web_list]
    frame.children += [sidebar, page]
    buses.use(app)

    snapshot = atspi.AtspiSource(FakeWindows()).snapshot()

    listed = {(e.role, e.name): e for e in snapshot.elements}
    assert listed[("listitem", "Keyboard")].box == (110, 140, 180, 32)
    assert ("listitem", "Display & Monitor") in listed
    assert listed[("listitem", "Bluetooth")].visible is False
    assert ("text", "Input & Output") in listed
    assert "Cell" not in names(snapshot)
    assert "Web row" not in names(snapshot)
    assert "Offscreen web row" not in names(snapshot)


def test_the_app_is_found_by_its_title_when_a_sandbox_hides_its_process(buses: Buses) -> None:
    buses.use(tree(bus=":1.9", pid=0))

    snapshot = atspi.AtspiSource(FakeWindows()).snapshot()

    assert snapshot.window == "Files"
    assert "Search" in names(snapshot)


def test_a_window_that_counts_from_its_own_corner_is_placed_on_the_screen(buses: Buses) -> None:
    """GTK 4 tells every place as if its window stood at 0, 0, and in half size."""
    app = tree()
    frame = app.children[0]
    frame.box = frame.inside = (0, 0, 400, 300)
    for item in frame.children:
        x, y, width, height = item.box
        item.box = ((x - 100) // 2, (y - 100) // 2, width // 2, height // 2)
    buses.use(app)

    snapshot = atspi.AtspiSource(FakeWindows()).snapshot()

    check = next(element for element in snapshot.elements if element.role == "checkbox")
    label = next(
        element
        for element in snapshot.elements
        if element.role == "text" and element.name == "Dark mode"
    )
    assert check.box == (150, 180, 20, 20)
    assert label.box == (150, 150, 90, 24)


def test_a_window_whose_frame_excludes_its_shadow_is_not_scaled(buses: Buses) -> None:
    """Firefox on X11 with Plasma 6.3.6 reports its frame without _GTK_FRAME_EXTENTS."""
    app = Item(ROOT, "application", "firefox", state=states(*SHOWN))
    app.bus, app.pid = ":1.7", 4242
    frame = Item(
        f"{ROOT}/frame",
        "frame",
        "Mozilla Firefox",
        state=states("active", *SHOWN),
        box=(226, 143, 948, 648),
        inside=(26, 23, 948, 648),
    )
    account = Item(
        f"{ROOT}/frame/account",
        "push button",
        "Account",
        state=states(*SHOWN),
        box=(1060, 187, 32, 32),
    )
    frame.children = [account]
    app.children = [frame]
    buses.use(app)
    window = Window(11, "Mozilla Firefox", "firefox", 4242, (226, 143, 948, 648), focused=True)

    snapshot = atspi.AtspiSource(FakeWindows(window, client=(200, 120, 1000, 700))).snapshot()

    by_name = {element.name: element for element in snapshot.elements}
    assert by_name["Account"].box == (1060, 187, 32, 32)


@pytest.mark.parametrize(
    ("window_box", "client_box", "frame_box", "inside_box", "button_box", "expected"),
    [
        # Shadow present, app reports frame without shadow in half-size units.
        (
            (226, 143, 948, 648),
            (200, 120, 1000, 700),
            (113, 72, 474, 324),
            (13, 12, 474, 324),
            (530, 94, 16, 16),
            (1060, 187, 32, 32),
        ),
        # Shadow present, app reports frame with shadow in half-size units.
        (
            (226, 143, 948, 648),
            (200, 120, 1000, 700),
            (100, 60, 500, 350),
            (0, 0, 500, 350),
            (530, 94, 16, 16),
            (1060, 188, 32, 32),
        ),
        # No shadow (title bar only), app reports client area in half-size units.
        (
            (100, 100, 800, 628),
            (100, 128, 800, 600),
            (50, 64, 400, 300),
            (0, 0, 400, 300),
            (200, 100, 40, 20),
            (400, 200, 80, 40),
        ),
    ],
)
def test_a_scaled_window_is_corrected_with_and_without_a_shadow(
    buses: Buses,
    window_box: tuple[int, int, int, int],
    client_box: tuple[int, int, int, int],
    frame_box: tuple[int, int, int, int],
    inside_box: tuple[int, int, int, int],
    button_box: tuple[int, int, int, int],
    expected: tuple[int, int, int, int],
) -> None:
    app = Item(ROOT, "application", "app", state=states(*SHOWN))
    app.bus, app.pid = ":1.7", 4242
    frame = Item(
        f"{ROOT}/frame",
        "frame",
        "App",
        state=states("active", *SHOWN),
        box=frame_box,
        inside=inside_box,
    )
    button = Item(
        f"{ROOT}/frame/button",
        "push button",
        "Account",
        state=states(*SHOWN),
        box=button_box,
    )
    frame.children = [button]
    app.children = [frame]
    buses.use(app)
    window = Window(11, "App", "app", 4242, window_box, focused=True)

    snapshot = atspi.AtspiSource(FakeWindows(window, client=client_box)).snapshot()

    by_name = {element.name: element for element in snapshot.elements}
    assert by_name["Account"].box == expected


def test_an_embedded_area_that_reports_an_old_window_place_is_corrected(
    buses: Buses,
) -> None:
    """KDE System Settings, from the tree in the review of #471.

    The frame and its direct children report correct places. Below them, a Qt Quick area
    embedded in the Qt Widgets window still reports the window place from before the last
    move, 335,188 instead of 420,230, and answers the same box for screen and window
    places. The correction comes from the first child of each embedded area's parent and
    also covers the separator beside it, which does not start at the parent's corner.
    """
    app = Item(ROOT, "application", "systemsettings", state=states(*SHOWN))
    app.bus, app.pid = ":1.7", 4242
    frame = Item(
        f"{ROOT}/frame",
        "frame",
        "System Settings",
        state=states("active", *SHOWN),
        box=(420, 230, 1000, 700),
        inside=(0, 0, 1000, 700),
    )
    sidebar = Item(
        f"{ROOT}/frame/sidebar",
        "filler",
        "",
        state=states(*SHOWN),
        box=(420, 230, 271, 700),
        inside=(0, 0, 271, 700),
    )
    embedded = Item(
        f"{ROOT}/frame/sidebar/embedded",
        "filler",
        "",
        state=states(*SHOWN),
        box=(335, 188, 270, 700),
        inside=(335, 188, 270, 700),
    )
    search = Item(
        f"{ROOT}/frame/sidebar/embedded/search",
        "entry",
        "Search",
        state=states("editable", *SHOWN),
        box=(339, 193, 226, 32),
        inside=(339, 193, 226, 32),
        text="",
    )
    keyboard = Item(
        f"{ROOT}/frame/sidebar/embedded/keyboard",
        "push button",
        "Keyboard",
        state=states(*SHOWN),
        box=(339, 240, 226, 36),
        inside=(339, 240, 226, 36),
    )
    separator = Item(
        f"{ROOT}/frame/sidebar/separator",
        "separator",
        "",
        state=states(*SHOWN),
        box=(605, 188, 1, 700),
        inside=(605, 188, 1, 700),
    )
    content = Item(
        f"{ROOT}/frame/content",
        "filler",
        "",
        state=states(*SHOWN),
        box=(691, 230, 729, 660),
        inside=(271, 0, 729, 660),
    )
    embedded_content = Item(
        f"{ROOT}/frame/content/embedded",
        "filler",
        "",
        state=states(*SHOWN),
        box=(606, 188, 729, 660),
        inside=(606, 188, 729, 660),
    )
    breeze = Item(
        f"{ROOT}/frame/content/embedded/breeze",
        "push button",
        "Breeze Dark",
        state=states(*SHOWN),
        box=(630, 250, 180, 120),
        inside=(630, 250, 180, 120),
    )
    apply = Item(
        f"{ROOT}/frame/apply",
        "push button",
        "Apply",
        state=states(*SHOWN),
        box=(1330, 890, 84, 34),
        inside=(910, 660, 84, 34),
    )
    embedded.children = [search, keyboard]
    sidebar.children = [embedded, separator]
    embedded_content.children = [breeze]
    content.children = [embedded_content]
    frame.children = [sidebar, content, apply]
    app.children = [frame]
    buses.use(app)
    window = Window(
        11, "System Settings", "systemsettings", 4242, (420, 230, 1000, 700), focused=True
    )

    snapshot = atspi.AtspiSource(FakeWindows(window)).snapshot()

    by_name = {element.name: element for element in snapshot.elements}
    assert by_name["Search"].box == (424, 235, 226, 32)
    assert by_name["Search"].visible
    assert by_name["Keyboard"].box == (424, 282, 226, 36)
    assert by_name["Keyboard"].visible
    assert by_name["Breeze Dark"].box == (715, 292, 180, 120)
    # A correct control outside the embedded areas is left where it stands.
    assert by_name["Apply"].box == (1330, 890, 84, 34)
    # Only containers and their first child are asked for window places, not every
    # control: the frame in _places, then frame, sidebar and content each ask for
    # their own window box and their first child's.
    asked = [
        call
        for call in buses.made[-1].calls
        if call.header.fields.get(HeaderFields.member) == "GetExtents" and call.body == (1,)
    ]
    assert len(asked) == 7


def test_an_app_that_does_not_answer_is_named_and_costs_only_the_time_given(buses: Buses) -> None:
    app = tree()
    app.children[0].hangs = True
    buses.use(app)

    snapshot = atspi.AtspiSource(FakeWindows()).snapshot(timeout_s=0.5)

    assert snapshot.elements == ()
    assert snapshot.note == (
        "pcmanfm did not answer in 0.5 seconds. It may be busy; look again when it responds."
    )


def test_a_page_that_shows_nothing_yet_is_asked_again(buses: Buses) -> None:
    app = tree()
    page = Item(
        f"{ROOT}/frame/page", "document web", "", state=states(*SHOWN), box=(120, 130, 500, 300)
    )
    page.empty_first_time = True
    page.children = [
        Item(f"{ROOT}/frame/page/1", "link", "Open", state=states(*SHOWN), box=(130, 140, 40, 20))
    ]
    app.children[0].children.append(page)
    buses.use(app)

    snapshot = atspi.AtspiSource(FakeWindows()).snapshot()

    assert "Open" in names(snapshot)
    assert snapshot.note == ""


def test_an_open_menu_comes_before_the_window(buses: Buses) -> None:
    app = tree()
    menu = Item(f"{ROOT}/menu", "popup menu", "", state=states(*SHOWN), box=(102, 126, 180, 60))
    menu.children = [
        Item(
            f"{ROOT}/menu/1", "menu item", "New tab", state=states(*SHOWN), box=(102, 126, 180, 30)
        ),
        Item(
            f"{ROOT}/menu/2",
            "check menu item",
            "Hidden files",
            state=states("checked", *SHOWN),
            box=(102, 156, 180, 30),
        ),
    ]
    app.children.append(menu)
    buses.use(app)

    snapshot = atspi.AtspiSource(FakeWindows()).snapshot()

    assert [e.name for e in snapshot.elements[:2]] == ["New tab", "Hidden files"]
    assert snapshot.elements[1].checked is True


def test_a_bus_that_went_away_is_reopened_on_the_next_look(buses: Buses) -> None:
    buses.use(tree())
    source = atspi.AtspiSource(FakeWindows())
    source.snapshot()
    buses.made[-1].fail_next = True

    # The look that lost the bus says so, the next one connects anew.
    assert "bus went away" in source.snapshot().note
    assert "Search" in names(source.snapshot())
    assert len(buses.made) == 2


class Connection:
    """The session bus of the desktop, asked once for the address of the accessibility bus."""

    def __init__(self, address_of: bool = True) -> None:
        self.asked: list[Any] = []
        self.address_of = address_of

    def __enter__(self) -> Connection:
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def send_and_get_reply(self, message: Any, timeout: float = 0) -> Any:
        self.asked.append(message)
        if message.header.fields[HeaderFields.member] == "Set":
            return new_method_return(message, None, ())
        if not self.address_of:
            return new_error(message, "org.freedesktop.DBus.Error.ServiceUnknown", "no service")
        return new_method_return(message, "s", ("unix:abstract=/tmp/dbus-1,guid=5",))


@pytest.mark.parametrize(
    ("environment", "session"),
    [
        ({}, "unix:path=/run/user/1000/bus"),
        ({"DBUS_SESSION_BUS_ADDRESS": "unix:path=/tmp/other"}, "unix:path=/tmp/other"),
    ],
)
def test_the_first_question_switches_accessibility_on_and_finds_the_bus(
    monkeypatch: pytest.MonkeyPatch, environment: dict[str, str], session: str
) -> None:
    monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS", raising=False)
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    monkeypatch.setenv("XDG_RUNTIME_DIR", "/run/user/1000")
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    connection = Connection()
    opened: list[str] = []
    monkeypatch.setattr(
        atspi, "open_dbus_connection", lambda address: opened.append(address) or connection
    )

    assert atspi._bus_address() == "unix:abstract=/tmp/dbus-1,guid=5"

    assert opened == [session]
    switch, question = connection.asked
    assert switch.header.fields[HeaderFields.member] == "Set"
    assert switch.body == ("org.a11y.Status", "IsEnabled", ("b", True))
    assert question.header.fields[HeaderFields.member] == "GetAddress"
    assert question.header.fields[HeaderFields.destination] == "org.a11y.Bus"


def test_a_desktop_without_an_accessibility_service_says_what_to_do(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(os, "getuid", lambda: 1000, raising=False)
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/run/user/1000/bus")
    monkeypatch.setattr(atspi, "open_dbus_connection", lambda address: Connection(False))

    with pytest.raises(
        RuntimeError, match="no accessibility service. Install the package at-spi2-core"
    ):
        atspi._bus_address()


def test_atspi_marks_only_title_bar_close_buttons_as_closing_window(buses: Buses) -> None:
    app = Item(ROOT, "application", "gedit", state=states(*SHOWN), box=(100, 100, 800, 600))
    app.bus, app.pid = ":1.7", 4242
    frame = Item(
        f"{ROOT}/frame",
        "frame",
        " Files ",
        state=states("active", *SHOWN),
        box=(100, 100, 800, 600),
        inside=(100, 100, 800, 600),
    )
    title_bar = Item(
        f"{ROOT}/frame/title",
        "title bar",
        "",
        state=states(*SHOWN),
        box=(100, 100, 800, 32),
    )
    title_min = Item(
        f"{ROOT}/frame/title/min",
        "push button",
        "Minimize",
        state=states(*SHOWN),
        box=(820, 102, 24, 24),
    )
    title_close = Item(
        f"{ROOT}/frame/title/close",
        "push button",
        "Close",
        state=states(*SHOWN),
        box=(860, 102, 24, 24),
    )
    dialog_panel = Item(
        f"{ROOT}/frame/dialog",
        "panel",
        "",
        state=states(*SHOWN),
        box=(200, 200, 400, 200),
    )
    dialog_close = Item(
        f"{ROOT}/frame/dialog/close",
        "push button",
        "Close",
        state=states(*SHOWN),
        box=(500, 350, 80, 30),
    )
    title_bar.children = [title_min, title_close]
    dialog_panel.children = [dialog_close]
    frame.children = [title_bar, dialog_panel]
    app.children = [frame]
    buses.use(app)

    snapshot = atspi.AtspiSource(FakeWindows()).snapshot()

    assert [(e.name, e.closes_window) for e in snapshot.elements] == [
        ("Minimize", False),
        ("Close", True),
        ("Close", False),
    ]


def test_invoke_calls_matching_atspi_action_and_skips_menu_actions(buses: Buses) -> None:
    app = tree()
    save = next(item for item in walk(app) if item.name == "Save")
    save.actions = ["ShowMenu", "Press"]
    check = next(item for item in walk(app) if item.role == "check box")
    check.actions = ["showMenu", "Toggle"]
    sync = next(item for item in walk(app) if item.name == "Sync now")
    sync.actions = ["click"]
    buses.use(app)

    source = atspi.AtspiSource(FakeWindows())
    snapshot = source.snapshot()
    by_name = {element.name: element for element in snapshot.elements if element.role != "text"}

    assert by_name["Save"].ref.startswith("atspi:")
    assert source.invoke(by_name["Save"]) is True
    assert save.invoked == [1]
    assert save.grabbed_focus == 1

    assert source.invoke(by_name["Dark mode"]) is True
    assert check.invoked == [1]
    assert check.grabbed_focus == 1

    # Disabled controls are never invoked over AT-SPI2.
    assert source.invoke(by_name["Sync now"]) is False
    assert sync.invoked == []
    assert sync.grabbed_focus == 0


def test_invoke_falls_back_to_nactions_and_handles_modal_timeout(buses: Buses) -> None:
    app = tree()
    save = next(item for item in walk(app) if item.name == "Save")
    save.actions = ["click"]
    save.no_get_actions = True
    buses.use(app)

    source = atspi.AtspiSource(FakeWindows())
    snapshot = source.snapshot()
    save_el = next(element for element in snapshot.elements if element.name == "Save")

    assert source.invoke(save_el) is True
    assert save.invoked == [0]

    # A button that opens a modal dialog can hang DoAction; reset the bus and let proof_wait check.
    save.hangs_on_action = True
    assert source.invoke(save_el, timeout_s=0.05) is True
    assert source._bus is None


def test_set_text_and_set_value_drive_editable_fields_and_sliders_over_atspi(buses: Buses) -> None:
    app = tree()
    search = next(item for item in walk(app) if item.name == "Search")
    search.caret = 5
    user = next(item for item in walk(app) if item.path.endswith("/frame/4"))
    user.no_insert_text = True
    volume = next(item for item in walk(app) if item.name == "Volume")
    buses.use(app)

    source = atspi.AtspiSource(FakeWindows())
    snapshot = source.snapshot()
    by_name = {element.name: element for element in snapshot.elements if element.role != "text"}

    assert source.set_text(by_name["Search"], " world", replace=False) is True
    assert search.text == "hello world"

    assert source.set_text(by_name["Search"], "replaced", replace=True) is True
    assert search.text == "replaced"

    # Empty field falls back to SetTextContents when InsertText is unsupported.
    assert source.set_text(by_name["User name"], "ada", replace=False) is True
    assert user.text == "ada"

    # Slider updated in one Properties.Set call.
    assert source.set_value(by_name["Volume"], 0.8) is True
    assert volume.value == pytest.approx(0.8)


@pytest.mark.parametrize("words", [" güneşli", " İstanbul hava durumu"])
def test_inserted_text_outside_ascii_arrives_whole(buses: Buses, words: str) -> None:
    # EditableText.InsertText takes the length of the text in bytes of UTF-8.
    app = tree()
    search = next(item for item in walk(app) if item.name == "Search")
    search.caret = 5
    buses.use(app)
    source = atspi.AtspiSource(FakeWindows())
    [field] = [e for e in source.snapshot().elements if e.name == "Search" and e.role != "text"]

    assert source.set_text(field, words, replace=False) is True
    assert search.text == "hello" + words


HIDDEN = ("enabled", "sensitive", "visible")
BROWSER = Window(12, "Ankara - Wikipedia - Chromium", "chromium", 4242, (0, 0, 1920, 1080))


def _page(title: str, content: list[Item]) -> Item:
    """Chromium with one page open, as it describes it over AT-SPI."""
    app = Item(ROOT, "application", "chromium", state=states(*SHOWN), box=(0, 0, 1920, 1080))
    app.bus, app.pid = ":1.7", 4242
    frame = Item(
        f"{ROOT}/frame",
        "frame",
        f"{title} - Chromium",
        state=states("active", *SHOWN),
        box=(0, 0, 1920, 1080),
        inside=(0, 0, 1920, 1080),
    )
    document = Item(
        f"{ROOT}/frame/doc", "document web", title, state=states(*SHOWN), box=(4, 87, 1911, 988)
    )
    app.children, frame.children, document.children = [frame], [document], content
    return app


def _far_paragraphs(parent: str, count: int, top: int) -> list[Item]:
    return [
        Item(
            f"{parent}/far{n}",
            "paragraph",
            "",
            state=states(*HIDDEN),
            box=(300, top + 60 * n, 800, 40),
            text=f"Paragraph {n}",
        )
        for n in range(count)
    ]


def ankara_at_ten_notches() -> Item:
    """Ankara on Wikipedia, ten wheel notches down (the e2e notes, "A11y snapshot after scroll").

    The page wrapper is one view tall. Scrolled above the view it is VISIBLE and not SHOWING,
    while the article inside it overflows it, fills the view and is SHOWING.
    """
    root = f"{ROOT}/frame/doc/wrapper"
    wrapper = Item(root, "section", "", state=states(*HIDDEN), box=(4, -1113, 1896, 988))
    header = Item(
        f"{root}/header", "link", "Main page", state=states(*HIDDEN), box=(20, -1090, 80, 20)
    )
    article = Item(
        f"{root}/article", "section", "", state=states(*SHOWN), box=(4, -1031, 1896, 41116)
    )
    infobox = Item(
        f"{root}/article/infobox", "table", "", state=states(*SHOWN), box=(1110, 300, 420, 700)
    )
    infobox.children = [
        Item(
            f"{root}/article/infobox/1",
            "link",
            "Turkey",
            state=states(*SHOWN),
            box=(1290, 420, 60, 20),
        ),
        Item(
            f"{root}/article/infobox/2",
            "paragraph",
            "",
            state=states(*SHOWN),
            box=(1118, 872, 405, 36),
            text="Population (31 December 2025)",
        ),
        Item(
            f"{root}/article/infobox/3",
            "paragraph",
            "",
            state=states(*SHOWN),
            box=(1314, 907, 209, 68),
            text="5,910,320",
        ),
    ]
    # The rest of the 41,116 pixels of the article, below the view.
    article.children = [infobox, *_far_paragraphs(f"{root}/article", 150, 1200)]
    wrapper.children = [header, article]
    return _page("Ankara - Wikipedia", [wrapper])


def github_at_ten_notches() -> Item:
    """A GitHub repository page: its content is SHOWING where it is in view, as most pages are."""
    root = f"{ROOT}/frame/doc/main"
    main = Item(root, "section", "", state=states(*SHOWN), box=(4, 87, 1896, 3000))
    main.children = [
        Item(f"{root}/1", "link", "Releases", state=states(*SHOWN), box=(1376, 479, 101, 31)),
        Item(f"{root}/2", "link", "README", state=states(*SHOWN), box=(207, 646, 133, 40)),
        Item(
            f"{root}/3",
            "paragraph",
            "",
            state=states(*SHOWN),
            box=(207, 700, 600, 30),
            text="An agent that uses your computer",
        ),
        *_far_paragraphs(root, 40, 1200),
    ]
    return _page("mertkayacs/localdive", [main])


def _ticking() -> Any:
    """A clock that moves a millisecond each time it is read, so the budget counts answers."""
    ticks = itertools.count()
    return lambda: next(ticks) * 0.001


def _in_view(snapshot: Snapshot) -> set[tuple[str, str, tuple[int, int, int, int]]]:
    return {(e.role, e.name, e.box) for e in snapshot.elements if e.visible and e.box[1] >= 87}


def test_a_page_scrolled_past_its_wrapper_still_shows_what_is_in_view(buses: Buses) -> None:
    buses.use(ankara_at_ten_notches())

    snapshot = atspi.AtspiSource(FakeWindows(BROWSER), clock=_ticking()).snapshot()

    assert _in_view(snapshot) == {
        ("link", "Turkey", (1290, 420, 60, 20)),
        ("text", "Population (31 December 2025)", (1118, 872, 405, 36)),
        ("text", "5,910,320", (1314, 907, 209, 68)),
    }


def test_the_walk_of_a_page_in_view_is_the_same_with_the_wrapper_rule(buses: Buses) -> None:
    buses.use(github_at_ten_notches())

    snapshot = atspi.AtspiSource(FakeWindows(BROWSER), clock=_ticking()).snapshot()

    assert _in_view(snapshot) == {
        ("link", "Releases", (1376, 479, 101, 31)),
        ("link", "README", (207, 646, 133, 40)),
        ("text", "An agent that uses your computer", (207, 700, 600, 30)),
    }


ANKARA_IN_VIEW = {
    ("link", "Turkey", (1290, 420, 60, 20)),
    ("text", "Population (31 December 2025)", (1118, 872, 405, 36)),
    ("text", "5,910,320", (1314, 907, 209, 68)),
}


def test_what_is_in_view_under_a_wrapper_is_read_beside_many_hidden_parts(buses: Buses) -> None:
    page = ankara_at_ten_notches()
    document = page.children[0].children[0]
    # Sixty parts to scroll to, beside the wrapper: their pass ends before it reaches the rows.
    document.children = [*document.children, *_far_paragraphs(document.path, 60, 3000)]
    buses.use(page)

    snapshot = atspi.AtspiSource(FakeWindows(BROWSER), clock=_ticking()).snapshot()

    assert _in_view(snapshot) == ANKARA_IN_VIEW
    shown = {(e.role, e.name, e.box) for e in snapshot.elements if e.visible}
    assert shown == ANKARA_IN_VIEW  # nothing off screen is marked visible


#: The lead paragraph of Ankara over AT-SPI: each link stands in its text as one U+FFFC.
LEAD_RAW = (
    "\ufffc is the \ufffc of \ufffc. Located in the \ufffc of \ufffc, the city has a population of "
    "over 5.3 million residents, making it the second-largest city in the country."
)


def _lead_page(ranges: Any = None, wire: str = "(iiii)") -> tuple[Item, list[tuple[int, int]]]:
    lead = Item(
        f"{ROOT}/frame/doc/lead",
        "paragraph",
        "",
        state=states(*SHOWN),
        box=(338, 427, 1185, 131),
        text=LEAD_RAW,
    )
    asked: list[tuple[int, int]] = []
    if ranges is not None:

        def range_box(start: int, end: int) -> tuple[int, int, int, int]:
            asked.append((start, end))
            return ranges

        lead.range_box = range_box
        lead.range_wire = wire
    return _page("Ankara - Wikipedia", [lead]), asked


@pytest.mark.parametrize("wire", ["iiii", "(iiii)"])
def test_the_words_of_a_text_are_ringed_through_its_text_interface(buses: Buses, wire: str) -> None:
    # at-spi2-atk answers four int32 values (text-adaptor.c); a struct is read the same.
    page, asked = _lead_page(ranges=(905, 519, 231, 22), wire=wire)
    buses.use(page)
    source = atspi.AtspiSource(FakeWindows(BROWSER))
    [lead] = [e for e in source.snapshot().elements if "5.3 million" in e.name]

    box = source.text_box(lead, "5.3 million residents")

    # The offsets count each link as the one character that stands for it.
    start = LEAD_RAW.index("5.3")
    assert asked == [(start, LEAD_RAW.index("residents") + len("residents"))]
    assert box == (905, 519, 231, 22)


def test_a_text_without_range_extents_has_no_ring_of_its_words(buses: Buses) -> None:
    page, _ = _lead_page()
    buses.use(page)
    source = atspi.AtspiSource(FakeWindows(BROWSER))
    [lead] = [e for e in source.snapshot().elements if "5.3 million" in e.name]

    assert source.text_box(lead, "5.3 million residents") is None
    assert source.text_box(lead, "nine million residents") is None


def test_a_field_inside_the_web_page_is_marked_as_in_the_page(buses: Buses) -> None:
    search = Item(
        f"{ROOT}/frame/doc/search", "entry", "Search Wikipedia", state=states(*SHOWN),
        box=(340, 108, 498, 41),
    )  # fmt: skip
    page = _page("Ankara - Wikipedia", [search])
    frame = page.children[0]
    bar = Item(
        f"{ROOT}/frame/bar", "entry", "Search with Google or enter address",
        state=states(*SHOWN), box=(166, 51, 1560, 24),
    )  # fmt: skip
    frame.children = [bar, *frame.children]
    buses.use(page)

    snapshot = atspi.AtspiSource(FakeWindows(BROWSER)).snapshot()

    marked = {e.name: e.in_page for e in snapshot.elements if e.role == "textbox"}
    assert marked == {"Search Wikipedia": True, "Search with Google or enter address": False}


def test_chromium_at_the_corner_of_the_screen_is_placed_at_its_own_numbers(
    buses: Buses,
) -> None:
    """The demo desktop of 2027-01-02: Chromium's numbers are screen pixels.

    Its X11 window stands at 0, 0 with an invisible shadow, _GTK_FRAME_EXTENTS (4, 4, 0, 4), and
    its frame is that whole window in both kinds of coordinates, as GTK 4 would answer too.
    """
    text = (
        "As of 2024, the population of the Metropolitan Province was 2,330,024, of whom "
        "1,433,861 live in the three urban districts."
    )
    lead = Item(
        f"{ROOT}/frame/doc/lead",
        "paragraph",
        "",
        state=states(*SHOWN),
        box=(334, 742, 1185, 261),
        text=text,
    )
    lead.range_box = lambda start, end: (334, 778, 102, 25)
    lead.range_wire = "(iiii)"
    page = _page("Konya - Wikipedia", [lead])
    frame = page.children[0]
    frame.box = frame.inside = (0, 0, 1919, 1079)
    buses.use(page)
    window = Window(12, "Konya - Wikipedia - Chromium", "chromium", 4242, (4, 0, 1911, 1075))
    source = atspi.AtspiSource(FakeWindows(window, client=(0, 0, 1919, 1079)))

    [paragraph] = [e for e in source.snapshot().elements if "2,330,024" in e.name]

    assert paragraph.box == (334, 742, 1185, 261)
    assert source.text_box(paragraph, "2,330,024") == (334, 778, 102, 25)


def test_a_gtk_4_window_with_a_shadow_is_placed_from_its_visible_corner(buses: Buses) -> None:
    """GTK 4 gives its frame as the part that is seen, and the X11 window holds the shadow."""
    app = tree()
    frame = app.children[0]
    frame.box = frame.inside = (0, 0, 800, 600)
    for item in frame.children:
        x, y, width, height = item.box
        item.box = (x - 100, y - 100, width, height)
    buses.use(app)
    source = atspi.AtspiSource(FakeWindows(client=(80, 74, 840, 652)))

    check = next(e for e in source.snapshot().elements if e.role == "checkbox")

    assert check.box == (150, 180, 20, 20)


#: Konya's lead with Turkey as a link. Its name stops at 120 characters, in the sentence with
#: the figure: "... As of 2024, the population".
KONYA_RAW = (
    "Konya is a major city in central \ufffc, on the southwestern edge of the Central Anatolian "
    "Plateau. As of 2024, the population of the Metropolitan Province was 2,330,024, making "
    "it the sixth most populous city in the country. It has been an important city since the "
    "time of the Seljuks. The old town lies around a hill."
)
#: A paragraph whose name stops inside the figure: "... Its population was 2,330,".
DISTRICT_RAW = (
    "The district lies on the old caravan road east of the city centre and north of the wide "
    "river. Its population was 2,330,024 at the last census."
)


def _shown_text(source: atspi.AtspiSource, tmp_path: Any, monkeypatch: Any, target: str) -> Any:
    """What localdive's locate, which showing uses, answers with this reader as its source."""
    from PIL import Image

    from localdive import api
    from localdive.interfaces import Point, Shot
    from localdive.perception.windows import NoWindows

    class Screen:
        def capture(self, monitor: Any = None) -> Shot:
            return Shot(Image.new("RGB", (1920, 1080), "white"), 1, (0, 0), 1.0)

    class Eyes:
        def locate(self, shot: Shot, target: str, window: Any = None) -> Point:
            raise AssertionError(f"the eyes were asked for {target}")

    runtime = api.Runtime(
        {"action_log": str(tmp_path / "actions.jsonl"), "takeover": False},
        screen=Screen(),
        elements=source,
        windows=NoWindows("no desktop in tests"),
        grounder=Eyes(),
    )
    monkeypatch.setattr(api, "_runtime", runtime)
    return api.locate(target, texts=True)


def test_the_whole_text_of_a_paragraph_is_read_past_its_name(buses: Buses) -> None:
    lead = Item(
        f"{ROOT}/frame/doc/lead",
        "paragraph",
        "",
        state=states(*SHOWN),
        box=(334, 707, 1185, 261),
        text=KONYA_RAW,
    )
    buses.use(_page("Konya - Wikipedia", [lead]))
    source = atspi.AtspiSource(FakeWindows(BROWSER))
    [text] = [e for e in source.snapshot().elements if e.role == "text"]

    assert text.name.endswith("As of 2024, the population") and len(text.name) == 120
    assert source.text_of(text) == KONYA_RAW.replace(" \ufffc,", " ,")


@pytest.mark.parametrize(
    "raw, target, figure",
    [
        (KONYA_RAW, "the population of the Metropolitan Province", "was 2,330,024, making it"),
        (KONYA_RAW, "population", "was 2,330,024, making it"),
        (DISTRICT_RAW, "population", "Its population was 2,330,024 at the last census."),
    ],
)
def test_a_shown_text_comes_back_with_the_figure_past_its_name(
    buses: Buses, tmp_path: Any, monkeypatch: Any, raw: str, target: str, figure: str
) -> None:
    lead = Item(
        f"{ROOT}/frame/doc/lead",
        "paragraph",
        "",
        state=states(*SHOWN),
        box=(334, 707, 1185, 261),
        text=raw,
    )
    buses.use(_page("Wikipedia", [lead]))

    located = _shown_text(atspi.AtspiSource(FakeWindows(BROWSER)), tmp_path, monkeypatch, target)

    assert located["ok"], located
    assert figure in located["text"]


def test_a_shown_city_with_a_dotted_capital_comes_back_with_its_own_sentence(
    buses: Buses, tmp_path: Any, monkeypatch: Any
) -> None:
    cities = (
        "Ankara has 5.9 million people. Bursa has 3.2 million people. "
        "İstanbul has 15.7 million people."
    )
    lead = Item(
        f"{ROOT}/frame/doc/lead",
        "paragraph",
        "",
        state=states(*SHOWN),
        box=(334, 707, 1185, 100),
        text=cities,
    )
    buses.use(_page("Wikipedia", [lead]))

    located = _shown_text(
        atspi.AtspiSource(FakeWindows(BROWSER)), tmp_path, monkeypatch, "İstanbul"
    )

    assert located["ok"], located
    assert located["text"] == "İstanbul has 15.7 million people."


def test_a_text_shown_by_its_opening_words_without_their_accents_comes_back_with_them(
    buses: Buses, tmp_path: Any, monkeypatch: Any
) -> None:
    cities = "São Paulo has 11.9 million people. Rio de Janeiro has 6.2 million people."
    lead = Item(
        f"{ROOT}/frame/doc/lead",
        "paragraph",
        "",
        state=states(*SHOWN),
        box=(334, 742, 1185, 261),
        text=cities,
    )
    buses.use(_page("Wikipedia", [lead]))

    located = _shown_text(
        atspi.AtspiSource(FakeWindows(BROWSER)), tmp_path, monkeypatch, "Sao Paulo"
    )

    assert located["ok"], located
    assert located["text"] == cities


def test_a_heading_that_is_the_target_is_shown_beside_a_link_to_its_main_article(
    buses: Buses, tmp_path: Any, monkeypatch: Any
) -> None:
    heading = Item(
        f"{ROOT}/frame/doc/history",
        "heading",
        "History",
        state=states(*SHOWN),
        box=(334, 400, 400, 30),
    )
    hatnote = Item(
        f"{ROOT}/frame/doc/main",
        "link",
        "History of Konya",
        state=states(*SHOWN),
        box=(334, 440, 200, 20),
    )
    buses.use(_page("Konya - Wikipedia", [heading, hatnote]))

    located = _shown_text(atspi.AtspiSource(FakeWindows(BROWSER)), tmp_path, monkeypatch, "History")

    assert located["ok"], located
    assert (located["x"], located["y"]) == (534, 415)


def test_a_label_with_a_part_of_the_target_beside_a_near_named_link_asks_which_one(
    buses: Buses, tmp_path: Any, monkeypatch: Any
) -> None:
    paragraph = Item(
        f"{ROOT}/frame/doc/p",
        "paragraph",
        "",
        state=states(*SHOWN),
        box=(334, 742, 1185, 261),
        text=KONYA_RAW,
    )
    label = Item(
        f"{ROOT}/frame/doc/label",
        "paragraph",
        "",
        state=states(*SHOWN),
        box=(1500, 300, 120, 20),
        text="Population",
    )
    link = Item(
        f"{ROOT}/frame/doc/see",
        "link",
        "Metropolitan Province",
        state=states(*SHOWN),
        box=(20, 900, 160, 20),
    )
    buses.use(_page("Konya - Wikipedia", [paragraph, label, link]))

    located = _shown_text(
        atspi.AtspiSource(FakeWindows(BROWSER)),
        tmp_path,
        monkeypatch,
        "the population of the Metropolitan Province",
    )

    assert (located["ok"], located.get("code")) == (False, "needs_user"), located


def _ankara_beside(siblings: int, children: int = 0) -> Item:
    """Ankara at ten notches with more parts to scroll to beside its scrolled-away wrapper."""
    page = ankara_at_ten_notches()
    document = page.children[0].children[0]
    extra = _far_paragraphs(document.path, siblings, 3000)
    for item in extra if children else ():
        item.role = "section"
        item.children = _far_paragraphs(item.path, children, 3000)
    document.children = [*document.children, *extra]
    return page


@pytest.mark.parametrize("siblings, children", [(120, 0), (300, 0), (60, 20)])
def test_what_is_in_view_is_read_however_much_is_hidden_beside_it(
    buses: Buses, siblings: int, children: int
) -> None:
    buses.use(_ankara_beside(siblings, children))
    clock = _ticking()

    snapshot = atspi.AtspiSource(FakeWindows(BROWSER), clock=clock).snapshot()

    assert _in_view(snapshot) == ANKARA_IN_VIEW
    assert {(e.role, e.name, e.box) for e in snapshot.elements if e.visible} == ANKARA_IN_VIEW
    assert clock() < 1.5 + 0.1  # the walk keeps to the time of a snapshot
