from __future__ import annotations

import importlib
import threading
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from platformdirs import user_data_dir

from localdive import __version__, ledger
from localdive.config import load_config, resolve_model
from localdive.events import EventBus
from localdive.interfaces import STT, TTS, Actuator, Bar, Brain, Grounder, Overlay, Point, Screen
from localdive.safety.killswitch import KillSwitch

if TYPE_CHECKING:
    import numpy as np

    from localdive.a11y.types import Element, ElementSource
    from localdive.agent.commands import Command
    from localdive.agent.decision import DecisionLoop
    from localdive.agent.executor import Executor, StepResult
    from localdive.agent.loop import AgentLoop
    from localdive.agent.result import AgentResult
    from localdive.agent.scope import ActionBudget
    from localdive.browser import BrowserTools, Judged
    from localdive.browser import Server as BrowserServer
    from localdive.decide.log import DecisionLog
    from localdive.decide.types import Decider
    from localdive.interfaces import Shot
    from localdive.perception.windows import Window, WindowSource
    from localdive.safety.policy import SafetyPolicy
    from localdive.voice.setup import VoiceSetup
else:
    class _NumpyTypes:
        ndarray = Any

    np = _NumpyTypes
    Element = ElementSource = DecisionLoop = Executor = StepResult = Any
    AgentLoop = AgentResult = Decider = Window = WindowSource = SafetyPolicy = VoiceSetup = Any
    BrowserServer = Any


_LAZY_EXPORTS: dict[str, tuple[str, str]] = {
    "make_brain": ("localdive.providers", "make_brain"),
    "make_decider": ("localdive.decide", "make_decider"),
}


def __getattr__(name: str) -> Any:
    target = _LAZY_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attr_name = target
    value = getattr(importlib.import_module(module_name), attr_name)
    globals()[name] = value
    return value


def _attr(name: str) -> Any:
    return globals()[name] if name in globals() else __getattr__(name)


class _UnavailableGrounder:
    def locate(self, shot: Shot, target: str, window: Window | None = None) -> Point:
        return Point(0, 0, found=False, note="No vision model is configured")


