import base64
import json
import threading
from io import BytesIO
from pathlib import Path
from typing import Any, cast

import pytest
from PIL import Image

from fake_desktop import Clock, Desktop, Pane
from localdive.agent.commands import Command
from localdive.agent.executor import Executor, StepResult
from localdive.agent.loop import AgentLoop, parse_json_calls
from localdive.agent.scope import ScopedWindows
from localdive.agent.tools import tool_names, tool_schemas
from localdive.events import EventBus
from localdive.interfaces import BrainReply, Point, Shot
from localdive.perception.windows import Window
from localdive.safety.killswitch import KillSwitch
from localdive.safety.policy import SafetyPolicy


def native(name: str, arguments: dict[str, Any]) -> BrainReply:
    return BrainReply(
        tool_calls=[
            {
                "id": "call-1",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(arguments)},
            }
        ]
    )


class FakeBrain:
    def __init__(self, replies: list[BrainReply]) -> None:
        self.replies = iter(replies)
        self.calls: list[tuple[list[dict], list[dict]]] = []
        self.vision = True

    def step(self, messages: list[dict], tools: list[dict]) -> BrainReply:
        self.calls.append((messages, tools))
        return next(self.replies)


class FakeScreen:
    def __init__(self) -> None:
        self.captures = 0

    def monitor_at(self, place: tuple[int, int]) -> int:
        return 1

    def capture(self, monitor: int | None = None) -> Shot:
        self.captures += 1
        return Shot(Image.new("RGB", (100, 100), "white"), 1, (0, 0), 1.0)


class FakeGrounder:
    def __init__(self, points: list[Point] | None = None) -> None:
        self.points = points
        self.targets: list[str] = []
        self.windows: list[Window | None] = []

    def locate(self, shot: Shot, target: str, window: Window | None = None) -> Point:
        self.targets.append(target)
        self.windows.append(window)
        if self.points is not None:
            return self.points.pop(0)
        return Point(10, 20, note=target)


class FakeWindows:
    def target(self) -> Window | None:
        return Window(7, title="Editor", app="TestApp", box=(0, 0, 400, 300))


class MonitorScreen(FakeScreen):
    def __init__(self) -> None:
        super().__init__()
        self.requested: list[int | None] = []

    def monitor_at(self, place: tuple[int, int]) -> int:
        return 2

    def capture(self, monitor: int | None = None) -> Shot:
        self.captures += 1
        self.requested.append(monitor)
        return Shot(Image.new("RGB", (100, 100), "white"), monitor or 1, (0, 0), 1.0)


class MonitorWindows(FakeWindows):
    def target(self) -> Window | None:
        return Window(7, title="Editor", app="TestApp", box=(2000, 100, 400, 300))


class RecordingActuator:
    def __init__(self) -> None:
        self.events: list[tuple[Any, ...]] = []

    def move(self, x: int, y: int, glide: float = 0.0) -> None:
        self.events.append(("move", x, y))

    def click(self, x: int, y: int, button: str = "left", double: bool = False) -> None:
        self.events.append(("click", x, y, button, double))

    def double_click(self, x: int, y: int, button: str = "left") -> None:
        self.click(x, y, button, True)

    def right_click(self, x: int, y: int) -> None:
        self.click(x, y, "right")

    def drag(self, start: tuple[int, int], end: tuple[int, int]) -> None:
        self.events.append(("drag", start, end))

    def type_text(self, text: str) -> None:
        self.events.append(("type", text))

    def press_keys(self, keys: list[str]) -> None:
        self.events.append(("keys", keys))

    def scroll(
        self,
        direction: str,
        amount: int = 5,
        x: int | None = None,
        y: int | None = None,
    ) -> None:
        self.events.append(("scroll", direction, amount, x, y))


class FakeOverlay:
    def __init__(self, answers: list[bool] | None = None) -> None:
        self.answers = answers or []
        self.points: list[tuple[Point, str]] = []
        self.prompts: list[str] = []
        self.clears = 0

    def clear(self) -> None:
        self.clears += 1

    def show_point(self, point: Point, label: str = "") -> None:
        self.points.append((point, label))

    def ask_confirm(self, prompt: str) -> bool:
        self.prompts.append(prompt)
        return self.answers.pop(0) if self.answers else False


def make_loop(
    brain: FakeBrain,
    *,
    grounder: FakeGrounder | None = None,
    overlay: FakeOverlay | None = None,
    policy: SafetyPolicy | None = None,
    bus: EventBus | None = None,
    stop: KillSwitch | None = None,
    log_path: Path | None = None,
    max_side: int = 1280,
    screen: FakeScreen | None = None,
    windows: Any = None,
    executor: Any = None,
) -> tuple[AgentLoop, RecordingActuator, FakeScreen]:
    actuator = RecordingActuator()
    screen = screen or FakeScreen()
    loop = AgentLoop(
        brain,
        screen,
        grounder or FakeGrounder(),
        actuator,
        overlay=overlay,
        policy=policy,
        bus=bus,
        stop=stop,
        sleep=lambda seconds: None,
        windows=cast(Any, windows or FakeWindows()),
        log_path=log_path,
        max_side=max_side,
        executor=executor,
    )
    return loop, actuator, screen


