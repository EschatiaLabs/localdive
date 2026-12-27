"""Control a web page through a Playwright MCP server that the user configured.

The page is read as Playwright's accessibility snapshot, so controls are found by name in the DOM
and not by pixels. Every action goes through the same safety policy as the desktop.
"""

import asyncio
import atexit
import json
import os
import re
import tempfile
import threading
import time
from collections.abc import Iterator
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeout
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import urlsplit

from mcp import Client, StdioServerParameters

from localdive.a11y.types import Element
from localdive.agent.executor import Executor, StepResult
from localdive.agent.result import CommandFailed
from localdive.agent.targets import CONTROLS, exact, nearest_names, readings
from localdive.perception.windows import Window
from localdive.safety.killswitch import KillSwitch, StoppedError
from localdive.safety.policy import PolicyDecision, SafetyPolicy

# The first start can download the server with npx.
_START_S = 120.0
# Playwright gives up on a page after 60 seconds and on a control after 5. A dialog in a tab that is
# not in front can keep it from answering at all.
_NAVIGATE_S = 75.0
_CALL_S = 30.0
_LISTED = 60
_LABEL = 80
#: With one of these the user chose a browser or a profile, so it is not replaced by a new one.
_OWN_PROFILE = ("--isolated", "--user-data-dir", "--cdp-endpoint", "--extension", "--endpoint")
#: What a browser needs to open a window. The MCP SDK passes on little more than PATH and HOME.
_DESKTOP_ENV = (
    "DISPLAY",
    "WAYLAND_DISPLAY",
    "XAUTHORITY",
    "XDG_RUNTIME_DIR",
    "DBUS_SESSION_BUS_ADDRESS",
    "PLAYWRIGHT_BROWSERS_PATH",
)
_ROLES = {
    "searchbox": "textbox",
    "spinbutton": "textbox",
    "option": "listitem",
    "menuitemcheckbox": "menuitem",
    "menuitemradio": "menuitem",
    # An item of a plain list is no control. It becomes one when it can be clicked.
    "listitem": "other",
}
_FIELDS = {"textbox", "combobox"}
_NODE = re.compile(
    r'(?P<role>[a-z]+)(?: (?P<name>"(?:[^"\\]|\\.)*"))?'
    r"(?P<marks>(?: \[[^\]]*\])*)(?::(?P<text>.*))?$"
)
_REF = re.compile(r"\[ref=(\w+)\]")
_BARE_REF = re.compile(r"(?:f\d+)?e\d+$")
_FIX_START = (
    "Run the command of [browser] in a terminal to see why. It needs Node.js 20 or newer and an "
    "installed browser."
)


@dataclass(frozen=True)
class Node:
    """One entry of a page snapshot. within holds the positions of the entries around it."""

    ref: str
    role: str
    name: str
    enabled: bool = True
    clickable: bool = False
    within: tuple[int, ...] = ()

    @property
    def control(self) -> bool:
        return bool(self.ref) and (self.role in CONTROLS or self.clickable)

    def __str__(self) -> str:
        name = self.name if len(self.name) <= _LABEL else f"{self.name[:_LABEL]}…"
        return f'{self.ref} {self.role} "{name}"' + ("" if self.enabled else " (disabled)")


@dataclass(frozen=True)
class Page:
    url: str = ""
    title: str = ""
    nodes: tuple[Node, ...] = ()
    text: str = field(default="", repr=False)

    @property
    def controls(self) -> list[Node]:
        return [node for node in self.nodes if node.control]

    @property
    def label(self) -> str:
        return self.title or self.url

    def listing(self) -> list[str]:
        """The controls as short lines. Field values are left out."""
        return [str(node) for node in self.controls[:_LISTED]]

    def around(self, node: Node) -> list[Node]:
        """The controls that a click on this one can reach: those around it and those in it.

        The name of a clickable area is all the text in it, so an area around it says nothing.
        """
        place = self.nodes.index(node)
        return [
            other
            for index, other in enumerate(self.nodes)
            if (index in node.within and other.role in CONTROLS)
            or (other.control and place in other.within)
        ]


def _unquoted(line: str) -> str:
    """Playwright puts an entry with special characters in single quotes, as YAML wants it."""
    if not line.startswith("'"):
        return line
    end = re.match(r"'((?:[^']|'')*)'(.*)$", line)
    return end[1].replace("''", "'") + end[2] if end else line


