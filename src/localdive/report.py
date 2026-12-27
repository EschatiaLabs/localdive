"""Turn what a run emits on the event bus into plain lines for the terminal and the run log."""

import getpass
import os
import platform
import re
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from platformdirs import user_data_dir

from localdive import __version__
from localdive.config import configured_secrets, redact_text
from localdive.events import EventBus
from localdive.linux_session import NO_DESKTOP

_KINDS = (
    "step",
    "plan",
    "model",
    "decision",
    "point",
    "action",
    "say",
    "confirm_request",
    "confirm_reply",
    "error",
    "done",
)
_HOW = {
    "accessibility": "found by name",
    "eyes": "found by the vision model",
    "keyboard": "by keyboard",
    "system": "by the system",
}
_FIXES = {
    "not_found": (
        "Bring the window with the target to the front, and use the name that is on the screen."
    ),
    "unverified": "Look at the screen to see what happened before you run the command again.",
    "needs_user": (
        "Run the command in a terminal to answer. --yolo allows risky actions without a question."
    ),
    "model_error": "Run 'localdive doctor' to check the model server and the models.",
    "limit": "Split the task into smaller commands, or raise max_steps in the configuration.",
}
_QUOTED = re.compile(r"(?<!\w)[\"'“‘«](.+?)[\"'”’»](?!\w)")
_PENDING_REQUEST = "Request: [recorded when the run ends]"
INSTALL = "https://github.com/EschatiaLabs/localdive#install"
NO_REASON = "localdive gave no reason. Run 'localdive logs' to see the last run."


def describe_error(error: BaseException) -> str:
    """The text of an error, or its type when it has none."""
    return " ".join(str(error).split()) or type(error).__name__


_NO_DISPLAY = re.compile(r"cannot connect to display|bad display name|display is unset", re.I)


def fix_for(result: dict[str, Any]) -> str:
    fix = str(result.get("fix") or _FIXES.get(str(result.get("code")), "")).strip()
    if not fix and _NO_DISPLAY.search(str(result.get("error") or "")):
        return NO_DESKTOP
    return fix


def failure(result: dict[str, Any]) -> list[str]:
    """What went wrong, why, and what to do, one line each and without repeating a line."""
    message = str(result.get("error") or result.get("summary") or "").strip() or NO_REASON
    lines = [f"Failed: {message}"]
    reason = str(result.get("reason") or "").strip()
    if reason and reason.casefold() not in message.casefold():
        lines.append(f"Reason: {reason}")
    fix = fix_for(result)
    if fix and fix not in message:
        lines.append(f"Fix: {fix}")
    return lines


def _seconds(data: dict[str, Any]) -> str:
    seconds = data.get("seconds")
    return f"{float(seconds):.1f} s" if seconds is not None else ""


def _action_target(arguments: dict[str, Any]) -> str:
    for key in ("target", "what", "url", "direction", "seconds"):
        if arguments.get(key):
            return str(arguments[key])
    if arguments.get("keys"):
        return "+".join(str(key) for key in arguments["keys"])
    if arguments.get("from_target"):
        return f"{arguments['from_target']} to {arguments.get('to_target', '')}"
    if arguments.get("x") is not None:
        return f"{arguments['x']},{arguments.get('y')}"
    return ""


