import asyncio
import json
import sys
import textwrap
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from mcp import Client
from mcp.types import ElicitResult

from fake_desktop import Desktop, Pane
from localdive import api
from localdive.agent.result import CommandFailed
from localdive.agent.tools import tool_names
from localdive.browser import (
    BrowserSession,
    Page,
    find,
    is_configured,
    parse_page,
    server_command,
    web_address,
)
from localdive.interfaces import BrainReply
from localdive.mcp_server import create_server
from localdive.safety.killswitch import KillSwitch, StoppedError

NAMES = {"browser_navigate", "browser_click", "browser_type"}
FORM = """
- generic [active] [ref=e1]:
  - textbox "Name" [ref=e2]: Ada
  - textbox "Password" [ref=e3]: hunter2
  - button "Next" [ref=e4]
  - button "Send order" [ref=e5]
"""
SAFE = """
- generic [ref=e1]:
  - searchbox "Search" [ref=e2]
  - button "Go" [ref=e3]
"""


def snapshot(body: str, title: str = "Shop", url: str = "http://shop.test/") -> str:
    head = f"### Page\n- Page URL: {url}\n- Page Title: {title}\n### Snapshot r1\n"
    return f"{head}```yaml\n{body.strip()}\n```"


class FakeServer:
    """A Playwright MCP server with one page in memory. script runs after an action."""

    def __init__(self, body: str = FORM, title: str = "Shop", opened: bool = True) -> None:
        self.body, self.title = body, title
        self.page: Page | None = parse_page(snapshot(body, title)) if opened else None
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.answer = "### Page"
        self.error: CommandFailed | None = None
        self.snapshots = 0
        self.change_at = 0
        self.change = ('"Send order" [ref=e5]', '"Delete all" [ref=e9]')

    def call(self, name: str, arguments: dict[str, Any], stop: KillSwitch | None = None) -> str:
        if name == "browser_snapshot":
            self.snapshots += 1
            if self.snapshots == self.change_at:
                self.body = self.body.replace(*self.change)
            return snapshot(self.body, self.title)
        self.calls.append((name, arguments))
        if self.error is not None:
            raise self.error
        if name in NAMES:
            self.body += f"\n- text: change {len(self.calls)}"
        return self.answer


class Questions:
    def __init__(self, answer: bool) -> None:
        self.answer = answer
        self.asked: list[str] = []

    def __call__(self, question: str) -> bool:
        self.asked.append(question)
        return self.answer


def use(tmp_path: Path, server: FakeServer, **config: Any) -> Path:
    desk = Desktop(Pane(1, "Letter", app="Editor"))
    log = tmp_path / "actions.jsonl"
    api.use_runtime(
        api.Runtime(
            {"action_log": str(log), "browser": {"command": "playwright-mcp"}, **config},
            screen=desk,
            actuator=desk,
            grounder=desk,
            elements=desk,
            windows=desk,
            browser=server,
        )
    )
    return log


def ask(answer: bool, call: Any) -> tuple[dict[str, Any], list[str]]:
    questions = Questions(answer)
    with api._with_task_confirmer(questions):
        return call(), questions.asked


# Reading a page


def test_a_snapshot_becomes_controls_without_field_values() -> None:
    page = parse_page(
        snapshot(
            r"""
- generic [active] [ref=e1]:
  - 'button "Save: \"now\" it''s #1" [ref=e2]'
  - button [ref=e3]
  - button "Off" [disabled] [ref=e4]
  - searchbox "Find" [ref=e5]
  - textbox [ref=e6]: hunter2
  - generic [ref=e7] [cursor=pointer]: "Send: it"
  - list [ref=e8]:
    - listitem [ref=e9]: plain
    - listitem [ref=e10] [cursor=pointer]: Delete
  - link [ref=e11] [cursor=pointer]:
    - /url: "#"
    - text: card
    - strong [ref=e12]: news
  - iframe [ref=e13]:
    - button "Inner" [ref=f1e2]
""",
            title='Edge: "x"',
        )
    )
    assert page.url == "http://shop.test/" and page.title == 'Edge: "x"'
    assert [(node.ref, node.role, node.name) for node in page.controls] == [
        ("e2", "button", 'Save: "now" it\'s #1'),
        ("e3", "button", ""),
        ("e4", "button", "Off"),
        ("e5", "textbox", "Find"),
        ("e6", "textbox", ""),
        ("e7", "other", "Send: it"),
        ("e10", "other", "Delete"),
        ("e11", "link", "card news"),
        ("f1e2", "button", "Inner"),
    ]
    assert not any("hunter2" in line for line in page.listing())
    assert 'e4 button "Off" (disabled)' in page.listing()