class FakeExecutor:
    """Records executor commands without a real desktop."""

    def __init__(self) -> None:
        self.step = 0
        self.calls: list[Any] = []

    def run(self, command: Any) -> StepResult:
        self.calls.append(command)
        return StepResult(True, f"Did {command.action}.", changed=True)

    def click_on(self, target: str, button: str = "left", double: bool = False) -> StepResult:
        self.calls.append(("click", target, button, double))
        return StepResult(True, f"Clicked {target}.", changed=True)


def test_three_step_task_uses_one_capture_per_step(tmp_path: Path) -> None:
    brain = FakeBrain(
        [
            native("click", {"target": "OK"}),
            BrainReply(content='{"action":"type_text","arguments":{"text":"hello"}}'),
            native("done", {"summary": "Finished"}),
        ]
    )
    log_path = tmp_path / "actions.jsonl"
    events: list[dict[str, Any]] = []
    bus = EventBus()
    bus.on("action", lambda **data: events.append(data))
    loop, actuator, screen = make_loop(brain, bus=bus, log_path=log_path)

    result = loop.run("Test the app")

    assert result.ok
    assert result.steps == 3
    assert actuator.events == [("click", 10, 20, "left", False), ("type", "hello")]
    assert screen.captures == 3
    assert brain.calls[0][1] == tool_schemas("do")
    logged = log_path.read_text()
    assert "hello" not in logged
    assert "[text omitted]" in logged
    published = json.dumps(events)
    assert "hello" not in published
    assert "[text omitted]" in published


def test_loop_captures_the_monitor_of_the_active_window() -> None:
    brain = FakeBrain([native("done", {"summary": "Done"})])
    screen = MonitorScreen()
    loop, _, _ = make_loop(brain, screen=screen, windows=MonitorWindows())

    result = loop.run("Check the screen")

    assert result.ok
    assert screen.requested == [2]


def test_vision_brain_receives_downscaled_screenshot_on_every_step() -> None:
    brain = FakeBrain(
        [native("click", {"target": "OK"}), native("done", {"summary": "Finished"})]
    )
    loop, _, _ = make_loop(brain, max_side=40)

    result = loop.run("Test the app")

    assert result.ok
    assert len(brain.calls) == 2
    for messages, _ in brain.calls:
        content = messages[-1]["content"]
        assert isinstance(content, list)
        assert content[0]["type"] == "text"
        assert content[1]["type"] == "image_url"
        encoded = content[1]["image_url"]["url"].split(",", 1)[1]
        with Image.open(BytesIO(base64.b64decode(encoded))) as image:
            assert image.size == (40, 40)


def test_text_brain_receives_action_results_and_grounder_notes() -> None:
    brain = FakeBrain(
        [native("click", {"target": "OK"}), native("done", {"summary": "Finished"})]
    )
    brain.vision = False
    loop, _, _ = make_loop(brain)

    result = loop.run("Test the app")

    assert result.ok
    first = brain.calls[0][0][-1]["content"]
    second = brain.calls[1][0][-1]["content"]
    assert isinstance(first, str)
    assert isinstance(second, str)
    assert "Active window: TestApp Editor" in first
    assert "Recent actions:\nNo actions yet." in first
    assert "Recent actions:\nclick OK: done" in second
    assert "Grounder notes:\nOK: OK at (10, 20)" in second


def test_executor_receives_tolerant_arguments_and_its_result_reaches_history() -> None:
    class RecordingExecutor:
        step = 0

        def __init__(self) -> None:
            self.clicks: list[tuple[str, str, bool]] = []

        def click_on(
            self, target: str, button: str = "left", double: bool = False
        ) -> StepResult:
            self.clicks.append((target, button, double))
            return StepResult(True, "Clicked the verified Save control.", changed=True)

    brain = FakeBrain(
        [
            native(
                "click",
                {"target": "Save", "button": None, "double": "false", "extra": "ignored"},
            ),
            native("done", {"summary": "Saved"}),
        ]
    )
    brain.vision = False
    executor = RecordingExecutor()
    loop, _, _ = make_loop(brain)
    loop.executor = executor  # type: ignore[assignment]

    result = loop.run("Save the document")

    assert result.ok
    assert executor.clicks == [("Save", "left", False)]
    assert "Clicked the verified Save control." in brain.calls[1][0][-1]["content"]


def test_a_no_ends_the_task_without_clicking() -> None:
    brain = FakeBrain(
        [
            native("click", {"target": "Send"}),
            native("done", {"summary": "Cancelled"}),
        ]
    )
    overlay = FakeOverlay([False])
    bus = EventBus()
    replies: list[bool] = []
    bus.on("confirm_reply", lambda **data: replies.append(data["approved"]))
    loop, actuator, _ = make_loop(brain, overlay=overlay, bus=bus)

    result = loop.run("Reply to the message")

    assert (result.ok, result.code) == (False, "declined")
    assert len(brain.calls) == 1
    assert actuator.events == []
    assert replies == [False]
    assert "Allow click?" in overlay.prompts[0]


class ChangingScreen(FakeScreen):
    """A screen whose color can change while a question is open."""

    def __init__(self) -> None:
        super().__init__()
        self.color = "white"

    def capture(self, monitor: int | None = None) -> Shot:
        self.captures += 1
        return Shot(Image.new("RGB", (100, 100), self.color), 1, (0, 0), 1.0)


class AskingOverlay(FakeOverlay):
    """Runs something while the question is open, like a person who waits."""

    def __init__(self, answers: list[bool], meanwhile: Any) -> None:
        super().__init__(answers)
        self.meanwhile = meanwhile

    def ask_confirm(self, prompt: str) -> bool:
        self.meanwhile(len(self.prompts))
        return super().ask_confirm(prompt)