class Runtime:
    def __init__(
        self,
        config: dict[str, Any],
        *,
        screen: Screen | None = None,
        actuator: Actuator | None = None,
        brain: Brain | None = None,
        grounder: Grounder | None = None,
        overlay: Overlay | None = None,
        tts: TTS | None = None,
        stt: STT | None = None,
        listener: Callable[[float], tuple[np.ndarray, int]] | None = None,
        bus: EventBus | None = None,
        stop: KillSwitch | None = None,
        decider: Decider | None = None,
        elements: ElementSource | None = None,
        windows: WindowSource | None = None,
        browser: BrowserServer | None = None,
    ) -> None:
        from localdive.agent.cache import RadixCache
        from localdive.config import require_hosted_consent

        require_hosted_consent(config)
        self.config = config
        if windows is None:
            from localdive.perception.windows import make_windows

            windows = make_windows()
        self.windows = windows
        self.bus = bus or EventBus()
        self.stop = stop or KillSwitch()
        self.radix_cache = RadixCache()
        if screen is None:
            from localdive.perception.screen import MSSScreen

            pinned = int(config.get("monitor") or 0) or None
            screen = MSSScreen(monitor=pinned)
        self.screen = screen
        self.overlay = overlay
        self.tts = tts
        self.stt = stt
        self.listener = listener
        self._actuator = actuator
        self._brain = brain
        self._grounder = grounder
        self._decider = decider
        self._elements = elements
        self._browser = browser
        self._voice: VoiceSetup | None = None
        ledger.configure(config, _log_path(self))

    def get_actuator(self) -> Actuator:
        if self._actuator is None:
            from localdive.actions.input import PynputActuator

            speed = float(self.config.get("cursor_speed", 0.2))
            self._actuator = PynputActuator(
                stop=self.stop,
                cursor_speed=speed,
                allowed=_input_allowed,
                input_backend=str(self.config.get("input_backend", "auto")),
            )
        return self._actuator

    def get_brain(self) -> Brain:
        if self._brain is None:
            settings = resolve_model(self.config, "brain")
            self._brain = _attr("make_brain")(settings, role="brain", on_event=self._model_event)
        return self._brain

    def get_optional_brain(self) -> Brain | None:
        if self._brain is None and not self.config.get("brain", {}).get("model"):
            return None
        return self.get_brain()

    def get_grounder(self) -> Grounder:
        if self._grounder is None:
            from localdive.grounding.grounder import VLMLocator, adapter_for

            make_brain = _attr("make_brain")
            if self.config.get("eyes") or self.config.get("brain"):
                eyes = resolve_model(self.config, "eyes")
                brain = make_brain(eyes, role="eyes", on_event=self._model_event)
                adapter = adapter_for(
                    str(eyes.get("adapter", "generic-json")), str(eyes.get("model", ""))
                )
            else:
                optional_brain = self.get_optional_brain()
                if optional_brain is None:
                    self._grounder = _UnavailableGrounder()
                    return self._grounder
                brain = optional_brain
                adapter = adapter_for("generic-json")
            primary = VLMLocator(brain, adapter)
            advisor_cfg = self.config.get("eyes", {}).get("advisor")
            if isinstance(advisor_cfg, dict) and advisor_cfg.get("enabled", True):
                advisor_settings = self._advisor_settings(advisor_cfg)
                if advisor_settings is not None:
                    from localdive.grounding.ensemble import DEFAULT_AGREE_PX, EnsembleGrounder

                    advisor_brain = make_brain(
                        advisor_settings, role="eyes", on_event=self._model_event
                    )
                    advisor_adapter = adapter_for(
                        str(advisor_settings.get("adapter", "generic-json")),
                        str(advisor_settings.get("model", "")),
                    )
                    advisor_locator = VLMLocator(advisor_brain, advisor_adapter)
                    referee = self.get_optional_brain()
                    if referee is None or not getattr(referee, "vision", False):
                        referee = advisor_brain if getattr(advisor_brain, "vision", False) else None
                    mode = str(advisor_cfg.get("mode", "fallback")).lower()
                    agree_px = float(advisor_cfg.get("agree_px", DEFAULT_AGREE_PX))
                    self._grounder = EnsembleGrounder(
                        primary,
                        advisor_locator,
                        mode=mode,  # type: ignore[arg-type]
                        agree_px=agree_px,
                        referee=referee,
                    )
                    return self._grounder
            self._grounder = primary
        return self._grounder

    def _advisor_settings(self, advisor_cfg: dict[str, Any]) -> dict[str, Any] | None:
        if advisor_cfg.get("model"):
            return dict(advisor_cfg)
        if not self.config.get("brain", {}).get("model"):
            return None
        base = resolve_model(self.config, "brain")
        overrides = {
            k: v for k, v in advisor_cfg.items() if k not in {"enabled", "mode", "agree_px"}
        }
        return {**base, **overrides}

    def get_decider(self) -> Decider:
        if self._decider is None:
            settings = resolve_model(self.config, "decider")
            self._decider = _attr("make_decider")(settings, on_event=self._model_event)
        return self._decider

    def get_elements(self) -> ElementSource:
        if self._elements is None:
            from localdive.a11y import make_source

            self._elements = make_source()
        return self._elements

    def get_browser(self) -> BrowserServer | None:
        """The browser of the configured Playwright MCP server, or None without one."""
        if self._browser is None and _names_browser(self.config):
            from localdive.browser import BrowserSession

            self._browser = BrowserSession(self.config["browser"])
        return self._browser

    def get_voice(self) -> VoiceSetup:
        """The microphone and the voice. Each part loads when it is used for the first time."""
        if self._voice is None:
            from localdive.voice.setup import VoiceSetup

            self._voice = VoiceSetup(self.config)
        return self._voice

    def has_voice(self) -> bool:
        from localdive.voice.setup import VoiceUnavailable

        try:
            return self.tts is not None or not self.get_voice().missing()
        except VoiceUnavailable:
            return False

    def _model_event(self, event: dict[str, Any]) -> None:
        self.bus.emit("model", **event)