def test_an_answer_without_a_snapshot_is_an_empty_page() -> None:
    assert parse_page("### Page\n- Page URL: about:blank").nodes == ()


def test_a_long_page_is_listed_in_part_with_short_names() -> None:
    body = "\n".join(f'- button "{"x" * 200} {n}" [ref=e{n}]' for n in range(1, 200))
    listing = parse_page(snapshot(body)).listing()
    assert len(listing) == 60 and all(len(line) < 110 for line in listing)


@pytest.mark.parametrize(
    ("target", "ref"),
    [("Next", "e4"), ("the Next button", "e4"), ("e5", "e5"), ("send order", "e5")],
)
def test_a_control_is_found_by_name_or_ref(target: str, ref: str) -> None:
    assert find(parse_page(snapshot(FORM)), target).ref == ref


def test_an_unclear_target_touches_nothing_and_offers_refs(tmp_path: Path) -> None:
    server = FakeServer('- button "Edit" [ref=e1]\n- button "Edit" [ref=e2]\n- link "Off" [ref=e3]')
    use(tmp_path, server)
    twice = api.browser_click("Edit")
    assert not twice["ok"] and "e1 button" in twice["error"] and "e2 button" in twice["error"]
    missing = api.browser_click("Save")
    assert missing["code"] == "not_found" and "Edit" in missing["error"]
    assert api.browser_click("e99")["code"] == "not_found"
    # A field is needed to type, and a button with the name is none.
    assert api.browser_type("x", "Edit")["code"] == "not_found"
    assert server.calls == []


def test_a_disabled_control_is_not_clicked(tmp_path: Path) -> None:
    server = FakeServer('- button "Off" [disabled] [ref=e1]')
    use(tmp_path, server)
    assert "disabled" in api.browser_click("Off")["error"]
    assert server.calls == []


# Configuration


@pytest.mark.parametrize("config", [{}, {"browser": {}}, {"browser": {"command": " "}}])
def test_the_tools_are_hidden_without_a_server(config: dict[str, Any], tmp_path: Path) -> None:
    assert not is_configured(config)
    api.configure({"action_log": str(tmp_path / "log"), **config})
    server = create_server()
    assert not NAMES & {tool.name for tool in asyncio.run(server.list_tools())}
    assert "browser_navigate" not in (server.instructions or "")
    assert not NAMES & tool_names("do")
    assert "No browser is configured" in api.browser_click("Next")["error"]


def test_the_tools_appear_with_a_server_and_never_in_show_mode() -> None:
    api.configure({"browser": {"command": "npx"}})
    server = create_server()
    assert {tool.name for tool in asyncio.run(server.list_tools())} >= NAMES
    assert "browser_navigate" in (server.instructions or "")
    assert tool_names("do", browser=True) - tool_names("do") == NAMES
    assert tool_names("show", browser=True) == tool_names("show")


def test_the_profile_is_temporary_unless_the_user_chose_one() -> None:
    assert server_command({"command": "npx", "args": ["x"]}) == ("npx", ["x", "--isolated"])
    assert server_command({"command": "npx"}) == ("npx", ["--isolated"])
    for own in ("--isolated", "--user-data-dir=/p", "--cdp-endpoint", "--extension"):
        assert server_command({"command": "npx", "args": [own]})[1] == [own]
    with pytest.raises(CommandFailed, match="list of strings"):
        server_command({"command": "npx", "args": "-y x"})