def test_a_changed_screen_after_a_yes_asks_again_and_never_clicks_on_the_old_yes() -> None:
    screen = ChangingScreen()
    overlay = AskingOverlay(
        [True, False], lambda number: setattr(screen, "color", "black") if number == 0 else None
    )
    bus = EventBus()
    logged: list[str] = []
    bus.on("action", lambda **data: logged.append(data["status"]))
    brain = FakeBrain([native("click", {"target": "Send"}), native("done", {"summary": "Sent"})])
    loop, actuator, _ = make_loop(brain, overlay=overlay, bus=bus, screen=screen)

    result = loop.run("Click Send")

    assert (result.ok, result.code) == (False, "declined")
    assert actuator.events == []
    assert len(overlay.prompts) == 2
    assert "approval_dropped" in logged


def test_a_new_window_after_a_yes_asks_again_in_the_llm_path() -> None:
    class Switching(FakeWindows):
        title = "Editor"

        def target(self) -> Window | None:
            return Window(7, title=self.title, app="TestApp", box=(0, 0, 400, 300))

    windows = Switching()
    overlay = AskingOverlay(
        [True, False], lambda number: setattr(windows, "title", "Bank") if number == 0 else None
    )
    brain = FakeBrain([native("click", {"target": "Send"}), native("done", {"summary": "Sent"})])
    loop, actuator, _ = make_loop(brain, overlay=overlay, windows=windows)

    result = loop.run("Click Send")

    assert (result.ok, result.code) == (False, "declined")
    assert actuator.events == []
    assert len(overlay.prompts) == 2


def test_a_yes_on_an_unchanged_screen_clicks_once_in_the_llm_path() -> None:
    screen = ChangingScreen()
    overlay = AskingOverlay([True], lambda number: None)
    brain = FakeBrain([native("click", {"target": "Send"}), native("done", {"summary": "Sent"})])
    loop, actuator, _ = make_loop(brain, overlay=overlay, screen=screen)

    assert loop.run("Click Send").ok
    assert len(overlay.prompts) == 1
    assert actuator.events == [("click", 10, 20, "left", False)]


def test_a_screen_that_keeps_changing_never_clicks_in_the_llm_path() -> None:
    screen = ChangingScreen()
    colors = iter(["black", "red", "blue", "green"])
    overlay = AskingOverlay([True, True], lambda number: setattr(screen, "color", next(colors)))
    brain = FakeBrain([native("click", {"target": "Send"}), native("done", {"summary": "Sent"})])
    loop, actuator, _ = make_loop(brain, overlay=overlay, screen=screen)

    result = loop.run("Click Send")

    assert not result.ok
    assert actuator.events == []
    assert len(overlay.prompts) == 2


def test_a_screen_that_changes_while_the_eyes_look_after_a_yes_is_never_clicked() -> None:
    """The grounder is a model call of seconds. The yes must hold after it, right before input."""
    screen = ChangingScreen()

    class SlowEyes(FakeGrounder):
        def locate(self, shot: Shot, target: str, window: Window | None = None) -> Point:
            screen.color = "black"
            return super().locate(shot, target, window)

    overlay = AskingOverlay([True], lambda number: None)
    brain = FakeBrain([native("click", {"target": "Send"}), native("done", {"summary": "Sent"})])
    loop, actuator, _ = make_loop(brain, overlay=overlay, screen=screen, grounder=SlowEyes())

    result = loop.run("Click Send")

    assert (result.ok, result.code) == (False, "unverified")
    assert actuator.events == []


class PlayingScreen(FakeScreen):
    """A video in a corner of the window, 5 percent of it, with another frame each time."""

    def capture(self, monitor: int | None = None) -> Shot:
        self.captures += 1
        image = Image.new("RGB", (100, 100), "white")
        color = (40 + self.captures * 37 % 200, 0, 0)
        image.paste(color, (70, 70, 90, 95))
        return Shot(image, 1, (0, 0), 1.0)


def test_a_video_in_the_window_does_not_take_the_yes_away_in_the_llm_path() -> None:
    overlay = AskingOverlay([True], lambda number: None)
    brain = FakeBrain([native("click", {"target": "Send"}), native("done", {"summary": "Sent"})])
    loop, actuator, _ = make_loop(brain, overlay=overlay, screen=PlayingScreen())

    assert loop.run("Click Send").ok
    assert len(overlay.prompts) == 1
    assert actuator.events == [("click", 10, 20, "left", False)]


def test_stop_event_mid_task() -> None:
    brain = FakeBrain(
        [native("click", {"target": "OK"}), native("done", {"summary": "Late"})]
    )
    bus = EventBus()
    stop = KillSwitch()
    loop, actuator, _ = make_loop(brain, bus=bus, stop=stop)
    bus.on(
        "action",
        lambda **data: bus.emit("stop", source="test")
        if data["status"] == "planned"
        else None,
    )

    result = loop.run("Stop safely")

    assert not result.ok
    assert result.summary == "Task stopped"
    assert result.steps == 1
    assert len(actuator.events) == 1


