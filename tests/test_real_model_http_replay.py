"""Replay sanitized local Qwen2-VL replies. No server or actual desktop needed."""

import json
import socket
from pathlib import Path

import httpx
import pytest
from PIL import Image

from localdive import api
from localdive.decide import JevDecider
from localdive.grounding import VLMLocator, adapter_for
from localdive.providers.openai_compat import OpenAICompatBrain
from model_http_fixture import request_key
from test_api import Shot, desktop_runtime

HOST = "http://127.0.0.1:19332"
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


def _run_case(name, fixture, tmp_path, monkeypatch):
    def unexpected_network(*args, **kwargs):
        raise AssertionError("the recorded task must not open a network connection")

    monkeypatch.setattr(socket.socket, "connect", unexpected_network)
    monkeypatch.setattr(socket.socket, "connect_ex", unexpected_network)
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

    replay = OrderedRoleReplay(fixture["entries"])
    runtime = api._get_runtime()

    def provider(role):
        return OpenAICompatBrain(
            HOST,
            "local-qwen2vl",
            role=role,
            vision=role == "eyes",
            transport=replay.transport(role),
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
    return result, replay, desk, pane


@pytest.mark.parametrize("name", ["decision", "visual"])
def test_recorded_qwen2vl_task(name, tmp_path, monkeypatch):
    fixture = _fixture(name)
    result, replay, desk, pane = _run_case(name, fixture, tmp_path, monkeypatch)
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
def test_missing_recorded_qwen2vl_reply_names_request(offset, presses, tmp_path, monkeypatch):
    fixture = _fixture("decision")
    role, method, path, _ = fixture["entries"][offset]["request"]
    fixture["entries"] = fixture["entries"][:offset]
    result, replay, desk, _ = _run_case("decision", fixture, tmp_path, monkeypatch)
    assert replay.offset == offset
    assert not result["ok"]
    assert f"unrecorded request at step {offset}: {role} {method} {path}" in json.dumps(result)
    # A late replay error must not be mistaken for "nothing happened".
    assert desk.presses("OK") == presses and desk.presses("Send") == 0
