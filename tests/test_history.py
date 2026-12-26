import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner

from localdive import api, history, report
from localdive.agent.prompts import with_context
from localdive.cli import app
from localdive.interfaces import BrainReply
from localdive.providers import OllamaBrain, OpenAICompatBrain
from test_api import ActionThenComplete, FixedDecider, desktop_runtime, task_runtime

ON = {"task_history": True}
LOCAL = "http://127.0.0.1:11434"


def kept() -> list[dict[str, Any]]:
    return history.read_tasks(100)


def keep(goal: str, **fields: Any) -> None:
    record = {"time": "2026-12-19T18:04:05+00:00", "mode": "do", "goal": goal, "ok": True}
    path = history.history_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({**record, **fields}) + "\n")


class SeenBrain:
    """Remember every prompt. Click OK once, then say that the task is done."""

    vision = False

    def __init__(self, *, local: bool = True) -> None:
        self.local = local
        self.prompts: list[str] = []
        self.clicked = False

    def runs_here(self) -> bool:
        return self.local

    def step(self, messages: list[dict], tools: list[dict], **options: Any) -> BrainReply:
        self.prompts.append(messages[-1]["content"])
        if not tools:
            return BrainReply(content="NONE")
        name, arguments = "click", {"target": "OK"}
        if self.clicked:
            name, arguments = "done", {"summary": "Finished"}
        self.clicked = True
        return BrainReply(tool_calls=[{"function": {"name": name, "arguments": arguments}}])


class LocalDecider(FixedDecider):
    def runs_here(self) -> bool:
        return True


def test_nothing_is_kept_or_sent_unless_the_user_asks_for_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desktop_runtime(tmp_path, monkeypatch)
    assert api.run_task("Click OK")["ok"]
    assert not history.history_path().exists()

    keep("open the budget sheet")
    brain = SeenBrain()
    desktop_runtime(tmp_path, monkeypatch, planner="llm")
    api._get_runtime()._brain = brain
    api.run_task("Continue where I left off")

    assert brain.prompts and not any("budget" in prompt for prompt in brain.prompts)
    assert len(kept()) == 1


def test_a_finished_task_is_one_line(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    desktop_runtime(tmp_path, monkeypatch, **ON)

    api.run_task("Click OK")

    (task,) = kept()
    assert (task["goal"], task["mode"]) == ("Click OK", "do")
    assert (task["ok"], task["code"], task["summary"]) == (True, "done", "Clicked OK.")


@pytest.mark.parametrize(
    "request_text", ["type swordfish into Subject", 'type "swordfish" into Subject']
)
def test_typed_text_is_left_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, request_text: str
) -> None:
    desktop_runtime(tmp_path, monkeypatch, **ON)

    assert api.run_task(request_text)["ok"]

    assert "[text omitted]" in kept()[0]["goal"]
    assert "swordfish" not in history.history_path().read_text(encoding="utf-8")
    assert "swordfish" not in report.log_path().read_text(encoding="utf-8")