class RunReport:
    """Describe events as (line, detail) pairs. Detail lines are for verbose output and the log."""

    def __init__(self) -> None:
        self._last_error = ""

    def lines(self, kind: str, data: dict[str, Any]) -> list[tuple[str, bool]]:
        describe: Callable[[dict[str, Any]], list[tuple[str, bool]]] = getattr(self, f"_{kind}")
        return describe(data)

    def _step(self, data: dict[str, Any]) -> list[tuple[str, bool]]:
        return [(f"Step {data['step']}/{data['max_steps']}", False)]

    def _plan(self, data: dict[str, Any]) -> list[tuple[str, bool]]:
        commands = [str(command) for command in data.get("commands", [])]
        return [(f"Plan {index}: {text}", True) for index, text in enumerate(commands, 1)]

    def _model(self, data: dict[str, Any]) -> list[tuple[str, bool]]:
        name, role, phase = data.get("model", ""), data.get("role", "model"), data.get("phase")
        if phase == "loading":
            return [(f"Loading {name}. The first answer can take a minute.", False)]
        if phase == "ready":
            return [(f"{name} is ready after {_seconds(data) or 'loading'}", False)]
        return [(f"  {role} {name} answered in {_seconds(data)}", True)]

    def _decision(self, data: dict[str, Any]) -> list[tuple[str, bool]]:
        options = sorted(
            data.get("options", []), key=lambda item: item.get("probability", 0), reverse=True
        )
        texts = {option.get("value"): option.get("text") for option in options}
        chosen = data.get("chosen")
        lines = [
            (
                f"  Decision {data.get('question', '')}: {texts.get(chosen) or chosen} "
                f"({float(data.get('confidence', 0)):.0%})",
                True,
            )
        ]
        others = [option for option in options if option.get("value") != chosen][:4]
        if others:
            choices = "; ".join(
                f"{option['text']} ({option.get('probability', 0):.0%})" for option in others
            )
            lines.append((f"  Other choices: {choices}", True))
        return lines

    def _point(self, data: dict[str, Any]) -> list[tuple[str, bool]]:
        point = data["point"]
        target = data.get("target", "")
        if not point.found:
            note = f": {point.note}" if point.note else ""
            return [(f"  Not found: {target}{note}", True)]
        lines = [(f"Grounded {target} at {point.x},{point.y}", False)]
        if point.box is not None:
            lines.append((f"Target box: {tuple(point.box)}", False))
        return lines

    def _action(self, data: dict[str, Any]) -> list[tuple[str, bool]]:
        status = data.get("status")
        if status not in {"planned", "done", "denied", "error", "failed"}:
            return []
        target = _action_target(data.get("arguments") or {})
        line = f"{data.get('action')}: {status}" + (f" ({target})" if target else "")
        lines = [(line, False)]
        details = [_HOW.get(data.get("how") or "", data.get("how") or ""), _seconds(data)]
        if any(details):
            lines.append((f"  {', '.join(detail for detail in details if detail)}", True))
        if status in {"error", "failed"}:
            reason = str(data.get("error") or (data.get("arguments") or {}).get("reason") or "")
            self._last_error = reason.strip()
            lines.append((f"  Reason: {self._last_error or NO_REASON}", False))
        return lines

    def _say(self, data: dict[str, Any]) -> list[tuple[str, bool]]:
        return [(f"  Says: {data.get('text', '')}", False)]

    def _confirm_request(self, data: dict[str, Any]) -> list[tuple[str, bool]]:
        return [(f"  Question: {data.get('prompt', '')}", True)]

    def _confirm_reply(self, data: dict[str, Any]) -> list[tuple[str, bool]]:
        return [(f"  Answer: {'yes' if data.get('approved') else 'no'}", True)]

    def _error(self, data: dict[str, Any]) -> list[tuple[str, bool]]:
        message = str(data.get("error") or "").strip() or NO_REASON
        # An action that failed has already printed the same reason.
        if self._last_error and message.endswith(self._last_error):
            return []
        return [(f"  Problem: {message}", False)]

    def _done(self, data: dict[str, Any]) -> list[tuple[str, bool]]:
        code = data.get("code") or ("done" if data.get("ok") else "failed")
        texts = [str(data[key]) for key in ("summary", "reason") if data.get(key)]
        detail = "; ".join(dict.fromkeys(texts))
        return [(f"  Result after {data.get('steps', 0)} steps: {code}. {detail}".rstrip(), True)]


def print_events(
    bus: EventBus, write: Callable[[str], None], *, verbose: bool = False
) -> Callable[[], None]:
    """Write every event of the bus as plain lines while it happens. Returns how to end that."""
    report = RunReport()

    def listen(kind: str) -> Callable[[], None]:
        def handler(**data: Any) -> None:
            for line, detail in report.lines(kind, data):
                if verbose or not detail:
                    write(line)

        return bus.on(kind, handler)

    endings = [listen(kind) for kind in _KINDS]

    def end() -> None:
        for unsubscribe in endings:
            unsubscribe()

    return end