def _scalar(text: str) -> str:
    text = text.strip()
    if text.startswith('"'):
        try:
            return str(json.loads(text))
        except ValueError:
            return text.strip('"')
    return _unquoted(text)


def parse_page(answer: str) -> Page:
    """Read the answer of browser_snapshot."""
    # The page chooses its title and its content, so only the lines before the snapshot count.
    head, _, rest = answer.partition("\n```yaml\n")
    body = rest.partition("\n```")[0]
    url = re.search(r"^- Page URL: (.*)$", head, re.M)
    title = re.search(r"^- Page Title: (.*)$", head, re.M)
    nodes: list[Node] = []
    texts: list[list[str]] = []
    open_: list[tuple[int, int]] = []
    for raw in body.splitlines():
        line = raw.lstrip(" ")
        if not line.startswith("- "):
            continue
        indent = len(raw) - len(line)
        while open_ and open_[-1][0] >= indent:
            open_.pop()
        within = tuple(index for _, index in open_)
        entry = line[2:]
        if entry.startswith("/"):
            continue
        if entry.startswith("text: "):
            for index in within:
                texts[index].append(_scalar(entry[6:]))
            continue
        found = _NODE.match(_unquoted(entry))
        if found is None:
            continue
        marks = found["marks"] or ""
        ref = _REF.search(marks)
        role = _ROLES.get(found["role"], found["role"])
        role = role if role in CONTROLS else "other"
        name = str(json.loads(found["name"])) if found["name"] else ""
        texts.append([])
        nodes.append(
            Node(
                ref[1] if ref else "",
                role,
                name,
                "[disabled]" not in marks,
                "[cursor=pointer]" in marks,
                within,
            )
        )
        inner = _scalar(found["text"] or "")
        open_.append((indent, len(nodes) - 1))
        # What stands in a field is its value, which can be private and is not its name.
        if role not in _FIELDS:
            for index in (*within, len(nodes) - 1):
                texts[index].extend(part for part in (name, inner) if part)
    return Page(
        url[1].strip() if url else "",
        title[1].strip() if title else "",
        tuple(
            node
            if node.name or node.role in _FIELDS
            else Node(
                node.ref,
                node.role,
                " ".join(" ".join(texts[index]).split()),
                node.enabled,
                node.clickable,
                node.within,
            )
            for index, node in enumerate(nodes)
        ),
        body,
    )


class Server(Protocol):
    """What BrowserTools needs of a session, so that tests can use a page in memory."""

    page: Page | None

    def call(self, name: str, arguments: dict[str, Any], stop: KillSwitch | None = None) -> str: ...


def is_configured(config: dict[str, Any]) -> bool:
    settings = config.get("browser")
    return isinstance(settings, dict) and bool(str(settings.get("command") or "").strip())


def server_command(settings: dict[str, Any]) -> tuple[str, list[str]]:
    """The command to start. The profile is temporary unless the arguments choose another one."""
    args = settings.get("args", [])
    if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
        raise CommandFailed(
            "browser.args must be a list of strings.",
            "error",
            fix='Write it like args = ["-y", "@playwright/mcp@latest"] in the configuration.',
        )
    if not any(arg.split("=", 1)[0] in _OWN_PROFILE for arg in args):
        args = [*args, "--isolated"]
    return str(settings["command"]).strip(), args