_runtime: Runtime | None = None
_config: dict[str, Any] | None = None
_risk_allowed: ContextVar[bool] = ContextVar("risk_allowed", default=False)
# One task can use two executors, the one of the fixed commands and the one of the loop.
_task_budget: ContextVar[ActionBudget | None] = ContextVar("task_budget", default=None)
_task_confirmer: ContextVar[Callable[[str], bool] | None] = ContextVar(
    "task_confirmer",
    default=None,
)


# A question waits for a person. Until it is answered, no other call may send input or speak:
# a click, a key or a spoken "yes" that reaches the question would answer it. The mark in the
# runtime folder carries this to the other localdive processes, such as localdive mcp.
_questions = 0
_questions_lock = threading.Lock()


@contextmanager
def _question_open() -> Iterator[None]:
    from localdive.agent.result import CommandFailed
    from localdive.safety import question

    global _questions
    with _questions_lock:
        _questions += 1
    if not question.opened():
        with _questions_lock:
            _questions -= 1
        raise CommandFailed(
            "The confirmation safety marker could not be acquired, so nothing was done.",
            "unavailable",
            "Other localdive processes could not be prevented from answering the question.",
            "Check that the user runtime folder is writable, then try again.",
        )
    try:
        yield
    finally:
        question.closed()
        with _questions_lock:
            _questions -= 1


def _refuse_while_asking() -> None:
    from localdive.agent.result import CommandFailed
    from localdive.safety import question

    if _questions or question.open_elsewhere():
        raise CommandFailed(
            "A question is waiting for the person, so nothing was done.",
            "waiting",
            "Only the person at this computer can answer it.",
            "Answer the question, then try again.",
        )


@contextmanager
def _input_allowed() -> Iterator[None]:
    """Hold back a question while one press goes out, and refuse the press while one waits."""
    with _questions_lock:
        _refuse_while_asking()
        yield


def configure(config: dict[str, Any]) -> None:
    global _config, _runtime
    _config = config
    _runtime = None


def use_runtime(runtime: Runtime) -> None:
    global _runtime
    _runtime = runtime


def attach_overlay(overlay: Overlay) -> None:
    _get_runtime().overlay = overlay


def shown_bar() -> Bar | None:
    """Where the bar of this process is. None when it has none."""
    bar = getattr(_runtime.overlay if _runtime else None, "bar", None)
    return bar() if bar else None


def attach_voice(
    *,
    tts: TTS | None = None,
    stt: STT | None = None,
    listener: Callable[[float], tuple[np.ndarray, int]] | None = None,
) -> None:
    runtime = _get_runtime()
    runtime.tts = tts
    runtime.stt = stt
    runtime.listener = listener


def _get_runtime() -> Runtime:
    global _runtime
    if _runtime is None:
        _runtime = Runtime(_config if _config is not None else load_config())
    return _runtime


def _policy(runtime: Runtime) -> SafetyPolicy:
    from localdive.safety.policy import SafetyPolicy

    return SafetyPolicy(
        yolo=bool(
            runtime.config.get("allow_risky") or runtime.config.get("yolo") or _risk_allowed.get()
        ),
        dry_run=bool(runtime.config.get("dry_run")),
    )


def _ask(prompt: str) -> bool:
    """Ask the user in the way the caller chose, or in the overlay."""
    runtime = _get_runtime()
    confirmer = _task_confirmer.get()
    if confirmer is not None:
        return confirmer(prompt)
    if runtime.overlay is not None:
        with _question_open():
            return runtime.overlay.ask_confirm(prompt)
    from localdive.agent.result import ConfirmationUnavailable

    raise ConfirmationUnavailable(
        prompt,
        "Run it while 'localdive up' is open, or set allow_risky = true in the configuration to "
        "allow risky actions without a question.",
    )


def action_log(config: dict[str, Any]) -> Path:
    default = Path(user_data_dir("localdive")) / "actions.jsonl"
    return Path(str(config.get("action_log") or default))