def test_stop_discards_a_late_language_model_answer() -> None:
    returned = threading.Event()
    release = threading.Event()

    class BlockingBrain:
        vision = False

        def step(self, messages: list[dict], tools: list[dict]) -> BrainReply:
            release.wait(1)
            returned.set()
            return native("done", {"summary": "Late"})

    switch = KillSwitch()
    loop, actuator, _ = make_loop(BlockingBrain(), stop=switch)
    threading.Timer(0.05, switch.stop).start()

    result = loop.run("Get the document ready")

    assert (result.ok, result.code) == (False, "stopped")
    assert actuator.events == []
    assert not returned.is_set()
    release.set()


@pytest.mark.parametrize("target", ["", "   ", None])
def test_click_requires_a_target_before_grounding(target: str | None) -> None:
    brain = FakeBrain([native("click", {"target": target}), native("done", {"summary": "Stopped"})])
    bus = EventBus()
    errors: list[str] = []
    bus.on("error", lambda **data: errors.append(data["error"]))
    brain.vision = False
    grounder = FakeGrounder()
    loop, actuator, _ = make_loop(brain, grounder=grounder, bus=bus)

    loop.run("Click Send")

    assert len(errors) == 1
    assert "target" in errors[0]
    retry_messages, _ = brain.calls[1]
    assert errors[0] in retry_messages[-1]["content"]
    assert grounder.targets == []
    assert actuator.events == []


def test_confirmed_click_uses_grounded_target() -> None:
    brain = FakeBrain([native("click", {"target": "Send"}), native("done", {"summary": "Sent"})])
    grounder = FakeGrounder([Point(30, 40)])
    loop, actuator, _ = make_loop(brain, grounder=grounder, overlay=FakeOverlay([True]))

    assert loop.run("Click Send").ok
    assert grounder.targets == ["Send"]
    assert [window.id for window in grounder.windows if window] == [7]
    assert actuator.events == [("click", 30, 40, "left", False)]


def test_not_found_recovery() -> None:
    brain = FakeBrain(
        [
            native("click", {"target": "Missing"}),
            native("click", {"target": "OK"}),
            native("done", {"summary": "Recovered"}),
        ]
    )
    grounder = FakeGrounder([Point(0, 0, found=False), Point(30, 40)])
    loop, actuator, _ = make_loop(brain, grounder=grounder)

    result = loop.run("Find the right button")

    assert result.ok
    assert actuator.events == [("click", 30, 40, "left", False)]


def test_malformed_json_recovery() -> None:
    brain = FakeBrain(
        [BrainReply(content="I cannot format this"), native("done", {"summary": "Recovered"})]
    )
    bus = EventBus()
    errors: list[str] = []
    bus.on("error", lambda **data: errors.append(data["error"]))
    loop, _, _ = make_loop(brain, bus=bus)

    result = loop.run("Recover")

    assert result.ok
    assert result.steps == 2
    assert len(errors) == 1
    assert "valid action" in errors[0]


def test_dry_run_draws_without_acting() -> None:
    brain = FakeBrain(
        [native("click", {"target": "OK"}), native("done", {"summary": "Previewed"})]
    )
    overlay = FakeOverlay()
    loop, actuator, _ = make_loop(brain, overlay=overlay, policy=SafetyPolicy(dry_run=True))

    result = loop.run("Preview a click")

    assert result.ok
    assert actuator.events == []
    assert overlay.points[0][1] == "Would click"


def test_show_me_registry_and_json_fallback() -> None:
    schemas = tool_schemas("show")
    names = tool_names("show")

    assert names == {"point", "wait", "say", "ask_user", "done", "fail"}
    assert "click" not in names
    schemas[0]["function"]["name"] = "changed"
    assert tool_schemas("show")[0]["function"]["name"] == "point"

    calls = parse_json_calls(
        '```json\n{"action":"point","target":"Save","note":"Here"}\n```'
    )
    assert calls[0].name == "point"
    assert calls[0].arguments == {"target": "Save", "note": "Here"}


def test_the_same_action_shares_a_fingerprint_across_shapes() -> None:
    from localdive.agent.loop import _fingerprint

    assert _fingerprint("click", {"target": "OK"}) == _fingerprint(
        "click", {"target": " ok ", "button": "left", "double": False}
    )
    assert _fingerprint("type_text", {"text": "ha", "target": "Answer"}) == _fingerprint(
        "type_text", {"text": "ha", "target": " answer ", "enter": False}
    )
    assert _fingerprint("type_text", {"text": "a  b"}) != _fingerprint(
        "type_text", {"text": "a b"}
    )
    assert _fingerprint("type_text", {"text": "ha"}) != _fingerprint(
        "type_text", {"text": "ha", "enter": True}
    )
    assert _fingerprint("point", {"target": "Save", "note": "one"}) == _fingerprint(
        "point", {"target": "save", "note": "the same one"}
    )
    assert _fingerprint("click", {"target": "OK"}) != _fingerprint(
        "click", {"target": "OK", "double": True}
    )
    assert _fingerprint("scroll", {"direction": "down"}) != _fingerprint(
        "scroll", {"direction": "up"}
    )
    assert _fingerprint("type_text", {"text": "ha"}) != _fingerprint(
        "type_text", {"text": "ho"}
    )
    assert _fingerprint("open", {"what": "/tmp/Report"}) != _fingerprint(
        "open", {"what": "/tmp/report"}
    )


