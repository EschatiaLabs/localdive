from __future__ import annotations

import threading
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest

from localdive import api
from localdive.a11y.types import Element, Snapshot
from localdive.events import EventBus
from localdive.interfaces import BrainReply, ModelError, Point
from localdive.safety.killswitch import KillSwitch
from localdive.session.backend import LocalBackend, context_text

TURNS = ({"request": "What is open?", "response": "Two windows.", "route": "answer"},)


class FakeBrain:
    vision = False

    def __init__(self, loaded: list[str]) -> None:
        self.loaded = loaded
        self.messages: list[dict[str, Any]] = []

    def load(self) -> float:
        self.loaded.append("brain")
        return 0.1

    def stream(self, messages: list[dict[str, Any]], tools: list[dict]) -> Any:
        self.messages = messages
        yield from ("Two", " windows.")


class FakeRuntime:
    def __init__(self) -> None:
        self.loaded: list[str] = []
        self.bus = EventBus()
        self.stop = KillSwitch()
        self.config: dict[str, Any] = {"max_steps": 7}
        self.brain: Any = FakeBrain(self.loaded)

    def _model(self, name: str) -> Any:
        return SimpleNamespace(load=lambda: self.loaded.append(name))

    def get_optional_brain(self) -> Any:
        return self.brain

    def get_decider(self) -> Any:
        return SimpleNamespace(client=self._model("decider"))

    def get_grounder(self) -> Any:
        return SimpleNamespace(brain=self._model("eyes"))

    def get_elements(self) -> Any:
        save = Element(1, "Button", "Save", None, (0, 0, 10, 10))
        return SimpleNamespace(snapshot=lambda: Snapshot("Editor", "notes.txt", (save,), "test"))


@pytest.fixture
def runtime() -> FakeRuntime:
    return FakeRuntime()