class BrowserSession:
    """One Playwright MCP server and its browser. It starts with the first call.

    The rest of localdive is synchronous, so the client lives in a thread with its own event loop.
    """

    def __init__(self, settings: dict[str, Any]) -> None:
        self.settings = settings
        self.page: Page | None = None
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._client: Client | None = None
        self._end: asyncio.Event | None = None
        self._thread: threading.Thread | None = None

    def call(self, name: str, arguments: dict[str, Any], stop: KillSwitch | None = None) -> str:
        """Call a tool and return its text. A stop ends the wait and closes the browser."""
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._start(stop)
            assert self._loop is not None and self._client is not None
            pending = asyncio.run_coroutine_threadsafe(
                self._client.call_tool(name, arguments), self._loop
            )
            try:
                seconds = _NAVIGATE_S if name == "browser_navigate" else _CALL_S
                result = self._wait(pending, seconds, stop)
            except StoppedError:
                self._close()
                raise
            except Exception as exc:
                self._close()
                slow = isinstance(exc, FutureTimeout)
                raise CommandFailed(
                    "The browser did not answer, so it was closed."
                    if slow
                    else "The connection to the browser broke.",
                    "unverified",
                    "" if slow else str(exc),
                    "Open the page again and look at what happened before you repeat the action.",
                ) from exc
        text = "\n".join(getattr(part, "text", "") for part in result.content)
        if result.is_error:
            reason = text.partition("### Error\n")[2] or text
            raise CommandFailed(
                "The browser could not do this.", "error", reason.strip().partition("\n###")[0]
            )
        return text

    @staticmethod
    def _wait(pending: "Future[Any]", seconds: float, stop: KillSwitch | None) -> Any:
        end = time.monotonic() + seconds
        while True:
            try:
                return pending.result(0.05)
            except FutureTimeout:
                if pending.done():
                    raise
                if stop is not None and stop.stopped:
                    pending.cancel()
                    raise StoppedError("Task stopped") from None
                if time.monotonic() >= end:
                    pending.cancel()
                    raise

    def _start(self, stop: KillSwitch | None) -> None:
        command, args = server_command(self.settings)
        self.page = None
        ready: Future[None] = Future()
        self._thread = threading.Thread(
            target=lambda: asyncio.run(self._serve(command, args, ready)),
            name="localdive-browser",
            daemon=True,
        )
        self._thread.start()
        atexit.register(self.close)
        try:
            self._wait(ready, _START_S, stop)
        except StoppedError:
            self._close()
            raise
        except Exception as exc:
            self._close()
            raise CommandFailed(
                "The Playwright MCP server did not start.", "error", str(exc), _FIX_START
            ) from exc

    async def _serve(self, command: str, args: list[str], ready: "Future[None]") -> None:
        self._loop, self._end = asyncio.get_running_loop(), asyncio.Event()
        env = {name: os.environ[name] for name in _DESKTOP_ENV if name in os.environ}
        try:
            # The server writes snapshots and console logs of the pages into its working folder.
            with tempfile.TemporaryDirectory(
                prefix="localdive-browser-", ignore_cleanup_errors=True
            ) as folder:
                server = StdioServerParameters(command=command, args=args, env=env, cwd=folder)
                async with Client(server) as client:
                    self._client = client
                    if not ready.done():
                        ready.set_result(None)
                    await self._end.wait()
        except BaseException as exc:
            if not ready.done():
                ready.set_exception(exc if isinstance(exc, Exception) else RuntimeError(str(exc)))

    def _close(self) -> None:
        thread, self._thread, self.page = self._thread, None, None
        if thread is None or not thread.is_alive():
            return
        if self._loop is not None and self._end is not None:
            # A server that just failed closes the loop before its thread ends.
            with suppress(RuntimeError):
                self._loop.call_soon_threadsafe(self._end.set)
        thread.join(10)
        atexit.unregister(self.close)

    def close(self) -> None:
        with self._lock:
            self._close()


