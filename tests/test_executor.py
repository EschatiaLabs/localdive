"""One command in, one proven result out, on a desktop in memory."""

import json
import threading
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from fake_desktop import Clock, Control, Desktop, Monitor, Pane
from localdive.a11y.types import Element, Snapshot
from localdive.agent.commands import Command, parse
from localdive.agent.executor import _FIELD, _SWITCH, _VALUE, Executor, StepResult
from localdive.agent.instant import carry_out
from localdive.agent.result import AgentResult, ConfirmationUnavailable
from localdive.agent.scope import ScopedWindows
from localdive.interfaces import Bar, BrainReply, ModelError, Point
from localdive.safety.killswitch import KillSwitch, StoppedError
from localdive.safety.policy import SafetyPolicy
from localdive.session.instance import InstanceControl


class Seer:
    """A language model with eyes. It answers questions about a picture from a list."""

    vision = True

    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)
        self.questions: list[str] = []

    def step(self, messages: list[dict], tools: list[dict], **_: Any) -> BrainReply:
        self.questions.append(messages[-1]["content"][1]["text"])
        return BrainReply(json.dumps({"answer": self.answers.pop(0)}))


class Bench:
    """An executor on a fake desktop, and everything it said and asked."""

    def __init__(self, desktop: Desktop, clock: Clock, tmp_path: Path) -> None:
        self.desktop = desktop
        self.clock = clock
        self.log = tmp_path / "actions.jsonl"
        self.questions: list[str] = []
        self.yes = True
        self.while_asking: Callable[[], None] = lambda: None
        self.opened: list[str] = []
        self.launches: dict[str, Callable[[], None]] = {}
        self.brain: Any = None
        self.policy = SafetyPolicy()
        self.stop = KillSwitch()
        self.events: list[tuple[str, dict[str, Any]]] = []

    def ask(self, question: str) -> bool:
        self.questions.append(question)
        self.desktop.menu = None  # the question takes the focus
        self.while_asking()
        return self.yes

    def launch(self, what: str) -> None:
        if what not in self.launches:
            raise FileNotFoundError(what)
        self.opened.append(what)
        self.launches[what]()

    def executor(self, overlay: Any = ..., windows: Any | None = None) -> Executor:
        desktop = self.desktop
        executor = Executor(
            desktop,
            desktop,
            desktop if windows is None else windows,
            desktop,
            lambda: desktop,
            ask=self.ask,
            stop=self.stop,
            policy=self.policy,
            overlay=desktop if overlay is ... else overlay,
            brain=self.brain,
            launch=self.launch,
            log_path=self.log,
        )
        for kind in ("plan", "step", "point", "action", "confirm_request", "done"):
            executor.bus.on(kind, lambda kind=kind, **data: self.events.append((kind, data)))
        return executor

    def say(self, request: str, *, show: bool = False) -> AgentResult:
        """What 'localdive do' does with a request that the parser understands."""
        commands = parse(request)
        assert commands, request
        return carry_out(commands, self.executor(), show=show)

    def one(self, request: str) -> StepResult:
        commands = parse(request)
        assert commands is not None and len(commands) == 1, request
        return self.executor().run(commands[0])


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    return Clock(monkeypatch)


@pytest.fixture
def bench(clock: Clock, tmp_path: Path) -> Callable[..., Bench]:
    def make(*panes: Pane, tree: bool = True, **options: Any) -> Bench:
        return Bench(Desktop(*panes, tree=tree, **options), clock, tmp_path)

    return make


def practice(page: str = "home") -> Pane:
    """The pages of the practice app that the bug reports are about."""
    pane = Pane(1, "Practice App", app="Practice")
    done: list[str] = []

    def line(text: str) -> None:
        done.append(text)
        pane.typed = text

    def show(name: str) -> None:
        pane.controls = list(pages[name])
        line(f"page {name}")

    def build(*make: Callable[[], object]) -> list[Control]:
        pane.controls = []
        for one in make:
            one()
        return pane.controls

    def launch() -> None:
        line("launched")
        launched.name = "Launched"

    def flip(control: Control) -> Callable[[], None]:
        def act() -> None:
            control.checked = not control.checked

        return act

    dark = Control("checkbox", "Dark mode", (20, 100, 160, 30), checked=False)
    dark.act = flip(dark)
    launched = Control("button", "Launch", (20, 160, 120, 40), launch)
    pages = {
        "home": build(
            lambda: pane.button("Settings", lambda: show("settings")),
            lambda: pane.button("Files"),
            lambda: pane.button("Send message", lambda: line("sent")),
            lambda: pane.button("Delete everything", lambda: line("deleted")),
            lambda: pane.controls.append(launched),
        ),
        "settings": build(
            lambda: pane.button("Back", lambda: show("home")),
            lambda: pane.button("Appearance", lambda: show("appearance")),
            lambda: pane.button("Refresh"),
            lambda: setattr(pane.button("Sync now"), "enabled", False),
        ),
        "appearance": build(
            lambda: pane.button("Back", lambda: show("settings")),
            lambda: pane.controls.append(dark),
        ),
    }
    show(page)
    done.clear()
    pane.done = done  # type: ignore[attr-defined]
    return pane


# What the bug reports showed


@pytest.mark.parametrize("tree", [True, False])
def test_a_button_is_pressed_exactly_once(bench: Any, tree: bool) -> None:
    pane = practice()
    desk = bench(pane, tree=tree)

    result = desk.say("Click the Launch button")

    assert (result.ok, result.code, result.summary) == (True, "done", "Clicked Launch.")
    assert pane.done == ["launched"]
    assert desk.desktop.input() == [("left", "Launch")]
    assert desk.questions == []


@pytest.mark.parametrize("tree", [True, False])
def test_back_goes_back_once(bench: Any, tree: bool) -> None:
    pane = practice("appearance")
    desk = bench(pane, tree=tree)

    assert desk.say("Click the Back button").ok
    assert pane.done == ["page settings"]


@pytest.mark.parametrize("verb", ["switch to", "close", "minimize"])
def test_a_scoped_task_leaves_the_windows_of_other_apps_alone(bench: Any, verb: str) -> None:
    desk = bench(Pane(2, "Shopping list", app="Notes"), Pane(1, "Start Page", app="Browser"))
    before = desk.desktop.windows()
    windows = ScopedWindows(desk.desktop, "Notes")

    result = desk.executor(windows=windows).run(parse(f"{verb} Browser")[0])

    assert (result.ok, result.code) == (False, "not_found")
    assert desk.desktop.events == []
    assert windows.windows() == before


@pytest.mark.parametrize("verb", ["switch to", "close", "minimize"])
def test_a_scoped_dry_run_refuses_a_window_of_another_app_like_the_real_run(
    bench: Any, verb: str
) -> None:
    desk = bench(Pane(2, "Shopping list", app="Notes"), Pane(1, "Start Page", app="Browser"))
    desk.policy = SafetyPolicy(dry_run=True)
    windows = ScopedWindows(desk.desktop, "Notes")

    result = desk.executor(windows=windows).run(parse(f"{verb} Browser")[0])

    assert (result.ok, result.code) == (False, "not_found")
    assert desk.desktop.events == []


@pytest.mark.parametrize("verb", ["switch to", "close", "minimize"])
def test_a_scoped_task_picks_the_window_of_its_app_over_another_with_the_same_title(
    bench: Any, verb: str
) -> None:
    desk = bench(Pane(1, "Notes", app="Browser"), Pane(2, "Shopping list", app="Notes"))
    windows = ScopedWindows(desk.desktop, "Notes")

    result = desk.executor(windows=windows).run(parse(f"{verb} Notes")[0])

    assert result.ok
    assert {title for _, title in desk.desktop.events} == {"Shopping list"}


def test_a_scoped_refusal_names_a_window_without_a_title_by_its_app(bench: Any) -> None:
    desk = bench(Pane(2, "Shopping list", app="Notes"), Pane(1, "", app="Browser"))
    windows = ScopedWindows(desk.desktop, "Notes")

    result = desk.executor(windows=windows).run(parse("close Browser")[0])

    assert (result.ok, result.code) == (False, "not_found")
    assert result.summary == "Browser is not a window of Notes, so nothing was done."


@pytest.mark.parametrize("verb", ["switch to", "close", "minimize"])
def test_a_scoped_task_controls_the_windows_of_its_app(bench: Any, verb: str) -> None:
    desk = bench(Pane(1, "Start Page", app="Browser"), Pane(2, "Shopping list", app="Notes"))
    windows = ScopedWindows(desk.desktop, "Notes")

    assert desk.executor(windows=windows).run(parse(f"{verb} Notes")[0]).ok


# Monitors, scaling and macOS keys


def test_a_click_on_a_monitor_left_of_the_primary(bench: Any) -> None:
    pane = Pane(1, "Practice App", (-700, 40, 500, 400), app="Practice")
    pane.button("Launch", lambda: setattr(pane, "typed", "launched"))
    desk = bench(pane, monitors=[Monitor(), Monitor(origin=(-800, 0))])
    result = desk.say("Click the Launch button")
    assert (result.ok, result.code, result.summary) == (True, "done", "Clicked Launch.")
    assert pane.typed == "launched"
    assert desk.desktop.input() == [("left", "Launch")]
    assert desk.desktop.pointer == (-610, 88)


def test_a_click_at_double_scale_is_seen_in_the_changed_picture(bench: Any) -> None:
    pane = practice("appearance")
    desk = bench(pane, tree=False, monitors=[Monitor(scale=2.0)])
    desk.brain = Seer("no", "yes")
    result = desk.say("Turn on dark mode")
    assert (result.ok, result.summary) == (True, "dark mode is on now.")
    assert pane.controls[1].checked is True
    assert desk.desktop.presses("Dark mode") == 1
    assert len(desk.brain.questions) == 2
    shot = desk.desktop.capture()
    assert (shot.image.size, shot.origin, shot.scale) == ((1600, 1200), (0, 0), 2.0)
    assert shot.image.getpixel((300, 310)) == (128, 192, 128)


def test_going_back_on_macos_presses_command_bracket(bench: Any) -> None:
    pane = Pane(1, "Practice App", app="Practice")
    pane.button("Settings")
    pane.on_key = lambda keys: setattr(pane, "typed", "home") if keys == ("cmd", "[") else None
    desk = bench(pane, platform="darwin")
    result = desk.executor().run(Command("goto", "back"))
    assert (result.ok, result.summary) == (True, "Went back.")
    assert desk.desktop.input() == [("keys", "cmd", "[")]
    assert pane.typed == "home"


@pytest.mark.parametrize("tree", [True, False])
def test_a_missing_button_is_an_error_and_nothing_else_is_pressed(bench: Any, tree: bool) -> None:
    desk = bench(practice("settings"), tree=tree)

    result = desk.say("Click the Export button")

    assert (result.ok, result.code) == (False, "not_found")
    assert result.summary == "I could not find Export in Practice App."
    assert desk.desktop.input() == []
    if tree:
        assert "Refresh" in result.reason and "Appearance" in result.reason


def test_an_approved_risk_is_asked_once_and_done_once(bench: Any) -> None:
    pane = practice()
    desk = bench(pane)

    assert desk.say("Click Delete everything").ok

    assert pane.done == ["deleted"]
    assert desk.questions == [
        'Click "Delete everything" in Practice App? This can delete something for good.'
    ]


def test_the_eyes_look_once_when_nothing_changed_during_the_question(bench: Any) -> None:
    pane = practice()
    desk = bench(pane, tree=False)

    assert desk.say("Click Delete everything").ok
    assert desk.desktop.looks == ["Delete everything"]
    assert pane.done == ["deleted"]


def test_the_eyes_look_again_when_the_window_changed_during_the_question(bench: Any) -> None:
    pane = practice()
    desk = bench(pane, tree=False)
    button = pane.controls[3]

    def move() -> None:
        button.box = (200, 250, 140, 36)

    desk.while_asking = move
    assert desk.say("Click Delete everything").ok
    assert desk.desktop.looks == ["Delete everything"] * 2
    assert pane.done == ["deleted"]


def test_a_small_change_on_the_button_after_the_yes_asks_again(bench: Any) -> None:
    """Far below the share of the window: a new word on the button itself."""
    pane = practice()
    desk = bench(pane)
    button = pane.controls[3]
    changes = iter(["now"])
    desk.while_asking = lambda: setattr(button, "value", next(changes, button.value))

    assert desk.say("Click Delete everything").ok

    assert len(desk.questions) == 2
    assert pane.done == ["deleted"]
    assert "approval_dropped" in desk.log.read_text()


def test_a_button_that_keeps_changing_after_the_yes_is_never_pressed(bench: Any) -> None:
    pane = practice()
    desk = bench(pane)
    button = pane.controls[3]
    count = iter(range(100))
    desk.while_asking = lambda: setattr(button, "value", str(next(count)))

    result = desk.say("Click Delete everything")

    assert (result.ok, result.code) == (False, "unverified")
    assert pane.done == []