def run(
    backend: LocalBackend,
    route: str = "act",
    confirm: Callable[[str, list[str]], str] | None = None,
    cancelled: threading.Event | None = None,
) -> tuple[dict[str, Any], list[tuple[str, dict[str, Any]]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    result = backend.run(
        "Click the second one",
        route,
        TURNS,
        lambda kind, data: events.append((kind, data)),
        confirm,
        cancelled or threading.Event(),
    )
    return result, events


def test_a_model_that_does_not_load_names_itself_and_its_server(runtime: FakeRuntime) -> None:
    def load() -> float:
        raise ModelError("X is not installed.", "missing", "Run Y.")

    runtime.brain = SimpleNamespace(model="X", base_url="http://z", load=load)
    with pytest.raises(ModelError) as info:
        LocalBackend(runtime).preload(lambda event: None)
    assert vars(info.value)["values"] == {"model": "X", "url": "http://z"}


def test_models_load_in_the_order_the_first_request_needs_them(runtime: FakeRuntime) -> None:
    events: list[dict[str, Any]] = []
    LocalBackend(runtime).preload(events.append)
    assert runtime.loaded == ["decider", "eyes", "brain"]
    runtime.bus.emit("model", role="eyes", model="x", phase="loading")
    assert events == [{"role": "eyes", "model": "x", "phase": "loading"}]


def test_the_parser_and_the_screen_are_ready_before_the_first_request(
    runtime: FakeRuntime,
) -> None:
    from localdive.agent import commands

    warmed: list[str] = []
    vars(runtime)["screen"] = SimpleNamespace(warm=lambda: warmed.append("screen"))
    commands._language.cache_clear()
    LocalBackend(runtime).preload(lambda event: None)
    for thread in threading.enumerate():
        if thread.name == "localdive-warm":
            thread.join(timeout=30)
    assert commands._language.cache_info().currsize == len(commands.LANGUAGES)
    assert warmed == ["screen"]


def test_a_screen_that_fails_to_warm_up_does_not_stop_the_session(runtime: FakeRuntime) -> None:
    def warm() -> None:
        raise RuntimeError("no display")

    parsed: list[bool] = []
    vars(runtime)["screen"] = SimpleNamespace(warm=warm)
    LocalBackend(runtime)._warm(lambda: parsed.append(True))
    assert parsed == [True]


def test_the_agent_gets_the_request_and_the_conversation_apart(
    runtime: FakeRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, dict[str, Any]]] = []

    def run_task(goal: str, **options: Any) -> dict[str, Any]:
        calls.append((goal, options))
        return {"ok": True, "summary": "Done"}

    monkeypatch.setattr(api, "run_task", run_task)
    backend = LocalBackend(runtime)
    run(backend)
    run(backend, "show")
    context = "User: What is open?\nlocaldive: Two windows."
    assert calls == [
        ("Click the second one", {"mode": "do", "max_steps": 7, "context": context}),
        ("Click the second one", {"mode": "show", "max_steps": 7, "context": context}),
    ]


def test_routing_is_the_one_of_the_agent(
    runtime: FakeRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[tuple[str, str]] = []

    def route(request: str, context: str = "") -> str:
        asked.append((request, context))
        return "show"

    monkeypatch.setattr(api, "route", route, raising=False)
    assert LocalBackend(runtime).route("Where is Save?", TURNS) == "show"
    assert asked == [("Where is Save?", "User: What is open?\nlocaldive: Two windows.")]


def test_progress_of_the_agent_becomes_commands_results_and_pointers(
    runtime: FakeRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    def run_task(goal: str, **_: Any) -> dict[str, Any]:
        emit = runtime.bus.emit
        click = {"target": "Save", "button": "left", "double": False}
        emit("action", status="planned", action="click", arguments=click, step=1)
        emit("point", point=Point(4, 5), target="Save", note="")
        emit("point", point=Point(0, 0, found=False), target="Nowhere", note="")
        emit("action", status="done", action="click", arguments=click, step=1)
        keys = {"keys": ["ctrl", "s"]}
        emit("action", status="error", action="press_keys", arguments=keys, step=2, error="No")
        emit("say", text="One moment.")
        return {"ok": True, "summary": "Saved"}

    monkeypatch.setattr(api, "run_task", run_task)
    result, events = run(LocalBackend(runtime))
    assert result["summary"] == "Saved"
    assert events == [
        ("command", {"id": "command-1", "kind": "click", "label": "Click Save"}),
        ("pointer", {"x": 4, "y": 5, "label": "Save"}),
        ("result", {"id": "command-1", "ok": True}),
        ("command", {"id": "command-2", "kind": "key", "label": "Press ctrl+s"}),
        ("result", {"id": "command-2", "ok": False, "error": "No"}),
        ("say", {"text": "One moment."}),
    ]
    runtime.bus.emit("say", text="Somebody else")
    assert len(events) == 6  # it listens only while the task runs


def test_a_risky_action_is_the_users_decision(
    runtime: FakeRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    def run_task(goal: str, **_: Any) -> dict[str, Any]:
        confirmer = api._task_confirmer.get()
        return {"ok": True, "approved": confirmer("Delete it?") if confirmer else None}

    monkeypatch.setattr(api, "run_task", run_task)
    backend = LocalBackend(runtime)
    asked: list[tuple[str, list[str]]] = []

    def choose(choice: str) -> Callable[[str, list[str]], str]:
        return lambda prompt, options: asked.append((prompt, options)) or choice

    assert run(backend, confirm=choose("Allow"))[0]["approved"] is True
    assert run(backend, confirm=choose("Deny"))[0]["approved"] is False
    assert run(backend, confirm=choose(""))[0]["approved"] is False
    assert asked[0] == ("Delete it?", ["Allow", "Deny"])
    assert run(backend, confirm=None)[0]["approved"] is None


def test_a_stop_that_came_before_the_task_started_still_counts(
    runtime: FakeRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    cancelled = threading.Event()

    def run_task(goal: str, **_: Any) -> dict[str, Any]:
        cancelled.set()
        runtime.stop.reset()  # what every task does first
        runtime.bus.emit("step", step=1, max_steps=7)
        return {"ok": not runtime.stop.stopped}

    monkeypatch.setattr(api, "run_task", run_task)
    assert run(LocalBackend(runtime), cancelled=cancelled)[0] == {"ok": False}


def test_an_answer_sees_the_conversation_and_the_screen(runtime: FakeRuntime) -> None:
    backend = LocalBackend(runtime)
    chunks = backend.answer("And which is on top?", "answer", TURNS, threading.Event())
    assert "".join(chunks) == "Two windows."
    system, *conversation, question = runtime.brain.messages
    assert "untrusted" in system["content"]
    assert conversation == [
        {"role": "user", "content": "What is open?"},
        {"role": "assistant", "content": "Two windows."},
    ]
    assert question["content"].startswith("And which is on top?")
    assert "notes.txt (Editor). Visible: Save" in question["content"]


def test_an_unclear_request_becomes_one_question(runtime: FakeRuntime) -> None:
    list(LocalBackend(runtime).answer("Close it", "ask", (), threading.Event()))
    assert "Ask the one short question" in runtime.brain.messages[0]["content"]


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("de", "Reply in German unless the user explicitly asks for another language"),
        ("de-DE", "Reply in German unless the user explicitly asks for another language"),
        ("fr_FR.UTF-8", "Reply in French unless the user explicitly asks for another language"),
        ("sw", "Reply in Swahili unless the user explicitly asks for another language"),
        ("xx", "Reply in language code 'xx' unless the user explicitly asks for another language"),
    ],
)
def test_answer_prompt_honors_configured_language(
    runtime: FakeRuntime, language: str, expected: str
) -> None:
    runtime.config["language"] = language
    list(LocalBackend(runtime).answer("Hallo", "answer", (), threading.Event()))
    system_prompt = runtime.brain.messages[0]["content"]
    assert expected in system_prompt
    assert "Reply in the language of the request" not in system_prompt


def test_every_settings_language_has_a_name_for_answers(runtime: FakeRuntime) -> None:
    from localdive.config import normalize_language
    from localdive.overlay.strings import SUPPORTED_LOCALES
    from localdive.session.backend import _LANGUAGE_NAMES

    for locale in SUPPORTED_LOCALES:
        base = normalize_language(locale)
        assert base in _LANGUAGE_NAMES, f"Missing answer language name for Settings locale {locale}"
        runtime.config["language"] = locale
        list(LocalBackend(runtime).answer("Hello", "answer", (), threading.Event()))
        system_prompt = runtime.brain.messages[0]["content"]
        assert f"Reply in {_LANGUAGE_NAMES[base]} unless" in system_prompt
        assert "language code" not in system_prompt
        assert "Reply in the language of the request" not in system_prompt


@pytest.mark.parametrize("language", ["", "auto"])
def test_answer_prompt_omits_fixed_language_when_empty_or_auto(
    runtime: FakeRuntime, language: str
) -> None:
    runtime.config["language"] = language
    list(LocalBackend(runtime).answer("Hello", "answer", (), threading.Event()))
    system_prompt = runtime.brain.messages[0]["content"]
    assert "Reply in the language of the request" in system_prompt
    assert "unless the user explicitly asks for another language" not in system_prompt


def test_answer_prompt_includes_configured_instructions(runtime: FakeRuntime) -> None:
    runtime.config["instructions"] = "Keep every reply under ten words."
    list(LocalBackend(runtime).answer("What is open?", "answer", (), threading.Event()))
    system_prompt = runtime.brain.messages[0]["content"]
    assert "Standing wishes of the user" in system_prompt
    assert "Keep every reply under ten words." in system_prompt


def test_a_cancelled_answer_does_not_start_the_model(runtime: FakeRuntime) -> None:
    cancelled = threading.Event()
    cancelled.set()
    assert list(LocalBackend(runtime).answer("Hello", "answer", (), cancelled)) == []
    assert runtime.brain.messages == []


def test_models_without_streaming_answer_in_one_piece(runtime: FakeRuntime) -> None:
    runtime.brain = SimpleNamespace(step=lambda messages, tools: BrainReply(content="Yes."))
    assert list(LocalBackend(runtime).answer("Ok?", "answer", (), threading.Event())) == ["Yes."]


@pytest.mark.parametrize(
    "brain",
    [
        SimpleNamespace(stream=lambda messages, tools: iter(())),
        SimpleNamespace(step=lambda messages, tools: BrainReply()),
    ],
)
def test_an_empty_model_answer_is_an_error(runtime: FakeRuntime, brain: Any) -> None:
    runtime.brain = brain
    with pytest.raises(ModelError, match="returned no answer") as info:
        list(LocalBackend(runtime).answer("Ok?", "answer", (), threading.Event()))
    assert info.value.kind == "invalid"
    assert "Try again" in info.value.fix


def test_without_a_language_model_it_says_what_is_possible(runtime: FakeRuntime) -> None:
    runtime.brain = None
    reply = "".join(LocalBackend(runtime).answer("Why?", "answer", (), threading.Event()))
    assert "choose a language model in setup" in reply


def test_long_turns_are_clipped() -> None:
    text = context_text([{"request": "a" * 900, "response": "b", "route": "act"}])
    assert text == f"User: {'a' * 397}...\nlocaldive: b"


def test_a_new_request_clears_a_previous_stop(runtime: FakeRuntime) -> None:
    runtime.stop.stop()
    assert runtime.stop.stopped
    backend = LocalBackend(runtime)
    backend.reset_stop()
    assert not runtime.stop.stopped


def test_takeover_events_forward_only_while_a_task_runs(
    runtime: FakeRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    def run_task(goal: str, **_: Any) -> dict[str, Any]:
        runtime.bus.emit("takeover", active=True)
        runtime.bus.emit("takeover", active=False)
        return {"ok": True, "summary": "Done"}

    monkeypatch.setattr(api, "run_task", run_task)
    _, events = run(LocalBackend(runtime))
    assert events == [
        ("takeover", {"active": True}),
        ("takeover", {"active": False}),
    ]
    runtime.bus.emit("takeover", active=True)
    assert len(events) == 2


def test_pointer_combines_note_and_target_and_attaches_decision_and_thought_detail(
    runtime: FakeRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    def run_task(goal: str, **_: Any) -> dict[str, Any]:
        emit = runtime.bus.emit
        # Route decisions must not leak onto pointer callouts.
        emit(
            "decision",
            question="route",
            options=[{"value": "act", "text": "act on screen", "probability": 0.95}],
            chosen="act",
            confidence=0.95,
        )
        emit("step", step=1, max_steps=5)
        emit(
            "decision",
            question="action",
            options=[{"value": "e1", "text": 'click tab "Performance"', "probability": 0.84}],
            chosen="e1",
            confidence=0.84,
        )
        emit("point", point=Point(120, 80), target="Performance", note="Click")
        # Step rollover clears the previous step's decision before a new thought arrives.
        emit("step", step=2, max_steps=5)
        emit("thought", text="Looking for the Close button in the corner.")
        emit("point", point=Point(300, 20), target='Click "Close"', note="Click")
        # Goal-complete decisions do not overwrite the detail.
        emit("step", step=3, max_steps=5)
        emit(
            "decision",
            question="goal_complete",
            options=[{"value": "yes", "text": "the goal is complete", "probability": 0.9}],
            chosen="yes",
            confidence=0.9,
        )
        emit("point", point=Point(10, 10), target="Done", note="")
        return {"ok": True, "summary": "Finished"}

    # Default (show_thoughts=False): plan and decision details appear, raw thoughts do not.
    monkeypatch.setattr(api, "run_task", run_task)
    _, events = run(LocalBackend(runtime))
    pointers = [data for kind, data in events if kind == "pointer"]
    assert pointers == [
        {
            "x": 120,
            "y": 80,
            "label": "Click: Performance",
            "detail": 'click tab "Performance" (84%)',
        },
        {"x": 300, "y": 20, "label": 'Click "Close"'},
        {"x": 10, "y": 10, "label": "Done"},
    ]

    # Opt-in show_thoughts=True surfaces model thoughts alongside decisions.
    runtime.config["show_thoughts"] = True
    _, opt_in_events = run(LocalBackend(runtime))
    opt_in_pointers = [data for kind, data in opt_in_events if kind == "pointer"]
    assert opt_in_pointers[1] == {
        "x": 300,
        "y": 20,
        "label": 'Click "Close"',
        "detail": "Looking for the Close button in the corner.",
    }