def _log_path(runtime: Runtime) -> Path | None:
    # action_log = false (the live benchmark) means no file at all, not the default one.
    if runtime.config.get("action_log") is False:
        return None
    return action_log(runtime.config)


def _decision_log(runtime: Runtime) -> DecisionLog | None:
    """The log of every decision, only when the configuration names a file for it."""
    from localdive.decide.log import DecisionLog

    path = runtime.config.get("decision_log")
    return DecisionLog(Path(str(path))) if path else None


def _executor(windows: WindowSource | None = None) -> Executor:
    from localdive.agent.executor import Executor

    runtime = _get_runtime()
    return Executor(
        runtime.screen,
        runtime.get_elements(),
        windows or runtime.windows,
        runtime.get_grounder(),
        runtime.get_actuator,
        ask=_ask,
        stop=runtime.stop,
        policy=_policy(runtime),
        bus=runtime.bus,
        overlay=runtime.overlay,
        brain=runtime.get_optional_brain(),
        log_path=_log_path(runtime),
        cache=runtime.radix_cache,
        a11y_actions=str(runtime.config.get("a11y_actions", "auto")),
        budget=_task_budget.get(),
    )


@contextmanager
def _own_budget() -> Iterator[None]:
    """Whatever budget the task sets inside the block ends with it."""
    token = _task_budget.set(None)
    try:
        yield
    finally:
        _task_budget.reset(token)


@contextmanager
def _approved_risk() -> Iterator[None]:
    token = _risk_allowed.set(True)
    try:
        yield
    finally:
        _risk_allowed.reset(token)


@contextmanager
def _with_task_confirmer(confirmer: Callable[[str], bool]) -> Iterator[None]:
    def asking(prompt: str) -> bool:
        with _question_open():
            return confirmer(prompt)

    token = _task_confirmer.set(asking)
    try:
        yield
    finally:
        _task_confirmer.reset(token)


def _failed(error: Exception, **details: Any) -> dict[str, Any]:
    from localdive.agent.result import failure

    ended = failure(error)
    return {
        "ok": False,
        "error": ended.summary,
        "reason": ended.reason,
        "code": ended.code,
        "fix": ended.fix,
        **details,
    }


def _prepare_input(runtime: Runtime) -> None:
    """Let the user agree to the input before the screen is read, where the desktop asks for it."""
    from localdive.actions.input import needs_consent

    if runtime.config.get("dry_run"):
        return
    # Elsewhere the mouse and the keyboard are created only once a step needs them: what works
    # through the accessibility tree alone also works without them.
    wanted = str(runtime.config.get("input_backend", "auto"))
    if runtime._actuator is None and not needs_consent(wanted):
        return
    prepare = getattr(runtime.get_actuator(), "prepare", None)
    if callable(prepare):
        prepare()


def _act(
    work: Callable[[Executor], StepResult], *, hands: bool = True, **details: Any
) -> dict[str, Any]:
    """Let the executor do one thing and tell the caller what came of it.

    hands is False for what needs neither the mouse nor the keyboard.
    """
    try:
        _refuse_while_asking()
        if hands:
            _prepare_input(_get_runtime())
        with ledger.task():
            result = work(_executor())
    except Exception as exc:
        return _failed(exc, **details)
    if result.point is not None and "x" in details:
        details.update(x=result.point.x, y=result.point.y)
    answer = {
        "ok": result.ok,
        "summary": result.summary,
        "code": result.code,
        "how": result.how,
        "changed": result.changed,
        **details,
    }
    if not result.ok:
        answer.update(error=result.error, reason=result.reason, fix=result.fix)
    return answer


def screenshot(monitor: int | None = None, max_side: int = 1280) -> dict[str, Any]:
    try:
        from localdive.perception.screen import downscale, png_base64

        shot = _get_runtime().screen.capture(monitor)
        image, _ = downscale(shot.image, max_side)
        return {
            "ok": True,
            "png_base64": png_base64(image),
            "width": image.width,
            "height": image.height,
            "monitor": shot.monitor,
        }
    except Exception as exc:
        return _failed(exc)


