"""Look at the desktop and find what a command names.

A control is looked for by its exact name, then by the eyes, then by a close name.
"""

import hashlib
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import partial
from typing import Any, Literal

from localdive import ledger
from localdive.a11y.types import NAME_CHARS, Element, ElementSource, Snapshot
from localdive.agent.cache import RadixCache
from localdive.agent.result import CommandFailed
from localdive.agent.scene import (
    Box,
    Place,
    Scene,
    center,
    changed,
    control_at,
    desktop_box,
    dirty_box,
    distance,
    holds,
    moving_area,
)
from localdive.agent.targets import (
    CONTROLS,
    ROLES,
    Reading,
    called,
    clean,
    close,
    ends_with_kind,
    exact,
    fold,
    nearest_names,
    normal,
    place_of,
    readings,
    sides,
    split_kind,
    window_named,
)
from localdive.events import EventBus
from localdive.grounding.ensemble import EnsembleGrounder
from localdive.grounding.grounder import VLMLocator
from localdive.interfaces import Bar, Grounder, ModelError, Screen, Shot
from localdive.perception.change import difference, wait_until_still
from localdive.perception.screen import capture_place
from localdive.perception.windows import Window, WindowSource
from localdive.safety.killswitch import KillSwitch
from localdive.safety.policy import press_risk

How = Literal["", "accessibility", "eyes", "keyboard", "system"]

_LOOKS = 3
_AGAIN_S = 1.0
#: The ring of localdive covers a whole monitor and lets every click through. Its bar does not.
_RING_SIZE = 600_000


@dataclass(frozen=True)
class Spot:
    """A control that was found: where it is, what it is called and what found it."""

    place: Place
    name: str
    how: How
    element: Element | None = None
    #: What to ring when it is a part of the element, such as a few words of a paragraph.
    ring: Box | None = None
    #: For a text, the sentence with the words and the next one, for the model to read.
    passage: str = ""

    @property
    def role(self) -> str:
        return self.element.role if self.element else ""

    @property
    def box(self) -> Box | None:
        return self.element.box if self.element else None


