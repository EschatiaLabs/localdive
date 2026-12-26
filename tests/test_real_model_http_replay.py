"""Replay sanitized local Qwen2-VL replies. No server or actual desktop needed.

After a change to a prompt, an option or the screen of a task here, serve a vision model with an
OpenAI-compatible API on this computer and record the replies again:

    LOCALDIVE_RECORD_URL=http://127.0.0.1:8080 uv run pytest -k record_qwen2vl

Then read the diff of the fixture. The replay checks below state what the recorded model did.
"""

import json
import os
import socket
from pathlib import Path

import httpx
import pytest
from PIL import Image

from localdive import api
from localdive.decide import JevDecider
from localdive.grounding import VLMLocator, adapter_for
from localdive.providers.openai_compat import OpenAICompatBrain
from model_http_fixture import RoleRecorder, request_key
from test_api import Shot, desktop_runtime

HOST = "http://127.0.0.1:19332"
RECORD_URL = os.environ.get("LOCALDIVE_RECORD_URL")
CASSETTE = Path(__file__).parent / "fixtures" / "decide" / "recorded_qwen2vl_desktop.json"


class OrderedRoleReplay:
    def __init__(self, entries):
        self.entries = entries
        self.offset = 0

    def transport(self, role):
        def handle(request):
            assert (request.url.scheme, request.url.host, request.url.port) == (
                "http",
                "127.0.0.1",
                19332,
            )
            assert not request.url.query
            assert not {"authorization", "cookie", "x-api-key"}.intersection(request.headers)
            key = [role, *request_key(request, compare_openai_png_pixels=True)]
            i = self.offset
            if i == len(self.entries) or self.entries[i]["request"] != key:
                raise AssertionError(f"unrecorded request at step {i}: {role} {key[1]} {key[2]}")
            self.offset += 1
            entry = self.entries[i]
            return httpx.Response(entry["status"], json=entry["reply"])

        return httpx.MockTransport(handle)


def _fixture(name):
    return json.loads(CASSETTE.read_text(encoding="utf-8"))[name]


@pytest.fixture
def no_network(monkeypatch):
    def unexpected_network(*args, **kwargs):
        raise AssertionError("the recorded task must not open a network connection")

    monkeypatch.setattr(socket.socket, "connect", unexpected_network)
    monkeypatch.setattr(socket.socket, "connect_ex", unexpected_network)


def _run_case(name, transport, tmp_path, monkeypatch, host=HOST):
    visual = name == "visual"
    desk = desktop_runtime(tmp_path, monkeypatch, tree=not visual, planner="decision")
    pane = desk.active
    assert pane is not None
    if visual:
        pane.box = (40, 40, 800, 600)
        pane.controls.clear()
        control = pane.button("Acknowledge", lambda: setattr(pane, "typed", "Acknowledged"))
        control.box = (140, 190, 260, 190)

        def capture(monitor=None):
            img = Image.new("RGB", (900, 700), "#204060")
            img.paste("#d0d0d0", (40, 40, 840, 640))
            img.paste("#107030" if pane.typed else "#b03040", (180, 230, 440, 420))
            return Shot(img, 1, (0, 0), 1.0)

        monkeypatch.setattr(desk, "capture", capture)

    runtime = api._get_runtime()

    def provider(role):
        return OpenAICompatBrain(
            host,
            "local-qwen2vl",
            role=role,
            vision=role == "eyes",
            transport=transport(role),
        )

    runtime._brain = provider("brain")
    runtime._decider = JevDecider(provider("decider"))
    if visual:
        runtime._grounder = VLMLocator(provider("eyes"), adapter_for("generic-json"))
        goal = (
            "The dialog can only be acknowledged through its large red rectangle. "
            "Please acknowledge it by selecting that rectangle once."
        )
    else:
        goal = "The current dialog is ready. Please confirm it using its OK button once, then stop."
    result = api.run_task(goal, mode="do", max_steps=2 if visual else 3)
    return result, desk, pane


@pytest.mark.parametrize("name", ["decision", "visual"])
def test_recorded_qwen2vl_task(name, tmp_path, monkeypatch, no_network):
    fixture = _fixture(name)
    replay = OrderedRoleReplay(fixture["entries"])
    result, desk, pane = _run_case(name, replay.transport, tmp_path, monkeypatch)
    assert replay.offset == len(fixture["entries"]), result
    assert result == fixture["result"]
    if name == "visual":
        assert [list(e) for e in desk.input()] == fixture["events"]
        assert not result["ok"] and result["code"] == "unverified"
        assert desk.presses("Acknowledge") == 0 and not pane.typed
    else:
        assert result["ok"] and result["code"] == "done"
        assert desk.presses("OK") == 1 and desk.presses("Send") == 0


@pytest.mark.parametrize(("offset", "presses"), [(2, 0), (6, 1)])
def test_missing_recorded_qwen2vl_reply_names_request(
    offset, presses, tmp_path, monkeypatch, no_network
):
    fixture = _fixture("decision")
    role, method, path, _ = fixture["entries"][offset]["request"]
    fixture["entries"] = fixture["entries"][:offset]
    replay = OrderedRoleReplay(fixture["entries"])
    result, desk, _ = _run_case("decision", replay.transport, tmp_path, monkeypatch)
    assert replay.offset == offset
    assert not result["ok"]
    assert f"unrecorded request at step {offset}: {role} {method} {path}" in json.dumps(result)
    # A late replay error must not be mistaken for "nothing happened".
    assert desk.presses("OK") == presses and desk.presses("Send") == 0


@pytest.mark.parametrize("name", ["decision", "visual"])
def test_recorder_writes_what_the_replay_reads(name, tmp_path, monkeypatch, no_network):
    fixture = _fixture(name)
    replay = OrderedRoleReplay(fixture["entries"])
    recorder = RoleRecorder()

    def transport(role):
        return recorder.transport(role, replay.transport(role))

    result, _, _ = _run_case(name, transport, tmp_path, monkeypatch)
    assert result == fixture["result"]
    assert recorder.entries == fixture["entries"]


@pytest.mark.skipif(not RECORD_URL, reason="LOCALDIVE_RECORD_URL names no local model server")
def test_record_qwen2vl_tasks(tmp_path, monkeypatch):
    recorded = {}
    for name in ("decision", "visual"):
        recorder = RoleRecorder()

        def transport(role, recorder=recorder):
            return recorder.transport(role, httpx.HTTPTransport())

        result, desk, _ = _run_case(name, transport, tmp_path, monkeypatch, host=RECORD_URL)
        events = [list(e) for e in desk.input()]
        recorded[name] = {"result": result, "events": events, "entries": recorder.entries}
    CASSETTE.write_text(json.dumps(recorded, indent=2) + "\n", encoding="utf-8")