class BrowserTools:
    """Navigate, click and type on a page, with the policy, questions and log of the executor."""

    def __init__(
        self, session: Server, executor: Executor, asked: "Judged | None" = None
    ) -> None:
        self.session = session
        self.executor = executor
        #: What the user was already asked about, when the caller asked before this call.
        self.asked = asked

    def navigate(self, url: str) -> StepResult:
        return self.executor.perform("browser_navigate", {"url": url}, lambda: self._navigate(url))

    def click(self, target: str) -> StepResult:
        return self.executor.perform(
            "browser_click", {"target": target}, lambda: self._click(target)
        )

    def type_text(self, text: str, target: str, enter: bool = False) -> StepResult:
        return self.executor.perform(
            "browser_type",
            {"text": text, "target": target, "enter": enter},
            lambda: self._type(text, target, enter),
        )

    # Every action reads the page, asks if it has to, reads the page again and only then acts.

    def _navigate(self, url: str) -> StepResult:
        address = web_address(url)
        self._permit(navigate_question(self.executor.policy, address))
        if self.executor.policy.dry_run:
            return StepResult(True, f"Would open {address}.")
        answer = self._act("browser_navigate", {"url": address})
        page, note = self._after(answer)
        return StepResult(True, f"Opened {page.label or address}.{note}", changed=True)

    def _click(self, target: str) -> StepResult:
        page = self._read()
        node = find(page, target)
        self._as_asked(page, node)
        if self._permit(click_question(self.executor.policy, page, node)):
            page = self._still(page, node)
        if self.executor.policy.dry_run:
            return StepResult(True, f"Would click {node.name}.")
        answer = self._act("browser_click", {"element": node.name, "target": node.ref})
        after, note = self._after(answer)
        return self._shown(f"Clicked {node.name or node.ref}.", page, after, note)

    def _type(self, text: str, target: str, enter: bool) -> StepResult:
        page = self._read()
        node = find(page, target, fields=True)
        self._as_asked(page, node, enter)
        if self._permit(type_question(self.executor.policy, page, node, text, enter)):
            page = self._still(page, node, enter)
        if self.executor.policy.dry_run:
            return StepResult(True, f"Would type into {node.name}.")
        try:
            answer = self._act(
                "browser_type",
                {"element": node.name, "target": node.ref, "text": text, "submit": enter},
            )
        except CommandFailed as exc:
            # Playwright repeats the text in its messages, and it can be a password.
            if text:
                exc.reason = exc.reason.replace(text, "[text omitted]").replace(
                    json.dumps(text)[1:-1], "[text omitted]"
                )
            raise
        after, note = self._after(answer)
        done = f"Typed into {node.name or node.ref}{' and pressed Enter' if enter else ''}."
        return self._shown(done, page, after, note)

    def _shown(self, done: str, before: Page, after: Page, note: str) -> StepResult:
        changed = (before.url, before.title, before.text) != (after.url, after.title, after.text)
        if not changed and not note:
            note = " The page shows no change."
        return StepResult(True, f"{done}{note}", changed=changed)

    def _act(self, name: str, arguments: dict[str, Any]) -> str:
        self.executor.stop.wait()
        return self.session.call(name, arguments, self.executor.stop)

    def _read(self) -> Page:
        if self.session.page is None:
            raise CommandFailed(
                "No page is open in the browser.", "not_found", fix="Use browser_navigate first."
            )
        return self._snapshot()

    def _snapshot(self) -> Page:
        page = parse_page(self._act("browser_snapshot", {}))
        self.session.page = page
        return page

    def _as_asked(self, page: Page, node: Node, enter: bool = False) -> None:
        """Refuse when the caller asked about another page than the one that is there now."""
        if self.asked is not None and judged_context(page, node, enter) != self.asked:
            raise page_changed(node.name or node.ref)

    def _still(self, before: Page, node: Node, enter: bool = False) -> Page:
        """The page after the user said yes. The yes covers only what the policy judged."""
        page = self._snapshot()
        now = next((other for other in page.nodes if other.ref == node.ref), None)
        if now is None or judged_context(page, now, enter) != judged_context(before, node, enter):
            raise page_changed(node.name or node.ref)
        return page

    def _after(self, answer: str) -> tuple[Page, str]:
        """Read the page after an action, and close a dialog that the page opened."""
        note = ""
        if dialog := re.search(
            r'^- \["(\w+)" dialog with message "(.*?)"\]: can be handled', answer, re.M | re.S
        ):
            kind, message = dialog.groups()
            self._act("browser_handle_dialog", {"accept": False})
            if kind != "alert":
                self._snapshot()
                raise CommandFailed(
                    f'The page asked "{message}" and localdive answered no.',
                    "needs_user",
                    "Only you may answer a question that the page asks in a dialog.",
                    "Do this step in the browser yourself.",
                )
            note = f' The page said "{message}".'
        # A click can open a tab, and the server stays on the one it had.
        if len(re.findall(r"^- \d+: ", answer.partition("### Page")[0], re.M)) > 1:
            note += " Another tab is open, which the browser tools do not follow."
        try:
            return self._snapshot(), note
        except CommandFailed as exc:
            raise CommandFailed(
                "The action was sent, but the page could not be read afterwards.",
                "unverified",
                exc.reason or str(exc),
                "Look at the page before you repeat the action.",
            ) from exc

    def _permit(self, asked: tuple[str, PolicyDecision]) -> bool:
        """Ask before something risky. True means that the user was asked and said yes."""
        what, judged = asked
        executor = self.executor
        if judged.forbidden:
            raise CommandFailed(judged.reason, "needs_user", judged.reason)
        if not judged.confirmation_required or executor.policy.dry_run:
            return False
        executor.confirm(f"{what}? {judged.reason}", judged.reason)
        return True