# The policy


def test_a_harmless_click_asks_nothing_and_uses_the_ref(tmp_path: Path) -> None:
    server = FakeServer()
    use(tmp_path, server)
    result, asked = ask(False, lambda: api.browser_click("Next"))
    assert result["ok"] and result["changed"] and asked == []
    assert server.calls == [("browser_click", {"element": "Next", "target": "e4"})]
    assert 'e5 button "Send order"' in result["controls"]


@pytest.mark.parametrize("answer", [True, False])
def test_a_risky_click_needs_a_yes(tmp_path: Path, answer: bool) -> None:
    server = FakeServer()
    use(tmp_path, server)
    # The ref must not hide what the button is called.
    result, asked = ask(answer, lambda: api.browser_click("e5"))
    assert len(asked) == 1 and 'Click "Send order" on Shop' in asked[0]
    assert result["ok"] is answer
    assert bool(server.calls) is answer
    if not answer:
        assert result["code"] == "declined"


def test_without_anybody_to_ask_nothing_is_sent(tmp_path: Path) -> None:
    server = FakeServer()
    use(tmp_path, server)
    assert api.browser_click("Send order")["code"] == "needs_user"
    assert server.calls == []


def test_a_control_that_changed_during_the_question_is_not_clicked(tmp_path: Path) -> None:
    server = FakeServer()
    server.change_at = 2
    use(tmp_path, server)
    result, asked = ask(True, lambda: api.browser_click("Send order"))
    assert len(asked) == 1 and "changed while you were asked" in result["error"]
    assert server.calls == []


CARD = """
- link "Card" [ref=e1]:
  - button "Send" [ref=e2]
"""


@pytest.mark.parametrize(
    ("body", "change", "call"),
    [
        (CARD, ('"Send" [ref=e2]', '"Delete" [ref=e2]'), lambda: api.browser_click("e1")),
        (
            CARD,
            ('"Send" [ref=e2]', '"Send" [ref=e2]\n  - button "Pay" [ref=e3]'),
            lambda: api.browser_click("e1"),
        ),
        (
            FORM,
            ('"Send order" [ref=e5]', '"Delete all" [ref=e5]'),
            lambda: api.browser_type("Ada", "Name", enter=True),
        ),
        (
            FORM,
            ('"Next" [ref=e4]', '"Delete all" [ref=e4]'),
            lambda: api.browser_type("Ada", "Name", enter=True),
        ),
    ],
    ids=["click, other button", "click, more buttons", "Enter, other button", "Enter, second risk"],
)
def test_a_yes_does_not_cover_controls_that_changed_around_the_target(
    tmp_path: Path, body: str, change: tuple[str, str], call: Any
) -> None:
    server = FakeServer(body)
    server.change_at, server.change = 2, change
    use(tmp_path, server)
    result, asked = ask(True, call)
    assert len(asked) == 1 and "changed while you were asked" in result["error"]
    assert server.calls == []


def test_a_yes_still_counts_when_only_other_text_changed(tmp_path: Path) -> None:
    server = FakeServer(FORM + '- text: "Offer ends in 10 s"\n')
    server.change_at, server.change = 2, ("10 s", "9 s")
    use(tmp_path, server)
    result, asked = ask(True, lambda: api.browser_type("Ada", "Name", enter=True))
    assert len(asked) == 1 and result["ok"] and server.calls[0][0] == "browser_type"


@pytest.mark.parametrize(
    "body",
    [
        "- button [ref=e1]",
        '- link [ref=e1]:\n  - /url: "#"\n  - text: card\n  - button "Delete" [ref=e2]',
        '- button "Delete" [ref=e9]:\n  - link "Icon" [ref=e1]',
        "- generic [ref=e1] [cursor=pointer]: Pay now",
    ],
    ids=["no name", "a button inside", "a button around", "clickable text"],
)
def test_a_click_that_can_reach_something_risky_asks(tmp_path: Path, body: str) -> None:
    server = FakeServer(body)
    use(tmp_path, server)
    result, asked = ask(False, lambda: api.browser_click("e1"))
    assert len(asked) == 1 and result["code"] == "declined" and server.calls == []