def locate(target: str, texts: bool = False) -> dict[str, Any]:
    """Find a control without touching it. texts also takes visible text, as showing does."""
    try:
        executor = _executor()
        hits = executor.finder._seen.hits
        spot = executor.find(target, texts)
    except Exception as exc:
        return _failed(exc, found=False)
    x, y = spot.place
    _get_runtime().bus.emit("point", point=Point(x, y, box=spot.box), target=spot.name, note="")
    found = {
        "ok": True,
        "x": x,
        "y": y,
        "found": True,
        "box": spot.box,
        "note": spot.name,
        "how": spot.how,
        "cached": executor.finder._seen.hits > hits,
    }
    if spot.passage:
        found["text"] = spot.passage
    return found


def _control(element: Element) -> dict[str, Any]:
    # No value: a text field can hold what the person typed.
    state: dict[str, bool] = {
        "enabled": element.enabled,
        "focused": element.focused,
        "visible": element.visible,
    }
    for name in ("checked", "selected", "expanded"):
        flag = getattr(element, name)
        if flag is not None:
            state[name] = flag
    control = {
        "id": element.id,
        "role": element.role,
        "name": element.name,
        "state": state,
        "box": list(element.box),
    }
    if element.in_page:
        control["in_page"] = True
    return control


def controls() -> dict[str, Any]:
    """List the controls of the front window from the accessibility tree, without values."""
    try:
        snapshot = _get_runtime().get_elements().snapshot()
    except Exception as exc:
        # An empty list with a note tells the client to fall back to a screenshot.
        return {
            "ok": True,
            "app": "",
            "window": "",
            "source": "none",
            "note": f"The accessibility tree could not be read: {exc}",
            "controls": [],
        }
    return {
        "ok": True,
        "app": snapshot.app,
        "window": snapshot.window,
        "source": snapshot.source,
        "note": snapshot.note,
        "controls": [_control(element) for element in snapshot.elements],
    }


def click(
    target: str | None = None,
    x: int | None = None,
    y: int | None = None,
    button: str = "left",
    double: bool = False,
) -> dict[str, Any]:
    if not target and (x is None or y is None):
        return _failed(ValueError("Provide a target or both x and y coordinates"))

    def work(executor: Executor) -> StepResult:
        if target or x is None or y is None:
            return executor.click_on(target or "", button, double)
        return executor.click_at(x, y, button, double)

    return _act(work, x=x, y=y, button=button, double=double)


def type_text(text: str, target: str | None = None, enter: bool = False) -> dict[str, Any]:
    from localdive.agent.commands import Command

    def work(executor: Executor) -> StepResult:
        typed = executor.run(Command("type", target or "", text=text))
        if typed.ok and enter:
            sent = executor.run(Command("press", keys=("enter",)))
            return sent if not sent.ok else typed
        return typed

    return _act(work, characters=len(text), enter=enter)


def press_keys(keys: list[str]) -> dict[str, Any]:
    from localdive.agent.commands import Command

    return _act(lambda executor: executor.run(Command("press", keys=tuple(keys))), keys=keys)


def scroll(direction: str, amount: int = 5, target: str | None = None) -> dict[str, Any]:
    from localdive.agent.commands import Command

    command = Command("scroll", target or "", direction=direction, amount=amount)
    return _act(lambda executor: executor.run(command), direction=direction, amount=amount)


def open(what: str) -> dict[str, Any]:
    from localdive.agent.commands import Command

    command = Command("goto" if urlsplit(what).scheme in {"http", "https"} else "open", what)
    return _act(lambda executor: executor.run(command), hands=False, what=what)


def point(target: str, note: str = "") -> dict[str, Any]:
    if _get_runtime().overlay is None:
        from localdive.agent.result import CommandFailed

        return _failed(
            CommandFailed(
                "The overlay is not running",
                "error",
                fix='Run localdive point "<target>" in a terminal to open the overlay.',
            )
        )
    from localdive.agent.commands import Command

    command = Command("point", target, text=note)
    return _act(lambda executor: executor.run(command), hands=False, x=0, y=0, note=note)