@pytest.mark.parametrize("native_tools", [False, True])
def test_repeated_type_plan_requires_a_fresh_observation(native_tools: bool) -> None:
    actions = [
        ("type_text", {"target": "Add a task", "text": "buy oat milk"}),
        ("type_text", {"target": "Add a task", "text": "buy oat milk"}),
        ("click", {"target": "Add task"}),
        ("done", {"summary": "Added task"}),
    ]
    if native_tools:
        plan = BrainReply(tool_calls=[native(name, args).tool_calls[0] for name, args in actions])
    else:
        plan = BrainReply(
            content=json.dumps(
                {
                    "actions": [{"action": name, "arguments": args} for name, args in actions],
                }
            )
        )
    brain = FakeBrain(
        [
            plan,
            native("click", {"target": "Add task"}),
            native("done", {"summary": "Added task"}),
        ]
    )
    loop, actuator, screen = make_loop(brain, policy=SafetyPolicy(yolo=True))

    result = loop.run("Add 'buy oat milk' to the list")

    typed = "".join(event[1] for event in actuator.events if event[0] == "type")
    assert typed == "buy oat milk"
    assert result.ok
    assert result.steps == 3
    assert screen.captures == 3
    assert actuator.events == [
        ("click", 10, 20, "left", False),
        ("type", "buy oat milk"),
        ("click", 10, 20, "left", False),
    ]


def test_typing_can_repeat_after_a_fresh_observation() -> None:
    brain = FakeBrain(
        [
            native("type_text", {"text": "ha"}),
            native("type_text", {"text": "ha"}),
            native("done", {"summary": "Typed twice"}),
        ]
    )
    loop, actuator, screen = make_loop(brain)

    result = loop.run("Type ha twice")

    assert result.ok
    assert actuator.events == [("type", "ha"), ("type", "ha")]
    assert screen.captures == 3


def test_a_repeated_executor_call_waits_and_looks_again() -> None:
    brain = FakeBrain(
        [
            native("type_text", {"target": "City", "text": "Ada"}),
            native("type_text", {"target": "City", "text": "Ada"}),
            native("done", {"summary": "Typed Ada"}),
        ]
    )
    executor = FakeExecutor()
    loop, _, screen = make_loop(brain, executor=executor)
    waits: list[float] = []
    loop._sleep = waits.append

    result = loop.run("Type Ada into City")

    assert result.ok
    assert len(executor.calls) == 1
    assert waits == [2.0]
    assert screen.captures == 3


def test_a_repeated_action_in_a_new_shape_waits_and_looks_again() -> None:
    brain = FakeBrain(
        [
            native("click", {"target": "OK"}),
            native("click", {"target": "  ok ", "button": "left", "double": False}),
            native("done", {"summary": "Clicked OK"}),
        ]
    )
    executor = FakeExecutor()
    loop, _, screen = make_loop(brain, executor=executor)
    waits: list[float] = []
    loop._sleep = waits.append

    result = loop.run("Click OK")

    assert result.ok
    assert len(executor.calls) == 1
    assert waits == [2.0]
    assert screen.captures == 3


@pytest.mark.parametrize("code", ["not_found", "unverified", "error"])
def test_an_executor_miss_goes_back_to_the_model(code: str) -> None:
    class MissOnce(FakeExecutor):
        def click_on(
            self, target: str, button: str = "left", double: bool = False
        ) -> StepResult:
            self.calls.append(("click", target, button, double))
            if len(self.calls) == 1:
                return StepResult(
                    False,
                    "The first action missed.",
                    error="The first action missed.",
                    code=code,
                    reason="The target was not ready.",
                )
            return StepResult(True, f"Clicked {target}.", changed=True)

    brain = FakeBrain(
        [
            native("click", {"target": "Missing"}),
            native("click", {"target": "OK"}),
            native("done", {"summary": "Recovered"}),
        ]
    )
    brain.vision = False
    executor = MissOnce()
    loop, _, _ = make_loop(brain, executor=executor)

    result = loop.run("Finish the task")

    assert result.ok
    assert [call[1] for call in executor.calls] == ["Missing", "OK"]
    assert "FAILED: click" in brain.calls[1][0][-1]["content"]
    assert "The target was not ready" in brain.calls[1][0][-1]["content"]


def test_a_failed_type_omits_its_text_from_recovery_context() -> None:
    secret = "private-value-941"

    class MissingType(FakeExecutor):
        def run(self, command: Any) -> StepResult:
            self.calls.append(command)
            if command.action == "type":
                return StepResult(
                    False,
                    "The text did not arrive.",
                    error="The text did not arrive.",
                    code="unverified",
                )
            return StepResult(True, f"Did {command.action}.", changed=True)

    brain = FakeBrain(
        [
            native("type_text", {"target": "Password", "text": secret}),
            native("click", {"target": "Cancel"}),
            native("done", {"summary": "Cancelled"}),
        ]
    )
    brain.vision = False
    errors: list[str] = []
    bus = EventBus()
    bus.on("error", lambda **data: errors.append(data["error"]))
    loop, _, _ = make_loop(brain, bus=bus, executor=MissingType())

    result = loop.run("Clear the form")

    assert result.ok
    prompt = brain.calls[1][0][-1]["content"]
    assert secret not in prompt
    assert "[text omitted]" in prompt
    assert all(secret not in error for error in errors)