class Finder:
    def __init__(
        self,
        screen: Screen,
        elements: ElementSource,
        windows: WindowSource,
        eyes: Grounder,
        *,
        stop: KillSwitch,
        bus: EventBus,
        clear_ring: Callable[[], None],
        bar: Callable[[], Bar | None] = lambda: None,
        cache: RadixCache | None = None,
        means: Callable[[str, Spot, Scene], bool] = lambda target, spot, scene: True,
    ) -> None:
        self.screen = ledger.timed_screen(screen)
        self.elements = elements
        self.windows = windows
        self.eyes = eyes
        self.stop = stop
        self.bus = bus
        self.clear_ring = clear_ring
        self.bar = bar
        self.means = means
        self.capture: Callable[[], Shot] = screen.capture
        self._seen = cache if cache is not None else RadixCache()
        self._snapshot: tuple[tuple[Any, ...] | None, Snapshot] | None = None
        self.recent_change: Box | None = None
        self._recent_meta: tuple[int, tuple[int, int], tuple[int, int], int | None] | None = None

    def record_change(self, before: Scene, after: Scene) -> Box | None:
        """Remember a compact dirty region after an action so the next grounding checks it first."""
        dirty = dirty_box(before, after, padding=32)
        if dirty is None:
            self.recent_change = None
            self._recent_meta = None
            return None
        full = desktop_box(after.shot)
        full_area = max(1, full[2] * full[3])
        if dirty[2] < 64 or dirty[3] < 64 or dirty[2] * dirty[3] >= 0.5 * full_area:
            self.recent_change = None
            self._recent_meta = None
            return None
        self.recent_change = dirty
        self._recent_meta = (
            after.shot.monitor,
            after.shot.origin,
            after.shot.image.size,
            after.window.id if after.window else None,
        )
        return dirty

    def _focus_for(self, scene: Scene) -> Box | None:
        if self.recent_change is None or self._recent_meta is None:
            return None
        meta = (
            scene.shot.monitor,
            scene.shot.origin,
            scene.shot.image.size,
            scene.window.id if scene.window else None,
        )
        if meta != self._recent_meta:
            self.recent_change = None
            self._recent_meta = None
            return None
        focus = self.recent_change
        self.recent_change = None
        self._recent_meta = None
        return focus

    # Looking

    def look(self, *, to_act: bool = True) -> Scene:
        """Read the window the user means, and bring it to the front to act in it."""
        self.stop.check()
        self.clear_ring()
        window = self.windows.target()
        if (
            window is not None
            and not window.focused
            and (to_act or self._covered(window))
            and self.windows.activate(window)
        ):
            wait_until_still(self.screen.capture, timeout_s=0.6, still_s=0.1, check=self.stop.check)
            window = self.windows.target() or window
        return self.read(window, self._aim(center(window.box) if window else None))

    def look_at(self, place: Place) -> Scene:
        """Read the window at a place, whatever it is."""
        self.stop.check()
        self.clear_ring()
        return self.read(self.window_at(place), self._aim(place))

    def now(self) -> Scene:
        """The window that is in front at this moment, whatever it is."""
        return self.read(self.windows.target(), self.capture())

    def read(self, window: Window | None, shot: Shot) -> Scene:
        listed = tuple(self.windows.windows())
        if window is not None:
            # The title may be a new one by now.
            window = next((other for other in listed if other.id == window.id), window)
        return Scene(window, listed, self.snapshot(window, shot), shot)

    def snapshot(self, window: Window | None, shot: Shot | None = None) -> Snapshot:
        """The controls of this window, reused only while its view is the same."""
        view = (shot.monitor, shot.origin, shot.scale, _view_tag(shot)) if shot is not None else ()
        key = (window.id, window.box, window.title, view) if window is not None else None
        if self._snapshot is not None and self._snapshot[0] == key:
            return self._snapshot[1]
        with ledger.span("a11y_read"):
            snapshot = self.elements.snapshot(window=window)
        self._snapshot = (key, snapshot)
        return snapshot

    def invalidate(self) -> None:
        """Forget a snapshot; call before reading the screen after an action."""
        self._snapshot = None

    def settle(self, scene: Scene) -> Scene:
        """The scene right before an action: hover colors are there, what moves alone is known.

        This has to be quick. A tooltip that comes up later would look like a change.
        """
        with ledger.span("settle_wait"):
            shot = wait_until_still(
                self.capture, timeout_s=0.5, still_s=0.15, check=self.stop.check, box=scene.box
            )
            if difference(scene.shot, shot, scene.box):
                scene = self.read(scene.window, shot)
            moving = None
            for _ in range(4):
                later = self.capture()
                if not difference(shot, later, scene.box):
                    break
                moving = moving_area(shot, later, moving)
                time.sleep(0.05)
        return replace(scene, shot=shot, moving=moving)

    def rest(self, seconds: float) -> None:
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            self.stop.check()
            time.sleep(min(0.05, left))

    def window_at(self, place: Place) -> Window | None:
        """The window that a click at this place would hit."""
        for window in self.windows.windows():
            ring = window.own and window.box[2] * window.box[3] > _RING_SIZE
            if ring or not holds(window.box, place) or self._see_through(window, place):
                continue
            return window
        return None

    def _see_through(self, window: Window, place: Place) -> bool:
        """Whether this is the window of the bar at a place where it shows nothing.

        The bar lets such a click through. Other windows of localdive take every click.
        """
        bar = self.bar() if window.own else None
        if bar is None or any(holds(part, place) for part in bar.parts):
            return False
        return all(abs(a - b) <= 2 for a, b in zip(window.box, bar.window, strict=True))

    def _covered(self, window: Window) -> bool:
        """Whether a window of another program lies on top of this one."""
        x, y, width, height = window.box
        for other in self.windows.windows():
            if other.id == window.id:
                return False
            left, top, wide, high = other.box
            apart = left >= x + width or x >= left + wide or top >= y + height or y >= top + high
            if not other.own and not apart:
                return True
        return False

    def _aim(self, place: Place | None) -> Shot:
        """Take this picture and the next ones on the monitor that shows the place."""
        shot = capture_place(self.screen, place)
        self.capture = partial(self.screen.capture, shot.monitor)
        return shot

    # Finding

    def find(
        self, description: str, scene: Scene, wording: str = "{}", texts: bool = False
    ) -> tuple[Scene, Spot]:
        """Find one control, with a second look when the screen is still changing.

        wording asks the eyes for the kind of control that is needed. With the bare name they point
        at the label, and a click there does nothing. texts is for showing only: a visible text
        with the same words beats a control out of view, and when no control has the name, a
        visible text that starts with or holds it will do.
        """
        scene, target = self._in_its_window(clean(description), scene)
        if not target.strip():
            raise CommandFailed(
                "No control name was given, so I did not click.",
                "not_found",
                "The action had an empty target.",
                "Name the control to use.",
            )
        prefer_text = texts and not ends_with_kind(target)
        for _ in range(_LOOKS):
            spot, elsewhere = self.named(target, scene, visible=prefer_text), ""
            if spot is None and prefer_text:
                # For a show, a visible text with the same words beats a control out of view, and
                # "The Save button" and "the second Edit link" still ask the eyes for a control.
                spot = (
                    self._exact_text(target, scene)
                    or self.named(target, scene)
                    or self._loose(target, scene, texts)
                )
            if spot is None:
                try:
                    spot, elsewhere = self.seen(target, scene, wording)
                except ModelError:
                    # Without the eyes a close name is better than nothing. A help text that holds
                    # "the Save button" is no Save button.
                    spot = self._similar(target, scene)
                    if spot is None:
                        raise
            spot = spot or self._similar(target, scene)
            if spot is not None:
                return scene, usable(spot)
            self.rest(_AGAIN_S)
            before, scene = scene, self.look()
            if not changed(before, scene):
                break
        raise self.missing(target, scene, elsewhere)

    def named(self, target: str, scene: Scene, *, visible: bool = False) -> Spot | None:
        """Find a control by its exact name, in the words of the app or of another language."""
        for reading in readings(target):
            candidates = [
                element
                for element in exact(reading, scene.elements)
                if element.role in CONTROLS and (not visible or element.visible)
            ]
            found = innermost(candidates)
            # Offscreen copies are safe to ignore for harmless names; a destructive name still asks.
            if (
                len(found) > 1
                and any(not element.visible for element in found)
                and not any(press_risk(element.name, element.role) for element in found)
            ):
                shown = [element for element in found if element.visible]
                found = innermost(shown) if shown else found
            if len(found) == 1:
                return spot_of(found[0])
            if found and reading.name:
                return self._chosen(found, reading, target, scene)
        return None

    def _seen_path(self, question: str, scene: Scene) -> tuple[str, ...]:
        """The shared screen prefix and the branch for this target."""
        window = scene.window
        where = f"{window.id}:{window.title}:{window.box}" if window else "no-window"
        shot = scene.shot
        where = f"{where}@{shot.monitor}:{shot.origin}:{shot.scale}"
        stack = ",".join(f"{other.id}:{other.box}" for other in scene.windows if not other.own)
        tree = tuple(
            (
                element.id,
                element.role,
                element.name,
                element.box,
                element.value,
                element.enabled,
                element.checked,
                element.selected,
                element.expanded,
            )
            for element in scene.elements
        )
        tree_tag = hashlib.sha1(repr(tree).encode()).hexdigest()
        return (where, stack, tree_tag, _view_tag(scene.shot), question)

    def seen(self, target: str, scene: Scene, wording: str = "{}") -> tuple[Spot | None, str]:
        """Ask the eyes. The second value is the title of another window where they saw it."""
        kind = split_kind(readings(target)[0].name)[1]
        question = target if kind else wording.format(target)
        cached = self._seen.get(self._seen_path(question, scene))
        if cached is not None:
            return cached, ""
        focus = self._focus_for(scene)
        with ledger.span("ground"):
            if focus is not None and isinstance(self.eyes, (VLMLocator, EnsembleGrounder)):
                point = self.stop.during(
                    lambda: self.eyes.locate(scene.shot, question, scene.window, focus=focus)
                )
            else:
                point = self.stop.during(
                    lambda: self.eyes.locate(scene.shot, question, scene.window)
                )
        place = (point.x, point.y)
        top = self.window_at(place) if point.found else None
        if point.found and (top is None or same_app(top, scene.window)):
            controls = tuple(element for element in scene.elements if element.role in CONTROLS)
            element = control_at(place, controls)
            name = element.name if element and element.name else short(target)
            spot = Spot(place, name, "eyes", element)
            # The eyes sometimes point at another control, like Favorites for Delete. A different
            # name can still be right: the hamburger menu is called Open Navigation, and some
            # lists are named after the value they show.
            if (
                element
                and element.name
                and element.name != element.value
                and not called(target, element)
                and not self.means(target, spot, scene)
            ):
                note = f"{element.name} is not {short(target)}."
                self.bus.emit(
                    "point", point=replace(point, found=False), target=target, note=note
                )
                return None, ""
            self._seen.put(self._seen_path(question, scene), spot)
            return spot, ""
        self.bus.emit("point", point=replace(point, found=False), target=target, note=point.note)
        return None, title(top) if top and not top.own else ""

    def missing(self, target: str, scene: Scene, elsewhere: str = "") -> CommandFailed:
        name = short(target)
        error = f"I could not find {name} in {title(scene.window)}."
        if elsewhere:
            return CommandFailed(
                error,
                "not_found",
                f"Something like it is in {elsewhere}, which is another window.",
                f'Say "{name} in {elsewhere}" if you mean that one.',
            )
        names = nearest_names(target, scene.elements)
        return CommandFailed(
            error,
            "not_found",
            f"I can see these there: {', '.join(names)}."
            if names
            else "Nothing on the screen looks like it.",
            "Use the name that is on the screen, or open the page with it first.",
        )

    def _in_its_window(self, target: str, scene: Scene) -> tuple[Scene, str]:
        """ "7 on the calculator" is the 7 in that window, so that window has to be in front."""
        for reading in readings(target):
            window = window_named(place_of(reading), scene.windows) if reading.place else None
            if window is None:
                continue
            if scene.window is None or window.id != scene.window.id:
                self.windows.activate(window)
                scene = self.look()
            return scene, target[: target.rindex(reading.place)].strip()
        return scene, target

    def _exact_text(self, target: str, scene: Scene) -> Spot | None:
        """A visible text whose whole name is the target."""
        wanted = readings(target)[0].name
        words = normal(wanted)
        if not words:
            return None
        found = innermost(
            [
                element
                for element in scene.elements
                if element.role == "text" and element.visible and normal(element.name) == words
            ]
        )
        if len(found) == 1:
            return self._in_text(found[0], wanted)
        if len(found) > 1:
            raise CommandFailed(
                f"There are {len(found)} texts with {wanted} in them, so I did not choose one.",
                "needs_user",
                "The request does not say which one.",
                "Say it with more of the words around it.",
            )
        return None

    def _text(self, target: str, scene: Scene) -> Spot | None:
        """The visible text that is the target, or else the one that starts with it as a word.

        Population (31 December 2025) is where a person looks for the population. Else the
        shortest text with the target's words in a row, such as a paragraph for "5.3 million
        residents", ringed around those words when the accessibility service can say where.
        """
        shown = [
            element for element in scene.elements if element.role == "text" and element.visible
        ]
        for reading in readings(target):
            words = normal(reading.name)
            if not words:
                continue
            same = [element for element in shown if normal(element.name) == words]
            start = [element for element in shown if normal(element.name).startswith(f"{words} ")]
            for found in (innermost(same), innermost(start)):
                if len(found) == 1:
                    return self._in_text(found[0], reading.name)
        for reading in readings(target):
            wanted = words_of(reading.name)
            held = innermost([e for e in shown if wanted and in_a_row(wanted, words_of(e.name))])
            if not held:
                continue
            held.sort(key=lambda element: len(element.name))
            ties = [element for element in held if len(element.name) == len(held[0].name)]
            if len(ties) > 1:
                raise CommandFailed(
                    f"There are {len(ties)} texts with {reading.name} in them, so I did not "
                    "choose one.",
                    "needs_user",
                    "The request does not say which one.",
                    "Say it with more of the words around it.",
                )
            return self._in_text(held[0], reading.name)
        return None

    def _in_text(self, element: Element, words: str) -> Spot:
        """The text, ringed around the words when it holds more than them and the app says where.

        A text that starts with the words, such as a paragraph named by its opening words, is
        ringed the same way as one that holds them further in.
        """
        passage = self._passage(element, words)
        words_box = getattr(self.elements, "text_box", None)
        more = normal(element.name) != normal(words)
        ring = words_box(element, words) if more and words_box is not None else None
        if ring is None:
            return replace(spot_of(element), passage=passage)
        middle = (ring[0] + ring[2] // 2, ring[1] + ring[3] // 2)
        return Spot(middle, element.name, "accessibility", element, ring, passage)

    def _passage(self, element: Element, words: str) -> str:
        """The sentence with the words and the next one, from the whole text where the app says it.

        A name stops at 120 characters, maybe inside a figure, as "2,330," of 2,330,024. Read from
        a name alone, a passage that runs to that end leaves out its last word and ends in " ...".
        """
        text_of = getattr(self.elements, "text_of", None)
        whole = text_of(element) if text_of is not None else None
        if whole:
            return passage_of(whole, words)
        passage = passage_of(element.name, words)
        if len(element.name) >= NAME_CHARS and passage and element.name.endswith(passage):
            passage = f"{passage.rsplit(' ', 1)[0]} ..." if " " in passage else ""
        return passage

    def _similar(self, target: str, scene: Scene) -> Spot | None:
        found = innermost(close(target, scene.elements))
        return spot_of(found[0]) if len(found) == 1 else None

    def _loose(self, target: str, scene: Scene, texts: bool) -> Spot | None:
        """A control with nearly the name or, for showing, a text with the target's words.

        No order of the two serves both "Save" beside Save draft and "population" beside a link
        named Population history, so when they answer with two elements the user says which. A
        text that is the target itself, as a History heading beside a link to History of Konya,
        and a link inside the text are no question.
        """
        similar = self._similar(target, scene)
        text = self._text(target, scene) if texts else None
        if similar is None or text is None:
            return similar or text
        control, held = similar.element, text.element
        if control is None or held is None or control is held or holds(held.box, control.center):
            return text
        # The whole target: a Population label is no answer to "the population of the province".
        if normal(held.name) == normal(readings(target)[0].name):
            return text
        words = held.name if len(held.name) <= 60 else f"{held.name[:57].rsplit(' ', 1)[0]} ..."
        raise CommandFailed(
            f'{control.name} and the text "{words}" both fit {target}, so I did not choose one.',
            "needs_user",
            "The request does not say which one.",
            "Say the whole name of the control, or more of the words of the text.",
        )

    def _chosen(self, found: list[Element], reading: Reading, target: str, scene: Scene) -> Spot:
        """One of several controls with the same name."""
        if not reading.ordinal and not reading.place:
            usable = [element for element in found if element.enabled]
            if len(usable) == 1:
                return spot_of(usable[0])
            if usable:
                found = usable
        if reading.ordinal:
            rows = sorted(found, key=lambda e: (round(e.center[1] / 12), e.center[0]))
            index = reading.ordinal - 1 if reading.ordinal > 0 else len(rows) - 1
            if index < len(rows):
                return spot_of(rows[index])
            raise CommandFailed(
                f"There are only {len(rows)} controls named {reading.name}.",
                "not_found",
                f"You asked for number {reading.ordinal}.",
                "Say which one you mean.",
            )
        near = self._near(found, reading, scene)
        if near is not None:
            return spot_of(near)
        if {e.role for e in found} <= {"link"} or {e.role for e in found} <= {"tab"}:
            # Pages repeat a link in the header and the footer. Both lead to the same place.
            return spot_of(found[0])
        if reading.place:
            point = self.stop.during(lambda: self.eyes.locate(scene.shot, target, scene.window))
            closest = min(found, key=lambda e: distance(e.box, (point.x, point.y)))
            if point.found and distance(closest.box, (point.x, point.y)) < 40:
                return spot_of(closest)
        name = found[0].name or short(target)
        raise CommandFailed(
            f"There are {len(found)} controls named {name}, so I did not choose one.",
            "needs_user",
            "The request does not say which one.",
            f'Say it more exactly, for example "the second {name}" or "{name} at the top".',
        )

    def _near(self, found: list[Element], reading: Reading, scene: Scene) -> Element | None:
        """Use the words for the place: a side of the window, or another control beside it."""
        place = place_of(reading)
        if not place or scene.box is None:
            return None
        x, y, width, height = scene.box
        if wanted := sides(place):
            across = {"left": x, "right": x + width}
            down = {"top": y, "bottom": y + height}
            return min(
                found,
                key=lambda e: sum(
                    abs(edges[side] - e.center[axis])
                    for axis, edges in enumerate((across, down))
                    for side in wanted & edges.keys()
                ),
            )
        for anchor in readings(place):
            beside = exact(anchor, scene.elements) if anchor.name else []
            if beside:
                # Things that belong together usually stand in one row.
                ax, ay = beside[0].center
                return min(found, key=lambda e: 3 * abs(e.center[1] - ay) + abs(e.center[0] - ax))
        return None


def _view_tag(shot: Shot) -> str:
    image = shot.image.convert("RGB")
    digest = hashlib.sha1(image.tobytes()).hexdigest()
    return f"{image.width}x{image.height}:{digest}"


#: A word as showing compares it: letters and digits, with case and punctuation left out.
_WORD = re.compile(r"[^\W_]+")


def words_of(text: str) -> list[str]:
    """The words of a text. A link stands in a text as U+FFFC, which is no word."""
    return [word.casefold() for word in _WORD.findall(text)]


#: The end of a sentence: a full stop, a question mark or an exclamation mark before a space.
_SENTENCE_END = re.compile(r"[.!?](?=\s|$)")
#: The most characters of a text that come back with the words found in it.
_PASSAGE = 240


def passage_of(text: str, words: str) -> str:
    """The sentence of the text that holds the words and the next one, at most 240 characters.

    In a long sentence the passage starts a few words before them, so what follows them, such as
    the figure after "the population was", stays in. Empty when the words are not in the text.
    """
    wanted = [_plain(word) for word in _WORD.findall(words)]
    found = list(_WORD.finditer(text))
    # Word by word, so the offsets stay those of the text: ß grows when it is case-folded.
    for first in range(len(found) - len(wanted) + 1) if wanted else ():
        if [_plain(word.group()) for word in found[first : first + len(wanted)]] == wanted:
            at, end = found[first].start(), found[first + len(wanted) - 1].end()
            break
    else:
        return ""
    ends = [stop.end() for stop in _SENTENCE_END.finditer(text)]
    start = max((stop for stop in ends if stop <= at), default=0)
    after = [stop for stop in ends if stop >= end]
    piece = text[start : after[1] if len(after) > 1 else len(text)].strip()
    if len(piece) > _PASSAGE and at - start > _PASSAGE // 4:
        space = text.rfind(" ", start, at - _PASSAGE // 4)
        piece = "... " + text[space + 1 if space >= 0 else at : start + len(piece)].strip()
    if len(piece) > _PASSAGE:
        piece = piece[: _PASSAGE - 4].rsplit(" ", 1)[0] + " ..."
    return piece


def _plain(word: str) -> str:
    """A word as names are compared, so Sao is São and Istanbul İstanbul, then case-folded."""
    return fold(word).casefold()


def in_a_row(wanted: list[str], words: list[str]) -> bool:
    size = len(wanted)
    return any(words[at : at + size] == wanted for at in range(len(words) - size + 1))


def spot_of(element: Element) -> Spot:
    return Spot(element.center, element.name, "accessibility", element)


def usable(spot: Spot) -> Spot:
    if spot.element is not None and not spot.element.enabled:
        raise CommandFailed(
            f"{spot.name} is greyed out, so it cannot be used right now.",
            "not_found",
            "The app has switched it off.",
            "Do what the app needs first, then try again.",
        )
    return spot


def innermost(found: list[Element]) -> list[Element]:
    """Leave out a control around another one with the same name, like a row around its link."""
    return [
        outer
        for outer in found
        if not any(inner.id > outer.id and holds(outer.box, inner.center) for inner in found)
    ]


def same_app(window: Window, other: Window | None) -> bool:
    """Whether two windows belong together, like an app and its menu or its dialog."""
    return other is not None and (
        window.id == other.id or (window.pid == other.pid and window.pid > 0)
    )


def title(window: Window | None) -> str:
    return _cut(window.title or window.app) if window else "the window"


def short(target: str) -> str:
    """What the user called a control, without "the" and "button"."""
    whole = readings(target)[0].name
    name, kind = split_kind(whole)
    return _cut(name if name and kind in ROLES else whole)


def _cut(text: str) -> str:
    return text if len(text) <= 60 else f"{text[:57]}..."