def _names_browser(config: dict[str, Any]) -> bool:
    """Most setups have no browser, so its module is loaded only when a table is there."""
    if not config.get("browser"):
        return False
    from localdive.browser import is_configured

    return is_configured(config)


def has_browser() -> bool:
    """Whether a Playwright MCP server is configured. Reading this starts nothing."""
    if _runtime is not None:
        return _names_browser(_runtime.config)
    try:
        return _names_browser(_config if _config is not None else load_config())
    except (OSError, ValueError):
        # The first tool call reports what is wrong with the configuration.
        return False


def _browse(
    work: Callable[[BrowserTools], StepResult], asked: Judged | None = None, **details: Any
) -> dict[str, Any]:
    session = _get_runtime().get_browser()
    if session is None:
        from localdive.agent.result import CommandFailed

        return _failed(
            CommandFailed(
                "No browser is configured.",
                "error",
                fix="Add a [browser] section with the command of a Playwright MCP server.",
            ),
            **details,
        )
    from localdive.browser import BrowserTools

    answer = _act(lambda executor: work(BrowserTools(session, executor, asked)), **details)
    page = session.page
    return {
        **answer,
        "url": page.url if page else "",
        "title": page.title if page else "",
        "controls": page.listing() if page else [],
    }


def browser_navigate(url: str) -> dict[str, Any]:
    return _browse(lambda browser: browser.navigate(url))


def browser_click(target: str, *, asked: Judged | None = None) -> dict[str, Any]:
    """asked is what the user already said yes to. The click is refused on any other page."""
    return _browse(lambda browser: browser.click(target), asked, target=target)


def browser_type(
    text: str, target: str, enter: bool = False, *, asked: Judged | None = None
) -> dict[str, Any]:
    return _browse(
        lambda browser: browser.type_text(text, target, enter),
        asked,
        target=target,
        characters=len(text),
        enter=enter,
    )


def say(text: str) -> dict[str, Any]:
    try:
        _refuse_while_asking()
        runtime = _get_runtime()
        # The overlay shows the text, also where nothing can speak it.
        silent = runtime.overlay is not None and not runtime.has_voice()
        speaker = None if silent else runtime.tts or runtime.get_voice().speaker()
        runtime.bus.emit("say", text=text)
        if speaker is not None:
            speaker.speak(text)
        return {"ok": True, "text": text, "spoken": speaker is not None}
    except Exception as exc:
        return _failed(exc)


def listen(seconds: float = 8.0) -> dict[str, Any]:
    """Return what the user says, as soon as the sentence is over. Waits seconds for the start."""
    try:
        runtime = _get_runtime()
        if runtime.stt is None or runtime.listener is None:
            transcript = runtime.get_voice().hear(seconds)
        else:
            audio, sample_rate = runtime.listener(seconds)
            transcript = runtime.stt.transcribe(audio, sample_rate)
        runtime.bus.emit("transcript", text=transcript)
        return {"ok": True, "text": transcript, "seconds": seconds}
    except Exception as exc:
        return _failed(exc)


def route(request: str, context: str = "") -> str:
    """Tell what a request wants: act, show, answer or ask. context is the conversation so far.

    It needs no look at the screen, and no model when the request is a plain command. Raises when
    the decision model cannot answer.
    """
    from localdive.agent import route as router

    runtime = _get_runtime()
    can_answer = runtime.get_optional_brain() is not None
    with ledger.task():
        return runtime.stop.during(
            lambda: router.route(
                request,
                context,
                runtime.get_decider(),
                runtime.bus,
                can_answer=can_answer,
                decision_log=_decision_log(runtime),
            )
        )