def test_an_executor_decline_still_ends_the_task() -> None:
    class Declining(FakeExecutor):
        def click_on(
            self, target: str, button: str = "left", double: bool = False
        ) -> StepResult:
            self.calls.append(("click", target, button, double))
            return StepResult(False, "Declined.", error="Declined.", code="declined")

    brain = FakeBrain(
        [
            native("click", {"target": "Send"}),
            native("click", {"target": "Send again"}),
        ]
    )
    executor = Declining()
    loop, _, _ = make_loop(brain, executor=executor)

    result = loop.run("Send the message")

    assert (result.ok, result.code) == (False, "declined")
    assert len(brain.calls) == 1
    assert len(executor.calls) == 1


def test_a_stopped_handover_does_not_start_the_model_loop() -> None:
    brain = FakeBrain(
        [
            native("click", {"target": "OK"}),
            native("done", {"summary": "Clicked OK"}),
        ]
    )
    stop = KillSwitch()
    stop.stop()
    executor = FakeExecutor()
    loop, _, _ = make_loop(brain, stop=stop, executor=executor)

    result = loop.run("Click OK", prior_attempts=[])

    assert (result.ok, result.code) == (False, "stopped")
    assert brain.calls == []
    assert executor.calls == []


def test_handover_does_not_repeat_typed_text_with_enter() -> None:
    brain = FakeBrain(
        [
            native(
                "type_text",
                {"target": "Search", "text": "localdive", "enter": True},
            ),
            native("done", {"summary": "The search is open"}),
        ]
    )
    executor = FakeExecutor()
    loop, _, _ = make_loop(brain, executor=executor)

    result = loop.run(
        "Search for localdive",
        prior_attempts=[Command("type", "Search", text="localdive")],
        prior_proven=True,
    )

    assert result.ok
    assert executor.calls == []


def test_drag_between_maps_the_screenshot_grid_through_the_executor() -> None:
    class Dragging(FakeExecutor):
        def drag_between(
            self, start: tuple[int, int], end: tuple[int, int]
        ) -> StepResult:
            self.calls.append(("drag_between", start, end))
            return StepResult(True, "Dragged between the points.", changed=True)

    brain = FakeBrain(
        [
            native(
                "drag_between",
                {"from_x": 100, "from_y": 200, "to_x": 900, "to_y": 800},
            ),
            native("done", {"summary": "Drew the line"}),
        ]
    )
    executor = Dragging()
    loop, _, _ = make_loop(brain, executor=executor)

    result = loop.run("Draw a line")

    assert result.ok
    assert executor.calls == [("drag_between", (10, 20), (90, 80))]


@pytest.mark.parametrize(
    ("code", "fix"),
    [
        ("not_found", ""),
        ("needs_user", 'Say it more exactly, for example "the second Open".'),
    ],
)
def test_executor_misses_have_a_fixed_task_cap(code: str, fix: str) -> None:
    class Missing(FakeExecutor):
        def click_on(
            self, target: str, button: str = "left", double: bool = False
        ) -> StepResult:
            self.calls.append(("click", target, button, double))
            return StepResult(False, "Missing.", error="Missing.", code=code, fix=fix)

    brain = FakeBrain([native("click", {"target": f"Missing {number}"}) for number in range(6)])
    executor = Missing()
    loop, _, _ = make_loop(brain, executor=executor)

    result = loop.run("Find a control")

    assert (result.ok, result.code) == (False, code)
    assert len(executor.calls) == 4
    assert len(brain.calls) == 4


def test_an_ambiguous_executor_target_returns_its_fix_to_the_model() -> None:
    class AmbiguousOnce(FakeExecutor):
        def click_on(
            self, target: str, button: str = "left", double: bool = False
        ) -> StepResult:
            self.calls.append(("click", target, button, double))
            if len(self.calls) == 1:
                return StepResult(
                    False,
                    "There are 2 controls named Open, so I did not choose one.",
                    error="There are 2 controls named Open, so I did not choose one.",
                    code="needs_user",
                    reason="The request does not say which one.",
                    fix='Say it more exactly, for example "the second Open".',
                )
            return StepResult(True, f"Clicked {target}.", changed=True)

    brain = FakeBrain(
        [
            native("click", {"target": "Open"}),
            native("click", {"target": "the second Open"}),
            native("done", {"summary": "Opened the second item"}),
        ]
    )
    brain.vision = False
    executor = AmbiguousOnce()
    loop, _, _ = make_loop(brain, executor=executor)

    result = loop.run("Open the right item")

    assert result.ok
    prompt = brain.calls[1][0][-1]["content"]
    assert 'Say it more exactly, for example "the second Open".' in prompt
    assert "These calls already failed" in prompt
    assert 'click {"target": "Open"}' in prompt


def test_a_failed_executor_call_uses_the_existing_repeat_stop() -> None:
    class Ambiguous(FakeExecutor):
        def click_on(
            self, target: str, button: str = "left", double: bool = False
        ) -> StepResult:
            self.calls.append(("click", target, button, double))
            return StepResult(
                False,
                "There are 2 controls named Open, so I did not choose one.",
                error="There are 2 controls named Open, so I did not choose one.",
                code="needs_user",
                fix='Say it more exactly, for example "the second Open".',
            )

    brain = FakeBrain([native("click", {"target": "Open"}) for _ in range(6)])
    executor = Ambiguous()
    loop, _, _ = make_loop(brain, executor=executor)

    result = loop.run("Open the right item")

    assert (result.ok, result.code) == (False, "unverified")
    assert len(executor.calls) == 1
    assert len(brain.calls) == 5
    assert "before repeating click" in result.reason


