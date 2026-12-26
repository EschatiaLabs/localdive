from dataclasses import replace

from PIL import Image

from localdive.a11y.types import Element, Snapshot
from localdive.agent.cache import RadixCache
from localdive.agent.finder import Finder
from localdive.events import EventBus
from localdive.interfaces import Point, Shot
from localdive.perception.windows import Window
from localdive.safety.killswitch import KillSwitch


class _Screen:
    def __init__(self) -> None:
        self.shots = 0

    def monitor_at(self, place: tuple[int, int]) -> int:
        return 1

    def capture(self, monitor=None) -> Shot:
        self.shots += 1
        image = Image.new("RGB", (100, 100), (self.shots, 0, 0))
        return Shot(image, 1, (0, 0), 1.0)


class _Elements:
    def __init__(self) -> None:
        self.calls = 0
        self.elements = (
            Element(1, "button", "Save", None, (10, 10, 60, 30)),
        )

    def snapshot(self, max_elements=200, timeout_s=1.5, window=None) -> Snapshot:
        self.calls += 1
        return Snapshot("Test", "Window", self.elements, "fake")


class _Windows:
    def __init__(self) -> None:
        self.window = Window(
            1, title="Window", app="Test", box=(0, 0, 400, 300), focused=True
        )

    def windows(self):
        return [self.window]

    def target(self):
        return self.window

    def activate(self, window) -> bool:
        return True


class _Eyes:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def locate(self, shot, target, window=None, **_):
        self.calls.append(target)
        return Point(20, 20)


def _finder() -> tuple[Finder, _Elements, _Eyes]:
    screen = _Screen()
    elements = _Elements()
    eyes = _Eyes()
    windows = _Windows()
    finder = Finder(
        screen,
        elements,
        windows,
        eyes,
        stop=KillSwitch(),
        bus=EventBus(),
        clear_ring=lambda: None,
    )
    return finder, elements, eyes


def test_radix_cache_branches_and_evicts_the_oldest_entry() -> None:
    cache = RadixCache(max_entries=2)
    cache.put(("screen", "target-a"), "a")
    cache.put(("screen", "target-b"), "b")

    assert cache.get(("screen", "target-a")) == "a"
    cache.put(("screen", "target-c"), "c")

    assert cache.get(("screen", "target-b")) is None
    assert cache.get(("screen", "target-c")) == "c"
    assert len(cache) == 2


def test_grounding_cache_hits_for_a_branch_and_asks_once_per_target() -> None:
    finder, _, eyes = _finder()
    scene = finder.look()

    first, _ = finder.seen("target A", scene)
    second, _ = finder.seen("target A", scene)
    other, _ = finder.seen("target B", scene)

    assert first is not None and second == first
    assert other is not None
    assert eyes.calls == ["target A", "target B"]


def test_grounding_cache_misses_when_the_screen_or_tree_changes() -> None:
    finder, elements, eyes = _finder()
    scene = finder.look()

    assert finder.seen("target", scene)[0] is not None
    assert finder.seen("target", scene)[0] is not None
    assert eyes.calls == ["target"]

    changed = replace(scene, shot=replace(scene.shot, image=Image.new("RGB", (100, 100), "blue")))
    assert finder.seen("target", changed)[0] is not None
    assert eyes.calls == ["target", "target"]

    elements.elements = (Element(1, "button", "Other", None, (10, 10, 60, 30)),)
    finder.invalidate()
    assert finder.seen("target", finder.read(scene.window, scene.shot))[0] is not None
    assert len(eyes.calls) == 3


def test_grounding_cache_misses_when_screen_colors_change_at_the_same_luminance() -> None:
    finder, _, eyes = _finder()
    scene = finder.look()
    red = replace(
        scene,
        shot=replace(scene.shot, image=Image.new("RGB", (100, 100), (255, 0, 0))),
    )
    green = replace(
        scene,
        shot=replace(scene.shot, image=Image.new("RGB", (100, 100), (0, 130, 0))),
    )

    assert finder.seen("target", red)[0] is not None
    assert finder.seen("target", green)[0] is not None

    assert eyes.calls == ["target", "target"]


def test_snapshot_cache_reuses_a_window_until_invalidated() -> None:
    finder, elements, _ = _finder()
    window = _Windows().window
    finder.look()
    finder.read(window, _Screen().capture())
    assert elements.calls == 1

    finder.invalidate()
    finder.read(window, _Screen().capture())
    assert elements.calls == 2


def test_snapshot_refreshes_when_the_view_changes_without_window_changes() -> None:
    finder, elements, _ = _finder()
    scene = finder.look()
    assert [element.name for element in scene.elements] == ["Save"]

    elements.elements = (Element(2, "button", "Publish", None, (10, 10, 60, 30)),)
    changed = replace(
        scene,
        shot=replace(scene.shot, image=Image.new("RGB", (100, 100), "blue")),
    )
    refreshed = finder.read(scene.window, changed.shot)

    assert [element.name for element in refreshed.elements] == ["Publish"]
    assert elements.calls == 2