def _watch_takeover(runtime: Runtime, mode: str) -> AbstractContextManager[Any]:
    """Pause the kill switch when the user moves the mouse during an active task."""
    if mode == "show" or runtime.config.get("dry_run") or not runtime.config.get("takeover", True):
        return nullcontext()
    if runtime._actuator is not None and not hasattr(runtime._actuator, "backend"):
        return nullcontext()
    try:
        actuator = runtime.get_actuator()
        backend = getattr(actuator, "backend", None)
        position = getattr(backend, "position", None)
        if not callable(position):
            return nullcontext()
        if position() is None:
            # Nothing tells that the user moves the mouse. Wayland keeps that to itself.
            return nullcontext()
    except Exception:
        return nullcontext()
    from localdive.safety.takeover import TakeoverWatcher

    return TakeoverWatcher(runtime.stop, position, actuator=actuator, bus=runtime.bus)


def _handover_report(command: Command, step: StepResult) -> str:
    if command.action in {"type", "set", "search"}:
        where = command.target or "the active window"
        outcome = "succeeded" if step.ok else f"failed with {step.code}"
        return f"{command.action} on {where} {outcome}."
    return step.summary if step.ok else f"{step.error} {step.reason}".strip()


def run_task(
    goal: str,
    mode: str = "do",
    max_steps: int = 25,
    context: str = "",
    app: str | None = None,
    max_seconds: float | None = None,
    max_actions: int | None = None,
) -> dict[str, Any]:
    """Finish a whole request. context is the conversation so far, kept apart from the request.

    app keeps every step inside the windows of that app. max_seconds defaults to the
    configured max_seconds, where 0 means no time limit. max_actions defaults to the
    configured max_actions, where 0 means no limit, and also counts commands without a model.
    """
    try:
        runtime = _get_runtime()
    except Exception as exc:
        return _failed(exc)
    from localdive.agent.commands import parse
    from localdive.agent.followup import follow_up, remember
    from localdive.agent.instant import carry_out
    from localdive.agent.result import failure
    from localdive.agent.scope import ActionBudget, ScopedWindows, scoped
    from localdive.history import recorded_task
    from localdive.report import logged_run

    app = (app or "").strip()
    with (
        logged_run(runtime.bus, goal, runtime.config, scope=app),
        recorded_task(runtime.bus, goal, mode, runtime.config, app) as task,
        _watch_takeover(runtime, mode),
        ledger.task(),
        _own_budget(),
    ):
        try:
            _refuse_while_asking()
            if max_seconds is None:
                max_seconds = float(runtime.config.get("max_seconds") or 0)
            if max_actions is None:
                max_actions = int(runtime.config.get("max_actions") or 0)
            _task_budget.set(ActionBudget(max_actions))
            windows = scoped(runtime.windows, app)
            if isinstance(windows, ScopedWindows):
                # Before any model starts: an app without a window ends the task at once.
                windows.bring_forward()
            if mode != "show":
                _prepare_input(runtime)
            commands = follow_up(goal)
            if commands is None:
                commands = parse(goal)
            hand_over = runtime.config.get("planner", "decision") == "llm" and mode == "do"
            rememberable = False
            if commands:
                if hand_over:
                    trace: list[tuple[Command, StepResult]] = []
                    result = carry_out(
                        commands,
                        _executor(windows),
                        show=mode == "show",
                        model_fallback=True,
                        trace=trace,
                    )
                    missed = not result.ok and result.code in {"not_found", "unverified"}
                    found_by_eyes = result.ok and any(step.how == "eyes" for _, step in trace)
                    rememberable = result.ok and not found_by_eyes
                else:
                    trace = []
                    result = carry_out(commands, _executor(windows), show=mode == "show")
                    missed = found_by_eyes = False
                    rememberable = result.ok
                if hand_over and (missed or found_by_eyes):
                    from localdive.agent.loop import AgentLoop as RuntimeAgentLoop

                    attempted = [
                        command for command, step in trace if step.ok or step.code == "unverified"
                    ]
                    reports = " ".join(_handover_report(command, step) for command, step in trace)
                    note = f"Fixed commands ran first. {reports}"
                    loop = _loop(runtime, mode, windows)
                    assert isinstance(loop, RuntimeAgentLoop)
                    result = loop.run(
                        goal,
                        mode,
                        max_steps,
                        f"{context}\n{note}".strip(),
                        max_seconds,
                        prior_attempts=attempted,
                        prior_proven=any(step.ok for _, step in trace),
                        **_reminder(runtime, loop),
                    )
            else:
                loop = _loop(runtime, mode, windows)
                result = loop.run(
                    goal, mode, max_steps, context, max_seconds, **_reminder(runtime, loop)
                )
            if commands and rememberable:
                remember(commands)
        except Exception as exc:
            # The loops report how they end. This one could not start.
            result = failure(exc)
            runtime.bus.emit("done", **asdict(result))
        task.result = asdict(result)
    return _answer(result)