def test_an_api_key_is_left_out(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    desktop_runtime(tmp_path, monkeypatch, brain={"api_key": "sk-secret-123"}, **ON)
    api._get_runtime()._brain = SeenBrain()

    api.run_task("Find the note about sk-secret-123")

    assert "sk-secret-123" not in history.history_path().read_text(encoding="utf-8")


def test_a_dry_run_is_not_kept(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    desktop_runtime(tmp_path, monkeypatch, dry_run=True, **ON)

    api.run_task("Click OK")

    assert not history.history_path().exists()


def test_a_task_that_does_not_work_is_kept_as_not_done(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desktop_runtime(tmp_path, monkeypatch, **ON)

    api.run_task("Click Nowhere")

    (task,) = kept()
    assert not task["ok"]
    assert f"not done ({task['code']})" in history.describe(task)


@pytest.mark.parametrize("local", [True, False])
def test_the_language_model_reads_past_tasks_only_when_it_runs_here(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, local: bool
) -> None:
    keep("open the budget sheet", ok=False, code="limit", summary="Reached the limit")
    brain = SeenBrain(local=local)
    desktop_runtime(tmp_path, monkeypatch, planner="llm", **ON)
    api._get_runtime()._brain = brain

    assert api.run_task("Continue where I left off")["ok"]

    first = brain.prompts[0]
    assert ('"open the budget sheet" -> not done (limit): Reached the limit' in first) is local
    assert ("Past tasks from earlier runs" in first) is local
    assert "Conversation so far" not in first
    assert len(kept()) == 2


def test_the_decision_model_never_reads_past_tasks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Decider(ActionThenComplete):
        def runs_here(self) -> bool:
            return True

    keep("open the budget sheet")
    brain, decider = SeenBrain(), Decider()
    desktop_runtime(tmp_path, monkeypatch, **ON)
    runtime = api._get_runtime()
    runtime._brain, runtime._decider = brain, decider

    assert api.run_task("Now press the button")["ok"]

    assert decider.states and "budget" not in str(decider.states)
    # The words to type come from the request alone, never from an earlier one.
    assert brain.prompts and not any("budget" in prompt for prompt in brain.prompts)


def test_routing_never_reads_past_tasks(tmp_path: Path) -> None:
    keep("open the budget sheet")
    decider = LocalDecider("act")
    task_runtime(tmp_path, decider=decider, config=ON)

    api.route("Carry on as before")

    assert decider.states and "budget" not in str(decider.states)


@pytest.mark.parametrize("local", [True, False])
def test_an_answer_reads_past_tasks_only_from_a_language_model_that_runs_here(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, local: bool
) -> None:
    keep("open the budget sheet")
    brain, decider = SeenBrain(local=local), LocalDecider("answer")
    desktop_runtime(tmp_path, monkeypatch, **ON)
    runtime = api._get_runtime()
    runtime._brain, runtime._decider = brain, decider

    api.run_task("What did I do before?", mode="auto")

    assert ("open the budget sheet" in brain.prompts[-1]) is local
    assert decider.states and "budget" not in str(decider.states)


def test_a_model_that_takes_over_from_a_fixed_command_reads_past_tasks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    keep("open the budget sheet")
    brain = SeenBrain()
    desktop_runtime(tmp_path, monkeypatch, planner="llm", **ON)
    api._get_runtime()._brain = brain

    api.run_task("Click Nowhere")

    assert any(
        "Fixed commands ran first" in prompt and "open the budget sheet" in prompt
        for prompt in brain.prompts
    )


def test_a_model_that_cannot_say_where_it_runs_gets_nothing() -> None:
    assert history.visible_to(object(), "past") == ""
    assert history.visible_to(None, "past") == ""


def test_past_tasks_have_their_own_heading() -> None:
    assert with_context("Go on", "") == "Go on"
    text = with_context("Go on", "User: hello", "open the sheet")
    assert text.index("Past tasks") < text.index("Conversation so far") < text.index("Go on")
    assert "Conversation so far" not in with_context("Go on", "", "open the sheet")


def test_only_the_last_three_reach_a_model_and_a_damaged_line_is_skipped() -> None:
    for number in range(5):
        keep(f"task {number}")
    with history.history_path().open("a", encoding="utf-8") as handle:
        handle.write("not json\n[1]\n")

    text = history.recent_text(ON)

    assert [f"task {number}" in text for number in range(5)] == [False, False, True, True, True]
    assert history.recent_text({}) == ""


def test_a_long_history_is_read_from_its_end() -> None:
    for number in range(400):
        keep(f"task {number} " + "x" * 300)

    tasks = history.read_tasks(1000)

    assert 0 < len(tasks) < 400
    assert tasks[-1]["goal"].startswith("task 399 ")
    assert len(history.describe(tasks[-1])) < 250


def answering(answer: httpx.Response | Exception) -> tuple[httpx.MockTransport, list[str]]:
    asked: list[str] = []

    def reply(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.path)
        if isinstance(answer, Exception):
            raise answer
        return answer

    return httpx.MockTransport(reply), asked


def listed(name: str, **fields: Any) -> httpx.Response:
    """The answer of /api/tags, as Ollama 0.40 gives it."""
    return httpx.Response(200, json={"models": [{"name": name, "size": 307, **fields}]})


REMOTE = {"remote_host": "https://ollama.com:443", "remote_model": "gpt-oss:120b"}


@pytest.mark.parametrize(
    ("base_url", "model", "answer", "here"),
    [
        (LOCAL, "qwen3.5:4b", listed("qwen3.5:4b"), True),
        ("http://localhost:11434", "qwen3.5:4b", listed("qwen3.5:4b"), True),
        ("http://[::1]:11434", "my-model", listed("my-model:latest"), True),
        (LOCAL, "my-copy", listed("my-copy:latest", **REMOTE), False),
        (LOCAL, "gpt-oss:120b-cloud", listed("gpt-oss:120b-cloud"), False),
        (LOCAL, "glm-5:cloud", listed("glm-5:cloud"), False),
        (LOCAL, "not-installed", listed("qwen3.5:4b"), False),
        ("http://192.168.1.20:11434", "qwen3.5:4b", listed("qwen3.5:4b"), False),
        ("http://models.example.com", "qwen3.5:4b", listed("qwen3.5:4b"), False),
        (LOCAL, "qwen3.5:4b", httpx.Response(500), False),
        (LOCAL, "qwen3.5:4b", httpx.ConnectError("refused"), False),
    ],
)
def test_an_ollama_model_runs_here(base_url: str, model: str, answer: Any, here: bool) -> None:
    transport, _ = answering(answer)

    assert OllamaBrain(base_url, model, transport=transport).runs_here() is here


@pytest.mark.parametrize(
    ("base_url", "answer", "here"),
    [
        ("http://127.0.0.1:1234/v1", httpx.Response(404), True),
        ("http://127.0.0.1:1234/v1", httpx.Response(200, json={"error": "no such path"}), True),
        ("http://127.0.0.1:11434/v1", listed("model:latest"), True),
        ("http://127.0.0.1:11434/v1", listed("model:latest", **REMOTE), False),
        ("https://api.example.com/v1", httpx.Response(404), False),
        ("http://127.0.0.1:8080/v1", httpx.ConnectError("refused"), False),
    ],
)
def test_an_openai_compatible_model_runs_here(base_url: str, answer: Any, here: bool) -> None:
    transport, asked = answering(answer)

    assert OpenAICompatBrain(base_url, "model", transport=transport).runs_here() is here
    assert set(asked) <= {"/api/tags"}


def test_the_history_command_prints_and_deletes(tmp_path: Path) -> None:
    runner = CliRunner()
    assert "No past tasks are kept." in runner.invoke(app, ["history"]).output
    keep("open the budget sheet")
    log = tmp_path / "home" / "data" / "localdive" / "actions.jsonl"
    log.write_text("{}\n", encoding="utf-8")

    listed = runner.invoke(app, ["history"])
    assert listed.exit_code == 0
    assert "open the budget sheet" in listed.output

    assert "Deleted" in runner.invoke(app, ["history", "clear"]).output
    assert not history.history_path().exists()
    assert log.exists()
    assert "no task history" in runner.invoke(app, ["history", "clear"]).output
