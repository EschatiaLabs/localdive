"""Carry out a request that is plain enough for the parser. No model decides anything here."""

from dataclasses import asdict, replace

from localdive.agent.commands import Command
from localdive.agent.executor import Executor, StepResult
from localdive.agent.result import AgentResult, failure
from localdive.safety.killswitch import StoppedError


def carry_out(
    commands: list[Command],
    executor: Executor,
    *,
    show: bool = False,
    model_fallback: bool = False,
    trace: list[tuple[Command, StepResult]] | None = None,
) -> AgentResult:
    """Run the commands one after another and end at the first one that does not work."""
    executor.stop.reset()
    if show:
        # The later controls are often not on the screen yet, so the first one is the answer.
        commands = [_pointing(commands[0])]
    shown = [
        str(replace(command, text="[text omitted]"))
        if command.action in {"type", "set", "search"} and command.text
        else str(command)
        for command in commands
    ]
    executor.bus.emit("plan", commands=shown)
    result = _run(commands, executor, show, trace)
    hand_over = model_fallback and (
        (not result.ok and result.code in {"not_found", "unverified"})
        or (result.ok and trace is not None and any(step.how == "eyes" for _, step in trace))
    )
    if hand_over:
        return result
    executor.bus.emit("status", status="Done" if result.ok else "Stopped")
    reported = asdict(result)
    for command in commands:
        if command.action not in {"type", "set", "search"} or not command.text:
            continue
        for key, value in reported.items():
            if isinstance(value, str):
                reported[key] = value.replace(command.text, "[text omitted]")
    executor.bus.emit("done", **reported)
    return result


def _run(
    commands: list[Command],
    executor: Executor,
    show: bool,
    trace: list[tuple[Command, StepResult]] | None = None,
) -> AgentResult:
    done: list[str] = []
    for number, command in enumerate(commands, start=1):
        executor.bus.emit("step", step=number, max_steps=len(commands))
        executor.step = number
        if show and command.action != "point":
            # There is nothing to point at, for example for a shortcut.
            done.append(f"{str(command)[0].upper()}{str(command)[1:]}.")
            continue
        try:
            result = executor.run(command)
        except StoppedError as exc:
            return failure(exc, number)
        if trace is not None:
            trace.append((command, result))
        if not result.ok:
            before = f" Done before that: {' '.join(done)}" if done else ""
            return AgentResult(
                False, result.error, number, f"{result.reason}{before}".strip(), result.code,
                result.fix,
            )  # fmt: skip
        done.append(result.summary)
    return AgentResult(True, " ".join(done), len(commands), code="done")


def _pointing(command: Command) -> Command:
    if command.action in {"goto", "press", "wait"} or not command.target:
        return command
    return Command("point", command.target)
