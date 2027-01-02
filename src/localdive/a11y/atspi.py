"""Linux accessibility elements, read from AT-SPI over D-Bus.

The usual client library comes in system packages that an isolated install cannot see, so this
talks to the accessibility bus itself. Every control is read by a small task of its own and all
questions are under way at the same time, which makes a window cost a few round trips.
"""

from __future__ import annotations

import heapq
import itertools
import math
import os
import re
import time
from collections import deque
from collections.abc import Callable, Generator, Iterator
from dataclasses import dataclass
from threading import Lock
from typing import Any

from jeepney import DBusAddress, HeaderFields, Message, MessageType, new_method_call
from jeepney.io.blocking import open_dbus_connection

from localdive.a11y.base import (
    ANYWHERE,
    ATSPI_ROLES,
    Box,
    Node,
    TreeSource,
    clean_name,
    clip,
    flatten,
    is_title_bar_role,
    normalize_role,
)
from localdive.a11y.types import Element
from localdive.perception.windows import Window

_ACCESSIBLE = "org.a11y.atspi.Accessible"
_ACTION = "org.a11y.atspi.Action"
_COMPONENT = "org.a11y.atspi.Component"
_EDITABLE_TEXT = "org.a11y.atspi.EditableText"
_TEXT = "org.a11y.atspi.Text"
_VALUE = "org.a11y.atspi.Value"
_SCREEN, _WINDOW = 0, 1
_LABELLED_BY = 2
_HANDLE_LIMIT = 2048
_CLICK_ACTIONS = ("click", "press", "activate", "toggle", "jump", "open", "select", "check")
_TOGGLE_ACTIONS = ("toggle", "click", "press", "check", "activate")
_FOCUS_ON_INVOKE = {"button", "checkbox", "radio", "switch", "tab"}

# Numbers of AtspiStateType.
_ACTIVE, _CHECKED, _EDITABLE, _ENABLED, _EXPANDABLE, _EXPANDED = 1, 4, 7, 8, 9, 10
_FOCUSABLE, _FOCUSED, _PRESSED, _SELECTABLE, _SELECTED = 11, 12, 20, 22, 23
_SENSITIVE, _SHOWING, _VISIBLE, _INDETERMINATE = 24, 25, 30, 32
_CHECKABLE, _HAS_POPUP = 41, 42

_FIELDS = {"textbox", "combobox", "slider"}
_CHECKED_ROLES = {"checkbox", "radio", "switch"}
_SELECTED_ROLES = {"tab", "listitem", "treeitem"}
#: Menus and lists that are open in a window of their own.
_POPUPS = {"window", "popup menu", "menu"}
_PAGES = {"document web", "document frame"}
#: A list with more rows than this is read only where it can be seen.
_MANY = 3000
#: Time for what is out of sight.
_HIDDEN_S = 0.3
#: Questions about what is out of sight that may wait for an answer at once. When the time
#: is over, the app still answers those that were sent before it hears anything new, so this
#: keeps the time for what is in view its own.
_OWED = 50
_LONGEST_TEXT = 1000

#: A task yields questions and is continued with the answers, None for each that failed.
_Task = Generator[list[Message], Any, None]


@dataclass(eq=False)
class _Object(Node):
    """One accessible object: its address on the bus and what it answered."""

    bus: str = ""
    path: str = ""
    states: int = 0
    kind: str = ""
    role: str = "other"
    name: str = ""
    description: str = ""
    value: str | None = None
    box: Box = (0, 0, 0, 0)
    #: Inside a web document, which the browser's own toolbar is not.
    in_page: bool = False

    def ask(
        self, method: str, signature: str | None = None, *body: Any, of: str = _ACCESSIBLE
    ) -> Message:
        return new_method_call(DBusAddress(self.path, self.bus, of), method, signature, body)

    def get(self, name: str, of: str = _ACCESSIBLE) -> Message:
        return self.ask("Get", "ss", of, name, of="org.freedesktop.DBus.Properties")

    def set(self, name: str, signature: str, value: Any, of: str = _ACCESSIBLE) -> Message:
        return self.ask(
            "Set",
            "ssv",
            of,
            name,
            (signature, value),
            of="org.freedesktop.DBus.Properties",
        )

    def extents(self, coordinates: int) -> Message:
        return self.ask("GetExtents", "u", coordinates, of=_COMPONENT)

    def has(self, *states: int) -> bool:
        return any(self.states >> state & 1 for state in states)

    def finish(
        self,
        place: Callable[[Box], Box],
        register: Callable[[str, str], str] | None = None,
    ) -> None:
        """Put the answers together, with all places in the units of the mouse."""
        checkable = self.role in _CHECKED_ROLES or self.has(_CHECKABLE)
        checkable = checkable or self.kind == "toggle button"
        ref = (
            register(self.bus, self.path)
            if register is not None and self.bus and self.path
            else ""
        )
        self.element = Element(
            id=0,
            role=self.role,
            name=self.name,
            value=self.value,
            box=place(self.box),
            enabled=self.has(_ENABLED, _SENSITIVE),
            focused=self.has(_FOCUSED),
            checked=self.has(_CHECKED, _PRESSED)
            if checkable and not self.has(_INDETERMINATE)
            else None,
            selected=self.has(_SELECTED) if self.role in _SELECTED_ROLES else None,
            expanded=self.has(_EXPANDED) if self.has(_EXPANDABLE) else None,
            description=self.description,
            visible=self.has(_SHOWING),
            ref=ref,
            in_page=self.in_page,
        )
        self.area = place(self.area)
        self.piece = self.kind == "static"
        for child in self.children:
            child.finish(place, register)