def _reminder(runtime: Runtime, loop: AgentLoop | DecisionLoop) -> dict[str, str]:
    """The past tasks for the language model of loop. Empty when there is nothing to tell it."""
    from localdive.history import recent_text, visible_to

    past = recent_text(runtime.config)
    past = visible_to(loop.brain, past) if past else ""
    return {"past_tasks": past} if past else {}


def _answer(result: AgentResult) -> dict[str, Any]:
    response: dict[str, Any] = {
        "ok": result.ok,
        "summary": result.summary,
        "steps": result.steps,
        "reason": result.reason,
        "code": result.code,
    }
    if not result.ok:
        response.update(error=result.summary, fix=result.fix)
    return response


def _loop(
    runtime: Runtime, mode: str, windows: WindowSource | None = None
) -> AgentLoop | DecisionLoop:
    planner = str(runtime.config.get("planner", "decision"))
    if planner not in {"decision", "llm"}:
        raise ValueError("planner must be 'decision' or 'llm'")
    # Without a confirmer of the caller, the loops ask in the overlay through _ask, which holds
    # every other call back while the question is open.
    confirm = _task_confirmer.get() or (_ask if runtime.overlay is not None else None)
    common: dict[str, Any] = {
        "overlay": runtime.overlay,
        "confirm": confirm,
        "tts": runtime.tts,
        "bus": runtime.bus,
        "policy": _policy(runtime),
        "stop": runtime.stop,
        "max_side": int(runtime.config.get("max_side", 1280)),
        "log_path": _log_path(runtime),
        "instructions": str(runtime.config.get("instructions", "")),
        "windows": windows or runtime.windows,
    }
    executor = _executor(windows)
    hands = (runtime.screen, runtime.get_grounder(), runtime.get_actuator())
    if planner == "llm" and mode != "auto":
        from localdive.agent.loop import AgentLoop

        browser = None
        if (session := runtime.get_browser()) is not None:
            from localdive.browser import BrowserTools

            browser = BrowserTools(session, executor)
        return AgentLoop(
            runtime.get_brain(),
            *hands,
            executor=executor,
            lookahead=int(runtime.config.get("lookahead_steps", 1)),
            browser=browser,
            **common,
        )
    from localdive.agent.decision import DecisionLoop

    return DecisionLoop(
        runtime.get_decider(),
        runtime.get_elements(),
        *hands,
        brain=runtime.get_optional_brain(),
        act_min_confidence=float(runtime.config.get("act_min_confidence", 0.6)),
        decision_log=_decision_log(runtime),
        executor=executor,
        **common,
    )


def status() -> dict[str, Any]:
    try:
        runtime = _get_runtime()
        return {
            "ok": True,
            "version": __version__,
            "profile": runtime.config.get("profile"),
            "stopped": runtime.stop.stopped,
            "overlay": runtime.overlay is not None,
            "voice": runtime.has_voice(),
        }
    except Exception as exc:
        return _failed(exc)


def last_run() -> dict[str, Any]:
    """Return what `localdive logs` prints. Before the first run the log is empty, with a note."""
    from localdive import report

    try:
        log = report.last_run(_get_runtime().config)
    except Exception as exc:
        return _failed(exc)
    if log is None:
        return {"ok": True, "log": "", "note": "Nothing has been run yet."}
    return {"ok": True, "log": log, "note": ""}