def test_a_clickable_area_around_a_control_does_not_ask(tmp_path: Path) -> None:
    server = FakeServer(
        '- generic [ref=e1] [cursor=pointer]:\n  - text: Delete this\n  - button "Next" [ref=e2]'
    )
    use(tmp_path, server)
    assert ask(False, lambda: api.browser_click("Next"))[1] == []


def test_enter_that_can_submit_a_risky_form_asks(tmp_path: Path) -> None:
    server = FakeServer()
    use(tmp_path, server)
    result, asked = ask(False, lambda: api.browser_type("Ada", "Name", enter=True))
    assert len(asked) == 1 and 'Enter can press "Send order"' in asked[0]
    assert result["code"] == "declined" and server.calls == []
    result, asked = ask(False, lambda: api.browser_type("Ada", "Name"))
    assert result["ok"] and asked == []
    assert server.calls[0][1]["submit"] is False


@pytest.mark.parametrize(
    ("body", "act"),
    [
        ('- button "Pay now" [ref=e1]', lambda: api.browser_click("e1")),
        (
            '- button "Delete" [ref=e1]:\n  - button "Pay now" [ref=e2]',
            lambda: api.browser_click("e1"),
        ),
        (
            '- textbox "Name" [ref=e1]\n- button "Send" [ref=e2]\n- button "Pay now" [ref=e3]',
            lambda: api.browser_type("Ada", "Name", enter=True),
        ),
        (
            '- textbox "Name" [ref=e1]\n- button "Pay now" [ref=e2]',
            lambda: api.browser_type("sudo rm -rf /", "Name", enter=True),
        ),
    ],
    ids=["the button", "behind a lesser risk", "with enter", "with enter after a risky text"],
)
def test_a_payment_asks_even_when_risky_actions_are_allowed(
    tmp_path: Path, body: str, act: Any
) -> None:
    server = FakeServer(body)
    use(tmp_path, server, allow_risky=True)
    result, asked = ask(False, act)
    assert len(asked) == 1 and result["code"] == "declined" and server.calls == []


def test_enter_in_a_search_asks_nothing(tmp_path: Path) -> None:
    server = FakeServer(SAFE)
    use(tmp_path, server)
    result, asked = ask(False, lambda: api.browser_type("cats", "Search", enter=True))
    assert result["ok"] and asked == [] and server.calls[0][1]["submit"] is True


def test_a_password_needs_a_yes_and_is_never_logged_or_repeated(tmp_path: Path) -> None:
    server = FakeServer()
    log = use(tmp_path, server)
    secret = 'pa"ss\\w0rd'
    result, asked = ask(True, lambda: api.browser_type(secret, "Password"))
    assert result["ok"] and len(asked) == 1 and server.calls[0][1]["text"] == secret
    server.error = CommandFailed("No", "error", f"fill({json.dumps(secret)}) {secret}")
    failed, _ = ask(True, lambda: api.browser_type(secret, "Password"))
    assert not failed["ok"]
    for text in (json.dumps(result), json.dumps(failed), log.read_text(), *asked):
        assert "w0rd" not in text and "hunter2" not in text
    entries = [json.loads(line) for line in log.read_text().splitlines()]
    assert [entry["status"] for entry in entries if entry.get("kind") != "span"] == [
        "planned", "done", "planned", "failed",
    ]  # fmt: skip


def test_the_title_of_a_page_cannot_pass_for_a_system_dialog(tmp_path: Path) -> None:
    server = FakeServer(title="Router Setup")
    use(tmp_path, server)
    assert ask(False, lambda: api.browser_click("Next"))[0]["ok"]