def log_path() -> Path:
    return Path(user_data_dir("localdive")) / "last-run.log"


_WIN_USER_PATH = re.compile(r"(?i)([a-z]:)(\\\\|\\|/)Users\2([^\\/\s\"',;<>|]+)")
_POSIX_USER_PATH = re.compile(r"(?<![A-Za-z0-9._-])(/(?:Users|home)/)([^/\s\"',;<>|]+)")
_UNC_PATH = re.compile(r"(?<![\w:\\>])(\\\\|\\)\1([A-Za-z0-9._-]+)\1([A-Za-z0-9$._-]+)")
_PATH_END = r"(?=$|[\\/\"'\s,;<>|:)\]}]|\.(?=$|\s))"
_GENERIC_USERNAMES = frozenset(
    {
        "admin",
        "administrator",
        "home",
        "linux",
        "localdive",
        "macos",
        "python",
        "root",
        "server",
        "share",
        "system",
        "test",
        "user",
        "users",
        "windows",
    }
)


def _home_variants(raw_home: str) -> tuple[str, ...]:
    if "\\" in raw_home or re.match(r"^[A-Za-z]:", raw_home):
        norm_win = raw_home.replace("/", "\\").rstrip("\\")
        if not norm_win or re.fullmatch(r"[A-Za-z]:", norm_win):
            return ()
        return tuple(
            dict.fromkeys(
                (
                    norm_win.replace("\\", "\\\\"),
                    norm_win,
                    norm_win.replace("\\", "/"),
                )
            )
        )
    return (raw_home,)


def redact_paths(
    text: str,
    *,
    home: Path | None = None,
    user: str | None = None,
) -> str:
    """Replace user home paths, UNC shares and OS usernames before sharing a field report log."""
    cleaned = text

    resolved_home = home
    if resolved_home is None:
        try:
            resolved_home = Path.home()
        except RuntimeError:
            resolved_home = None
    if resolved_home is not None:
        raw_home = str(resolved_home).rstrip("\\/")
        if raw_home and len(raw_home) > 1:
            for variant in _home_variants(raw_home):
                cleaned = re.sub(
                    rf"(?<![A-Za-z0-9._-])(?:{re.escape(variant)}){_PATH_END}",
                    "<HOME>",
                    cleaned,
                    flags=re.IGNORECASE,
                )

    resolved_user = user
    if resolved_user is None:
        resolved_user = os.environ.get("USERNAME") or os.environ.get("USER") or ""
        if not resolved_user:
            try:
                resolved_user = getpass.getuser()
            except Exception:
                resolved_user = ""
    candidate = resolved_user.strip()
    valid_user = len(candidate) >= 3 and candidate.casefold() not in _GENERIC_USERNAMES

    if valid_user:
        cleaned = re.sub(
            rf"(?i)([a-z]:)(\\\\|\\|/)Users\2{re.escape(candidate)}{_PATH_END}",
            lambda m: f"{m.group(1)}{m.group(2)}Users{m.group(2)}<user>",
            cleaned,
        )
        cleaned = re.sub(
            rf"(?i)(?<![A-Za-z0-9._-])(/(?:Users|home)/){re.escape(candidate)}{_PATH_END}",
            lambda m: f"{m.group(1)}<user>",
            cleaned,
        )

    cleaned = _WIN_USER_PATH.sub(
        lambda m: f"{m.group(1)}{m.group(2)}Users{m.group(2)}<user>",
        cleaned,
    )
    cleaned = _POSIX_USER_PATH.sub(lambda m: f"{m.group(1)}<user>", cleaned)
    cleaned = _UNC_PATH.sub(
        lambda m: f"{m.group(1) * 2}<server>{m.group(1)}<share>",
        cleaned,
    )

    if valid_user:
        cleaned = re.sub(
            rf"(?<!\w){re.escape(candidate)}(?!\w)",
            "<user>",
            cleaned,
            flags=re.IGNORECASE,
        )
    return cleaned