@dataclass
class _Round:
    """The questions a task waits for."""

    task: _Task
    answers: list[Any]
    open: int
    rank: int = 0


class _Bus:
    """A D-Bus connection on which many small tasks run at the same time."""

    def __init__(self, address: str, clock: Callable[[], float]) -> None:
        self._connection = open_dbus_connection(address)
        self._clock = clock
        #: Tasks that can go on, lowest rank first, then in the order they became ready.
        self._ready: list[tuple[int, int, _Task, list[Any] | None]] = []
        self._order = itertools.count()
        #: Questions of a round that are not sent yet.
        self._unsent: deque[tuple[_Round, int, Message]] = deque()
        #: Set when an answer did not come in time during the last look.
        self.late = False

    def start(self, task: _Task, rank: int = 0) -> None:
        heapq.heappush(self._ready, (rank, next(self._order), task, None))

    def ask(self, questions: list[Message], deadline: float) -> list[Any]:
        """Return the answers, None for each that failed or came too late."""
        answers: list[Any] = [None] * len(questions)

        def task() -> _Task:
            answers[:] = yield questions

        self.start(task())
        self.run(deadline)
        return answers

    def run(self, deadline: float, owed: int | None = None) -> bool:
        """Run all tasks to their end. Return False when the time was over before.

        With owed, no more questions than that wait for an answer at once, and the tasks of
        the lowest rank ask first: the app answers in order, so a question asked now waits
        behind no more than those.
        """
        waiting: dict[int, tuple[_Round, int, bool]] = {}
        while True:
            self._connection.sock.sendall(b"".join(self._continue(waiting, owed)))
            if not waiting:
                return True
            left = deadline - self._clock()
            if left <= 0:
                return self._stop()
            try:
                reply = self._connection.receive(timeout=left)
            except TimeoutError:
                return self._stop()
            # Signals and answers to an older look that ran out of time are nobody's.
            found = waiting.pop(reply.header.fields.get(HeaderFields.reply_serial, 0), None)
            if found is None:
                continue
            round_, index, is_property = found
            if reply.header.message_type is MessageType.method_return:
                if not reply.body:
                    round_.answers[index] = True
                elif is_property:
                    round_.answers[index] = reply.body[0][1]
                elif len(reply.body) > 1:
                    # GetRangeExtents answers x, y, width and height each on its own.
                    round_.answers[index] = reply.body
                else:
                    round_.answers[index] = reply.body[0]
            round_.open -= 1
            if not round_.open:
                self._go_on(round_.rank, round_.task, round_.answers)

    def _go_on(self, rank: int, task: _Task, answers: list[Any]) -> None:
        heapq.heappush(self._ready, (rank, next(self._order), task, answers))

    def _stop(self) -> bool:
        """The time is over: what was not asked yet is not asked."""
        self.late = True
        self._ready.clear()
        self._unsent.clear()
        return False

    def _continue(
        self, waiting: dict[int, tuple[_Round, int, bool]], owed: int | None
    ) -> Iterator[bytes]:
        while owed is None or len(waiting) < owed:
            if not self._unsent:
                if not self._ready:
                    return
                rank, _, task, answers = heapq.heappop(self._ready)
                try:
                    questions = task.send(answers)
                except StopIteration:
                    continue
                if not questions:
                    self._go_on(rank, task, [])
                    continue
                round_ = _Round(task, [None] * len(questions), len(questions), rank)
                self._unsent.extend((round_, index, asked) for index, asked in enumerate(questions))
            round_, index, question = self._unsent.popleft()
            serial = next(self._connection.outgoing_serial)
            is_property = question.header.fields[HeaderFields.member] == "Get"
            waiting[serial] = round_, index, is_property
            yield question.serialise(serial)