def test_a_missed_target_can_be_clicked_once_it_appears(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = Clock(monkeypatch)
    # The new button is far below the share of the window that makes it another screen.
    pane = Pane(1, "Setup", box=(0, 0, 800, 600), app="Setup wizard")
    pane.button("Help")

    def go_on() -> None:
        pane.title = "Next page"

    clock.after(1.5, lambda: pane.button("OK", go_on))
    desktop = Desktop(pane)
    brain = FakeBrain(
        [native("click", {"target": "OK"}) for _ in range(3)]
        + [native("done", {"summary": "Clicked OK"})]
    )
    brain.vision = False
    loop = AgentLoop(
        brain,
        desktop,
        desktop,
        desktop,
        sleep=clock.sleep,
        windows=desktop,
        executor=Executor(desktop, desktop, desktop, desktop, lambda: desktop, ask=lambda _: False),
    )

    result = loop.run("Click OK")

    assert result.ok
    assert desktop.presses("OK") == 1
    prompts = [messages[-1]["content"] for messages, _ in brain.calls]
    assert ["These calls already failed" in prompt for prompt in prompts] == [
        False,
        True,
        False,
        False,
    ]


class FlickeringScreen(FakeScreen):
    """A screen that looks different at every capture."""

    def capture(self, monitor: int | None = None) -> Shot:
        self.captures += 1
        color = "white" if self.captures % 2 else "black"
        return Shot(Image.new("RGB", (100, 100), color), 1, (0, 0), 1.0)


class FailingClicks(FakeExecutor):
    def __init__(self, code: str) -> None:
        super().__init__()
        self.code = code

    def click_on(self, target: str, button: str = "left", double: bool = False) -> StepResult:
        self.calls.append(("click", target, button, double))
        fix = "Say it more exactly." if self.code == "needs_user" else ""
        return StepResult(False, "Failed.", error="Failed.", code=self.code, fix=fix)


@pytest.mark.parametrize(
    ("code", "screen", "clicks"),
    [
        ("not_found", FlickeringScreen(), 4),
        ("not_found", FakeScreen(), 1),
        ("unverified", FlickeringScreen(), 1),
        ("error", FlickeringScreen(), 1),
        ("needs_user", FlickeringScreen(), 1),
    ],
)
def test_only_a_missed_target_is_tried_again_and_only_on_a_new_screen(
    code: str, screen: FakeScreen, clicks: int
) -> None:
    executor = FailingClicks(code)
    brain = FakeBrain([native("click", {"target": "OK"}) for _ in range(6)])
    loop, _, _ = make_loop(brain, screen=screen, executor=executor)

    result = loop.run("Click OK")

    assert (result.ok, result.code) == (False, code if clicks == 4 else "unverified")
    assert len(executor.calls) == clicks


def test_text_is_not_typed_again_when_enter_had_no_window() -> None:
    class WindowGone(FakeExecutor):
        def run(self, command: Any) -> StepResult:
            self.calls.append(command.action)
            if command.action == "type":
                return StepResult(True, "Typed.", changed=True)
            return StepResult(False, "No window.", error="No window.", code="not_found")

    executor = WindowGone()
    call = {"target": "Search", "text": "localdive", "enter": True}
    brain = FakeBrain([native("type_text", call) for _ in range(6)])
    loop, _, _ = make_loop(brain, screen=FlickeringScreen(), executor=executor)

    assert not loop.run("Search for localdive").ok
    assert executor.calls == ["type", "press"]


def test_typing_failure_reobserves_before_another_planned_attempt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    brain = FakeBrain(
        [
            BrainReply(
                content=json.dumps(
                    {
                        "actions": [
                            {"action": "type_text", "text": "partial"},
                            {"action": "type_text", "text": "partial"},
                        ]
                    }
                )
            ),
            native("done", {"summary": "Checked partial input"}),
        ]
    )
    loop, actuator, screen = make_loop(brain)

    def partial_type(text: str) -> None:
        actuator.events.append(("type", text))
        raise RuntimeError("Input stopped after typing")

    monkeypatch.setattr(actuator, "type_text", partial_type)
    result = loop.run("Handle interrupted typing")

    assert result.ok
    assert actuator.events == [("type", "partial")]
    assert screen.captures == 2


def test_actions_without_typing_still_run_in_one_batch() -> None:
    brain = FakeBrain(
        [
            BrainReply(
                content=json.dumps(
                    {
                        "actions": [
                            {"action": "click", "target": "Editor"},
                            {"action": "press_keys", "keys": ["home"]},
                            {"action": "done", "summary": "Ready"},
                        ]
                    }
                )
            )
        ]
    )
    loop, actuator, screen = make_loop(brain)

    result = loop.run("Focus the editor")

    assert result.ok
    assert actuator.events == [("click", 10, 20, "left", False), ("keys", ["home"])]
    assert screen.captures == 1


def test_agent_loop_forbids_system_dialog_even_when_confirm_approves() -> None:
    class SystemWindows:
        def target(self) -> Window:
            return Window(7, "", app="SecurityAgent")

    asked: list[str] = []
    brain = FakeBrain([native("click", {"target": "Allow"}), native("done", {"summary": "Done"})])
    loop, actuator, _ = make_loop(brain)
    loop.windows = SystemWindows()  # type: ignore[assignment]
    loop.confirm = lambda prompt: asked.append(prompt) or True

    result = loop.run("Approve the prompt")

    assert (result.ok, result.code) == (False, "needs_user")
    assert asked == []
    assert actuator.events == []


def test_agent_loop_confirms_type_text_with_enter_in_messenger() -> None:
    class SlackWindows:
        def target(self) -> Window:
            return Window(7, "General", app="Slack")

    brain = FakeBrain(
        [
            native("type_text", {"text": "Confirmed", "enter": True}),
            native("done", {"summary": "Sent"}),
        ]
    )
    overlay = FakeOverlay([False])
    loop, actuator, _ = make_loop(brain, overlay=overlay)
    loop.windows = SlackWindows()  # type: ignore[assignment]

    result = loop.run("Reply in Slack")

    assert (result.ok, result.code) == (False, "declined")
    assert actuator.events == []
    assert overlay.prompts and "Allow type_text?" in overlay.prompts[0]



def scoped_agent(app: str, brain: FakeBrain) -> tuple[AgentLoop, Desktop]:
    desktop = Desktop(Pane(1, "Start Page", app="Browser"), Pane(2, "Shopping list", app="Notes"))
    loop = AgentLoop(
        brain,
        FakeScreen(),
        FakeGrounder(),
        RecordingActuator(),
        sleep=lambda seconds: None,
        windows=ScopedWindows(desktop, app),
    )
    return loop, desktop


def test_a_scoped_llm_step_names_the_app_window_and_brings_it_forward() -> None:
    brain = FakeBrain([native("done", {"summary": "Saved"})])
    loop, desktop = scoped_agent("Notes", brain)

    result = loop.run("save the list")

    assert result.ok
    prompt = brain.calls[0][0][1]["content"][0]["text"]
    assert "Active window: Notes Shopping list" in prompt
    assert ("activate", "Shopping list") in desktop.events


def test_a_scoped_llm_task_without_a_window_of_the_app_never_asks_the_model() -> None:
    brain = FakeBrain([])
    loop, desktop = scoped_agent("Calculator", brain)

    result = loop.run("add 2 and 2")

    assert (result.ok, result.steps, result.code) == (False, 0, "not_found")
    assert "Calculator" in result.summary
    assert brain.calls == []
    assert desktop.events == []


def test_time_budget_stops_the_language_model_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = Clock(monkeypatch)

    class SlowBrain(FakeBrain):
        def step(self, messages: list[dict], tools: list[dict]) -> BrainReply:
            clock.sleep(4)
            return super().step(messages, tools)

    brain = SlowBrain([native("click", {"target": name}) for name in "ABCDEF"])
    loop, actuator, _ = make_loop(brain)

    result = loop.run("Click every button", max_seconds=10)

    # Steps start at 0, 4 and 8 seconds. The fourth would start at 12.
    assert len(brain.calls) == 3
    assert [event[0] for event in actuator.events].count("click") == 3
    assert (result.ok, result.code, result.steps) == (False, "limit", 3)
    assert result.summary == "Reached the 10-second limit"
    assert "max_seconds" in result.fix


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("scroll", {"direction": "down", "amount": [5]}),
        ("wait", {"seconds": {"value": 1}}),
        ("press_keys", {"keys": 5}),
    ],
)
def test_malformed_arguments_still_get_a_fingerprint(name: str, arguments: dict) -> None:
    from localdive.agent.loop import _fingerprint

    assert _fingerprint(name, arguments) in {_fingerprint(name, dict(arguments))}


