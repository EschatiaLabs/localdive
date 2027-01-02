import json
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner

from localdive import api, history, report
from localdive.agent.prompts import with_context
from localdive.cli import app
from localdive.events import EventBus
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


def _pending() -> list[Path]:
    """The running-task files beside the history file."""
    path = history.history_path()
    return sorted(path.parent.glob(f"{path.stem}-running*.json"))


def _cut_off_task(
    goal: str,
    *,
    mode: str = "do",
    app_name: str = "",
    config: dict[str, Any] | None = None,
    setup: str = "pass",
    result: dict[str, Any] | None = None,
) -> None:
    """Start recorded_task in a child process and end that process abruptly with os._exit.

    setup runs in the child before the task. With result the task also ends with it, so setup has
    to cut the child off on the way.
    """
    path = str(history.history_path())
    script = (
        "import json, os; from pathlib import Path; "
        "from localdive import history; from localdive.events import EventBus; "
        f"history.history_path = lambda: Path({path!r}); "
        f"{setup}; "
        f"cfg = {({**ON, **(config or {})})!r}; "
        f"cm = history.recorded_task(EventBus(), {goal!r}, {mode!r}, cfg, {app_name!r}); "
        "task = cm.__enter__(); "
        f"task.result = {result!r}; "
        "task.result is None or cm.__exit__(None, None, None); "
        "os._exit(1)"
    )
    proc = subprocess.run([sys.executable, "-c", script], check=False)
    assert proc.returncode == 1


def test_a_cut_off_task_is_kept_with_quoted_text_and_keys_left_out() -> None:
    _cut_off_task(
        'Send "swordfish" with sk-secret-123',
        app_name="Mail",
        config={"brain": {"api_key": "sk-secret-123"}},
    )

    (pending,) = history.pending_paths()
    raw = pending.read_text(encoding="utf-8")
    assert "swordfish" not in raw
    assert "sk-secret-123" not in raw

    (task,) = kept()
    assert history.pending_paths() == []
    assert (task["mode"], task["app"], task["ok"], task["code"]) == (
        "do",
        "Mail",
        False,
        "interrupted",
    )
    assert task["id"] == json.loads(raw)["id"]
    assert "[text omitted]" in task["goal"]
    assert "***" in task["goal"]
    assert "steps" not in task
    assert "not done (interrupted)" in history.describe(task)


def test_a_running_task_is_not_treated_as_cut_off() -> None:
    with history.recorded_task(EventBus(), "open the budget sheet", "do", ON) as task:
        assert len(history.pending_paths()) == 1
        assert kept() == []
        assert len(history.pending_paths()) == 1
        task.result = {"ok": True, "code": "done", "steps": 2, "summary": "Opened it."}

    assert history.pending_paths() == []
    (done,) = kept()
    assert (done["goal"], done["ok"], done["code"]) == ("open the budget sheet", True, "done")


def test_a_task_cut_off_after_its_line_is_not_kept_twice() -> None:
    # The line is written and the process ends before it removes the pending file.
    _cut_off_task(
        "open the budget sheet",
        setup="history._finish_pending = lambda *_: os._exit(1)",
        result={"ok": True, "code": "done", "steps": 2, "summary": "Opened it."},
    )
    assert len(_pending()) == 1

    (done,) = kept()

    assert (done["goal"], done["ok"], done["code"]) == ("open the budget sheet", True, "done")
    assert _pending() == []
    assert history.last_unfinished() is None


def test_a_task_cut_off_while_another_one_runs_is_kept() -> None:
    with history.recorded_task(EventBus(), "open the budget sheet", "do", ON) as task:
        _cut_off_task("add a row for May", app_name="Excel")

        (cut,) = kept()
        assert (cut["goal"], cut["app"], cut["code"]) == (
            "add a row for May",
            "Excel",
            "interrupted",
        )
        task.result = {"ok": True, "code": "done", "steps": 2, "summary": "Opened it."}

    assert [(line["goal"], line["code"]) for line in kept()] == [
        ("add a row for May", "interrupted"),
        ("open the budget sheet", "done"),
    ]
    assert _pending() == []


def test_a_cut_off_task_waits_while_the_history_cannot_be_written() -> None:
    keep("open the budget sheet")
    path = history.history_path()
    _cut_off_task("add a row for May")
    path.chmod(stat.S_IREAD)
    try:
        try:
            path.open("a").close()
        except OSError:
            pass
        else:
            pytest.skip("this user can write to a read-only file")

        assert [line["goal"] for line in kept()] == ["open the budget sheet"]
        assert len(_pending()) == 1
    finally:
        path.chmod(stat.S_IREAD | stat.S_IWRITE)

    assert [(line["goal"], line.get("code")) for line in kept()] == [
        ("open the budget sheet", None),
        ("add a row for May", "interrupted"),
    ]
    assert len(kept()) == 2
    assert _pending() == []


def test_a_recovery_that_removes_a_new_empty_file_does_not_lose_the_task() -> None:
    # Another process recovers between the moment the file is made and the moment its task locks
    # it. It finds the file empty and removes it, so the task must not go on with a lost file.
    setup = """
lock = history._try_lock
def first(handle, **how):
    history._try_lock = lock
    history._recover_pending(history.history_path())
    return lock(handle, **how)
history._try_lock = first
"""
    _cut_off_task("open the budget sheet", setup=f"exec({setup!r})")

    (cut,) = kept()

    assert (cut["goal"], cut["code"]) == ("open the budget sheet", "interrupted")
    assert _pending() == []


def test_a_cut_off_task_is_kept_when_another_task_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _cut_off_task("open the budget sheet", app_name="Excel")
    desktop_runtime(tmp_path, monkeypatch, **ON)

    assert api.run_task("Click OK")["ok"]

    first, second = kept()
    assert (first["goal"], first["app"], first["code"]) == (
        "open the budget sheet",
        "Excel",
        "interrupted",
    )
    assert (second["goal"], second["ok"]) == ("Click OK", True)
    assert first["id"] != second["id"]


def test_a_damaged_pending_file_is_dropped() -> None:
    pending = history.history_path().with_name("history-running-damaged.json")
    pending.parent.mkdir(parents=True, exist_ok=True)
    pending.write_text("not json", encoding="utf-8")

    assert kept() == []
    assert not pending.exists()


def test_clear_also_deletes_a_leftover_pending_file() -> None:
    _cut_off_task("open the budget sheet")
    assert len(history.pending_paths()) == 1
    assert not history.history_path().exists()

    assert history.clear() is True
    assert history.pending_paths() == []
    assert history.clear() is False
