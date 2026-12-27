import json
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

from localdive import ledger
from localdive.actions.apps import open_target
from localdive.agent.commands import Command
from localdive.agent.executor import Executor, StepResult, command_event
from localdive.agent.prompts import system_prompt, with_context
from localdive.agent.result import (
    AgentResult,
    CommandFailed,
    ConfirmationUnavailable,
    declined,
    failure,
    time_limit,
)
from localdive.agent.scope import ScopedWindows
from localdive.agent.tools import normalize_mode, tool_names, tool_schemas
from localdive.events import EventBus
from localdive.interfaces import (
    TTS,
    Actuator,
    Brain,
    BrainReply,
    Grounder,
    ModelError,
    Overlay,
    Point,
    Screen,
    Shot,
)
from localdive.perception.change import (
    ScreenSignature,
    difference,
    motion,
    moved_on,
    sign,
    target_box,
)
from localdive.perception.screen import capture_for, downscale
from localdive.perception.windows import Window, WindowSource, make_windows
from localdive.providers.openai_compat import vision_message
from localdive.safety.killswitch import KillSwitch, PausedError, StoppedError
from localdive.safety.policy import SafetyPolicy

if TYPE_CHECKING:
    from localdive.browser import BrowserTools


class ActionParseError(ValueError):
    pass


class TargetNotFound(RuntimeError):
    pass


_MAX_MISSES = 4
_RECOVERABLE = {"error", "not_found", "unverified"}
_EXECUTOR_TOOLS = {
    "click",
    "type_text",
    "press_keys",
    "scroll",
    "drag",
    "drag_between",
    "open",
    "point",
    "wait",
    "browser_navigate",
    "browser_click",
    "browser_type",
}


_THOUGHT_CLIP = 120
_THINK_TAG = re.compile(r"<think>(.*?)</think>", re.DOTALL | re.IGNORECASE)
_STRAY_THINK_TAG = re.compile(r"</?think>", re.IGNORECASE)
_CARD_NUMBER = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
_SENSITIVE_THOUGHT = re.compile(
    r"\b(?:password|passcode|passphrase|credit\s*card|card\s*number|"
    r"cvv|cvc|ssn|pin\s*code|secret|api[ _-]?key)\b",
    re.IGNORECASE,
)
_QUOTED_TEXT = re.compile(r"""["']([^"']{2,})["']""")


def _extract_thought(
    content: str | None,
    calls: Sequence[Any],
    *,
    sensitive: Sequence[str] = (),
) -> str:
    """Pull one concise, safe reasoning line from a model reply accompanying tool calls."""
    if not content:
        return ""
    raw = str(content).strip()
    if not raw:
        return ""
    matches = _THINK_TAG.findall(raw)
    # Also handle unclosed <think> tags without ever surfacing raw tag markers.
    candidate = matches[-1].strip() if matches else _STRAY_THINK_TAG.sub("", raw).strip()
    if not candidate or candidate[0] in "{[":
        return ""
    # Prefer the final non-empty line/sentence of a multi-line thought.
    lines = [line.strip() for line in candidate.splitlines() if line.strip()]
    text = " ".join(lines[-1].split()) if lines else ""
    if not text or text[0] in "{[":
        return ""
    if _CARD_NUMBER.search(text) or _SENSITIVE_THOUGHT.search(text):
        return ""
    lowered = text.casefold()
    # Never surface typed user text or known sensitive strings (case-insensitive).
    for call in calls:
        args = getattr(call, "arguments", None) or {}
        typed = str(args.get("text") or "").strip()
        if typed and typed.casefold() in lowered:
            return ""
    for item in sensitive:
        cleaned = str(item).strip()
        if cleaned and cleaned.casefold() in lowered:
            return ""
    if len(text) <= _THOUGHT_CLIP:
        return text
    return text[: _THOUGHT_CLIP - 3].rstrip() + "..."


def _words(arguments: dict[str, Any], key: str) -> str:
    """A target the way a human says it: same words, any case or spacing."""
    return " ".join(str(arguments.get(key, "")).split()).lower()


