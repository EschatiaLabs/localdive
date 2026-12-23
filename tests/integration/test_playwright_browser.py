"""The browser tools with a real Playwright MCP server and a real browser on a local page.

LOCALDIVE_TEST_BROWSER can name the browser program. Without it, Playwright looks for Chrome.
"""

import os
import shutil
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

import pytest

from fake_desktop import Desktop, Pane
from localdive import api

BROWSER = os.environ.get("LOCALDIVE_TEST_BROWSER", "")
SERVER = "@playwright/mcp@0.0.88"
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        sys.platform != "linux" or not os.environ.get("DISPLAY"),
        reason="requires an X11 display",
    ),
    pytest.mark.skipif(
        not shutil.which("npx") or not (BROWSER or shutil.which("google-chrome")),
        reason="requires npx and Chrome, or LOCALDIVE_TEST_BROWSER",
    ),
]
FORM = b"""<!doctype html><title>Order</title>
<a href="/form">Start</a>
<form method="post" action="/order">
<label>Name <input name="name"></label><button>Send order</button></form>"""


@pytest.fixture
def site() -> Iterator[tuple[str, list[dict[str, list[str]]]]]:
    posts: list[dict[str, list[str]]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.reply(FORM)

        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            posts.append(parse_qs(body.decode()))
            self.reply(b"<!doctype html><title>Thanks</title><p>Received")

        def reply(self, body: bytes) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_: object) -> None:
            return None

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/", posts
    server.shutdown()
    server.server_close()


@pytest.fixture
def browser(tmp_path: Path) -> Iterator[None]:
    args = ["-y", SERVER, *(["--executable-path", BROWSER] if BROWSER else [])]
    desk = Desktop(Pane(1, "Letter", app="Editor"))
    runtime = api.Runtime(
        {
            "action_log": str(tmp_path / "actions.jsonl"),
            "browser": {"command": "npx", "args": args},
        },
        screen=desk,
        actuator=desk,
        grounder=desk,
        elements=desk,
        windows=desk,
    )
    api.use_runtime(runtime)
    yield
    session: Any = runtime.get_browser()
    session.close()


def answering(answer: bool, call: Any) -> tuple[dict[str, Any], list[str]]:
    asked: list[str] = []

    def confirm(question: str) -> bool:
        asked.append(question)
        return answer

    with api._with_task_confirmer(confirm):
        return call(), asked


def test_navigate_click_and_type_and_a_declined_submit_sends_nothing(
    browser: None, site: tuple[str, list[dict[str, list[str]]]]
) -> None:
    address, posts = site
    opened = api.browser_navigate(address)
    assert opened["ok"], opened
    assert opened["title"] == "Order"

    clicked, asked = answering(False, lambda: api.browser_click("Start"))
    assert clicked["ok"] and clicked["url"].endswith("/form") and asked == [], clicked
    typed, asked = answering(False, lambda: api.browser_type("Ada", "Name"))
    assert typed["ok"] and typed["changed"] and asked == [], typed

    declined, asked = answering(False, lambda: api.browser_click("Send order"))
    assert declined["code"] == "declined" and len(asked) == 1, declined
    declined, asked = answering(False, lambda: api.browser_type("Eve", "Name", enter=True))
    assert declined["code"] == "declined" and len(asked) == 1, declined
    assert posts == []

    sent, asked = answering(True, lambda: api.browser_click("Send order"))
    assert sent["ok"] and sent["title"] == "Thanks" and len(asked) == 1, sent
    assert posts == [{"name": ["Ada"]}]