def page_changed(target: str) -> CommandFailed:
    return CommandFailed(
        f"The page around {target} changed while you were asked, so nothing was done.",
        "unverified",
        fix="Look at the page and try again.",
    )


def web_address(url: str) -> str:
    address = url.strip()
    parts = urlsplit(address)
    if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
        raise CommandFailed(
            f"{address or 'An empty address'} is no web address.",
            "error",
            "The browser tools open only http and https pages.",
            "Give the whole address, for example https://example.com.",
        )
    return address


def find(page: Page, target: str, *, fields: bool = False) -> Node:
    """The one control that target names, or the one with this ref."""
    wanted = target.strip()
    nodes = [node for node in page.controls if not fields or node.role in _FIELDS]
    found = [node for node in nodes if node.ref == wanted] if _BARE_REF.match(wanted) else []
    if not found:
        for matches in _matches(wanted, nodes):
            found = matches
            if found:
                break
    kind = "field" if fields else "control"
    if not found:
        near = nearest_names(wanted, [_element(0, node) for node in nodes])
        names = f" The page has: {', '.join(near)}." if near else ""
        raise CommandFailed(
            f"There is no {kind} {wanted} on the page.{names}",
            "not_found",
            fix="Use a name or a ref from the controls of the last result.",
        )
    if len(found) > 1:
        raise CommandFailed(
            f"{len(found)} {kind}s are called {wanted}: {', '.join(map(str, found[:8]))}.",
            "not_found",
            fix="Give the ref of the one you mean, for example " + found[0].ref + ".",
        )
    if not found[0].enabled:
        raise CommandFailed(f"{found[0].name or wanted} is disabled.", "not_found")
    return found[0]


def _element(index: int, node: Node) -> Element:
    return Element(index, node.role, node.name, None, (0, 0, 0, 0), enabled=node.enabled)


def _matches(target: str, nodes: list[Node]) -> Iterator[list[Node]]:
    elements = [_element(index, node) for index, node in enumerate(nodes)]
    for reading in readings(target):
        if reading.name:
            yield [nodes[element.id] for element in exact(reading, elements)]


def _window(page: Page) -> Window:
    # As a browser names its window. The bare title of a page could pass for a system dialog.
    return Window(0, title=f"{page.title} - Web page", app="Playwright browser")


def navigate_question(policy: SafetyPolicy, url: str) -> tuple[str, PolicyDecision]:
    return f"Open {url}", policy.judge("open", name=url)


#: What a question about a page was about. A yes counts only for an equal one.
Judged = tuple[Any, ...]


def judged_context(page: Page, node: Node, enter: bool) -> Judged:
    """Everything the policy looks at for this click, or for text and Enter in this field."""
    others = page.controls if enter else page.around(node)
    return (
        page.url,
        page.title,
        (node.ref, node.role, node.name, node.enabled),
        [(other.ref, other.role, other.name, other.enabled) for other in others],
    )


def click_question(policy: SafetyPolicy, page: Page, node: Node) -> tuple[str, PolicyDecision]:
    around = [(other.name, other.role) for other in page.around(node)]
    judged = policy.judge_page_click(node.name, node.role, around, _window(page))
    return f'Click "{node.name or node.ref}" on {page.label}', judged


def type_question(
    policy: SafetyPolicy, page: Page, node: Node, text: str, enter: bool
) -> tuple[str, PolicyDecision]:
    what = f'Type into "{node.name or node.ref}"'
    window = _window(page)
    judged = policy.judge("type", name=node.name, role=node.role, text=text, window=window)
    if enter:
        what += " and press Enter"
        if not judged.confirmation_required:
            buttons = [(other.name, other.role) for other in page.controls if other.enabled]
            pressed = policy.judge_page_enter(node.name, node.role, buttons, window)
            judged = pressed if pressed.risky else judged
    return f"{what} on {page.label}", judged


def question_for(
    session: Server, policy: SafetyPolicy, target: str, typed: tuple[str, bool] | None = None
) -> tuple[str, PolicyDecision, Judged] | None:
    """What a click, or typing (text, enter), will ask on the open page, and about what.

    This neither starts a browser nor acts.
    """
    if session.page is None:
        return None
    page = parse_page(session.call("browser_snapshot", {}))
    node = find(page, target, fields=typed is not None)
    if typed is None:
        return *click_question(policy, page, node), judged_context(page, node, False)
    text, enter = typed
    return *type_question(policy, page, node, text, enter), judged_context(page, node, enter)