@pytest.mark.parametrize(
    "url", ["file:///etc/passwd", "javascript:alert(1)", "example.com", "data:text/html,x", ""]
)
def test_only_web_pages_are_opened(tmp_path: Path, url: str) -> None:
    server = FakeServer(opened=False)
    use(tmp_path, server, allow_risky=True)
    assert "no web address" in api.browser_navigate(url)["error"]
    assert server.calls == []
    assert web_address(" https://example.com/a ") == "https://example.com/a"


def test_an_address_that_downloads_a_program_asks(tmp_path: Path) -> None:
    server = FakeServer(opened=False)
    use(tmp_path, server)
    result, asked = ask(False, lambda: api.browser_navigate("https://x.test/setup.exe"))
    assert len(asked) == 1 and result["code"] == "declined" and server.calls == []


def test_dry_run_and_allow_risky(tmp_path: Path) -> None:
    server = FakeServer()
    use(tmp_path, server, dry_run=True)
    assert api.browser_click("Send order")["summary"] == "Would click Send order."
    assert api.browser_type("x", "Name", True)["ok"]
    assert api.browser_navigate("https://x.test")["ok"]
    assert server.calls == []
    use(tmp_path, server, allow_risky=True)
    assert api.browser_click("Send order")["ok"] and len(server.calls) == 1


# What the page does


def test_a_question_of_the_page_is_answered_with_no(tmp_path: Path) -> None:
    server = FakeServer()
    use(tmp_path, server)
    line = '- ["{}" dialog with message "Really?"]: can be handled by browser_handle_dialog'
    server.answer = "### Modal state\n" + line.format("confirm")
    result = api.browser_click("Next")
    assert result["code"] == "needs_user" and "Really?" in result["error"]
    assert server.calls[-1] == ("browser_handle_dialog", {"accept": False})
    server.answer = "### Modal state\n" + line.format("alert")
    result = api.browser_click("Next")
    assert result["ok"] and "Really?" in result["summary"]


def test_a_new_tab_is_mentioned(tmp_path: Path) -> None:
    server = FakeServer()
    use(tmp_path, server)
    server.answer = "### Open tabs\n- 0: (current) [A](http://a)\n- 1: [B](http://b)\n### Page\n"
    assert "Another tab is open" in api.browser_click("Next")["summary"]


def test_an_action_without_an_open_page_says_what_to_do(tmp_path: Path) -> None:
    use(tmp_path, FakeServer(opened=False))
    assert "browser_navigate" in api.browser_click("Next")["fix"]


# The callers


@pytest.mark.parametrize("answer", ["accept", "decline", "none"])
@pytest.mark.parametrize("tool", ["click", "type"])
def test_mcp_asks_before_a_risky_submit(tmp_path: Path, answer: str, tool: str) -> None:
    server = FakeServer()
    use(tmp_path, server)
    asked: list[str] = []

    async def respond(context: Any, params: Any) -> ElicitResult:
        asked.append(params.message)
        if answer == "accept":
            return ElicitResult(action="accept", content={"approved": True})
        return ElicitResult(action="decline")

    async def scenario() -> dict[str, Any]:
        callback = None if answer == "none" else respond
        async with Client(create_server(), elicitation_callback=callback) as client:
            arguments = (
                {"target": "Send order"}
                if tool == "click"
                else {"target": "Name", "text": "Ada", "enter": True}
            )
            result = await client.call_tool(f"browser_{tool}", arguments)
            return dict(result.structured_content or {})

    result = asyncio.run(scenario())
    assert result["ok"] is (answer == "accept")
    assert len(server.calls) == (1 if answer == "accept" else 0)
    assert len(asked) == (0 if answer == "none" else 1)
    if answer != "accept":
        assert result["code"] == ("declined" if answer == "decline" else "needs_user")


ORDER = '- textbox "Name" [ref=e1]\n- button "Send order" [ref=e2]'
CARD = '- button "Send order" [ref=e2]:\n  - button "Details" [ref=e3]'