class _Look:
    """One look at a window and at the menus it has open."""

    def __init__(
        self,
        bus: _Bus,
        clock: Callable[[], float],
        deadline: float,
        register: Callable[[str, str], str] | None = None,
    ) -> None:
        self._bus, self._clock, self._deadline = bus, clock, deadline
        self._register = register
        self._seconds = f"{max(0.0, deadline - clock()):.1f}"
        self._coordinates = _SCREEN
        self._registry: list[_Object] | None = []
        #: Whether the app was found on the bus by its process number or by its title.
        self._found = False
        self._hidden: list[tuple[int, _Object, Box, tuple[int, int], bool, bool]] = []
        #: Parts in view found inside hidden ones: they are read after those, in a moment of
        #: their own, so the parts to scroll to beside them cannot use up the time first.
        self._shown: list[_Task] = []
        self._empty: list[tuple[_Object, Box, tuple[int, int]]] = []

    def read(self, window: Window, client: Box) -> tuple[list[Element], str]:
        self._bus.late = False
        roots = self._roots(window)
        if not roots:
            return [], self._why(window)
        place = self._places(roots[0], window, client)
        for root in roots:
            self._bus.start(self._visit(root, ANYWHERE))
        complete = self._bus.run(self._deadline)
        while self._empty and self._clock() < self._deadline:
            # A browser starts to describe its page when somebody asks for the first time.
            time.sleep(0.1)
            pages, self._empty = self._empty, []
            for node, area, shift in pages:
                self._bus.start(self._visit(node, area, shift=shift))
            complete = self._bus.run(self._deadline) and complete
        self._read_hidden()
        for root in roots:
            root.finish(place, self._register)
        # A menu that is open lies on top, so it comes first.
        found = [element for root in (*roots[1:], roots[0]) for element in flatten(root)]
        if self._empty:
            return found, "the page shows no controls yet"
        return found, "" if complete else "the app answered slowly, some controls are missing"

    def _why(self, window: Window) -> str:
        """Say why nothing could be read, and what to do."""
        if self._registry is None:
            return (
                f"The accessibility service of the desktop did not answer in {self._seconds} "
                "seconds. Log out and in again, then try once more."
            )
        if self._found and self._bus.late:
            return (
                f"{window.app or 'This app'} did not answer in {self._seconds} seconds. "
                "It may be busy; look again when it responds."
            )
        return (
            "This app does not show its controls to the accessibility service. Apps that "
            "were open before localdive may do so after a restart."
        )

    def _read_hidden(self) -> None:
        """Read what has to be scrolled into view, nearest first, as far as a moment allows."""
        self._hidden.sort(key=lambda found: found[0])
        deadline = min(self._deadline, self._clock() + _HIDDEN_S)
        for start in range(0, len(self._hidden), 50):
            batch = self._hidden[start : start + 50]
            for rank, (_, node, area, shift, page, in_focusable_list) in enumerate(batch, start):
                visit = self._visit(
                    node,
                    area,
                    hidden=True,
                    shift=shift,
                    page=page,
                    rank=rank,
                    in_focusable_list=in_focusable_list,
                )
                self._bus.start(visit, rank)
            if not self._bus.run(deadline, _OWED):
                break
        shown, self._shown = self._shown, []
        for visit in shown:
            self._bus.start(visit)
        if shown:
            self._bus.run(min(self._deadline, self._clock() + _HIDDEN_S))

    def _roots(self, window: Window) -> list[_Object]:
        """Return the window, then the menus and lists that are open in windows of their own."""
        registry = _Object(bus="org.a11y.atspi.Registry", path="/org/a11y/atspi/accessible/root")
        daemon = _Object(bus="org.freedesktop.DBus", path="/org/freedesktop/DBus")
        apps = self._children([registry], self._deadline)
        if apps is None:
            self._registry = None
            return []
        pids = self._bus.ask(
            [
                daemon.ask("GetConnectionUnixProcessID", "s", app.bus, of="org.freedesktop.DBus")
                for app in apps
            ],
            self._deadline,
        )
        title = clean_name(window.title)
        own = [app for app, pid in zip(apps, pids, strict=True) if pid == window.pid]
        if own:
            self._found = True
            tops = self._tops(own, self._deadline)
        else:
            # A sandbox hides the process number, then the title tells. An app that hangs
            # must not use up the time of the others.
            for app in apps:
                self._bus.late = False
                tops = self._tops([app], min(self._deadline, self._clock() + 0.2))
                if title and any(top.name == title for top in tops):
                    self._found = True
                    break
            else:
                return []
        popups = [top for top in tops if top.kind in _POPUPS]
        windows = [top for top in tops if top.kind not in _POPUPS]
        windows.sort(
            key=lambda top: (
                top.name != title,
                math.dist(top.box, window.box),
                not top.has(_ACTIVE),
            )
        )
        return windows[:1] + popups if windows else []

    def _children(self, nodes: list[_Object], deadline: float) -> list[_Object] | None:
        lists = self._bus.ask([node.ask("GetChildren") for node in nodes], deadline)
        if not any(found is not None for found in lists):
            return None
        return _objects([address for found in lists for address in found or ()])

    def _tops(self, apps: list[_Object], deadline: float) -> list[_Object]:
        """Return the windows of the apps that are on the screen."""
        tops = self._children(apps, deadline) or []
        questions = [
            question
            for top in tops
            for question in (
                top.ask("GetState"),
                top.ask("GetRoleName"),
                top.get("Name"),
                top.extents(_SCREEN),
                # Chromium builds its tree when somebody asks for this.
                top.ask("GetAttributes"),
            )
        ]
        answers = self._bus.ask(questions, deadline)
        for index, top in enumerate(tops):
            states, kind, name, box, _ = answers[5 * index : 5 * index + 5]
            top.states, top.kind, top.name = _bits(states), kind or "", clean_name(name)
            top.box = box or top.box
        return [top for top in tops if top.has(_SHOWING)]

    def _places(self, main: _Object, window: Window, client: Box) -> Callable[[Box], Box]:
        """Find out how the app counts: most in pixels, some in larger units or from the window."""
        [inside] = self._bus.ask([main.extents(_WINDOW)], self._deadline)
        left, top = 0, 0
        origin = window.box
        if main.box[:2] == (0, 0):
            # GTK 4 does not know where its window is and calls every place on the screen 0, 0.
            self._coordinates = _WINDOW
            if tuple(main.box) == client:
                # Chromium at the corner of the screen: its frame is the whole X11 window, with
                # the shadow it draws, and it counts from there. GTK 4 gives the part that is seen.
                origin = client
        elif inside:
            client_left, client_top = main.box[0] - inside[0], main.box[1] - inside[1]
            # Firefox leaves the shadow out of its frame; pick whichever box fits it best.
            if (
                client != window.box
                and main.box[2]
                and main.box[3]
                and _fit(window.box, main.box, main.box[0], main.box[1])
                <= _fit(client, main.box, client_left, client_top)
            ):
                left, top = main.box[0], main.box[1]
            else:
                left, top = client_left, client_top
                origin = client
        scale = origin[2] / main.box[2] if main.box[2] else 1.0
        quarters = round(scale * 4) / 4
        # The window may count its title bar and border, which the client area leaves out.
        scale = quarters if quarters and abs(scale / quarters - 1) < 0.03 else scale
        if scale == 1 and self._coordinates == _SCREEN:
            return lambda box: box
        return lambda box: (
            round(origin[0] + scale * (box[0] - left)),
            round(origin[1] + scale * (box[1] - top)),
            round(scale * box[2]),
            round(scale * box[3]),
        )

    def _visit(
        self,
        node: _Object,
        area: Box,
        *,
        page: bool = False,
        popup: bool = False,
        hidden: bool = False,
        title_bar: bool = False,
        shift: tuple[int, int] = (0, 0),
        rank: int = 0,
        in_focusable_list: bool = False,
    ) -> _Task:
        """Read one object and start a task for each child. area is where it can be seen.

        rank orders the parts out of sight: those nearest to what is shown are read first.
        """
        if not node.states:
            yield from _states([node])
        kind, box, count = yield [
            node.ask("GetRoleName"),
            node.extents(self._coordinates),
            node.get("ChildCount"),
        ]
        if box and shift != (0, 0):
            # Inside an embedded area that reports an old window place, every box is
            # corrected before it is cut to the area where it can be seen.
            box = (box[0] + shift[0], box[1] + shift[1], box[2], box[3])
        node.kind, node.box, node.area = kind or "", box or node.box, area
        node.in_title_bar = title_bar
        node.in_page = page
        if hidden and (min(node.box) < ANYWHERE[0] or clip(node.box, area) == node.box):
            # Closed menus have no place, and what is in sight but not shown is on another page.
            return
        role = normalize_role(kind, ATSPI_ROLES)
        # Pages and toolbars are full of cells and pictures that cannot be used.
        # A named row directly in a focusable list outside a web page is the
        # exception: KDE System Settings marks only the list focusable, so its
        # sidebar entries would otherwise never be listed. Unnamed rows are
        # still dropped later, and cells and icons keep the old rule.
        sidebar_row = in_focusable_list and not page and kind in {"list item", "listitem"}
        if role == "listitem" and not sidebar_row and not node.has(_SELECTABLE, _FOCUSABLE):
            role = "other"
        if self._coordinates == _WINDOW and (kind == "menu" or popup and role == "other"):
            # GTK 4 gives wrong places for what is open in a popup.
            return
        node.role = role
        if role == "other" and min(node.box[2:]) > 0 and (not page or kind == "scroll pane"):
            # On a web page a part may lie outside the one it belongs to.
            area = clip(node.box, area)
        elif role in {"menuitem", "combobox"} or node.has(_HAS_POPUP):
            area = ANYWHERE
        if kind in _PAGES and not page:
            page = True
            if count == 0:
                self._empty.append((node, node.area, shift))
        if count is None or count > 0:
            if (count or 0) > _MANY:
                addresses = yield from self._seen_rows(node, area, shift)
            else:
                [addresses] = yield [node.ask("GetChildren")]
            node.children = _objects(addresses)
            yield from _states(node.children)
            shown = [index for index, child in enumerate(node.children) if child.has(_SHOWING)]
            child_shift = shift
            if (
                shift == (0, 0)
                and self._coordinates == _SCREEN
                and role == "other"
                and not page
                and shown
            ):
                # A Qt Quick area embedded in a Qt Widgets window, as in KDE System
                # Settings, still reports the window place from before the last move.
                # The sign is at the point where the area starts: this container tells
                # screen and window places apart, but its first child answers the same
                # box both ways. That child starts at this container's corner, so the
                # difference of the corners corrects everything below it. The other
                # children of this container, like a separator at its edge, get the
                # same correction. Only containers are asked, and only about their
                # first showing child, so a large window is not asked twice over.
                first = node.children[shown[0]]
                own_window, first_kind, first_screen, first_window = yield [
                    node.extents(_WINDOW),
                    first.ask("GetRoleName"),
                    first.extents(_SCREEN),
                    first.extents(_WINDOW),
                ]
                if (
                    own_window
                    and min(node.box[2:]) > 0
                    and min(own_window[2:]) > 0
                    and node.box[:2] != own_window[:2]
                    and first_screen
                    and first_screen == first_window
                    and min(first_screen[2:]) > 0
                    and normalize_role(first_kind, ATSPI_ROLES) == "other"
                ):
                    child_shift = (
                        node.box[0] - first_screen[0],
                        node.box[1] - first_screen[1],
                    )
            child_title_bar = title_bar or is_title_bar_role(kind)
            child_in_focusable_list = kind == "list" and node.has(_FOCUSABLE)
            for index, child in enumerate(node.children):
                if child.has(_SHOWING) or hidden:
                    popups = node.has(_HAS_POPUP)
                    visit = self._visit(
                        child,
                        area,
                        page=page,
                        popup=popups,
                        # A part in view is read as shown, even inside one that is not:
                        # a page wrapper scrolled above the view holds the whole article.
                        hidden=hidden and not child.has(_SHOWING),
                        title_bar=child_title_bar,
                        shift=child_shift,
                        rank=rank,
                        in_focusable_list=child_in_focusable_list,
                    )
                    if hidden and child.has(_SHOWING):
                        self._shown.append(visit)
                    else:
                        self._bus.start(visit, rank)
                elif child.has(_VISIBLE):
                    far = min((abs(index - other) for other in shown), default=index)
                    self._hidden.append(
                        (far, child, area, child_shift, page, child_in_focusable_list)
                    )
        if role != "other" or node.has(_FOCUSED):
            yield from _describe(node)
        elif page:
            # Text between other things belongs to the part of the page it stands in.
            text = yield from _text(node)
            node.name = clean_name((text or "").replace("\ufffc", " "))
            node.role = "text" if node.name else "other"

    def _seen_rows(
        self, node: _Object, area: Box, shift: tuple[int, int] = (0, 0)
    ) -> Generator[list[Message], Any, list[tuple[str, str]]]:
        """Return the rows of a very long list that are on the screen."""
        x, y, width, height = clip(node.box, area)
        # The app is asked in the places it reports, so a correction is taken back off.
        points = [
            (x + width * part // 6 - shift[0], y + down - shift[1])
            for part in (1, 3, 5)
            for down in range(6, height, 12)
        ]
        if not points:
            return []
        found = yield [
            node.ask("GetAccessibleAtPoint", "iiu", *point, self._coordinates, of=_COMPONENT)
            for point in points
        ]
        rows = dict.fromkeys(address for address in found if address)
        return [
            address for address in rows if address[1] not in (node.path, "/org/a11y/atspi/null")
        ]


def _objects(addresses: list[tuple[str, str]] | None) -> list[_Object]:
    return [_Object(bus=bus, path=path) for bus, path in addresses or ()]


def _states(nodes: list[_Object]) -> _Task:
    answers = yield [node.ask("GetState") for node in nodes]
    for node, states in zip(nodes, answers, strict=True):
        node.states = _bits(states)


def _text(node: _Object) -> Generator[list[Message], Any, str | None]:
    """Return the text of a field or a part of a page. Firefox wants to be asked for no more."""
    [length] = yield [node.get("CharacterCount", _TEXT)]
    if not length:
        return None if length is None else ""
    [text] = yield [node.ask("GetText", "ii", 0, min(length, _LONGEST_TEXT), of=_TEXT)]
    return None if text is None else str(text)


#: A word of a text: letters and digits. U+FFFC, which stands for a link, is none.
_WORD = re.compile(r"[^\W_]+")


def _run(text: str, wanted: list[str]) -> tuple[int, int] | None:
    """The offsets from the first to the last of the wanted words, where they stand in a row."""
    words = list(_WORD.finditer(text))
    for at in range(len(words) - len(wanted) + 1):
        if [word.group().casefold() for word in words[at : at + len(wanted)]] == wanted:
            return words[at].start(), words[at + len(wanted) - 1].end()
    return None


def _whole_text(bus: Any, node: _Object, deadline: float) -> str | None:
    """The text of a node through its Text interface, up to 1000 characters."""
    [length] = bus.ask([node.get("CharacterCount", _TEXT)], deadline)
    if not isinstance(length, int) or length <= 0:
        return None
    [text] = bus.ask([node.ask("GetText", "ii", 0, min(length, _LONGEST_TEXT), of=_TEXT)], deadline)
    return str(text or "")


def _part_of(box: Box, own: Any, part: Any) -> Box | None:
    """part of a text in the units of its box. own is the text's box as the app gives it."""
    if not (isinstance(own, (list, tuple)) and isinstance(part, (list, tuple))):
        return None
    if min(own[2], own[3], part[2], part[3]) <= 0:
        return None
    # Whatever the app's coordinates, the words keep their place and size inside the text.
    x, y = box[2] / own[2], box[3] / own[3]
    ring = (
        box[0] + round((part[0] - own[0]) * x),
        box[1] + round((part[1] - own[1]) * y),
        max(1, round(part[2] * x)),
        max(1, round(part[3] * y)),
    )
    return ring if clip(ring, box) == ring else None


def _describe(node: _Object) -> _Task:
    """Ask for the name, the value and what the control says about itself."""
    name, description = yield [node.get("Name"), node.get("Description")]
    node.name, node.description = clean_name(name), clean_name(description)
    if node.role == "combobox" and not node.has(_EDITABLE):
        # The name of a list is the row it shows, its label stands beside it.
        node.value, node.name = node.name or None, ""
    elif node.role in {"textbox", "combobox"} and node.kind != "password text":
        node.value = yield from _text(node)
    elif node.role == "slider":
        [number] = yield [node.get("CurrentValue", "org.a11y.atspi.Value")]
        node.value = None if number is None else f"{number:g}"
    if node.role in _FIELDS and not node.name:
        relations, attributes = yield [node.ask("GetRelationSet"), node.ask("GetAttributes")]
        targets = [t for kind, found in relations or () if kind == _LABELLED_BY for t in found]
        labels = yield [target.get("Name") for target in _objects(targets)]
        label = clean_name(" ".join(filter(None, labels))).rstrip(" :*")
        hints = attributes or {}
        hint = hints.get("placeholder-text") or hints.get("placeholder")
        node.name = label or clean_name(hint) or node.description


def _bits(states: list[int] | None) -> int:
    return sum(part << 32 * index for index, part in enumerate(states or ()))


def _fit(origin: Box, frame: Box, left: int, top: int) -> float:
    """Return how far a uniformly scaled frame misses a window box in x, y and height."""
    scale = origin[2] / frame[2]
    return (
        abs(scale * left - origin[0])
        + abs(scale * top - origin[1])
        + abs(scale * frame[3] - origin[3])
    )


def _choose_action(names: list[str], role: str) -> int | None:
    """Pick the primary AT-SPI2 Action index for a control, avoiding secondary/menu actions."""
    normalized = [name.strip().lower() for name in names]
    preferred = _TOGGLE_ACTIONS if role in _CHECKED_ROLES else _CLICK_ACTIONS
    for wanted in preferred:
        for index, name in enumerate(normalized):
            if name == wanted:
                return index
    return None


class AtspiSource(TreeSource):
    """Read a window and its open menus, and invoke controls directly over AT-SPI2."""

    name = "atspi"

    def __init__(self, windows: Any = None, *, clock: Callable[[], float] = time.monotonic) -> None:
        super().__init__(windows, clock=clock)
        self._lock = Lock()
        self._bus: _Bus | None = None
        self._handles: dict[str, tuple[str, str]] = {}
        self._by_address: dict[tuple[str, str], str] = {}
        self._next_handle = itertools.count(1)

    def _register(self, bus: str, path: str) -> str:
        address = (bus, path)
        existing = self._by_address.get(address)
        if existing is not None:
            return existing
        ref = f"atspi:{next(self._next_handle)}"
        self._handles[ref] = address
        self._by_address[address] = ref
        while len(self._handles) > _HANDLE_LIMIT:
            oldest_ref, oldest_addr = next(iter(self._handles.items()))
            self._handles.pop(oldest_ref, None)
            self._by_address.pop(oldest_addr, None)
        return ref

    def _resolve(self, element: Element) -> _Object | None:
        if not element.ref or not element.enabled:
            return None
        address = self._handles.get(element.ref)
        if address is None:
            return None
        bus, path = address
        return _Object(bus=bus, path=path)

    def _connected(self) -> _Bus:
        self._bus = self._bus or _Bus(_bus_address(), self._clock)
        return self._bus

    def _action_names(self, bus: _Bus, node: _Object, deadline: float) -> list[str]:
        [actions] = bus.ask([node.ask("GetActions", of=_ACTION)], deadline)
        if isinstance(actions, list) and actions:
            return [str(entry[0]) for entry in actions if entry]
        [count] = bus.ask([node.get("NActions", _ACTION)], deadline)
        if not isinstance(count, int) or count <= 0:
            return []
        names = bus.ask(
            [node.ask("GetName", "i", index, of=_ACTION) for index in range(min(count, 16))],
            deadline,
        )
        return [str(name or "") for name in names]

    def read(self, window: Window, deadline: float) -> tuple[list[Element], str]:
        with self._lock:
            try:
                bus = self._connected()
                look = _Look(bus, self._clock, deadline, self._register)
                return look.read(window, self._windows.client_box(window))
            except Exception:
                # The service may have been started again. The next look connects anew.
                self._bus = None
                raise

    def invoke(self, element: Element, *, timeout_s: float = 1.0) -> bool:
        """Invoke a control directly via org.a11y.atspi.Action.DoAction."""
        with self._lock:
            node = self._resolve(element)
            if node is None:
                return False
            deadline = self._clock() + timeout_s
            try:
                bus = self._connected()
                bus.late = False
                names = self._action_names(bus, node, deadline)
                index = _choose_action(names, element.role)
                if index is None:
                    return False
                if element.role in _FOCUS_ON_INVOKE and not element.focused:
                    # Match mouse clicks on focusable controls (e.g. GTK3 buttons) so visual focus
                    # moves cleanly; non-focusable widgets return False and leave focus untouched.
                    bus.ask([node.ask("GrabFocus", of=_COMPONENT)], deadline)
                bus.late = False
                # Give DoAction a dedicated slice even if GetActions used part of the budget.
                action_deadline = max(deadline, self._clock() + min(timeout_s, 0.5))
                [done] = bus.ask([node.ask("DoAction", "i", index, of=_ACTION)], action_deadline)
                if done is True:
                    return True
                if bus.late:
                    # A button that opens a modal dialog can block DoAction until the dialog closes.
                    # Reset the bus so a late reply never confuses future reads, and let proof_wait
                    # verify whether the modal or screen changed.
                    self._bus = None
                    return True
                return False
            except Exception:
                self._bus = None
                return False

    def set_text(
        self,
        element: Element,
        text: str,
        *,
        replace: bool = True,
        timeout_s: float = 1.0,
    ) -> bool:
        """Write text directly via org.a11y.atspi.EditableText."""
        with self._lock:
            node = self._resolve(element)
            if node is None:
                return False
            deadline = self._clock() + timeout_s
            try:
                bus = self._connected()
                bus.late = False
                if replace:
                    [done] = bus.ask(
                        [node.ask("SetTextContents", "s", text, of=_EDITABLE_TEXT)], deadline
                    )
                    return bool(done)
                caret, count = bus.ask(
                    [node.get("CaretOffset", _TEXT), node.get("CharacterCount", _TEXT)],
                    deadline,
                )
                pos = (
                    caret
                    if isinstance(caret, int) and caret >= 0
                    else (count if isinstance(count, int) and count >= 0 else 0)
                )
                # AT-SPI reads the length in bytes of UTF-8: GTK3 cuts text sent by characters.
                size = len(text.encode("utf-8"))
                [done] = bus.ask(
                    [node.ask("InsertText", "isi", pos, text, size, of=_EDITABLE_TEXT)],
                    deadline,
                )
                if done is True:
                    return True
                if count == 0:
                    [done] = bus.ask(
                        [node.ask("SetTextContents", "s", text, of=_EDITABLE_TEXT)], deadline
                    )
                    return bool(done)
                return False
            except Exception:
                self._bus = None
                return False

    def text_box(self, element: Element, words: str, *, timeout_s: float = 0.5) -> Box | None:
        """Where the words are inside a text, in the units of its box, from its Text interface.

        A link stands in the text as one U+FFFC, and the offsets count it as one character.
        None when the app cannot say: the text is then ringed whole.
        """
        wanted = [word.casefold() for word in _WORD.findall(words)]
        with self._lock:
            node = self._resolve(element)
            if node is None or not wanted:
                return None
            deadline = self._clock() + timeout_s
            try:
                bus = self._connected()
                text = _whole_text(bus, node, deadline)
                span = _run(text, wanted) if text is not None else None
                if span is None:
                    return None
                own, part = bus.ask(
                    [
                        node.extents(_SCREEN),
                        node.ask("GetRangeExtents", "iiu", *span, _SCREEN, of=_TEXT),
                    ],
                    deadline,
                )
            except Exception:
                self._bus = None
                return None
        return _part_of(element.box, own, part)

    def text_of(self, element: Element, *, timeout_s: float = 0.5) -> str | None:
        """The whole text of a text, up to 1000 characters, with a space for each link.

        Its name stops at 120 characters, which can fall inside a figure. None when the app
        cannot say.
        """
        with self._lock:
            node = self._resolve(element)
            if node is None:
                return None
            try:
                text = _whole_text(self._connected(), node, self._clock() + timeout_s)
            except Exception:
                self._bus = None
                return None
        return re.sub(r"\s+", " ", (text or "").replace("\ufffc", " ")).strip() or None

    def set_value(self, element: Element, value: float, *, timeout_s: float = 1.0) -> bool:
        """Set a slider or numeric control directly via org.a11y.atspi.Value.CurrentValue."""
        with self._lock:
            node = self._resolve(element)
            if node is None:
                return False
            deadline = self._clock() + timeout_s
            try:
                bus = self._connected()
                bus.late = False
                [done] = bus.ask([node.set("CurrentValue", "d", float(value), of=_VALUE)], deadline)
                return bool(done)
            except Exception:
                self._bus = None
                return False


def _bus_address() -> str:
    """Switch accessibility on, as a screen reader does, and return the address of its bus."""
    folder = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    session = os.environ.get("DBUS_SESSION_BUS_ADDRESS") or f"unix:path={folder}/bus"
    service = DBusAddress("/org/a11y/bus", "org.a11y.Bus", "org.a11y.Bus")
    with open_dbus_connection(session) as connection:
        switch = new_method_call(
            service.with_interface("org.freedesktop.DBus.Properties"),
            "Set",
            "ssv",
            ("org.a11y.Status", "IsEnabled", ("b", True)),
        )
        connection.send_and_get_reply(switch, timeout=2)
        reply = connection.send_and_get_reply(new_method_call(service, "GetAddress"), timeout=2)
    if reply.header.message_type is not MessageType.method_return:
        raise RuntimeError(
            "this desktop has no accessibility service. Install the package at-spi2-core and log "
            "in again"
        )
    return str(reply.body[0])