def test_the_screen_is_looked_at_again_after_the_eyes_and_before_the_click(bench: Any) -> None:
    """The eyes take seconds. What changes while they look must not get the old yes."""
    pane = practice()
    desk = bench(pane, tree=False)
    button = pane.controls[3]
    eyes = desk.desktop.locate
    looks: list[str] = []

    def slow_eyes(shot: Any, target: str, window: Any = None) -> Any:
        looks.append(target)
        if len(looks) == 2:
            button.value = "now"
        return eyes(shot, target, window)

    desk.desktop.locate = slow_eyes
    desk.while_asking = lambda: setattr(pane, "typed", "a note below")

    result = desk.say("Click Delete everything")

    assert len(looks) >= 2
    assert len(desk.questions) == 2 or (result.ok, result.code) == (False, "unverified")
    assert "approval_dropped" in desk.log.read_text()


def test_a_video_in_the_window_does_not_take_the_yes_away(bench: Any) -> None:
    """3 percent of the window shows another frame on every look."""
    pane = practice()
    desk = bench(pane)
    capture = desk.desktop.capture
    frames = iter(range(10_000))

    def playing(monitor: int | None = None) -> Any:
        shot = capture(monitor)
        shot.image.paste((40 + next(frames) * 37 % 200, 0, 0), (400, 300, 500, 360))
        return shot

    desk.desktop.capture = playing

    assert desk.say("Click Delete everything").ok

    assert len(desk.questions) == 1
    assert pane.done == ["deleted"]


def menu_of(desk: Bench, pane: Pane, *entries: str) -> Callable[[], None]:
    """Open a menu that also covers a part of the desktop beside the window."""

    def choose(name: str) -> Callable[[], None]:
        return lambda: pane.done.append(name)  # type: ignore[attr-defined]

    def open_it() -> None:
        controls = [
            Control("menuitem", name, (10, 10 + 40 * number, 160, 30), choose(name))
            for number, name in enumerate(entries)
        ]
        desk.desktop.menu = Pane(90, "", (420, 300, 190, 40 * len(entries) + 20), controls=controls)

    return open_it


@pytest.mark.parametrize("tree", [True, False])
def test_a_menu_stays_open_for_the_next_step(bench: Any, tree: bool) -> None:
    pane = practice()
    desk = bench(pane, tree=tree)
    pane.controls[1].alternate = menu_of(desk, pane, "Open", "Copy")

    assert desk.say("Right-click Files, then click Copy").ok

    assert pane.done == ["Copy"]
    assert desk.desktop.events == [("right", "Files"), ("left", "Copy")]


@pytest.mark.parametrize("tree", [True, False])
def test_a_menu_that_the_question_closed_is_opened_again(bench: Any, tree: bool) -> None:
    pane = practice()
    desk = bench(pane, tree=tree)
    pane.controls[1].alternate = menu_of(desk, pane, "Open", "Delete")

    assert desk.say("Right-click Files, then click Delete").ok

    assert len(desk.questions) == 1
    assert pane.done == ["Delete"]
    assert desk.desktop.input() == [("right", "Files"), ("right", "Files"), ("left", "Delete")]


def test_a_note_that_goes_away_during_the_question_repeats_nothing(bench: Any) -> None:
    pane = practice()
    desk = bench(pane)
    files = pane.controls[1]
    files.act = lambda: setattr(pane, "typed", "sorted")
    desk.while_asking = lambda: setattr(pane, "typed", "")

    assert desk.say("Click Files, then click Delete everything").ok
    assert desk.desktop.presses("Files") == 1
    assert desk.desktop.presses("Delete everything") == 1


def test_a_refused_risk_does_nothing(bench: Any) -> None:
    pane = practice()
    desk = bench(pane)
    desk.yes = False

    result = desk.say("Click Send message")

    assert (result.ok, result.code) == (False, "declined")
    assert pane.done == [] and desk.desktop.input() == []
    assert desk.events[-2][1]["status"] == "denied"


def test_nobody_to_ask_means_no_risk(bench: Any) -> None:
    desk = bench(practice())

    def nobody(question: str) -> bool:
        raise ConfirmationUnavailable(question)

    desk.ask = nobody
    result = desk.say("Click Delete everything")

    assert (result.code, desk.desktop.input()) == ("needs_user", [])


def test_show_mode_shows_once_and_ends(bench: Any) -> None:
    desk = bench(practice(), tree=False)

    result = desk.say("Click Files", show=True)

    assert (result.ok, result.steps, result.summary) == (True, 1, "Files is here.")
    assert [kind for kind, _ in desk.events].count("point") == 1
    assert desk.desktop.input() == []
    assert desk.desktop.ring is not None


class ArrivalGuard:
    """The desktop overlay that fails when an input lands before the ghost cursor arrives."""

    def __init__(self, desktop: Desktop) -> None:
        self.desktop = desktop
        self.arrivals: list[tuple[int, int]] = []

    def show_point(self, point: Point, label: str = "") -> None:
        self.desktop.show_point(point, label)

    def glide_to(self, point: Point) -> None:
        assert not self.desktop.input(), f"input before the ghost arrived: {self.desktop.input()}"
        self.arrivals.append((point.x, point.y))

    def clear(self) -> None:
        self.desktop.clear()


def test_the_ghost_glides_to_the_target_before_the_click(bench: Any) -> None:
    pane = practice()
    desk = bench(pane)
    guard = ArrivalGuard(desk.desktop)

    result = desk.executor(overlay=guard).click_on("Launch")

    assert (result.ok, result.summary) == (True, "Clicked Launch.")
    assert guard.arrivals == [(130, 220)]
    assert desk.desktop.input() == [("left", "Launch")]


def test_typing_starts_once_the_ghost_arrives(bench: Any) -> None:
    pane = form()
    desk = bench(pane)
    guard = ArrivalGuard(desk.desktop)

    result = desk.executor(overlay=guard).run(Command("type", "City", text="Ada"))

    assert (result.ok, result.summary) == (True, 'Typed "Ada" into City.')
    assert guard.arrivals == [(170, 145)]
    assert pane.controls[1].value == "Ada"


def test_the_command_path_glides_to_every_pointed_target(bench: Any) -> None:
    desk = bench(practice())

    assert desk.say("Click the Launch button").ok

    assert desk.desktop.glides == [(130, 220)]


def test_without_an_overlay_nothing_glides_and_the_click_lands_at_once(bench: Any) -> None:
    pane = practice()
    desk = bench(pane)

    result = desk.executor(overlay=None).click_on("Launch")

    assert result.ok
    assert desk.desktop.glides == []
    assert desk.desktop.input() == [("left", "Launch")]


def test_a_checkbox_is_switched_once_without_a_question(bench: Any) -> None:
    pane = practice("appearance")
    desk = bench(pane)

    result = desk.say("Turn on dark mode")

    assert (result.ok, result.summary) == (True, "Dark mode is on now.")
    assert pane.controls[1].checked is True
    assert desk.desktop.presses("Dark mode") == 1
    assert desk.questions == []


def test_a_checkbox_that_is_right_already_is_not_touched(bench: Any) -> None:
    pane = practice("appearance")
    pane.controls[1].checked = True
    desk = bench(pane)

    result = desk.say("Turn on dark mode")

    assert (result.ok, result.summary) == (True, "Dark mode was already on.")
    assert desk.desktop.input() == []


def test_an_entry_that_shows_its_selection_with_a_thin_line(bench: Any) -> None:
    """Windows draws a line of 2 x 18 pixels, as small as a caret. The focus tells it as well."""
    pane = Pane(1, "Practice App")
    chosen = pane.button("Budget.xlsx", lambda: setattr(pane, "focused", chosen), "listitem")
    pane.button("Report.txt", role="listitem")
    desk = bench(pane)

    assert desk.one("Select Budget.xlsx").summary == "Clicked Budget.xlsx."
    assert desk.desktop.presses("Budget.xlsx") == 1

    assert desk.one("Select Budget.xlsx").summary == "Budget.xlsx is selected."
    assert desk.one("Select Report.txt").code == "unverified"


def test_no_effect_is_no_success(bench: Any) -> None:
    desk = bench(practice("settings"))

    result = desk.say("Click Refresh")

    assert (result.ok, result.code) == (False, "unverified")
    assert result.summary == (
        "I clicked Refresh in Practice App, but nothing changed on the screen."
    )
    assert desk.desktop.presses("Refresh") == 1


def test_no_effect_by_eye_tells_the_place(bench: Any) -> None:
    desk = bench(practice("settings"), tree=False)

    result = desk.say("Click Refresh")

    assert (result.ok, result.code) == (False, "unverified")
    assert "I clicked Refresh at 460,88 in Practice App" in result.summary
    assert "show me Refresh" in result.fix
    assert desk.desktop.presses("Refresh") == 1


def test_no_effect_in_an_elevated_app_names_the_administrator_rights(bench: Any) -> None:
    app = practice("settings")
    app.elevated = True
    desk = bench(app)

    result = desk.say("Click Back")

    assert (result.ok, result.code) == (False, "unverified")
    assert result.summary == "I clicked Back in Practice App, but nothing changed on the screen."
    assert result.reason == (
        "Practice runs with administrator rights and localdive does not, "
        "so Windows ignores the input localdive sends it."
    )
    assert "Run as administrator" in result.fix
    assert "run Practice without administrator rights" in result.fix
    assert app.done == []


def test_no_effect_by_eye_in_an_elevated_app_also_names_the_rights(bench: Any) -> None:
    app = practice("settings")
    app.elevated = True
    desk = bench(app, tree=False)

    result = desk.say("Click Back")

    assert result.code == "unverified"
    assert "I clicked Back at" in result.summary
    assert "administrator rights" in result.reason
    assert "Run as administrator" in result.fix


def test_no_effect_in_a_standard_app_keeps_todays_text(bench: Any) -> None:
    desk = bench(practice("settings"))

    result = desk.say("Click Refresh")

    assert result.reason == "The control may do nothing right now, or it works without showing it."
    assert "administrator" not in result.fix


def test_a_greyed_out_button_is_not_pressed(bench: Any) -> None:
    desk = bench(practice("settings"))

    result = desk.say("Click Sync now")

    assert not result.ok and "greyed out" in result.summary
    assert desk.desktop.input() == []


def test_several_steps_and_the_plan(bench: Any) -> None:
    pane = practice()
    desk = bench(pane)

    result = desk.say("Click Settings, then click Appearance, then turn on dark mode")

    assert result.ok and result.steps == 3
    assert pane.done == ["page settings", "page appearance"]
    assert pane.controls[1].checked is True
    plan = next(data for kind, data in desk.events if kind == "plan")
    assert plan["commands"] == ["click Settings", "click Appearance", "turn on dark mode"]


def test_a_chain_ends_at_the_first_failure(bench: Any) -> None:
    desk = bench(practice())

    result = desk.say("Click Settings, then click Export, then click Back")

    assert (result.ok, result.code, result.steps) == (False, "not_found", 2)
    assert "Done before that: Clicked Settings." in result.reason
    assert desk.desktop.presses("Back") == 0


# Finding


def test_the_eyes_get_a_clean_description(bench: Any) -> None:
    desk = bench(practice("settings"), tree=False)

    assert desk.one("Click the Back button at (75, 137)").ok
    assert desk.desktop.looks == ["Back button"]


def test_the_name_in_another_language(bench: Any) -> None:
    pane = practice("appearance")
    desk = bench(pane)

    assert desk.say("Karanlık modu aç").ok
    assert pane.controls[1].checked is True


def test_a_control_in_another_window_is_not_pressed(bench: Any) -> None:
    other = Pane(2, "Files", (560, 40, 200, 300))
    other.button("Back")
    desk = bench(practice(), other, tree=False)

    result = desk.say("Click the Back button")

    assert (result.ok, result.code) == (False, "not_found")
    assert "Files" in result.reason and "Back in Files" in result.fix
    assert desk.desktop.input() == []


def test_a_window_that_is_named_comes_to_the_front(bench: Any) -> None:
    calculator = Pane(2, "Calculator", (560, 40, 200, 300))
    seven = calculator.button("7", lambda: setattr(calculator, "typed", "7"))
    desk = bench(practice(), calculator)

    assert desk.say("Click 7 on the calculator").ok
    assert calculator.typed == "7" and seven
    assert desk.desktop.panes[0] is calculator


def test_a_page_that_is_still_loading(bench: Any) -> None:
    pane = Pane(1, "Shop")
    desk = bench(pane)

    def load() -> None:
        pane.button("Cart", lambda: setattr(pane, "typed", "cart"))

    desk.clock.after(0.5, load)
    assert desk.say("Click Cart").ok
    assert desk.desktop.presses("Cart") == 1


def test_a_typing_error_finds_the_close_name(bench: Any) -> None:
    pane = practice("settings")
    desk = bench(pane)

    assert desk.say("Click Apearance").ok
    assert pane.done == ["page appearance"]


def browser(desk_of: Any, name: str, seen_for: str) -> tuple[Bench, Pane]:
    """A window with one button, and eyes that point at it whatever it is called."""
    pane = Pane(1, "Edge")
    pane.button(name, lambda: setattr(pane, "typed", "pressed"))
    desk = desk_of(pane)
    box = pane.controls[0].box
    desk.desktop.sees[seen_for] = (pane.box[0] + box[0] + 5, pane.box[1] + box[1] + 5)
    return desk, pane