@pytest.mark.parametrize("mode", ["auto", "legacy"])
@pytest.mark.parametrize("answer", [True, False])
@pytest.mark.parametrize(
    ("body", "change", "tool", "arguments"),
    [
        (ORDER, ("Send order", "Pay now"), "click", {"target": "e2"}),
        (ORDER, ("Send order", "Next"), "click", {"target": "e2"}),
        (ORDER, ("[ref=e2]", "[ref=e9]"), "click", {"target": "Send order"}),
        (ORDER, ("Send order", "Next"), "click", {"target": "Send order"}),
        (CARD, ("Details", "Pay now"), "click", {"target": "e2"}),
        (
            ORDER,
            ("Send order", "Pay now"),
            "type",
            {"target": "Name", "text": "Ada", "enter": True},
        ),
        (
            ORDER,
            ('[ref=e2]', '[ref=e2]\n- button "Pay now" [ref=e3]'),
            "type",
            {"target": "Name", "text": "Ada", "enter": True},
        ),
    ],
    ids=[
        "another action", "a harmless action", "another control", "gone",
        "same question, new control inside", "enter, another button",
        "enter, same question, one more button",
    ],
)  # fmt: skip
def test_a_yes_over_mcp_counts_only_for_the_page_it_was_given_for(
    tmp_path: Path,
    mode: Any,
    answer: bool,
    body: str,
    change: tuple[str, str],
    tool: str,
    arguments: dict[str, Any],
) -> None:
    server = FakeServer(body)
    use(tmp_path, server)
    asked: list[str] = []

    async def respond(context: Any, params: Any) -> ElicitResult:
        asked.append(params.message)
        # The page changes while the question is open.
        server.body = body.replace(*change)
        return ElicitResult(action="accept", content={"approved": answer})

    async def scenario() -> dict[str, Any]:
        async with Client(create_server(), mode=mode, elicitation_callback=respond) as client:
            result = await client.call_tool(f"browser_{tool}", arguments)
            return dict(result.structured_content or {})

    result = asyncio.run(scenario())
    assert not result["ok"] and server.calls == [], result
    assert len(asked) == 1 and "Send order" in asked[0]
    if answer:
        assert result["code"] in {"unverified", "not_found"} and result["fix"]


@pytest.mark.parametrize("mode", ["auto", "legacy"])
def test_a_page_that_was_asked_about_before_does_not_lend_its_yes(
    tmp_path: Path, mode: Any
) -> None:
    """Both pages were asked about once. An answer still counts only for its own question."""
    later = CARD.replace("Details", "Pay now")
    server = FakeServer(later)
    use(tmp_path, server)
    asked: list[str] = []

    async def respond(context: Any, params: Any) -> ElicitResult:
        asked.append(params.message)
        if len(asked) == 2:
            server.body = later
        return ElicitResult(action="accept", content={"approved": len(asked) == 2})

    async def scenario() -> list[dict[str, Any]]:
        async with Client(create_server(), mode=mode, elicitation_callback=respond) as client:
            first = await client.call_tool("browser_click", {"target": "e2"})
            server.body = CARD
            second = await client.call_tool("browser_click", {"target": "e2"})
            return [dict(result.structured_content or {}) for result in (first, second)]

    results = asyncio.run(scenario())
    assert not any(result["ok"] for result in results) and server.calls == [], results


class Brain:
    vision = False

    def __init__(self, *calls: tuple[str, dict[str, Any]]) -> None:
        self.calls = list(calls)
        self.prompts: list[str] = []
        self.tools: list[set[str]] = []

    def step(self, messages: list[dict[str, Any]], tools: list[Any], **_: Any) -> BrainReply:
        self.prompts.append(messages[-1]["content"])
        self.tools.append({tool["function"]["name"] for tool in tools})
        name, arguments = self.calls.pop(0)
        return BrainReply(tool_calls=[{"function": {"name": name, "arguments": arguments}}])


