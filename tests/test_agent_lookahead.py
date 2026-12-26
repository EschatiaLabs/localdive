import json
from typing import Any

from PIL import Image

from localdive.agent.executor import StepResult
from localdive.agent.loop import AgentLoop
from localdive.agent.prompts import system_prompt
from localdive.interfaces import BrainReply, Point, Shot
from localdive.perception.windows import Window


def native(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": "call-" + name,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(arguments)},
    }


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
    def locate(self, shot, target, window=None):
        return Point(10, 20)


class FakeActuator:
    def move(self, *args, **kwargs):
        pass

    def click(self, *args, **kwargs):
        pass


class FakeWindows:
    def target(self) -> Window | None:
        return Window(7, title="Editor", app="TestApp", box=(0, 0, 400, 300))


class FakeExecutor:
    def __init__(self, fail_run: bool = False) -> None:
        self.step = 0
        self.events: list[tuple[str, ...]] = []
        self.fail_run = fail_run

    def click_on(self, target, button="left", double=False):
        self.events.append(("click", target, button, str(double)))
        return StepResult(True, f"Clicked {target}.", changed=True, how="accessibility")

    def run(self, command):
        self.events.append((command.action, command.target, command.keys))
        if self.fail_run and command.action == "press":
            return StepResult(False, "Target not found.", code="not_found", reason="Missing.")
        return StepResult(True, f"Ran {command.action}.", changed=True, how="keyboard")


def make_loop(
    brain: FakeBrain,
    executor: FakeExecutor,
    *,
    lookahead: int,
) -> tuple[AgentLoop, FakeScreen, FakeExecutor]:
    screen = FakeScreen()
    loop = AgentLoop(
        brain,
        screen,
        FakeGrounder(),
        FakeActuator(),
        windows=FakeWindows(),
        executor=executor,
        lookahead=lookahead,
    )
    return loop, screen, executor


def test_a_two_action_plan_uses_one_brain_call() -> None:
    brain = FakeBrain(
        [
            BrainReply(
                tool_calls=[
                    native("click", {"target": "Search"}),
                    native("press_keys", {"keys": ["enter"]}),
                ]
            ),
            BrainReply(tool_calls=[native("done", {"summary": "Done"})]),
        ]
    )
    executor = FakeExecutor()
    loop, screen, _ = make_loop(brain, executor, lookahead=2)

    result = loop.run("Do two things")

    assert result.ok
    assert len(brain.calls) == 2
    assert executor.events == [
        ("click", "Search", "left", "False"),
        ("press", "", ("enter",)),
    ]
    assert screen.captures == 3


def test_a_failed_planned_step_replans_instead_of_failing() -> None:
    brain = FakeBrain(
        [
            BrainReply(
                tool_calls=[
                    native("click", {"target": "Search"}),
                    native("press_keys", {"keys": ["enter"]}),
                ]
            ),
            BrainReply(tool_calls=[native("done", {"summary": "Done"})]),
        ]
    )
    executor = FakeExecutor(fail_run=True)
    loop, _, _ = make_loop(brain, executor, lookahead=2)

    result = loop.run("Do two things")

    assert result.ok
    assert len(brain.calls) == 2
    assert len(executor.events) == 2


def test_a_failed_first_action_discards_the_plan_and_replans() -> None:
    brain = FakeBrain(
        [
            BrainReply(
                tool_calls=[
                    native("press_keys", {"keys": ["enter"]}),
                    native("click", {"target": "Search"}),
                ]
            ),
            BrainReply(tool_calls=[native("click", {"target": "Search"})]),
            BrainReply(tool_calls=[native("done", {"summary": "Done"})]),
        ]
    )
    executor = FakeExecutor(fail_run=True)
    loop, _, _ = make_loop(brain, executor, lookahead=2)

    result = loop.run("Do two things")

    assert result.ok
    assert len(brain.calls) == 3
    assert executor.events == [
        ("press", "", ("enter",)),
        ("click", "Search", "left", "False"),
    ]


def test_a_repeated_first_action_discards_the_plan_and_replans() -> None:
    brain = FakeBrain(
        [
            BrainReply(tool_calls=[native("click", {"target": "Search"})]),
            BrainReply(
                tool_calls=[
                    native("click", {"target": "Search"}),
                    native("press_keys", {"keys": ["enter"]}),
                ]
            ),
            BrainReply(tool_calls=[native("done", {"summary": "Done"})]),
        ]
    )
    executor = FakeExecutor()
    loop, screen, _ = make_loop(brain, executor, lookahead=2)
    waits: list[float] = []
    loop._sleep = waits.append

    result = loop.run("Open Search")

    assert result.ok
    assert len(brain.calls) == 3
    assert executor.events == [("click", "Search", "left", "False")]
    assert waits == [2.0]
    assert screen.captures == 3


def test_lookahead_is_off_by_default_and_survives_an_invalid_second_call() -> None:
    brain = FakeBrain(
        [
            BrainReply(
                tool_calls=[
                    native("click", {"target": "Search"}),
                    native("click", {"target": "Search"}),
                ]
            ),
            BrainReply(tool_calls=[native("done", {"summary": "Done"})]),
        ]
    )
    executor = FakeExecutor()
    loop, _, _ = make_loop(brain, executor, lookahead=1)

    result = loop.run("Do two things")

    assert result.ok
    assert len(brain.calls) == 2


def test_the_lookahead_prompt_only_appears_when_enabled() -> None:
    assert "up to 2 actions" not in system_prompt("do")
    assert "up to 2 actions" in system_prompt("do", "", lookahead=2)


def test_lookahead_runs_two_actions_with_the_real_executor(
    monkeypatch: Any, tmp_path: Any
) -> None:
    from fake_desktop import Clock, Desktop, Pane
    from localdive.agent.executor import Executor
    from localdive.events import EventBus
    from localdive.safety.killswitch import KillSwitch
    from localdive.safety.policy import SafetyPolicy

    Clock(monkeypatch)
    pane = Pane(1, "Practice", app="Practice")
    clicked: list[str] = []

    def settings() -> None:
        clicked.append("settings")
        pane.title = "Settings"

    def appearance() -> None:
        clicked.append("appearance")
        pane.title = "Appearance"

    pane.button("Settings", settings)
    pane.button("Appearance", appearance)
    desktop = Desktop(pane)
    bus = EventBus()
    executor = Executor(
        desktop,
        desktop,
        desktop,
        desktop,
        lambda: desktop,
        ask=lambda _: True,
        stop=KillSwitch(),
        policy=SafetyPolicy(),
        overlay=desktop,
        log_path=tmp_path / "actions.jsonl",
    )
    brain = FakeBrain(
        [
            BrainReply(
                tool_calls=[
                    native("click", {"target": "Settings"}),
                    native("click", {"target": "Appearance"}),
                ]
            ),
            BrainReply(tool_calls=[native("done", {"summary": "Done"})]),
        ]
    )
    loop = AgentLoop(
        brain,
        desktop,
        desktop,
        desktop,
        overlay=desktop,
        confirm=lambda _: True,
        bus=bus,
        policy=SafetyPolicy(),
        stop=KillSwitch(),
        windows=desktop,
        executor=executor,
        lookahead=2,
    )

    result = loop.run("Click Settings then Appearance")

    assert result.ok
    assert clicked == ["settings", "appearance"]
    assert len(brain.calls) == 2
    assert result.steps == 3