@pytest.mark.parametrize("answer", ["no", "unclear"])
def test_a_control_with_another_name_is_not_clicked(bench: Any, answer: str) -> None:
    desk, _ = browser(bench, "Favorites", "Delete")
    desk.brain = Seer(answer)

    result = desk.say("Click Delete")

    assert (result.ok, result.code) == (False, "not_found")
    assert "Delete" in result.summary and "Favorites" in result.reason
    assert desk.desktop.input() == []


def test_a_control_with_another_name_is_not_pointed_at(bench: Any) -> None:
    desk, _ = browser(bench, "Refresh", "Recycle Bin")
    desk.brain = Seer("no")

    result = desk.executor().run(Command("point", "Recycle Bin"))

    assert (result.ok, result.code) == (False, "not_found")
    assert not any(kind == "point" and data["point"].found for kind, data in desk.events)


def test_a_control_described_in_other_words_is_clicked(bench: Any) -> None:
    desk, pane = browser(bench, "Open Navigation", "hamburger menu")
    desk.brain = Seer("yes")

    assert desk.say("Click the hamburger menu").ok
    assert pane.typed == "pressed"
    assert "hamburger menu" in desk.brain.questions[0]
    assert "Open Navigation" in desk.brain.questions[0]


def test_without_a_model_to_ask_the_eyes_are_trusted(bench: Any) -> None:
    desk, pane = browser(bench, "Open Navigation", "hamburger menu")

    assert desk.say("Click the hamburger menu").ok
    assert pane.typed == "pressed"


def test_broken_eyes_are_a_model_error_with_a_fix(bench: Any) -> None:
    desk = bench(practice(), tree=False)
    broken = ModelError("Ollama does not answer.", "unreachable", "Start it.")
    desk.desktop.sees["Settings"] = broken

    result = desk.say("Click Settings")

    assert (result.code, result.summary, result.fix) == (
        "model_error",
        "Ollama does not answer.",
        "Start it.",
    )


def rows() -> Pane:
    pane = Pane(1, "Downloads")
    for number, name in enumerate(("Report.txt", "Photo.png", "Notes.md")):
        top = 40 + 60 * number
        pane.controls.append(Control("listitem", name, (20, top, 200, 40)))
        act = lambda name=name: setattr(pane, "typed", f"opened {name}")  # noqa: E731
        pane.controls.append(Control("button", "Open", (300, top, 100, 40), act))
    return pane


def test_several_controls_with_one_name_are_a_question(bench: Any) -> None:
    desk = bench(rows())

    result = desk.say("Click the Open button")

    assert (result.ok, result.code) == (False, "needs_user")
    assert result.summary == "There are 3 controls named Open, so I did not choose one."
    assert "the second Open" in result.fix
    assert desk.desktop.input() == []


def test_hidden_duplicate_control_is_not_an_ambiguous_name(bench: Any) -> None:
    pane = Pane(1, "App")
    pane.controls.append(
        Control("button", "Search", (100, 10, 80, 24), lambda: setattr(pane, "typed", "search"))
    )
    desk = bench(pane)
    desk.desktop.snapshot = lambda *args, **kwargs: Snapshot(
        "App",
        "App",
        (
            Element(1, "button", "Search", None, (150, 50, 80, 24)),
            Element(2, "button", "Search", None, (150, 120, 80, 24), visible=False),
        ),
        "fake",
    )

    assert desk.say("Click Search").ok
    assert pane.typed == "search"


def test_offscreen_delete_duplicate_still_asks(bench: Any) -> None:
    pane = Pane(1, "App")
    pane.controls.append(Control("button", "Delete", (100, 10, 80, 24)))
    desk = bench(pane)
    desk.desktop.snapshot = lambda *args, **kwargs: Snapshot(
        "App",
        "App",
        (
            Element(1, "button", "Delete", None, (150, 50, 80, 24)),
            Element(2, "button", "Delete", None, (150, 120, 80, 24), visible=False),
        ),
        "fake",
    )

    result = desk.say("Click Delete")

    assert (result.ok, result.code) == (False, "needs_user")
    assert "2 controls named Delete" in result.summary
    assert desk.desktop.input() == []


@pytest.mark.parametrize(
    "request_",
    ["Click the second Search button", "Click the Search button at the bottom"],
)
def test_ordinal_and_place_count_a_disabled_duplicate(bench: Any, request_: str) -> None:
    pane = Pane(1, "App")
    pane.controls.append(
        Control("button", "Search", (10, 10, 80, 24), lambda: setattr(pane, "typed", "first"))
    )
    pane.controls.append(Control("button", "Search", (10, 50, 80, 24), enabled=False))
    desk = bench(pane)

    result = desk.say(request_)

    assert (result.ok, result.code) == (False, "not_found")
    assert "greyed out" in result.summary
    assert pane.typed == ""


def test_disabled_duplicate_control_does_not_block_the_enabled_one(bench: Any) -> None:
    pane = Pane(1, "App")
    pane.controls.append(Control("button", "Search", (10, 10, 50, 24), enabled=False))
    pane.controls.append(
        Control("button", "Search", (100, 10, 80, 24), lambda: setattr(pane, "typed", "search"))
    )
    desk = bench(pane)

    assert desk.say("Click Search").ok
    assert pane.typed == "search"


@pytest.mark.parametrize(
    ("request_", "opened"),
    [
        ("Click the second Open button", "Photo.png"),
        ("Click the last Open button", "Notes.md"),
        ("Click the Open button next to Photo.png", "Photo.png"),
        ("Click the Open button at the bottom", "Notes.md"),
    ],
)
def test_words_that_tell_them_apart(bench: Any, request_: str, opened: str) -> None:
    pane = rows()
    desk = bench(pane)

    assert desk.say(request_).ok
    assert pane.typed == f"opened {opened}"


# The right window


def test_a_window_on_top_does_not_get_the_click(bench: Any) -> None:
    pane = practice("settings")
    desk = bench(pane)
    executor = desk.executor()
    scene = executor.finder.look()
    notice = Pane(9, "Crash report", (40, 40, 400, 200))
    notice.button("Close")
    desk.desktop.panes.insert(0, notice)
    spot = executor.finder.named("Back", scene)

    executor._hit(scene, spot)

    assert pane.done == ["page home"]
    assert ("left", "Close") not in desk.desktop.events


def test_a_window_that_stays_on_top_is_named(bench: Any) -> None:
    pane = practice("settings")
    notice = Pane(9, "Crash report", (40, 40, 400, 200))
    desk = bench(pane)
    desk.desktop.panes.insert(0, notice)
    desk.desktop.raise_ = lambda pane: None

    result = desk.say("Click the Back button")

    assert (result.ok, result.code) == (False, "needs_user")
    assert result.summary == "Crash report covers Back, so I did not click."
    assert desk.desktop.input() == []


def test_the_terminal_that_started_localdive_gets_no_text(bench: Any) -> None:
    terminal = Pane(5, "bash", launcher=True)
    desk = bench(terminal)

    result = desk.say('Type "rm notes"')

    assert (result.ok, result.code) == (False, "not_found")
    assert terminal.typed == "" and desk.desktop.input() == []


def test_the_app_behind_the_terminal_gets_the_text(bench: Any) -> None:
    terminal = Pane(5, "bash", (0, 0, 700, 500), launcher=True)
    editor = Pane(2, "Notes")
    desk = bench(terminal, editor)
    desk.desktop.active = terminal

    assert desk.say('Type "hello world"').ok
    assert (editor.typed, terminal.typed) == ("hello world", "")


def test_no_text_when_the_window_does_not_come_to_the_front(bench: Any) -> None:
    terminal = Pane(5, "bash", launcher=True)
    editor = Pane(2, "Notes")
    desk = bench(terminal, editor)
    desk.desktop.active = terminal
    desk.desktop.stubborn.add(2)

    result = desk.say('Type "hello world"')

    assert (result.ok, result.code) == (False, "needs_user")
    assert terminal.typed == "" and editor.typed == ""


def test_a_system_dialog_is_left_to_the_user(bench: Any) -> None:
    dialog = Pane(7, "", app="UserNotificationCenter")
    dialog.button("Allow")
    desk = bench(dialog, practice())
    desk.policy = SafetyPolicy(yolo=True)

    result = desk.say("Click Allow")

    assert (result.ok, result.code) == (False, "needs_user")
    assert desk.desktop.input() == [] and desk.questions == []


# States, fields, lists and sliders


def test_without_names_the_picture_shows_the_state(bench: Any) -> None:
    pane = practice("appearance")
    desk = bench(pane, tree=False)
    desk.brain = Seer("no", "yes")

    result = desk.say("Turn on dark mode")

    assert (result.ok, result.summary) == (True, "dark mode is on now.")
    assert pane.controls[1].checked is True
    assert len(desk.brain.questions) == 2 and "dark mode" in desk.brain.questions[0]


def test_a_state_in_the_picture_that_is_right_already(bench: Any) -> None:
    desk = bench(practice("appearance"), tree=False)
    desk.brain = Seer("yes")

    assert desk.say("Turn on dark mode").ok
    assert desk.desktop.input() == []


def test_an_unknown_state_is_left_alone(bench: Any) -> None:
    desk = bench(practice("appearance"), tree=False)

    result = desk.say("Turn off dark mode")

    assert (result.ok, result.code) == (False, "unverified")
    assert "cannot tell" in result.summary and "click dark mode" in result.fix
    assert desk.desktop.input() == []


def form() -> Pane:
    pane = Pane(1, "Profile")
    pane.controls.append(Control("textbox", "Name", (20, 40, 200, 30), value="old"))
    pane.controls.append(Control("textbox", "City", (20, 90, 200, 30), value=""))
    size = Control("combobox", "Text size", (20, 140, 200, 30), value="Small")
    pane.controls.append(size)

    def choose(name: str) -> Callable[[], None]:
        def act() -> None:
            size.value = name
            pane.controls = pane.controls[:4]

        return act

    def unfold() -> None:
        for number, name in enumerate(("Small", "Medium", "Large")):
            box = (20, 175 + 30 * number, 200, 28)
            pane.controls.append(Control("listitem", name, box, choose(name)))

    size.act = unfold
    volume = Control("slider", "Volume", (20, 290, 200, 30), value="50 %")
    pane.controls.append(volume)

    def key(keys: tuple[str, ...]) -> None:
        if pane.focused is volume and keys[0] in {"left", "right"}:
            change = 5 if keys[0] == "right" else -5
            volume.value = f"{int(volume.value.split()[0]) + change} %"

    pane.on_key = key
    return pane


def test_text_goes_into_the_field(bench: Any) -> None:
    pane = form()
    desk = bench(pane)

    result = desk.say("Type Ada Lovelace into the City field")

    assert (result.ok, result.summary) == (True, 'Typed "Ada Lovelace" into City.')
    assert pane.controls[1].value == "Ada Lovelace"


@pytest.mark.parametrize(
    ("app", "title"),
    [
        ("Spotify", "Spotify"),
        *(
            (browser, page)
            for browser in ("Chrome", "Firefox", "Edge")
            for page in ("Spotify", "YouTube", "Gmail", "WhatsApp", "Facebook")
        ),
    ],
)
def test_search_uses_a_page_field_that_is_not_named_search(
    bench: Any, app: str, title: str
) -> None:
    pane = Pane(1, title, app=app)
    field = Control("textbox", "Entry", (20, 10, 200, 30))
    pane.controls.append(field)

    def enter(keys: tuple[str, ...]) -> None:
        if keys == ("enter",):
            pane.typed = "results"

    pane.on_key = enter
    desk = bench(pane)
    desk.desktop.sees["search field"] = (
        pane.box[0] + field.box[0] + field.box[2] // 2,
        pane.box[1] + field.box[1] + field.box[3] // 2,
    )

    result = desk.executor().run(Command("search", text="funny videos"))

    assert result.ok
    assert desk.desktop.looks == ["search field"]
    assert field.value == "funny videos"
    assert pane.typed == "results"


def test_browser_search_without_a_field_skips_eyes_and_uses_web_search(bench: Any) -> None:
    pane = Pane(1, "Web page", app="Chrome")
    desk = bench(pane)
    url = "https://duckduckgo.com/?q=cats"
    desk.launches[url] = lambda: setattr(pane, "title", "cats - DuckDuckGo")

    result = desk.executor().run(Command("search", text="cats"))

    assert result.ok
    assert desk.desktop.looks == []


def test_browser_search_falls_back_when_the_eyes_fail(bench: Any) -> None:
    pane = Pane(1, "Web page", app="Chrome")
    pane.controls.append(Control("textbox", "Entry", (20, 10, 200, 30)))
    desk = bench(pane)
    desk.desktop.sees["search field"] = ModelError(
        "Ollama does not answer.", "unreachable", "Start it."
    )
    url = "https://duckduckgo.com/?q=cats"
    desk.launches[url] = lambda: setattr(pane, "title", "cats - DuckDuckGo")

    result = desk.executor().run(Command("search", text="cats"))

    assert result.ok
    assert desk.desktop.looks == ["search field"]