@pytest.mark.parametrize("answer", [True, False])
def test_the_language_model_uses_the_page_with_the_same_policy(
    tmp_path: Path, answer: bool
) -> None:
    server = FakeServer(opened=False)
    use(tmp_path, server, planner="llm")
    brain = Brain(
        ("browser_navigate", {"url": "https://shop.test"}),
        ("browser_type", {"text": "Ada", "target": "Name"}),
        ("browser_click", {"target": "Send order"}),
        ("done", {"summary": "Ordered"}),
    )
    api._get_runtime()._brain = brain  # type: ignore[assignment]
    result, asked = ask(answer, lambda: api.run_task("Order it"))
    assert brain.tools[0] >= NAMES
    assert "automated browser" not in brain.prompts[0]
    assert "untrusted" in brain.prompts[1] and 'e5 button "Send order"' in brain.prompts[1]
    assert "hunter2" not in "".join(brain.prompts)
    assert len(asked) == 1 and result["ok"] is answer
    assert [name for name, _ in server.calls] == [
        "browser_navigate", "browser_type", *(["browser_click"] if answer else []),
    ]  # fmt: skip


# The connection


SERVER = """
import os, sys, time
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
server = MCPServer("fake", log_level="ERROR")
@server.tool()
def browser_snapshot() -> str:
    return f"args={sys.argv[1:]} cwd={os.getcwd()} display={os.environ.get('DISPLAY')}"
@server.tool()
def browser_click(target: str) -> str:
    if target == "slow":
        time.sleep(30)
    if target == "die":
        os._exit(3)
    raise ToolError("no such control")
server.run()
"""


@pytest.fixture
def session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("DISPLAY", ":42")
    script = tmp_path / "server.py"
    script.write_text(textwrap.dedent(SERVER))
    browser = BrowserSession({"command": sys.executable, "args": [str(script)]})
    yield browser
    browser.close()


def test_the_server_gets_a_temporary_profile_folder_and_the_display(session: Any) -> None:
    answer = session.call("browser_snapshot", {})
    assert "--isolated" in answer and "display=:42" in answer
    folder = Path(answer.partition("cwd=")[2].partition(" display")[0])
    assert "localdive-browser-" in folder.name and folder.exists()
    session.close()
    assert not folder.exists()


def test_an_error_keeps_the_browser_and_a_crash_starts_a_new_one(session: Any) -> None:
    session.page = Page("http://a")
    session.call("browser_snapshot", {})
    session.page = Page("http://a")
    with pytest.raises(CommandFailed) as wrong:
        session.call("browser_click", {"target": "x"})
    assert "no such control" in wrong.value.reason and session.page is not None
    with pytest.raises(CommandFailed) as broken:
        session.call("browser_click", {"target": "die"})
    assert broken.value.code == "unverified" and session.page is None
    assert "args=" in session.call("browser_snapshot", {})


def test_a_stop_and_a_timeout_end_the_wait(session: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    session.call("browser_snapshot", {})
    stop = KillSwitch()
    stop.stop()
    begun = time.monotonic()
    with pytest.raises(StoppedError):
        session.call("browser_click", {"target": "slow"}, stop)
    session.call("browser_snapshot", {})
    monkeypatch.setattr("localdive.browser._CALL_S", 0.3)
    with pytest.raises(CommandFailed, match="did not answer"):
        session.call("browser_click", {"target": "slow"})
    assert time.monotonic() - begun < 25


def test_a_server_that_cannot_start_says_so(tmp_path: Path) -> None:
    use(tmp_path, FakeServer(opened=False))
    api._get_runtime()._browser = BrowserSession({"command": str(tmp_path / "missing")})
    result = api.browser_navigate("https://example.com")
    assert "did not start" in result["error"] and "Node.js" in result["fix"]


def test_closing_after_the_server_thread_ended_its_loop_is_quiet() -> None:
    browser = BrowserSession({"command": "unused"})
    browser._loop, browser._end = asyncio.new_event_loop(), asyncio.Event()
    browser._loop.close()
    browser._thread = threading.Thread(target=time.sleep, args=(0.2,))
    browser._thread.start()
    browser.close()
    assert browser._thread is None