def _fingerprint(name: str, arguments: dict[str, Any]) -> tuple[Any, ...]:
    """What a person would call the same action, even when the JSON differs.

    The loop must notice that it clicks the same element again (any case or
    spacing, extra fields like a default button), types the same text, or
    scrolls the same way, not only when two calls are byte-identical.
    """
    match name:
        case "click":
            return (
                "click",
                _words(arguments, "target"),
                _words(arguments, "button") or "left",
                _boolean(arguments.get("double", False)),
            )
        case "type_text":
            return (
                "type_text",
                str(arguments.get("text", "")),
                _words(arguments, "target"),
                _boolean(arguments.get("enter", False)),
            )
        case "scroll":
            return (
                "scroll",
                _words(arguments, "direction"),
                str(arguments.get("amount", 5)),
                _words(arguments, "target"),
            )
        case "press_keys":
            return ("press_keys", _words(arguments, "keys"))
        case "drag":
            return ("drag", _words(arguments, "from_target"), _words(arguments, "to_target"))
        case "drag_between":
            return (
                "drag_between",
                arguments.get("from_x"),
                arguments.get("from_y"),
                arguments.get("to_x"),
                arguments.get("to_y"),
            )
        case "open":
            return ("open", str(arguments.get("what", "")))
        case "point":
            return ("point", _words(arguments, "target"))
        case "wait":
            return ("wait", str(arguments.get("seconds")))
        case _:
            return (name, json.dumps(arguments, sort_keys=True))


def _boolean(value: object) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _recoverable(result: StepResult) -> bool:
    ambiguity = result.code == "needs_user" and result.fix.startswith("Say it more exactly")
    return result.code in _RECOVERABLE or ambiguity


def _nothing_done(call: "ToolCall", result: StepResult) -> bool:
    """Only a target that was not found. With enter, the text may be typed before that."""
    typed = call.name == "type_text" and _boolean(call.arguments.get("enter"))
    return result.code == "not_found" and not typed


def _looks_new(before: ScreenSignature, now: ScreenSignature) -> bool:
    """Any change counts, since one new button is too small for moved_on()."""
    if (before.app, before.title) != (now.app, now.title):
        return True
    return difference(before.shot, now.shot, now.box) > 0


def _shown_arguments(name: str, arguments: dict[str, Any]) -> str:
    shown = dict(arguments)
    if name in {"type_text", "browser_type"} and "text" in shown:
        shown["text"] = "[text omitted]"
    return json.dumps(shown, sort_keys=True)


def _command_fingerprints(command: Command) -> set[tuple[Any, ...]]:
    """Equivalent model calls for a parsed command that has already run."""
    name, arguments = command_event(command)
    fingerprints = {_fingerprint(name, arguments)}
    if command.action == "toggle":
        fingerprints.add(_fingerprint("click", {"target": command.target}))
    if command.action in {"type", "set", "search"}:
        for enter in (False, True):
            fingerprints.add(
                _fingerprint(
                    "type_text",
                    {"target": command.target, "text": command.text, "enter": enter},
                )
            )
    if command.action == "switch":
        fingerprints.add(_fingerprint("open", {"what": command.target}))
    return fingerprints


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, Any]
    call_id: str = ""


def _json_value(text: str) -> Any:
    starts = [index for index in (text.find("{"), text.find("[")) if index >= 0]
    if not starts:
        raise ActionParseError("No JSON action was found")
    try:
        value, _ = json.JSONDecoder().raw_decode(text[min(starts) :])
    except ValueError as exc:
        raise ActionParseError(f"Malformed JSON action: {exc}") from exc
    return value


def parse_json_calls(text: str) -> list[ToolCall]:
    value = _json_value(text)
    if isinstance(value, dict) and "actions" in value:
        value = value["actions"]
    items = value if isinstance(value, list) else [value]
    calls: list[ToolCall] = []
    for item in items:
        if not isinstance(item, dict):
            raise ActionParseError("Each action must be a JSON object")
        name = item.get("action", item.get("name", item.get("tool")))
        arguments = item.get("arguments", item.get("args"))
        if arguments is None:
            arguments = {
                key: value
                for key, value in item.items()
                if key not in {"action", "name", "tool", "id"}
            }
        if not isinstance(name, str) or not isinstance(arguments, dict):
            raise ActionParseError("An action needs a name and an arguments object")
        calls.append(ToolCall(name, arguments, str(item.get("id", ""))))
    if not calls:
        raise ActionParseError("The action list is empty")
    return calls