def test_extract_thought_parses_reasoning_skips_json_and_protects_typed_text() -> None:
    from localdive.agent.loop import ToolCall, _extract_thought

    click_call = [ToolCall("click", {"target": "Close"})]
    assert (
        _extract_thought(
            "<think>Task Manager is open.\nClick the Close button now.</think>", click_call
        )
        == "Click the Close button now."
    )
    # Unclosed <think> tags must never surface raw tag markers.
    assert _extract_thought("<think>Click the Save button now.", click_call) == (
        "Click the Save button now."
    )
    assert (
        _extract_thought("Searching for the Performance tab.", click_call)
        == "Searching for the Performance tab."
    )
    assert _extract_thought('{"action": "click", "target": "Close"}', click_call) == ""

    # Private text cases must be filtered out even on click calls or with different casing.
    assert (
        _extract_thought(
            "I will click the Password field first, then type hunter2.", click_call
        )
        == ""
    )
    assert (
        _extract_thought(
            "The user's card is 4111 1111 1111 1111, I click Card number", click_call
        )
        == ""
    )
    secret_call = [ToolCall("type_text", {"target": "Password", "text": "hunter2"})]
    assert _extract_thought("<think>Now typing hunter2 into Password</think>", secret_call) == ""
    assert _extract_thought("I will type HUNTER2 now", secret_call) == ""
    assert (
        _extract_thought(
            "Next I will enter MyPrivateCode into the box.",
            click_call,
            sensitive=["myprivatecode"],
        )
        == ""
    )

    thoughts: list[str] = []
    bus = EventBus()
    bus.on("thought", lambda text="", **_: thoughts.append(text))
    reply = BrainReply(
        content="<think>Clicking Save to store the file.</think>",
        tool_calls=native("click", {"target": "Save"}).tool_calls,
    )
    brain = FakeBrain([reply, native("done", {"summary": "Saved"})])
    loop, _, _ = make_loop(brain, bus=bus, policy=SafetyPolicy(yolo=True))
    result = loop.run("Save the file")
    assert result.ok
    assert thoughts == ["Clicking Save to store the file."]