def test_browser_search_target_keeps_model_error(bench: Any) -> None:
    pane = Pane(1, "Web page", app="Chrome")
    pane.controls.append(Control("textbox", "Entry", (20, 10, 200, 30)))
    desk = bench(pane)
    desk.desktop.sees["search field"] = ModelError(
        "Ollama does not answer.", "unreachable", "Start it."
    )

    result = desk.say("search for cats on this page")

    assert (result.ok, result.code) == (False, "model_error")
    assert result.summary == "Ollama does not answer."


def test_native_search_keeps_model_error(bench: Any) -> None:
    pane = Pane(1, "Spotify", app="Spotify")
    pane.controls.append(Control("textbox", "Entry", (20, 10, 200, 30)))
    desk = bench(pane)
    desk.desktop.sees["search field"] = ModelError(
        "Ollama does not answer.", "unreachable", "Start it."
    )

    result = desk.say("search for cats")

    assert (result.ok, result.code) == (False, "model_error")
    assert result.summary == "Ollama does not answer."


def labelled(desk: Bench, pane: Pane, label: str, control: Control) -> None:
    """Without a control tree: the bare name is the text beside the control, as on most pages."""
    x, y, width, height = control.box
    pane.controls.append(Control("text", label, (x - 110, y, 100, height)))
    pane.controls.append(control)
    left, top = pane.box[:2]
    desk.desktop.sees[label.casefold()] = (left + x - 60, top + y + 15)
    middle = (left + x + width // 2, top + y + 15)
    for wording in (_SWITCH, _VALUE, _FIELD):
        desk.desktop.sees[wording.format(label.casefold())] = middle


def test_the_eyes_are_asked_for_the_control_beside_the_label(bench: Any) -> None:
    pane = Pane(1, "Settings")
    desk = bench(pane, tree=False)
    size = Control("combobox", "", (140, 40, 120, 30), value="Small")
    labelled(desk, pane, "Text size", size)
    other = len(pane.controls)

    def choose() -> None:
        size.value = "Large"
        del pane.controls[other:]

    entry = Control("listitem", "Large", (140, 72, 120, 28), choose)
    size.act = lambda: pane.controls.append(entry)
    desk.brain = Seer("yes")

    result = desk.say("Set the text size to Large")

    assert (result.ok, result.summary) == (True, "text size is Large now.")
    assert size.value == "Large"
    assert not any(event[0] in {"type", "keys"} for event in desk.desktop.events)


def test_a_list_final_value_is_proof_when_the_click_change_was_missed(
    bench: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    pane = Pane(1, "Settings")
    pane.controls.append(Control("text", "Text size", (20, 40, 100, 30)))
    size = Control("combobox", "Small", (140, 40, 120, 30))
    pane.controls.append(size)

    def choose() -> None:
        size.name = "Large"
        pane.controls.remove(entry)

    entry = Control("listitem", "Large", (140, 72, 120, 28), choose)
    size.act = lambda: pane.controls.append(entry)
    desk = bench(pane)
    desk.desktop.sees[_VALUE.format("text size")] = (250, 95)
    desk.desktop.snapshot = lambda *args, **kwargs: Snapshot(
        "Practice",
        "Settings",
        (
            Element(1, "text", "Text size", None, (70, 80, 100, 30)),
            Element(2, "combobox", "Small", "Small", (190, 80, 120, 30)),
        ),
        "fake",
    )
    desk.brain = Seer("no")
    executor = desk.executor()
    hit = executor._hit

    def miss_change(*args: Any, **kwargs: Any) -> None:
        hit(*args, **kwargs)

    monkeypatch.setattr(executor, "_hit", miss_change)
    command = parse("Set the text size to Large")
    assert command is not None

    result = executor.run(command[0])

    assert (result.ok, result.summary) == (True, "Small is Large now.")
    assert size.name == "Large"


def test_nothing_is_typed_after_a_click_that_did_nothing(bench: Any) -> None:
    pane = Pane(1, "Settings")
    pane.controls.append(Control("text", "Text size", (20, 40, 100, 30)))
    desk = bench(pane, tree=False)
    desk.brain = Seer("no")

    result = desk.say("Set the text size to Large")

    assert (result.ok, result.code) == (False, "unverified")
    assert "nothing changed" in result.summary
    assert desk.desktop.input() == [("left", "Text size")]


def test_a_field_without_a_control_tree_is_replaced(bench: Any) -> None:
    pane = Pane(1, "Profile")
    desk = bench(pane, tree=False)
    name = Control("textbox", "", (140, 40, 120, 30), value="old")
    labelled(desk, pane, "Name", name)
    desk.brain = Seer("yes", "yes")  # it is a text field, and it shows the new text

    assert desk.say("Set the name to Grace").ok
    assert name.value == "Grace"


def test_eyes_ignore_a_disabled_container_over_a_drawn_button(bench: Any) -> None:
    pane = Pane(1, "Practice App")
    launched: list[bool] = []

    def launch() -> None:
        launched.append(True)
        pane.typed = "launched"

    pane.button("Launch", launch)
    desk = bench(pane)
    desk.desktop.snapshot = lambda *args, **kwargs: Snapshot(
        "Practice",
        "Practice App",
        (Element(1, "other", "Practice App", None, pane.box, enabled=False),),
        "fake",
    )

    result = desk.say("Click the Launch button")

    assert result.ok and launched == [True]
    assert desk.desktop.looks == ["Launch button"]


def test_a_plain_text_match_falls_back_to_eyes_for_a_web_button(bench: Any) -> None:
    pane = Pane(1, "Web page", app="Chrome")
    localdive = Pane(2, "localdive", (700, 500, 60, 40), own=True)
    subscribed: list[bool] = []

    def subscribe() -> None:
        subscribed.append(True)
        pane.typed = "subscribed"

    pane.button("Subscribe", subscribe)
    desk = bench(pane, localdive)
    desk.desktop.snapshot = lambda *args, **kwargs: Snapshot(
        "Chrome",
        "Web page",
        (Element(1, "text", "Subscribe", None, (350, 300, 100, 30)),),
        "fake",
    )
    locate = desk.desktop.locate
    click = desk.desktop.click

    def lose_focus(*args: Any, **kwargs: Any) -> Any:
        point = locate(*args, **kwargs)
        desk.desktop.raise_(localdive)
        return point

    def click_after_focus(x: int, y: int, button: str = "left", double: bool = False) -> None:
        if desk.desktop.active is localdive:
            desk.desktop.raise_(pane)
            return
        click(x, y, button, double)

    desk.desktop.locate = lose_focus
    desk.desktop.click = click_after_focus
    target = desk.desktop.target

    def stale_target() -> Any:
        window = target()
        return replace(window, focused=True) if window is not None else None

    desk.desktop.target = stale_target

    result = desk.say("Click the Subscribe button")

    assert result.ok and subscribed == [True]
    assert desk.desktop.looks == ["Subscribe button"]


def test_text_that_lands_in_another_field_is_no_success(bench: Any) -> None:
    pane = Pane(1, "Form")
    desk = bench(pane, tree=False)
    pane.controls.append(Control("text", "Subject", (20, 40, 100, 30)))
    other = Control("textbox", "", (20, 200, 200, 30), value="")
    pane.controls.append(other)
    pane.focused = other
    desk.brain = Seer("no")

    result = desk.say("Type Hello into the Subject field")

    assert (result.ok, result.code) == (False, "unverified")
    assert "did not arrive" in result.summary


def test_text_that_does_not_arrive_is_no_success(bench: Any) -> None:
    pane = form()
    desk = bench(pane)
    desk.desktop.type_text = lambda text: None

    result = desk.say("Type Ada into the City field")

    assert (result.ok, result.code) == (False, "unverified")


def test_text_cut_off_before_the_caret_is_no_success(bench: Any) -> None:
    pane = form()
    pane.focused = pane.controls[0]
    desk = bench(pane)
    desk.desktop.type_text = lambda text: setattr(pane.focused, "value", text[:10])

    result = desk.say('Type "Ada Lovelace"')

    assert (result.ok, result.code) == (False, "unverified")


def test_whole_text_at_the_caret_is_a_success(bench: Any) -> None:
    pane = form()
    pane.focused = pane.controls[1]
    desk = bench(pane)

    result = desk.say('Type "Ada Lovelace"')

    assert result.ok
    assert pane.controls[1].value == "Ada Lovelace"


def test_text_stays_trusted_when_the_focused_control_has_nothing_to_read(bench: Any) -> None:
    pane = Pane(1, "Terminal")
    pane.controls.append(Control("text", "buffer", (0, 0, 200, 300)))
    pane.focused = pane.controls[0]
    desk = bench(pane)

    result = desk.say('Type "ls"')

    assert result.ok


def test_silent_field_update_is_accepted_from_a_fresh_read(bench: Any) -> None:
    pane = form()
    desk = bench(pane)
    executor = desk.executor()

    def write(scene: Any, text: str) -> None:
        pane.controls[1].value = text
        return None

    executor._write = write
    commands = parse("Type Ada into the City field")
    assert commands
    result = executor.run(commands[0])

    assert result.ok
    assert pane.controls[1].value == "Ada"


def test_silent_update_in_the_focused_field_is_accepted(bench: Any) -> None:
    pane = form()
    desk = bench(pane)
    executor = desk.executor()

    def write(scene: Any, text: str) -> None:
        pane.focused = pane.controls[0]
        pane.controls[0].value = text
        return None

    executor._write = write
    commands = parse("Type Ada into the City field")
    assert commands
    result = executor.run(commands[0])

    assert result.ok
    assert pane.controls[0].value == "Ada"


def test_other_text_on_screen_is_not_a_typed_field(bench: Any) -> None:
    pane = form()
    pane.controls.append(Control("textbox", "Notes", (20, 340, 200, 30), value="Ada"))
    desk = bench(pane)
    desk.desktop.type_text = lambda text: None

    result = desk.say("Type Ada into the City field")

    assert (result.ok, result.code) == (False, "unverified")
    assert pane.controls[1].value == ""


def test_a_field_is_replaced_and_emptied(bench: Any) -> None:
    pane = form()
    desk = bench(pane)

    assert desk.say("Replace the text in the Name field with Grace").ok
    assert pane.controls[0].value == "Grace"
    assert desk.say("Clear the Name field").ok
    assert pane.controls[0].value == ""


def test_an_entry_of_a_list_is_chosen(bench: Any) -> None:
    pane = form()
    desk = bench(pane)

    result = desk.say("Set the text size to Large")

    assert (result.ok, result.summary) == (True, "Text size is Large now.")
    assert pane.controls[2].value == "Large"
    assert desk.say("Set the text size to Large").summary == "Text size was already Large."


def test_an_entry_that_is_not_in_the_list(bench: Any) -> None:
    pane = form()
    desk = bench(pane)

    result = desk.say("Set the text size to Huge")

    assert (result.ok, result.code) == (False, "not_found")
    assert "Medium" in result.reason
    assert pane.controls[2].value == "Small"


def test_a_slider_is_moved_with_the_keys(bench: Any) -> None:
    pane = form()
    desk = bench(pane)

    result = desk.say("Set the volume to 80")

    assert (result.ok, result.summary) == (True, "Volume is 80 now.")
    assert pane.controls[3].value == "80 %"


# Apps and windows


def test_an_app_is_started_and_its_window_is_waited_for(bench: Any) -> None:
    desk = bench(practice())
    new = Pane(3, "Calculator")
    desk.launches["calculator"] = lambda: desk.clock.after(2.0, lambda: desk.desktop.add(new))

    result = desk.say("Open the app calculator")

    assert (result.ok, result.summary) == (True, "Calculator is open.")
    assert desk.opened == ["calculator"]


def test_an_open_app_comes_to_the_front(bench: Any) -> None:
    desk = bench(practice(), Pane(3, "Calculator", (300, 200, 200, 200)))

    assert desk.say("Open the app calculator").ok
    assert desk.opened == [] and desk.desktop.panes[0].title == "Calculator"


def test_an_app_that_does_not_exist(bench: Any) -> None:
    desk = bench(practice())

    result = desk.say("Open the app Zorblax Studio")

    assert (result.ok, result.code) == (False, "not_found")
    assert result.summary == "There is no app named Zorblax Studio on this computer."


def test_an_app_without_a_window_is_not_proven(bench: Any) -> None:
    desk = bench(practice())
    desk.launches["daemon"] = lambda: None

    result = desk.say("Open the app daemon")

    assert (result.ok, result.code) == (False, "unverified")


@pytest.mark.parametrize("tree", [True, False])
def test_open_uses_the_control_in_the_window_first(bench: Any, tree: bool) -> None:
    pane = practice()
    desk = bench(pane, tree=tree)
    desk.launches["Settings"] = lambda: None

    assert desk.say("Open Settings").ok
    assert pane.done == ["page settings"] and desk.opened == []


def test_opening_a_file_on_screen_asks_first(bench: Any) -> None:
    pane = Pane(1, "Downloads")
    entry = Control("listitem", "update.bat", (20, 100, 160, 30))
    entry.alternate = lambda: setattr(entry, "selected", True)
    pane.controls.append(entry)
    desk = bench(pane)

    result = desk.say("Open update.bat")

    assert (result.ok, result.summary) == (True, "Double-clicked update.bat.")
    assert entry.selected is True
    assert desk.questions == [
        'Open "update.bat"? This starts a program or an installer from a file.'
    ]
    assert desk.desktop.input() == [("double", "update.bat")]


def test_refusing_to_open_a_file_on_screen_does_nothing(bench: Any) -> None:
    pane = Pane(1, "Downloads")
    entry = Control("listitem", "update.bat", (20, 100, 160, 30))
    entry.alternate = lambda: setattr(entry, "selected", True)
    pane.controls.append(entry)
    desk = bench(pane)
    desk.yes = False

    result = desk.say("Open update.bat")

    assert (result.ok, result.code) == (False, "declined")
    assert entry.selected is None
    assert desk.desktop.input() == []
    assert desk.questions == [
        'Open "update.bat"? This starts a program or an installer from a file.'
    ]


def test_drag_between_uses_the_executor_gate_and_proves_the_covered_area(bench: Any) -> None:
    pane = Pane(1, "Canvas")
    source = Control("button", "Shape", (40, 100, 80, 40), lambda: None)
    destination = Control("button", "Destination", (240, 100, 80, 40))
    pane.controls.extend((source, destination))
    desk = bench(pane)

    result = desk.executor().drag_between((100, 160), (330, 160))

    assert result.ok
    assert source.box == destination.box
    actions = [data for kind, data in desk.events if kind == "action"]
    assert [action["status"] for action in actions] == ["planned", "done"]
    assert actions[0]["action"] == "drag_between"
    assert actions[0]["arguments"] == {"from": (100, 160), "to": (330, 160)}


def test_drag_between_rejects_points_outside_the_front_window(bench: Any) -> None:
    desk = bench(Pane(1, "Canvas"))

    result = desk.executor().drag_between((100, 100), (700, 500))

    assert (result.ok, result.code) == (False, "not_found")
    assert desk.desktop.input() == []


def test_drag_between_reports_an_unchanged_area_as_unverified(bench: Any) -> None:
    desk = bench(Pane(1, "Canvas"))

    result = desk.executor().drag_between((100, 100), (300, 300))

    assert (result.ok, result.code) == (False, "unverified")
    assert desk.desktop.input() == [("drag", None, None)]
    assert len(desk.questions) == 1


def test_drag_between_declines_a_risky_destination(bench: Any) -> None:
    pane = Pane(1, "Canvas")
    pane.controls.append(Control("button", "Delete everything", (240, 100, 120, 40)))
    desk = bench(pane)
    desk.yes = False

    result = desk.executor().drag_between((100, 160), (350, 160))

    assert (result.ok, result.code) == (False, "declined")
    assert desk.desktop.input() == []
    assert "delete something for good" in desk.questions[0]


def test_right_clicking_a_risky_button_asks_first(bench: Any) -> None:
    pane = practice()
    desk = bench(pane)
    desk.yes = False

    result = desk.say("Right-click Delete everything")

    assert (result.ok, result.code) == (False, "declined")
    assert pane.done == []
    assert desk.questions == [
        'Right-click "Delete everything" in Practice App? This can delete something for good.'
    ]


@pytest.mark.parametrize(
    ("words", "action", "summary"),
    [
        ("Close the window", "close", "Closed Practice App."),
        ("Minimize the window", "minimize", "Minimized Practice App."),
    ],
)
def test_close_and_minimize_use_the_window_source(
    bench: Any, words: str, action: str, summary: str
) -> None:
    desk = bench(practice())

    result = desk.one(words)

    assert (result.ok, result.summary, result.how) == (True, summary, "system")
    assert desk.desktop.events == [(action, "Practice App")]


def test_clicking_a_windows_close_button_asks_for_confirmation(bench: Any) -> None:
    pane = Pane(1, "Probe Notes")
    closed: list[bool] = []
    pane.button("close button", lambda: closed.append(True))
    desk = bench(pane)
    desk.yes = False

    result = desk.one("Click close button")

    assert (result.ok, result.code) == (False, "declined")
    assert closed == []
    assert desk.questions == [
        'Click "close button" in Probe Notes? This can close work that is not saved.'
    ]


def _log(desk: Any) -> list[dict[str, Any]]:
    return [json.loads(line) for line in desk.log.read_text().splitlines()]


def test_another_window_title_while_asking_drops_the_approval(bench: Any) -> None:
    pane = Pane(1, "Probe Notes")
    closed: list[bool] = []
    pane.button("close button", lambda: closed.append(True))
    desk = bench(pane)
    asked: list[int] = []

    def other_window_comes_up() -> None:
        asked.append(1)
        if len(asked) == 1:
            pane.title = "Bank Transfer"
        else:
            desk.yes = False

    desk.while_asking = other_window_comes_up

    result = desk.one("Click close button")

    assert (result.ok, result.code) == (False, "declined")
    assert closed == []
    assert desk.desktop.presses("close button") == 0
    assert desk.desktop.input() == []
    assert len(desk.questions) == 2


def test_a_changed_screen_while_asking_drops_the_approval(bench: Any) -> None:
    pane = Pane(1, "Probe Notes")
    closed: list[bool] = []
    pane.button("close button", lambda: closed.append(True))
    desk = bench(pane)
    asked: list[int] = []

    def the_page_changes() -> None:
        asked.append(1)
        if len(asked) == 1:
            pane.controls.append(Control("button", "Other", (300, 200, 150, 100)))
        else:
            desk.yes = False

    desk.while_asking = the_page_changes

    result = desk.one("Click close button")

    assert (result.ok, result.code) == (False, "declined")
    assert closed == []
    assert desk.desktop.input() == []
    assert len(desk.questions) == 2
    assert "approval_dropped" in [row["status"] for row in _log(desk)]


def test_the_new_question_can_be_answered_yes_and_then_runs_once(bench: Any) -> None:
    pane = Pane(1, "Probe Notes")
    closed: list[bool] = []
    pane.button("close button", lambda: closed.append(True))
    desk = bench(pane)
    asked: list[int] = []

    def the_page_changes_once() -> None:
        asked.append(1)
        if len(asked) == 1:
            pane.controls.append(Control("button", "Other", (300, 200, 150, 100)))

    desk.while_asking = the_page_changes_once

    desk.one("Click close button")

    assert len(desk.questions) == 2
    assert closed == [True]


def test_a_screen_that_keeps_changing_never_dispatches(bench: Any) -> None:
    pane = Pane(1, "Probe Notes")
    closed: list[bool] = []
    pane.button("close button", lambda: closed.append(True))
    desk = bench(pane)
    desk.while_asking = lambda: pane.controls.append(
        Control("button", "Other", (300, 100 + 150 * (len(pane.controls) - 1), 150, 100))
    )

    result = desk.one("Click close button")

    assert not result.ok
    assert closed == []
    assert len(desk.questions) == 2


def test_an_unchanged_screen_dispatches_after_one_yes(bench: Any) -> None:
    pane = Pane(1, "Probe Notes")
    closed: list[bool] = []
    pane.button("close button", lambda: closed.append(True))
    desk = bench(pane)

    desk.one("Click close button")

    assert len(desk.questions) == 1
    assert closed == [True]


def test_a_small_animated_region_does_not_drop_the_approval(bench: Any) -> None:
    pane = Pane(1, "Probe Notes")
    closed: list[bool] = []
    pane.button("close button", lambda: closed.append(True))
    desk = bench(pane)
    desk.while_asking = lambda: setattr(pane, "typed", "12:01")

    desk.one("Click close button")

    assert len(desk.questions) == 1
    assert closed == [True]


def test_clicking_title_bar_close_asks_while_dialog_close_does_not(bench: Any) -> None:
    notepad = Pane(1, "Untitled - Notepad")
    closed: list[bool] = []
    notepad.button("Close", lambda: closed.append(True), closes_window=True)
    desk = bench(notepad)
    desk.yes = False

    result = desk.one("Click Close")

    assert (result.ok, result.code) == (False, "declined")
    assert closed == []
    assert desk.questions == [
        'Click "Close" in Untitled - Notepad? This can close work that is not saved.'
    ]

    dialog = Pane(2, "Settings")
    dismissed: list[bool] = []
    dialog.button("Close", lambda: (dismissed.append(True), setattr(dialog, "typed", "closed")))
    dialog_desk = bench(dialog)
    dialog_desk.yes = False

    dialog_result = dialog_desk.one("Click Close")

    assert dialog_result.ok
    assert dismissed == [True]
    assert dialog_desk.questions == []


# What moves on its own, the ring, pauses and stops


def test_a_video_is_no_proof(bench: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    pane = Pane(1, "Player")
    pane.button("Refresh")
    desk = bench(pane)
    capture = desk.desktop.capture

    def playing(monitor: int | None = None) -> Any:
        shot = capture(monitor)
        shade = int(time.monotonic() * 1000) % 200
        shot.image.paste((shade, shade, shade), (300, 250, 500, 400))
        return shot

    monkeypatch.setattr(desk.desktop, "capture", playing)
    result = desk.say("Click Refresh")

    assert (result.ok, result.code) == (False, "unverified")


def test_the_ring_is_never_in_the_picture(bench: Any) -> None:
    desk = bench(practice("settings"))
    capture = desk.desktop.capture
    seen: list[bool] = []

    def spying(monitor: int | None = None) -> Any:
        seen.append(desk.desktop.ring is not None)
        return capture(monitor)

    desk.desktop.capture = spying
    result = desk.say("Click Refresh")

    assert result.code == "unverified" and not any(seen)


def test_a_pause_while_looking_starts_the_command_again(bench: Any) -> None:
    pane = practice("settings")
    desk = bench(pane, tree=False)
    locate = desk.desktop.locate

    def interrupted(*args: Any) -> Any:
        desk.desktop.locate = locate
        desk.stop.pause()
        threading.Timer(0.05, desk.stop.resume).start()
        return locate(*args)

    desk.desktop.locate = interrupted
    assert desk.say("Click Back").ok
    assert pane.done == ["page home"]


def test_a_text_is_not_typed_twice_after_a_pause(bench: Any) -> None:
    pane = form()
    desk = bench(pane)

    def type_text(text: str) -> None:
        pane.controls[1].value = "Ad"
        desk.stop.pause()
        desk.stop.check()

    desk.desktop.type_text = type_text
    threading.Timer(0.2, desk.stop.resume).start()
    result = desk.say("Type Ada into the City field")

    assert (result.ok, result.code) == (False, "needs_user")
    assert pane.controls[1].value == "Ad"


def test_keys_without_an_observed_effect_are_not_done(bench: Any) -> None:
    desk = bench(practice())

    result = desk.one("Press Cmd+N")

    assert (result.ok, result.code, result.changed) == (False, "unverified", False)
    assert result.summary == "I pressed Cmd+N in Practice App, but nothing changed."
    assert desk.desktop.input() == [("keys", "cmd", "n")]


def test_keys_are_not_pressed_again_after_a_pause(bench: Any) -> None:
    pane = form()
    desk = bench(pane)
    press = desk.desktop.press_keys
    left = [2]
    pane.on_key = lambda keys: setattr(pane, "typed", pane.typed + keys[0])

    def press_keys(keys: list[str]) -> None:
        if left[0] == 0:
            left[0] -= 1
            desk.stop.pause()
            threading.Timer(0.05, desk.stop.resume).start()
        desk.stop.check()
        left[0] -= 1
        press(keys)

    desk.desktop.press_keys = press_keys
    assert desk.say("Press down 5 times").ok
    assert pane.keys == [("down",)] * 5


def test_a_stop_ends_a_model_call_at_once_and_its_answer_is_dropped(bench: Any) -> None:
    desk = bench(practice("settings"), tree=False)
    answered = threading.Event()
    locate = desk.desktop.locate

    def slow(*args: Any) -> Any:
        desk.stop.stop()
        answered.wait(5)
        return locate(*args)

    desk.desktop.locate = slow
    started = time.perf_counter()
    result = desk.say("Click Back")
    answered.set()

    assert (result.ok, result.code) == (False, "stopped")
    assert time.perf_counter() - started < 2
    assert desk.desktop.input() == []


def test_during_returns_and_raises_what_the_call_does() -> None:
    stop = KillSwitch()
    assert stop.during(lambda: 7) == 7
    with pytest.raises(ValueError, match="bad"):
        stop.during(lambda: (_ for _ in ()).throw(ValueError("bad")))
    stop.stop()
    with pytest.raises(StoppedError):
        stop.during(lambda: 7)


# What is reported


def test_a_dry_run_only_shows(bench: Any) -> None:
    desk = bench(form())
    desk.policy = SafetyPolicy(dry_run=True)

    for request in ("Click Name", "Type Ada into the City field", "Set the volume to 80"):
        assert desk.say(request).summary.startswith("Would ")
    assert desk.desktop.input() == []


def test_missing_permission_is_for_the_user(bench: Any) -> None:
    desk = bench(practice())

    def refuse(*_: Any) -> None:
        raise PermissionError("macOS does not let localdive use the mouse. Allow it in Settings.")

    desk.desktop.move = refuse
    result = desk.say("Click Settings")

    assert (result.ok, result.code) == (False, "needs_user")
    assert result.summary == "macOS does not let localdive use the mouse. Allow it in Settings."


def test_events_and_the_log_without_the_text(bench: Any) -> None:
    desk = bench(form())

    assert desk.say("Type Rue de Rivoli into the City field").ok

    actions = [data for kind, data in desk.events if kind == "action"]
    assert [data["status"] for data in actions] == ["planned", "done"]
    assert actions[1]["action"] == "type_text"
    assert actions[1]["how"] == "accessibility" and actions[1]["seconds"] > 0
    published = repr(desk.events)
    assert "Rivoli" not in published
    assert "[text omitted]" in published
    done = desk.events[-1][1]
    assert (done["ok"], done["code"]) == (True, "done")
    written = desk.log.read_text()
    assert "Rivoli" not in written
    assert json.loads(written.splitlines()[-1])["arguments"]["target"] == "City field"


def test_changed_view_crops_to_compact_dirty_region_and_falls_back_on_large_changes() -> None:
    from PIL import Image, ImageDraw

    from localdive.a11y.types import Snapshot
    from localdive.agent.executor import _changed_view
    from localdive.agent.scene import Scene
    from localdive.interfaces import Shot
    from localdive.perception.windows import Window

    win = Window(1, title="Editor", app="editor", box=(0, 0, 1200, 800), focused=True)
    snap = Snapshot(source="test", app="editor", window="Editor", elements=())
    base = Image.new("RGB", (1200, 800), "white")
    small = base.copy()
    ImageDraw.Draw(small).rectangle((100, 100, 220, 160), fill="black")
    big = base.copy()
    ImageDraw.Draw(big).rectangle((0, 0, 1199, 799), fill="navy")

    before = Scene(win, (win,), snap, Shot(base, 1, (0, 0), 1.0))
    after_small = Scene(win, (win,), snap, Shot(small, 1, (0, 0), 1.0))
    after_big = Scene(win, (win,), snap, Shot(big, 1, (0, 0), 1.0))

    crop = _changed_view(before, after_small)
    assert crop.size == (185, 125)  # 121x61 dirty rect + 32 px padding on each side

    whole = _changed_view(before, after_big)
    assert whole.size == (1200, 800)


def test_finder_records_compact_dirty_change_and_drops_stale_context(bench: Any) -> None:
    from PIL import Image, ImageDraw

    from localdive.a11y.types import Snapshot
    from localdive.agent.scene import Scene
    from localdive.interfaces import Shot
    from localdive.perception.windows import Window

    desk = bench(practice())
    finder = desk.executor().finder
    win1 = Window(1, title="App", app="app", box=(0, 0, 1200, 800), focused=True)
    win2 = Window(2, title="Other", app="other", box=(0, 0, 1200, 800), focused=True)
    snap = Snapshot(source="test", app="app", window="App", elements=())
    base = Image.new("RGB", (1200, 800), "white")
    popup = base.copy()
    ImageDraw.Draw(popup).rectangle((200, 200, 350, 320), fill="black")

    s_before = Scene(win1, (win1,), snap, Shot(base, 1, (0, 0), 1.0))
    s_after = Scene(win1, (win1,), snap, Shot(popup, 1, (0, 0), 1.0))
    s_other = Scene(win2, (win2,), snap, Shot(popup, 1, (0, 0), 1.0))

    recorded = finder.record_change(s_before, s_after)
    assert recorded is not None
    assert finder.recent_change == recorded
    # Switching windows invalidates the recorded focus instead of reusing a stale region.
    assert finder._focus_for(s_other) is None
    assert finder.recent_change is None

    # Matching window consumes the focus once and clears it.
    recorded = finder.record_change(s_before, s_after)
    assert finder._focus_for(s_after) == recorded
    assert finder.recent_change is None


def test_finder_rejects_empty_target_without_calling_vision_model(bench: Any) -> None:
    desk = bench(practice())
    result = desk.executor().click_on("   ")

    assert (result.ok, result.code) == (False, "not_found")
    assert desk.desktop.looks == []
    assert desk.desktop.input() == []


def test_searching_in_a_terminal_asks_first(bench: Any) -> None:
    pane = Pane(1, "PowerShell", app="PowerShell")
    pane.controls.append(Control("textbox", "Search", (20, 100, 300, 24)))
    desk = bench(pane)
    desk.yes = False

    result = desk.say("Search for cats")

    assert (result.ok, result.code) == (False, "declined")
    assert pane.typed == ""
    assert desk.questions == [
        'Search for "cats" in PowerShell? This types into a terminal, '
        "where text can run as a command."
    ]


def test_clicking_at_a_bare_coordinate_asks_first(bench: Any) -> None:
    pane = Pane(1, "Downloads")
    desk = bench(pane)
    desk.yes = False

    result = desk.executor().click_at(200, 150)

    assert (result.ok, result.code) == (False, "declined")
    assert desk.questions == [
        'Click "200,150" in Downloads? This clicks a place localdive could not identify.'
    ]


@pytest.mark.parametrize(
    ("window", "part", "clicked"),
    [
        ((0, 0, 800, 640), (0, 560, 800, 80), True),
        ((0, 0, 800, 640), (0, 0, 800, 640), False),
        # Another window of localdive, such as its settings, takes the click.
        ((500, 500, 300, 100), (500, 500, 300, 100), False),
    ],
    ids=["see-through part", "visible part", "other window"],
)
def test_the_bar_blocks_only_the_clicks_it_takes(
    bench: Any, window: Any, part: Any, clicked: bool
) -> None:
    pane = practice("settings")
    desk = bench(pane)
    executor = desk.executor()
    executor.finder.bar = lambda: Bar(window, (part,))
    scene = executor.finder.look()
    spot = executor.finder.named("Back", scene)
    desk.desktop.panes.insert(0, Pane(9, "localdive", (0, 0, 800, 640), own=True))
    desk.desktop.raise_ = lambda pane: None

    if clicked:
        assert executor.finder.window_at(spot.place).title == pane.title
    else:
        assert executor.finder.window_at(spot.place).title == "localdive"


@pytest.mark.parametrize(
    ("part", "clicked"),
    [((0, 560, 800, 80), True), ((0, 0, 800, 640), False)],
    ids=["see-through part", "visible part"],
)
def test_the_bar_of_a_running_instance_blocks_only_the_clicks_it_takes(
    bench: Any, part: Any, clicked: bool
) -> None:
    pane = practice("settings")
    desk = bench(pane)
    # `localdive do` has no bar of its own and asks `localdive up` for its bar.
    executor = desk.executor()
    scene = executor.finder.look()
    spot = executor.finder.named("Back", scene)
    desk.desktop.panes.insert(0, Pane(9, "localdive", (0, 0, 800, 640), own=True))
    desk.desktop.raise_ = lambda pane: None
    control = InstanceControl()
    control.bar = lambda: Bar((0, 0, 800, 640), (part,))
    assert control.start(on_show=lambda: None, on_stop=lambda: None)
    try:
        hit = executor.finder.window_at(spot.place)
    finally:
        control.close()

    assert hit.title == (pane.title if clicked else "localdive")


class _DirectA11yAdapter:
    """Wraps a FakeDesktop element source with direct accessibility actions (like AT-SPI2)."""

    def __init__(self, desk: Any, *, allow_invoke: bool = True, allow_text: bool = True) -> None:
        self._desk = desk
        self.allow_invoke = allow_invoke
        self.allow_text = allow_text
        self.invoked: list[str] = []
        self.texts: list[tuple[str, str, bool]] = []
        self.values: list[tuple[str, float]] = []

    def snapshot(self, *args: Any, **kwargs: Any) -> Any:
        snap = self._desk.desktop.snapshot(*args, **kwargs)
        tagged = tuple(
            replace(el, ref=f"atspi:{el.id}") if el.role != "text" else el for el in snap.elements
        )
        return replace(snap, elements=tagged)

    def _control(self, element: Any) -> Control | None:
        pane = self._desk.desktop.panes[0]
        for ctrl in pane.controls:
            if ctrl.role == element.role and ctrl.name == element.name:
                return ctrl
        return None

    def invoke(self, element: Any, *, timeout_s: float = 1.0) -> bool:
        if not self.allow_invoke:
            return False
        ctrl = self._control(element)
        if ctrl is None or not ctrl.enabled:
            return False
        self.invoked.append(ctrl.name)
        if ctrl.act is not None:
            ctrl.act()
        elif ctrl.role in {"checkbox", "switch", "radio"}:
            ctrl.checked = not bool(ctrl.checked)
        return True

    def set_text(
        self, element: Any, text: str, *, replace: bool = True, timeout_s: float = 1.0
    ) -> bool:
        if not self.allow_text:
            return False
        ctrl = self._control(element)
        if ctrl is None or ctrl.role != "textbox":
            return False
        self.texts.append((ctrl.name, text, replace))
        ctrl.value = text if replace else f"{ctrl.value or ''}{text}"
        return True

    def set_value(self, element: Any, value: float, *, timeout_s: float = 1.0) -> bool:
        ctrl = self._control(element)
        if ctrl is None or ctrl.role != "slider":
            return False
        self.values.append((ctrl.name, value))
        ctrl.value = f"{value:g}"
        return True


def test_a11y_actions_always_drives_controls_without_mouse_or_keyboard(bench: Any) -> None:
    pane = Pane(1, "Calculator", app="Calculator")
    clicks: list[str] = []
    pane.button("Seven", lambda: (clicks.append("7"), setattr(pane, "typed", "".join(clicks))))
    pane.controls.append(Control("checkbox", "Scientific", (20, 120, 140, 26), checked=False))
    pane.controls.append(Control("textbox", "Notes", (20, 160, 220, 28), value=""))
    pane.controls.append(Control("slider", "Precision", (20, 200, 180, 24), value="2"))
    desk = bench(pane)
    direct = _DirectA11yAdapter(desk)
    executor = Executor(
        desk.desktop,
        direct,
        desk.desktop,
        desk.desktop,
        lambda: desk.desktop,
        ask=lambda q: True,
        a11y_actions="always",
    )

    assert executor.run(parse("Click Seven")[0]).ok
    assert executor.run(parse("Turn on Scientific")[0]).ok
    assert executor.run(parse('Type "2+2" into Notes')[0]).ok
    assert executor.run(parse("Set Notes to 42")[0]).ok
    assert executor.run(parse("Set Precision to 8")[0]).ok

    assert clicks == ["7"]
    assert direct.invoked == ["Seven", "Scientific"]
    assert direct.texts == [("Notes", "2+2", False), ("Notes", "42", True)]
    assert direct.values == [("Precision", 8.0)]
    # Zero physical mouse moves, clicks, or keystrokes were sent!
    assert desk.desktop.input() == []


def test_a11y_actions_auto_activates_on_wayland_and_falls_back_when_unsupported(
    bench: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    pane = Pane(1, "Calculator", app="Calculator")
    clicks: list[str] = []
    pane.button("Seven", lambda: (clicks.append("7"), setattr(pane, "typed", "".join(clicks))))
    desk = bench(pane)
    direct = _DirectA11yAdapter(desk, allow_invoke=True)
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    executor = Executor(
        desk.desktop,
        direct,
        desk.desktop,
        desk.desktop,
        lambda: desk.desktop,
        ask=lambda q: True,
        a11y_actions="auto",
    )

    assert executor.run(parse("Click Seven")[0]).ok
    assert direct.invoked == ["Seven"]
    assert desk.desktop.input() == []

    # When the widget does not expose an AT-SPI2 Action, Executor falls back to pointer click.
    direct.allow_invoke = False
    assert executor.run(parse("Click Seven")[0]).ok
    assert len(clicks) == 2
    assert desk.desktop.input() != []


def test_a11y_actions_auto_falls_back_when_pointer_click_fails(
    bench: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.delenv("XDG_SESSION_TYPE", raising=False)
    pane = Pane(1, "Calculator", app="Calculator")
    clicks: list[str] = []
    pane.button("Seven", lambda: (clicks.append("7"), setattr(pane, "typed", "".join(clicks))))
    desk = bench(pane)
    direct = _DirectA11yAdapter(desk, allow_invoke=True)

    def broken_click(*args: Any, **kwargs: Any) -> None:
        raise OSError("X11 display unavailable")

    monkeypatch.setattr(desk.desktop, "click", broken_click)
    executor = Executor(
        desk.desktop,
        direct,
        desk.desktop,
        desk.desktop,
        lambda: desk.desktop,
        ask=lambda q: True,
        a11y_actions="auto",
    )

    assert executor.run(parse("Click Seven")[0]).ok
    assert clicks == ["7"]
    assert direct.invoked == ["Seven"]


def test_a11y_actions_turbo_uses_fast_path_skips_glide_and_falls_back(bench: Any) -> None:
    pane = Pane(1, "Calculator", app="Calculator")
    clicks: list[str] = []
    pane.button("Seven", lambda: (clicks.append("7"), setattr(pane, "typed", "".join(clicks))))
    pane.controls.append(Control("textbox", "Notes", (20, 160, 220, 28), value=""))
    pane.controls.append(Control("slider", "Precision", (20, 200, 180, 24), value="2"))
    desk = bench(pane)
    direct = _DirectA11yAdapter(desk, allow_invoke=True)
    shown: list[str] = []
    glides: list[str] = []
    overlay = SimpleNamespace(
        show_point=lambda point, label="": shown.append(label),
        glide_to=lambda point: glides.append(point.note),
        clear=lambda: None,
    )
    executor = Executor(
        desk.desktop,
        direct,
        desk.desktop,
        desk.desktop,
        lambda: desk.desktop,
        ask=lambda q: True,
        overlay=overlay,
        a11y_actions="turbo",
    )

    assert executor.run(parse("Click Seven")[0]).ok
    assert executor.run(parse("Set Notes to 42")[0]).ok
    assert executor.run(parse("Set Precision to 8")[0]).ok
    assert direct.invoked == ["Seven"]
    assert direct.texts == [("Notes", "42", True)]
    assert direct.values == [("Precision", 8.0)]
    assert desk.desktop.input() == []
    # Visual highlight ring stays active, while slow ghost-cursor glide is skipped in turbo mode.
    assert shown == ["Click", "Set", "Set"]
    assert glides == []

    # Hybrid fallback: when a control has no AT-SPI2 action, real pointer click runs instead.
    direct.allow_invoke = False
    assert executor.run(parse("Click Seven")[0]).ok
    assert len(clicks) == 2
    assert desk.desktop.input() != []


def test_a11y_actions_precheck_refuses_occluded_target_before_dispatch(bench: Any) -> None:
    pane = Pane(1, "Calculator", app="Calculator", box=(0, 0, 500, 400))
    cover = Pane(2, "Cover", app="OtherApp", box=(0, 0, 500, 400))
    clicks: list[str] = []
    pane.button("Seven", lambda: (clicks.append("7"), setattr(pane, "typed", "".join(clicks))))
    desk = bench(pane, cover)
    # Keep pane as target while Cover remains visually stacked on top at the button's coordinates.
    desk.desktop.panes = [cover, pane]
    desk.desktop.target = lambda: pane
    desk.desktop.activate = lambda window: False
    direct = _DirectA11yAdapter(desk, allow_invoke=True)
    executor = Executor(
        desk.desktop,
        direct,
        desk.desktop,
        desk.desktop,
        lambda: desk.desktop,
        ask=lambda q: True,
        a11y_actions="turbo",
    )

    result = executor.run(parse("Click Seven")[0])
    assert not result.ok
    assert result.code == "needs_user"
    assert "covers Seven" in result.summary
    assert direct.invoked == []
    assert clicks == []


def test_a11y_actions_never_double_fires_risky_control_on_no_visual_change(bench: Any) -> None:
    pane = Pane(1, "Files", app="Files")
    mouse_clicks: list[str] = []
    # Button with no side effect in FakeDesktop so changed() stays False.
    pane.button("Delete", lambda: None)
    desk = bench(pane)
    direct = _DirectA11yAdapter(desk, allow_invoke=True)
    orig_click = desk.desktop.click

    def spy_click(*args: Any, **kwargs: Any) -> None:
        mouse_clicks.append("click")
        orig_click(*args, **kwargs)

    desk.desktop.click = spy_click
    executor = Executor(
        desk.desktop,
        direct,
        desk.desktop,
        desk.desktop,
        lambda: desk.desktop,
        ask=lambda q: True,
        a11y_actions="turbo",
    )

    result = executor.run(parse("Click Delete")[0])
    assert not result.ok
    assert result.code == "unverified"
    assert direct.invoked == ["Delete"]
    # Because Delete is risky and DoAction already dispatched, pointer fallback must NOT run.
    assert mouse_clicks == []


def test_a11y_actions_never_double_fires_any_dispatched_control(bench: Any) -> None:
    pane = Pane(1, "Calculator", app="Calculator")
    mouse_clicks: list[str] = []
    pane.button("No-op", lambda: None)
    desk = bench(pane)
    direct = _DirectA11yAdapter(desk, allow_invoke=True)
    orig_click = desk.desktop.click

    def spy_click(*args: Any, **kwargs: Any) -> None:
        mouse_clicks.append("click")
        orig_click(*args, **kwargs)

    desk.desktop.click = spy_click
    executor = Executor(
        desk.desktop,
        direct,
        desk.desktop,
        desk.desktop,
        lambda: desk.desktop,
        ask=lambda q: True,
        a11y_actions="turbo",
    )

    result = executor.run(parse("Click No-op")[0])
    assert not result.ok
    assert result.code == "unverified"
    assert direct.invoked == ["No-op"]
    assert mouse_clicks == []


def test_a11y_actions_never_types_again_after_unverified_direct_write(bench: Any) -> None:
    pane = Pane(1, "Editor", app="Editor")
    pane.controls.append(Control("textbox", "Notes", (20, 160, 220, 28), value=""))
    desk = bench(pane)
    direct = _DirectA11yAdapter(desk)

    def unverified_write(
        element: Any, text: str, *, replace: bool = True, timeout_s: float = 1.0
    ) -> bool:
        direct.texts.append((element.name, text, replace))
        return True

    direct.set_text = unverified_write  # type: ignore[method-assign]
    executor = Executor(
        desk.desktop,
        direct,
        desk.desktop,
        desk.desktop,
        lambda: desk.desktop,
        ask=lambda q: True,
        a11y_actions="always",
    )

    result = executor.run(parse('Type "hello" into Notes')[0])
    assert not result.ok
    assert result.code == "unverified"
    assert direct.texts == [("Notes", "hello", False)]
    assert desk.desktop.input() == []


def _infobox(bench: Any, *, shown: bool = True) -> Bench:
    """Ankara on Wikipedia: the population row of the infobox is plain text, not a control."""
    pane = Pane(1, "Ankara - Wikipedia", box=(0, 0, 1600, 1000))
    pane.controls += [
        Control("link", "Turkey", (1290, 420, 60, 20)),
        Control("text", "Population (31 December 2025)", (1118, 872, 405, 36), visible=shown),
        Control("text", "5,910,320", (1314, 907, 209, 68), visible=shown),
        Control("text", "Total population growth", (300, 500, 400, 30), visible=shown),
    ]
    return bench(pane)


@pytest.mark.parametrize(
    "target, middle",
    [("the population", (1320, 890)), ("Population", (1320, 890)), ("5,910,320", (1418, 941))],
)
def test_showing_points_at_visible_text_that_is_or_starts_with_the_target(
    bench: Any, target: str, middle: tuple[int, int]
) -> None:
    desk = _infobox(bench)

    result = desk.executor().run(Command("point", target))

    assert result.ok, result.summary
    assert (result.point.x, result.point.y) == middle
    assert desk.desktop.input() == []


@pytest.mark.parametrize("target", ["Popul", "ation growth"])
def test_showing_needs_whole_words_of_a_text(bench: Any, target: str) -> None:
    desk = _infobox(bench)

    result = desk.executor().run(Command("point", target))

    assert (result.ok, result.code) == (False, "not_found")


def test_showing_takes_a_whole_word_inside_a_text(bench: Any) -> None:
    desk = _infobox(bench)

    result = desk.executor().run(Command("point", "growth"))

    assert result.ok and result.point.box == (300, 500, 400, 30)


def test_text_that_has_to_be_scrolled_into_view_is_not_shown(bench: Any) -> None:
    desk = _infobox(bench, shown=False)

    result = desk.executor().run(Command("point", "the population"))

    assert (result.ok, result.code) == (False, "not_found")


@pytest.mark.parametrize("request_", ["Click the population", "Type 5 into the population"])
def test_clicks_and_typing_still_need_a_control(bench: Any, request_: str) -> None:
    desk = _infobox(bench)

    result = desk.say(request_)

    assert (result.ok, result.code) == (False, "not_found")
    assert desk.desktop.input() == []


#: The lead paragraph of Ankara on Wikipedia. Its links are elements of their own, so they are
#: missing from its text.
LEAD = (338, 427, 1185, 131)
LEAD_TEXT = (
    "is the of . Located in the of , the city has a population of over 5.3 million residents, "
    "making it the second-largest city in the country."
)


def _lead(bench: Any, *more: Control) -> Bench:
    pane = Pane(1, "Ankara - Wikipedia", box=(0, 0, 1600, 1000))
    pane.controls += [
        Control("link", "capital", (420, 430, 60, 20)),
        Control("text", LEAD_TEXT, LEAD),
        *more,
    ]
    return bench(pane)


def test_showing_rings_the_words_of_a_text_that_holds_the_target(bench: Any) -> None:
    desk = _lead(bench)
    asked = []

    def text_box(element: Any, words: str) -> tuple[int, int, int, int]:
        asked.append((element.name, words))
        return (900, 500, 240, 20)

    desk.desktop.text_box = text_box

    result = desk.executor().run(Command("point", "5.3 million residents"))

    assert result.ok, result.summary
    assert result.point.box == (900, 500, 240, 20)
    assert (result.point.x, result.point.y) == (1020, 510)
    assert asked == [(LEAD_TEXT, "5.3 million residents")]
    assert desk.desktop.input() == []


@pytest.mark.parametrize("words_box", ["none", "fails"])
def test_showing_rings_the_whole_text_when_its_words_have_no_box(
    bench: Any, words_box: str
) -> None:
    desk = _lead(bench)
    if words_box == "fails":  # no Text interface, or the app has no extents for the range
        desk.desktop.text_box = lambda element, words: None

    result = desk.executor().run(Command("point", "5.3 million residents"))

    assert result.ok, result.summary
    assert result.point.box == LEAD


def test_the_shortest_text_with_the_words_is_shown(bench: Any) -> None:
    caption = Control("text", "Over 5.3 million residents (2025)", (338, 700, 400, 24))
    desk = _lead(bench, caption)

    result = desk.executor().run(Command("point", "5.3 million residents"))

    assert result.ok and result.point.box == caption.box


def test_two_texts_of_one_length_with_the_words_are_not_chosen_between(bench: Any) -> None:
    desk = _lead(
        bench,
        Control("text", "5.3 million residents in 2024", (338, 700, 400, 24)),
        Control("text", "5.3 million residents in 2025", (338, 740, 400, 24)),
    )

    result = desk.executor().run(Command("point", "5.3 million residents"))

    assert (result.ok, result.code) == (False, "needs_user")
    assert "did not choose one" in result.summary


@pytest.mark.parametrize(
    "command",
    [
        Command("click", "5.3 million residents"),
        Command("type", "5.3 million residents", text="5"),
    ],
)
def test_clicks_and_typing_never_take_words_inside_a_text(bench: Any, command: Command) -> None:
    desk = _lead(bench)

    result = desk.executor().run(command)

    assert (result.ok, result.code) == (False, "not_found")
    assert desk.desktop.input() == []


#: Konya's lead as the accessibility tree reads it: a link such as Turkey stands as a space.
KONYA = (334, 707, 1185, 261)
KONYA_TEXT = (
    "Konya is a major city in central , on the southwestern edge of the Central Anatolian "
    "Plateau. As of 2024, the population of the Metropolitan Province was 2,330,024, making it "
    "the sixth most populous city in the country. It has been an important city since the time "
    "of the Seljuks. The old town lies around a hill."
)
KONYA_PASSAGE = (
    "As of 2024, the population of the Metropolitan Province was 2,330,024, making it the sixth "
    "most populous city in the country. It has been an important city since the time of the "
    "Seljuks."
)


def test_showing_a_text_tells_its_sentence_and_the_next_one(bench: Any) -> None:
    pane = Pane(1, "Konya - Wikipedia", box=(0, 0, 1600, 1000))
    pane.controls += [
        Control("text", KONYA_TEXT, KONYA),
        Control("button", "Save", (100, 100, 80, 30)),
    ]
    desk = bench(pane)

    shown = desk.executor().run(Command("point", "the population of the Metropolitan Province"))
    control = desk.executor().run(Command("point", "Save"))

    assert shown.ok, shown.summary
    assert f'"{KONYA_PASSAGE}"' in shown.summary
    assert "links may be missing" in shown.summary
    assert control.summary == "Save is here."


@pytest.mark.parametrize(
    "text, words, passage",
    [
        ("One. Two three four. Five six. Seven.", "three", "Two three four. Five six."),
        ("No end here with the words", "the words", "No end here with the words"),
        (
            "A long sentence " + "with many words " * 20 + "before the figure of 42 apples, "
            "and more words after it. The next one.",
            "figure",
            "... words with many words with many words with many words before the figure of 42 "
            "apples, and more words after it. The next one.",
        ),
    ],
)
def test_the_passage_of_a_text_is_its_sentence_and_the_next_one(
    text: str, words: str, passage: str
) -> None:
    from localdive.agent.finder import passage_of

    assert passage_of(text, words) == passage
    assert len(passage_of(text * 3, words)) <= 240


#: Konya's population paragraph, which D3 take 1 named by its opening words.
KONYA_OPENING = "As of 2024, the population of the Metropolitan Province was"
KONYA_FIGURES = (
    f"{KONYA_OPENING} 2,330,024, of whom 1,433,861 live in the three urban districts "
    "(Karatay, Selcuklu, Meram), making Konya the sixth most populous city in the country."
)


@pytest.mark.parametrize("words_box", ["rings", "none", "absent"])
def test_showing_rings_the_words_a_text_starts_with(bench: Any, words_box: str) -> None:
    pane = Pane(1, "Konya - Wikipedia", box=(0, 0, 1600, 1000))
    pane.controls += [Control("text", KONYA_FIGURES, (334, 742, 1185, 261))]
    desk = bench(pane)
    asked = []
    if words_box != "absent":

        def text_box(element: Any, words: str) -> tuple[int, int, int, int] | None:
            asked.append((element.name, words))
            return (334, 746, 580, 57) if words_box == "rings" else None

        desk.desktop.text_box = text_box

    result = desk.executor().run(Command("point", KONYA_OPENING))

    assert result.ok, result.summary
    ringed = words_box == "rings"
    assert result.point.box == ((334, 746, 580, 57) if ringed else (334, 742, 1185, 261))
    assert asked == ([] if words_box == "absent" else [(KONYA_FIGURES, KONYA_OPENING)])


def test_showing_a_text_that_is_the_target_rings_it_whole(bench: Any) -> None:
    desk = _infobox(bench)
    asked = []
    desk.desktop.text_box = lambda element, words: asked.append(words) or (1, 1, 1, 1)

    result = desk.executor().run(Command("point", "5,910,320"))

    assert result.ok, result.summary
    assert result.point.box == (1314, 907, 209, 68)
    assert asked == []


def test_a_passage_from_a_cut_name_leaves_out_its_last_word(bench: Any) -> None:
    # A name stops at 120 characters, here inside the figure: "Its population was 2,330,".
    from localdive.a11y.base import clean_name

    name = clean_name(
        "The district lies on the old caravan road east of the city centre and north of the "
        "wide river. Its population was 2,330,024 at the last census."
    )
    pane = Pane(1, "District - Wikipedia", box=(0, 0, 1600, 1000))
    pane.controls += [Control("text", name, (334, 707, 1185, 100))]
    desk = bench(pane)

    result = desk.executor().run(Command("point", "population"))

    assert result.ok, result.summary
    assert '"Its population was ..."' in result.summary
    assert "2,330" not in result.summary


CITIES = (
    "Ankara has 5.9 million people. Bursa has 3.2 million people. İstanbul has 15.7 million people."
)
STREETS = (
    "Berlin hat 3,8 Millionen Einwohner. Die Torstraße ist 2,1 km lang. "
    "Die Friedrichstraße ist 3,3 km lang."
)


@pytest.mark.parametrize(
    "text, words, passage",
    [
        # Case folding makes İ an i with a dot above and ß a double s, word by word.
        (CITIES, "İstanbul", "İstanbul has 15.7 million people."),
        (CITIES, "BURSA", "Bursa has 3.2 million people. İstanbul has 15.7 million people."),
        (STREETS, "Friedrichstraße", "Die Friedrichstraße ist 3,3 km lang."),
        (CITIES, "İzmir", ""),
        (CITIES, "Bursa Ankara", ""),
    ],
)
def test_the_passage_holds_the_words_whatever_their_case(
    text: str, words: str, passage: str
) -> None:
    from localdive.agent.finder import passage_of

    assert passage_of(text, words) == passage


SAO_PAULO = "São Paulo has 11.9 million people. Rio de Janeiro has 6.2 million people."


@pytest.mark.parametrize(
    "text, words, passage",
    [
        # A text is found by a name compared without accents, so the passage is looked for alike.
        (SAO_PAULO, "Sao Paulo", SAO_PAULO),
        (SAO_PAULO, "sao paulo has", SAO_PAULO),
        (CITIES, "Istanbul", "İstanbul has 15.7 million people."),
        (STREETS, "FRIEDRICHSTRASSE", "Die Friedrichstraße ist 3,3 km lang."),
    ],
)
def test_the_passage_holds_the_words_written_without_their_accents(
    text: str, words: str, passage: str
) -> None:
    from localdive.agent.finder import passage_of

    assert passage_of(text, words) == passage


class _EyesOnTheIcon(dict):
    """Eyes that answer every question with the middle of an icon without a name."""

    def __contains__(self, key: object) -> bool:
        return True

    def __getitem__(self, key: object) -> tuple[int, int]:
        return (710, 316)


class _EyesDown(dict):
    """Eyes that cannot answer: the eyes model is down."""

    def __contains__(self, key: object) -> bool:
        return True

    def __getitem__(self, key: object) -> ModelError:
        return ModelError("The eyes model does not answer.", "unreachable", "Start it.")


#: A button without a name, where _EyesOnTheIcon points.
ICON = ("button", "", (700, 300, 20, 32))
#: The Konya paragraph as AT-SPI gives it when the province in it is a link.
KONYA_LINKED = KONYA_TEXT.replace("Metropolitan Province", "")
SAVE_TEXT = ("text", "Click the Save button to keep your changes.", (100, 600, 500, 24))
EDIT_TEXT = ("text", "Edit the title first, then edit the body.", (100, 640, 500, 24))
SAVE_DRAFT = ("button", "Save draft", (700, 300, 90, 32))


def _prose(target: str, text: str) -> list[Any]:
    """Words a number or a kind word is read from: the text answers, with the eyes up or down."""
    page = [ICON, ("text", text, (100, 600, 900, 24))]
    return [
        pytest.param(target, page, eyes, "text", [f'"{text}"'], False, id=f"{target}, eyes {eyes}")
        for eyes in ("up", "down")
    ]


SHOWS = [
    *_prose(
        "the second largest city",
        "Ankara is the second largest city in Turkey after Istanbul. It has 5.9 million people.",
    ),
    *_prose(
        "Top 10 results", "Top 10 results are shown first. The others follow on the next page."
    ),
    *_prose("the list of districts", "The list of districts follows the map."),
    *_prose("the table of contents", "The table of contents names every chapter."),
    *_prose("the field of study", "Her field of study is plant biology."),
    *_prose("the box office", "The film did well at the box office in 2024."),
    *_prose("the link between diet and health", "Doctors study the link between diet and health."),
    *_prose("menu of the day", "The menu of the day is lentil soup."),
    *_prose("item 4", "Read item 4 before you sign."),
    *_prose("option 1", "We chose option 1 for the roof."),
    *_prose("Section 2.1", "Section 2.1 explains the terms."),
    # A control with nearly the name and a text with the words: the user says which.
    *(
        pytest.param(
            "population",
            [("text", KONYA_TEXT, KONYA), ("link", "Population history", (20, 300, 150, 20))],
            eyes,
            "needs_user",
            ["Population history", "Konya is a major city"],
            False,
            id=f"a near-named link elsewhere, eyes {eyes}",
        )
        for eyes in ("up", "down")
    ),
    pytest.param(
        "Save",
        [SAVE_DRAFT, ("text", "Drafts save on their own every minute.", (100, 600, 500, 24))],
        "up",
        "needs_user",
        ["Save draft", "Drafts save on their own every minute."],
        False,
        id="Save draft beside a text with save",
    ),
    # A label that is only a part of the target is no text that is the target itself.
    pytest.param(
        "the population of the Metropolitan Province",
        [
            ("text", KONYA_TEXT, KONYA),
            ("text", "Population", (1500, 300, 120, 20)),
            ("link", "Metropolitan Province", (20, 900, 160, 20)),
        ],
        "up",
        "needs_user",
        ["Metropolitan Province", '"Population"'],
        False,
        id="a label with a part of the target beside a near-named link",
    ),
    # A link inside the text is a part of it.
    *(
        pytest.param(
            "the population of the Metropolitan Province",
            [("text", KONYA_LINKED, KONYA), ("link", "Metropolitan Province", (640, 742, 170, 20))],
            eyes,
            "text",
            ["2,330,024"],
            False,
            id=f"a link inside the sentence, eyes {eyes}",
        )
        for eyes in ("up", "down")
    ),
    # A text that is the target itself, as a heading beside a link to its main article.
    *(
        pytest.param(
            name,
            [
                ("text", name, (334, 400, 400, 30)),
                ("link", f"{name} of Konya", (334, 440, 200, 20)),
            ],
            "up",
            "point",
            (534, 415),
            False,
            id=f"the {name} heading beside a link to {name} of Konya",
        )
        for name in ("History", "Economy")
    ),
    # A visible text with the same words beats a control out of view.
    *(
        pytest.param(
            "History",
            [
                ("text", "History", (334, 400, 400, 30)),
                Control("link", "History", (334, 1400, 100, 20), visible=False),
            ],
            eyes,
            "point",
            (534, 415),
            False,
            id=f"the History heading beside an off-screen History link, eyes {eyes}",
        )
        for eyes in ("up", "down")
    ),
    # A visible control still wins over visible text with the same name.
    pytest.param(
        "History",
        [
            ("text", "History", (334, 400, 400, 30)),
            ("link", "History", (334, 440, 100, 20)),
        ],
        "up",
        "point",
        (384, 450),
        False,
        id="a visible History link beside the History heading",
    ),
    # Multiple off-screen controls do not block a visible heading with the same words.
    pytest.param(
        "History",
        [
            ("text", "History", (334, 400, 400, 30)),
            Control("button", "History", (334, 1400, 100, 20), visible=False),
            Control("button", "History", (334, 1500, 100, 20), visible=False),
        ],
        "up",
        "point",
        (534, 415),
        False,
        id="the History heading beside two off-screen History buttons",
    ),
    # Two visible headings with the same words ask instead of pointing off screen.
    pytest.param(
        "History",
        [
            ("text", "History", (334, 400, 400, 30)),
            ("text", "History", (334, 600, 400, 30)),
            Control("link", "History", (334, 1400, 100, 20), visible=False),
        ],
        "up",
        "needs_user",
        ["2 texts with History", "did not choose one"],
        False,
        id="two visible History headings beside an off-screen History link",
    ),
    # Only a visible text with the same words beats an off-screen control, not prose holding it.
    pytest.param(
        "History",
        [
            ("text", "The city has a long history in Anatolia.", (334, 400, 500, 30)),
            Control("link", "History", (334, 1400, 100, 20), visible=False),
        ],
        "down",
        "point",
        (384, 1410),
        False,
        id="an off-screen History link beside prose mentioning history",
    ),
    # Asking for a control kind still targets the link rather than the plain heading.
    pytest.param(
        "the History link",
        [
            ("text", "History", (334, 400, 400, 30)),
            Control("link", "History", (334, 1400, 100, 20), visible=False),
        ],
        "down",
        "point",
        (384, 1410),
        False,
        id="the History link beside a visible History heading",
    ),
    # Nearly the name, and no text holds it: the control.
    pytest.param("Save", [SAVE_DRAFT], "up", "point", (745, 316), False, id="Save draft alone"),
    # A kind word at the end asks for a control, and the help text is no answer without the eyes.
    pytest.param(
        "the Save button", [ICON, SAVE_TEXT], "up", "point", (710, 316), True, id="Save button"
    ),
    pytest.param(
        "the second Edit link", [ICON, EDIT_TEXT], "up", "point", (710, 316), True, id="Edit link"
    ),
    pytest.param(
        "the Save button",
        [ICON, SAVE_TEXT],
        "down",
        "model_error",
        [],
        True,
        id="Save button, eyes down",
    ),
    pytest.param(
        "the Save button",
        [SAVE_TEXT],
        "finding nothing",
        "not_found",
        [],
        True,
        id="Save button, eyes finding nothing",
    ),
]


@pytest.mark.parametrize("target, controls, eyes, outcome, expected, asked", SHOWS)
def test_a_show_of_words_takes_a_text_and_a_show_of_a_kind_asks_for_a_control(
    bench: Any,
    target: str,
    controls: list[Any],
    eyes: str,
    outcome: str,
    expected: Any,
    asked: bool,
) -> None:
    pane = Pane(1, "Notes", box=(0, 0, 1600, 1000))
    pane.controls += [
        replace(control) if isinstance(control, Control) else Control(*control)
        for control in controls
    ]
    desk = bench(pane)
    desk.desktop.sees = {"up": _EyesOnTheIcon(), "down": _EyesDown()}.get(eyes, {})

    result = desk.executor().run(Command("point", target))

    if outcome in ("needs_user", "model_error", "not_found"):
        assert (result.ok, result.code) == (False, outcome), result.summary
    else:
        assert result.ok, result.summary
    if outcome == "point":
        assert (result.point.x, result.point.y) == expected
    else:
        assert all(words in result.summary for words in expected), result.summary
    assert bool(desk.desktop.looks) == asked


def test_clicking_still_takes_an_off_screen_control_over_visible_text(bench: Any) -> None:
    pane = Pane(1, "Notes", box=(0, 0, 1600, 1000))
    pane.controls += [
        Control("text", "History", (334, 400, 400, 30)),
        Control("link", "History", (334, 1400, 100, 20), visible=False),
    ]
    desk = bench(pane)
    executor = desk.executor()

    click_spot = executor.find("History")
    show_spot = executor.find("History", texts=True)

    assert click_spot.element is not None
    assert (click_spot.element.role, click_spot.element.visible, click_spot.place) == (
        "link",
        False,
        (384, 1410),
    )
    assert show_spot.element is not None
    assert (show_spot.element.role, show_spot.element.visible, show_spot.place) == (
        "text",
        True,
        (534, 415),
    )

    executor.run(Command("click", "History"))
    assert desk.desktop.pointer == (384, 1410)
    assert desk.desktop.looks == []