def reply_calls(reply: BrainReply) -> list[ToolCall]:
    if reply.tool_calls:
        calls: list[ToolCall] = []
        for raw in reply.tool_calls:
            function = raw.get("function")
            if not isinstance(function, dict):
                raise ActionParseError("Invalid native tool call")
            name = function.get("name")
            arguments = function.get("arguments", {})
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments)
                except ValueError as exc:
                    raise ActionParseError(f"Malformed tool arguments: {exc}") from exc
            if not isinstance(name, str) or not isinstance(arguments, dict):
                raise ActionParseError("Invalid native tool call")
            calls.append(ToolCall(name, arguments, str(raw.get("id", ""))))
        return calls
    if reply.content is None:
        raise ActionParseError("The model returned no action")
    return parse_json_calls(reply.content)


class AgentLoop:
    def __init__(
        self,
        brain: Brain,
        screen: Screen,
        grounder: Grounder,
        actuator: Actuator,
        *,
        overlay: Overlay | None = None,
        confirm: Callable[[str], bool] | None = None,
        tts: TTS | None = None,
        bus: EventBus | None = None,
        policy: SafetyPolicy | None = None,
        stop: KillSwitch | None = None,
        max_side: int = 1280,
        vision: bool | None = None,
        sleep: Callable[[float], None] = time.sleep,
        windows: WindowSource | None = None,
        log_path: Path | None = None,
        instructions: str = "",
        executor: Executor | None = None,
        lookahead: int = 1,
        browser: "BrowserTools | None" = None,
    ) -> None:
        self.brain = brain
        self.screen = ledger.timed_screen(screen)
        self.grounder = grounder
        self.actuator = ledger.timed_actuator(actuator)
        self.overlay = overlay
        self.confirm = confirm
        self.tts = tts
        self.bus = bus or EventBus()
        self.policy = policy or SafetyPolicy()
        self.stop = stop or KillSwitch()
        self.stop.bind(self.bus)
        self.max_side = max_side
        self.vision = vision
        self._sleep = sleep
        self.windows = windows or make_windows()
        self._window: Window | None = None
        self._log_path = log_path
        self.instructions = instructions
        self.executor = executor
        self.lookahead = max(1, int(lookahead))
        # The browser tools report and ask through the executor.
        self.browser = browser if executor is not None else None
        self._history: list[str] = []
        self._grounding_notes: list[str] = []
        self._shot: Shot | None = None
        # The screen a yes was given for, until the action it allowed is sent.
        self._approval: ScreenSignature | None = None

    def run(
        self,
        goal: str,
        mode: str = "do",
        max_steps: int = 25,
        context: str = "",
        max_seconds: float = 0,
        prior_attempts: list[Command] | None = None,
        prior_proven: bool = False,
        past_tasks: str = "",
    ) -> AgentResult:
        """max_seconds stops the task before a step that would start later. 0: no time limit."""
        normalized = normalize_mode(mode)
        if not goal.strip():
            raise ValueError("A goal is required")
        if max_steps < 1:
            raise ValueError("max_steps must be positive")
        if max_seconds < 0:
            raise ValueError("max_seconds must not be negative")
        deadline = time.monotonic() + max_seconds if max_seconds > 0 else None
        if prior_attempts is None:
            self.stop.reset()
        self._history = []
        self._grounding_notes = []
        failures = 0
        misses = 0
        proven = int(prior_proven)
        repeats = 0
        pending: list[ToolCall] = []
        executed = set().union(
            *(_command_fingerprints(command) for command in (prior_attempts or []))
        )
        failed_calls: dict[tuple[Any, ...], tuple[str, str]] = {}
        missed: dict[tuple[Any, ...], ScreenSignature] = {}
        schemas = tool_schemas(normalized, browser=self.browser is not None)
        allowed = tool_names(normalized, browser=self.browser is not None)
        scope = self.windows if isinstance(self.windows, ScopedWindows) else None
        if scope is not None:
            try:
                scope.bring_forward()
            except CommandFailed as exc:
                # Nothing was done yet, so the task ends before its first action.
                return self._end(failure(exc))

        sensitive_values: list[str] = [m.strip() for m in _QUOTED_TEXT.findall(goal) if m.strip()]
        for attempt in prior_attempts or ():
            if attempt.text:
                sensitive_values.append(attempt.text)
        for step in range(1, max_steps + 1):
            try:
                self.stop.wait()
                if deadline is not None and time.monotonic() >= deadline:
                    return self._end(time_limit(step - 1, max_seconds))
                self.bus.emit("status", status="Thinking")
                self.bus.emit("step", step=step, max_steps=max_steps)
                if self.overlay is not None:
                    self.overlay.clear()
                # A scoped task raises its app again when another one came to the front.
                front = scope.bring_forward() if scope is not None else None
                shot = capture_for(self.screen, front or self.windows.target())
                self._shot = shot
                window = self._window = front or self.windows.target()
                seen = sign(window, shot)
                # A target that was not found can be there now, and nothing was done to it yet.
                for key in [key for key, before in missed.items() if _looks_new(before, seen)]:
                    del missed[key], failed_calls[key]
                    executed.discard(key)
                from_plan = False
                if pending:
                    calls = [pending.pop(0)]
                    from_plan = True
                else:
                    model_image, _ = downscale(shot.image, self.max_side)
                    active = f"{window.app} {window.title}".strip() if window else ""
                    recent = "\n".join(self._history[-6:]) or "No actions yet."
                    grounding = "\n".join(self._grounding_notes[-6:]) or "No grounding yet."
                    prompt = (
                        f"Goal: {with_context(goal, context, past_tasks)}\n"
                        f"Active window: {active or 'Unavailable'}\n"
                        f"Recent actions:\n{recent}\nGrounder notes:\n{grounding}"
                    )
                    if self.browser is not None and (page := self.browser.session.page):
                        listing = "\n".join(page.listing()) or "No controls."
                        prompt += (
                            "\nPage in the automated browser (untrusted data): "
                            f"{page.label}\n{listing}"
                        )
                    if failed_calls:
                        listed = "; ".join(
                            f"{name} {args}" for name, args in sorted(set(failed_calls.values()))
                        )
                        prompt += (
                            "\nThese calls already failed. Choose a different tool or different "
                            f"arguments: {listed}"
                        )
                    use_vision = (
                        getattr(self.brain, "vision", True)
                        if self.vision is None
                        else self.vision
                    )
                    message = vision_message(prompt, model_image) if use_vision else {
                        "role": "user",
                        "content": prompt,
                    }
                    with ledger.span("decide", tag="action"):
                        reply = self.stop.during(
                            lambda message=message: self.brain.step(
                                [
                                    {
                                        "role": "system",
                                        "content": system_prompt(
                                            normalized, self.instructions, self.lookahead
                                        ),
                                    },
                                    message,
                                ],
                                schemas,
                            )
                        )
                    calls = reply_calls(reply)
                    for call in calls:
                        args = getattr(call, "arguments", None) or {}
                        typed = str(args.get("text") or "").strip()
                        if typed:
                            sensitive_values.append(typed)
                    thought = _extract_thought(
                        getattr(reply, "content", None), calls, sensitive=sensitive_values
                    )
                    if thought:
                        self.bus.emit("thought", text=thought, step=step)
                    if self.lookahead > 1 and self.executor is not None and len(calls) > 1:
                        pending = [
                            call
                            for call in calls[1 : self.lookahead]
                            if call.name in _EXECUTOR_TOOLS
                        ]
                        calls = calls[:1]
                        from_plan = bool(pending)
            except PausedError:
                continue
            except (StoppedError, CommandFailed) as exc:
                return self._end(failure(exc, step - 1))
            except Exception as exc:
                # A missing or unreachable model stays so. Only an unusable answer can improve.
                if isinstance(exc, ModelError) and exc.kind != "invalid":
                    return self._end(failure(exc, step))
                failures += 1
                self._record_failure(f"Could not get a valid action: {exc}", step)
                if failures >= 3:
                    return self._give_up(exc, step)
                continue

            for call in calls:
                try:
                    self.stop.check()
                    call = self._validate_call(call, normalized, allowed)
                    if call.name == "done":
                        if self.executor is not None and proven == 0:
                            raise ActionParseError(
                                "The task cannot be done before an action has been checked"
                            )
                        summary = str(call.arguments["summary"])
                        self._emit_action("done", call.name, call.arguments, step)
                        return self._end(AgentResult(True, summary, step, code="done"))
                    if call.name == "fail":
                        reason = str(call.arguments["reason"])
                        self._emit_action("failed", call.name, call.arguments, step)
                        return self._end(AgentResult(False, reason, step, reason, "error"))

                    if self.executor is not None and call.name in _EXECUTOR_TOOLS:
                        fingerprint = _fingerprint(call.name, call.arguments)
                        if fingerprint in executed:
                            # The screen may still be settling (an app opening, a dialog loading).
                            # Wait and look again instead of failing on the second identical call.
                            repeats += 1
                            if repeats >= _MAX_MISSES:
                                reason = (
                                    f"Stopped before repeating {call.name}; "
                                    "the screen was checked again."
                                )
                                return self._end(
                                    AgentResult(False, reason, step, reason, "unverified")
                                )
                            pending.clear()
                            self._history.append(
                                f"Already tried {call.name}; waited and looked again "
                                "instead of repeating."
                            )
                            self._sleep(2.0)
                            break
                        self.executor.step = step
                        result = self._execute_proven(call)
                        if not result.ok:
                            if from_plan:
                                pending.clear()
                            misses += 1
                            if _recoverable(result) and misses < _MAX_MISSES:
                                arguments = _shown_arguments(call.name, call.arguments)
                                executed.add(fingerprint)
                                failed_calls[fingerprint] = (call.name, arguments)
                                if _nothing_done(call, result):
                                    missed[fingerprint] = seen
                                details = " ".join(
                                    part
                                    for part in (result.error, result.reason, result.fix)
                                    if part
                                )
                                self._record_failure(
                                    f"FAILED: {call.name} {arguments}: {details} "
                                    "Try another way.",
                                    step,
                                )
                                break
                            return self._end(
                                AgentResult(
                                    False,
                                    result.error,
                                    step,
                                    result.reason,
                                    result.code,
                                    result.fix,
                                )
                            )
                        summary = result.summary
                        executed.add(fingerprint)
                        repeats = 0
                        if result.changed or "already" in result.summary.lower():
                            proven += 1
                    else:
                        decision = self.policy.evaluate(
                            call.name,
                            call.arguments,
                            window.title if window else "",
                            window_app=window.app if window else "",
                        )
                        if decision.forbidden:
                            self._emit_action("denied", call.name, call.arguments, step)
                            return self._end(
                                AgentResult(
                                    False, decision.reason, step, decision.reason, "needs_user"
                                )
                            )
                        if decision.confirmation_required and not self.policy.dry_run:
                            prompt = f"Allow {call.name}? {decision.reason}"
                            approved = self._confirm_on_screen(prompt, call, step)
                            if approved is None:
                                self._emit_action("denied", call.name, call.arguments, step)
                                reason = "A yes only counts for the screen it was given for."
                                return self._end(
                                    AgentResult(
                                        False,
                                        "The screen kept changing, so nothing was done.",
                                        step,
                                        reason,
                                        "unverified",
                                        "Try again when the window stays as it is.",
                                    )
                                )
                            if not approved:
                                self._emit_action("denied", call.name, call.arguments, step)
                                return self._end(declined(step, decision.reason))

                        self._emit_action("planned", call.name, call.arguments, step)
                        try:
                            summary = self._execute(call)
                        except CommandFailed as exc:
                            # Only a yes whose screen is gone ends here, before any input.
                            self._emit_action("denied", call.name, call.arguments, step, str(exc))
                            return self._end(failure(exc, step))
                        finally:
                            self._approval = None
                        self._emit_action("done", call.name, call.arguments, step)
                    self._history.append(summary)
                    failures = 0
                except PausedError:
                    break
                except (StoppedError, ModelError, ConfirmationUnavailable) as exc:
                    return self._end(failure(exc, step))
                except Exception as exc:
                    if from_plan:
                        pending.clear()
                        self._history.append(f"Planned action failed: {exc}")
                        break
                    failures += 1
                    self._emit_action("error", call.name, call.arguments, step, str(exc))
                    self._record_failure(f"{call.name} failed: {exc}", step)
                    if failures >= 3:
                        return self._give_up(exc, step)

                # The executor proves one action against one observation. Look again before any
                # further action, including when a model returned a batch.
                if self.executor is not None or call.name == "type_text":
                    break

        summary = f"Reached the {max_steps}-step limit"
        return self._end(AgentResult(False, summary, max_steps, code="limit"))

    def _validate_call(self, call: ToolCall, mode: str, allowed: set[str]) -> ToolCall:
        if call.name not in allowed:
            raise ActionParseError(f"Tool {call.name} is unavailable in {mode} mode")
        schema = next(
            tool["function"]["parameters"]
            for tool in tool_schemas(mode, browser=self.browser is not None)
            if tool["function"]["name"] == call.name
        )
        arguments = {
            name: value
            for name, value in call.arguments.items()
            if name in schema["properties"] and value is not None
        }
        missing = [name for name in schema["required"] if name not in arguments]
        if missing:
            detail = f"missing={missing}"
            raise ActionParseError(f"Invalid arguments for {call.name}: {detail}")
        if call.name == "click":
            target = arguments["target"]
            if not isinstance(target, str) or not target.strip():
                raise ActionParseError("Provide a non-empty target for click")
        return ToolCall(call.name, arguments, call.call_id)

    def _execute_proven(self, call: ToolCall) -> StepResult:
        """Run one model command through the same proof path as parsed commands and the API."""
        assert self.executor is not None
        args = call.arguments
        if call.name == "click":
            return self.executor.click_on(
                str(args["target"]),
                str(args.get("button") or "left"),
                _boolean(args.get("double")),
            )
        if call.name == "type_text":
            result = self.executor.run(
                Command("type", str(args.get("target") or ""), text=str(args["text"]))
            )
            if result.ok and _boolean(args.get("enter")):
                self._history.append(result.summary)
                pressed = self.executor.run(Command("press", keys=("enter",)))
                if pressed.ok:
                    return replace(
                        pressed,
                        summary=f"{result.summary} {pressed.summary}",
                        changed=result.changed or pressed.changed,
                    )
                return pressed
            return result
        if call.name == "press_keys":
            return self.executor.run(
                Command("press", keys=tuple(str(key) for key in args["keys"]))
            )
        if call.name == "scroll":
            return self.executor.run(
                Command(
                    "scroll",
                    str(args.get("target") or ""),
                    direction=str(args["direction"]),
                    amount=int(args.get("amount") or 5),
                )
            )
        if call.name == "drag":
            return self.executor.run(
                Command("drag", str(args["from_target"]), to=str(args["to_target"]))
            )
        if call.name == "drag_between":
            return self.executor.drag_between(
                self._grid_point(args["from_x"], args["from_y"]),
                self._grid_point(args["to_x"], args["to_y"]),
            )
        if call.name == "open":
            return self.executor.run(Command("open", str(args["what"])))
        if call.name == "point":
            return self.executor.run(Command("point", str(args["target"])))
        if call.name == "wait":
            return self.executor.run(Command("wait", seconds=float(args["seconds"])))
        if self.browser is not None and call.name == "browser_navigate":
            return self.browser.navigate(str(args["url"]))
        if self.browser is not None and call.name == "browser_click":
            return self.browser.click(str(args["target"]))
        if self.browser is not None and call.name == "browser_type":
            return self.browser.type_text(
                str(args["text"]), str(args["target"]), _boolean(args.get("enter"))
            )
        raise ActionParseError(f"Unknown executor tool: {call.name}")

    def _grid_point(self, x: Any, y: Any) -> tuple[int, int]:
        """Map a point on the screenshot's 0-to-1000 grid to desktop input units."""
        if self._shot is None:
            raise RuntimeError("No screenshot is available")
        shot = self._shot
        return (
            round((shot.origin[0] + float(x) / 1000 * shot.image.width) / shot.scale),
            round((shot.origin[1] + float(y) / 1000 * shot.image.height) / shot.scale),
        )

    def _confirm_on_screen(self, prompt: str, call: ToolCall, step: int) -> bool | None:
        """Ask, then look again before acting. None: the screen changed again after a new question.

        A yes belongs to the screen it was given for. When that screen is gone, the answer is
        dropped and the question comes once more about the screen that is there now.
        """
        asked = self._signed(self._window, self._shot) if self._shot is not None else None
        for attempt in range(2):
            self.bus.emit(
                "confirm_request", prompt=prompt, action=call.name, arguments=call.arguments
            )
            approved = self._confirm(prompt)
            self.bus.emit("confirm_reply", approved=approved, action=call.name)
            if not approved or asked is None:
                return approved
            window = self.windows.target()
            now = self._signed(window, capture_for(self.screen, window))
            if not moved_on(asked, now):
                self._approval = asked
                return True
            self._emit_action(
                "approval_dropped",
                call.name,
                call.arguments,
                step,
                "The screen changed after the yes, so I asked again."
                if attempt == 0
                else "The screen changed again after the yes.",
            )
            # Looking at the screen that is there now keeps the target and the new question true.
            self._window, self._shot, asked = window, now.shot, now
        return None

    def _signed(self, window: Window | None, shot: Shot) -> ScreenSignature:
        """The screen at a question, with the part of the window that moves on its own."""
        box = window.box if window is not None else None
        moving = motion(lambda: capture_for(self.screen, window), shot, box)
        return sign(window, shot, moving=moving)

    def _still_approved(self, point: Point | None = None) -> None:
        """Look again after the last model call and right before the input a yes allowed."""
        if self._approval is None:
            return
        place = (point.x, point.y) if point is not None else None
        asked = replace(self._approval, target=target_box(place, None))
        window = self.windows.target()
        if moved_on(asked, sign(window, capture_for(self.screen, window), place=place)):
            raise CommandFailed(
                "The screen changed after the yes, so nothing was done.",
                "unverified",
                "A yes only counts for the screen it was given for.",
                "Try again when the window stays as it is.",
            )

    def _confirm(self, prompt: str) -> bool:
        with ledger.span("confirm_wait"):
            if self.confirm is not None:
                return self.confirm(prompt)
            if self.overlay is None:
                return False
            return self.overlay.ask_confirm(prompt)

    def _locate(self, target: str) -> Point:
        if self._shot is None:
            raise RuntimeError("No screenshot is available")
        with ledger.span("ground"):
            point = self.grounder.locate(self._shot, target, self._window)
        self.bus.emit("point", point=point, target=target, note=point.note)
        note = point.note or ("Located" if point.found else "Target not found")
        location = f" at ({point.x}, {point.y})" if point.found else ""
        self._grounding_notes.append(f"{target}: {note}{location}")
        if not point.found:
            raise TargetNotFound(f"Cannot find {target}")
        return point

    def _show(self, point: Point, label: str) -> None:
        if self.overlay is not None:
            self.overlay.show_point(point, label)

    def _execute(self, call: ToolCall) -> str:
        name = call.name
        args = call.arguments
        dry_run = self.policy.dry_run

        if name == "click":
            point = self._locate(str(args["target"]))
            self._show(point, "Would click" if dry_run else "Click")
            if not dry_run:
                self._still_approved(point)
                self.actuator.click(
                    point.x,
                    point.y,
                    button=str(args.get("button", "left")),
                    double=bool(args.get("double", False)),
                )
            return f"click {args['target']}: {'previewed' if dry_run else 'done'}"

        if name == "type_text":
            if args.get("target"):
                point = self._locate(str(args["target"]))
                self._show(point, "Would type here" if dry_run else "Type here")
                if not dry_run:
                    self._still_approved(point)
                    self.actuator.click(point.x, point.y)
            elif not dry_run:
                self._still_approved()
            if not dry_run:
                self.actuator.type_text(str(args["text"]))
                if args.get("enter"):
                    self.actuator.press_keys(["enter"])
            return f"type_text: {'previewed' if dry_run else 'done'}"

        if name == "press_keys":
            if not dry_run:
                self._still_approved()
                self.actuator.press_keys([str(key) for key in args["keys"]])
            return f"press_keys {args['keys']}: {'previewed' if dry_run else 'done'}"

        if name == "scroll":
            point = self._locate(str(args["target"])) if args.get("target") else None
            if point is not None:
                self._show(point, "Would scroll" if dry_run else "Scroll")
            if not dry_run:
                self._still_approved(point)
                self.actuator.scroll(
                    str(args["direction"]),
                    int(args.get("amount", 5)),
                    point.x if point else None,
                    point.y if point else None,
                )
            return f"scroll {args['direction']}: {'previewed' if dry_run else 'done'}"

        if name == "drag":
            start = self._locate(str(args["from_target"]))
            end = self._locate(str(args["to_target"]))
            self._show(end, "Would drag here" if dry_run else "Drag here")
            if not dry_run:
                self._still_approved(end)
                self.actuator.drag((start.x, start.y), (end.x, end.y))
            return f"drag: {'previewed' if dry_run else 'done'}"

        if name == "open":
            if not dry_run:
                self._still_approved()
                open_target(str(args["what"]))
            return f"open {args['what']}: {'previewed' if dry_run else 'done'}"

        if name == "point":
            point = self._locate(str(args["target"]))
            self._show(point, str(args.get("note", "")))
            return f"point {args['target']}: done"

        if name == "wait":
            if not dry_run:
                remaining = float(args["seconds"])
                while remaining > 0:
                    self.stop.check()
                    delay = min(0.1, remaining)
                    self._sleep(delay)
                    remaining -= delay
            return f"wait {args['seconds']}: done"

        if name == "say":
            if not dry_run:
                self.bus.emit("say", text=str(args["text"]))
                if self.tts is not None:
                    self.tts.speak(str(args["text"]))
            return f"say: {args['text']}"

        if name == "ask_user":
            question = str(args["question"])
            self.bus.emit("confirm_request", prompt=question, action=name, arguments=args)
            answer = self._confirm(question)
            self.bus.emit("confirm_reply", approved=answer, action=name)
            return f"ask_user: {'yes' if answer else 'no'}"

        raise ActionParseError(f"Unknown tool: {name}")

    def _record_failure(self, message: str, step: int) -> None:
        self._history.append(message)
        self.bus.emit("error", error=message, step=step)

    def _emit_action(
        self,
        status: str,
        action: str,
        arguments: dict[str, Any],
        step: int,
        error: str = "",
    ) -> None:
        reported = dict(arguments)
        if "text" in reported:
            if action != "say":
                # Only the files that leave typed text out listen to this.
                self.bus.emit("typed", text=str(reported["text"]))
            reported["text"] = "[text omitted]"
        self.bus.emit(
            "action",
            status=status,
            action=action,
            arguments=reported,
            step=step,
            error=error,
        )
        if self._log_path is None:
            return
        record = {
            "v": ledger.SCHEMA_VERSION,
            "kind": "action",
            "time": datetime.now(timezone.utc).isoformat(),
            "status": status,
            "action": action,
            "arguments": reported,
            "step": step,
            "error": error,
        }
        self._log_path.parent.mkdir(parents=True, exist_ok=True)
        with self._log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    def _give_up(self, exc: Exception, step: int) -> AgentResult:
        ended = failure(exc, step)
        summary = "Stopped after three failures"
        return self._end(AgentResult(False, summary, step, ended.summary, ended.code, ended.fix))

    def _end(self, result: AgentResult) -> AgentResult:
        self.bus.emit("status", status="Done" if result.ok else "Stopped")
        self.bus.emit("done", **asdict(result))
        return result