def last_run(config: dict[str, Any]) -> str | None:
    """Return the log of the last run without the API keys of config, or None before the first run.

    RunLog leaves them out while it writes. This also covers a log from before a key was set.
    """
    try:
        content = log_path().read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    return redact_text(content, configured_secrets(config))


class TextFilter:
    """Leave out of a written line what must not be kept: quoted and typed text, and API keys."""

    def __init__(self, goal: str, config: dict[str, Any]) -> None:
        self._secrets: list[str] = configured_secrets(config)
        self._typed: list[str] = []
        self.hide(*(match.group(1) for match in _QUOTED.finditer(goal)))

    def hide(self, *texts: str) -> None:
        self._typed.extend(text for text in texts if text.strip())
        self._typed.sort(key=len, reverse=True)

    def clean(self, line: str) -> str:
        if self._secrets:
            line = redact_text(line, self._secrets)
        for text in self._typed:
            line = re.sub(rf"(?<!\w){re.escape(text)}(?!\w)", "[text omitted]", line)
        return line

    def attach(self, bus: EventBus) -> Callable[[], None]:
        """Learn what gets typed while the task runs. Returns how to end that."""

        def typed(**data: Any) -> None:
            text = (data.get("arguments") or {}).get("text")
            if text and text != "[text omitted]" and data.get("action") != "say":
                self.hide(str(text))

        # Actions are reported without their text, so the text comes in an event of its own.
        endings = [bus.on("typed", lambda text: self.hide(text)), bus.on("action", typed)]

        def end() -> None:
            for unsubscribe in endings:
                unsubscribe()

        return end


class RunLog:
    """Keep the last run in a file for bug reports. Text that was typed is left out."""

    def __init__(self, path: Path, goal: str, config: dict[str, Any], *, scope: str = "") -> None:
        self.path = path
        self._started = time.monotonic()
        self._goal = goal
        self._text = TextFilter(goal, config)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
        python = platform.python_version()
        self.write(f"localdive {__version__}, {platform.platform()}, Python {python}")
        for role in ("brain", "eyes", "decider"):
            settings = config.get(role)
            if isinstance(settings, dict):
                self.write(f"{role}: {settings.get('model')} on {settings.get('runtime')}")
            elif settings:
                self.write(f"{role}: {settings}")
        setup = f"planner: {config.get('planner')}, profile: {config.get('profile')}"
        if scope:
            setup += f", scope: {scope}"
        self.write(setup)
        # Text to type is only known while the task runs. Keep the goal out until then.
        self.write(_PENDING_REQUEST)

    def write(self, line: str) -> None:
        line = self._text.clean(line)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(f"{time.monotonic() - self._started:7.1f}  {line}\n")

    def attach(self, bus: EventBus) -> Callable[[], None]:
        endings = [self._text.attach(bus), print_events(bus, self.write, verbose=True)]

        def end() -> None:
            for unsubscribe in endings:
                unsubscribe()
            try:
                content = self.path.read_text(encoding="utf-8")
                request = f"Request: {self._text.clean(self._goal)}"
                self.path.write_text(
                    content.replace(_PENDING_REQUEST, request, 1), encoding="utf-8"
                )
            except OSError:
                pass

        return end


@contextmanager
def logged_run(
    bus: EventBus, request: str, config: dict[str, Any], *, scope: str = ""
) -> Iterator[None]:
    """Log everything the bus reports inside the block as the last run.

    scope names the app a task is kept in.
    """
    try:
        end = RunLog(log_path(), request, config, scope=scope).attach(bus)
    except OSError:
        # A read-only home must not stop the task.
        yield
        return
    try:
        yield
    finally:
        end()


def use_safe_output() -> None:
    """Print a replacement for characters that the console cannot show, instead of failing."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="replace")
