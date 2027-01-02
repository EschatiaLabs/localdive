import json
from pathlib import Path
from typing import Any

import pytest
from click.testing import Result
from typer.testing import CliRunner

from localdive import api, cli, history
from test_api import desktop_runtime
from test_history import _cut_off_task, keep

LIMIT = {"ok": False, "code": "limit", "summary": "Reached the 60-second limit"}


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """The tasks that were started, instead of running them."""
    tasks: list[dict[str, Any]] = []

    def run_task(goal: str, **options: Any) -> dict[str, Any]:
        tasks.append({"goal": goal, **options})
        return {"ok": True, "summary": "Done", "code": "done"}

    monkeypatch.setattr(api, "run_task", run_task)
    monkeypatch.setattr(cli, "_attach_temporary_overlay", lambda runtime: None)
    use_config(monkeypatch, yolo=True)
    return tasks


def use_config(monkeypatch: pytest.MonkeyPatch, **config: Any) -> None:
    monkeypatch.setattr(cli, "_load_cli_config", lambda: {"task_history": True, **config})


def resume(answer: str = "y\n", *options: str) -> Result:
    return CliRunner().invoke(cli.app, ["history", "resume", *options], input=answer)


def test_nothing_to_resume(started: list[dict[str, Any]]) -> None:
    assert "no unfinished task" in resume().output
    keep("open the mail")
    result = resume()

    assert result.exit_code == 0
    assert "no unfinished task" in result.output
    assert not started


def test_a_yes_runs_the_last_unfinished_task(started: list[dict[str, Any]]) -> None:
    keep("open the mail", **LIMIT)
    keep("add a row for May", steps=4, app="", **LIMIT)
    keep("open the calendar")

    result = resume()

    assert result.exit_code == 0, result.output
    assert [(task["goal"], task["mode"]) for task in started] == [("add a row for May", "do")]
    assert "app" not in started[0]
    for text in ("2026-12-19 18:04 UTC", "add a row for May", "may happen twice"):
        assert text in result.output
    assert "It ended after 4 steps with: Reached the 60-second limit" in result.output
    assert "one app" not in result.output


@pytest.mark.parametrize("answer", ["n\n", "\n", "maybe\n"])
def test_anything_but_a_yes_runs_nothing(started: list[dict[str, Any]], answer: str) -> None:
    keep("add a row for May", **LIMIT)

    assert resume(answer).exit_code == cli.EXIT_CODES["declined"]
    assert not started


def test_nobody_to_ask_runs_nothing(started: list[dict[str, Any]]) -> None:
    keep("add a row for May", **LIMIT)

    assert resume("").exit_code == cli.EXIT_CODES["needs_user"]
    assert not started


@pytest.mark.parametrize(
    ("code", "offered"),
    [
        ("limit", True),
        ("model_error", True),
        ("not_found", True),
        ("unverified", True),
        ("needs_user", True),
        ("error", True),
        ("interrupted", True),
        ("declined", False),
        ("stopped", False),
        ("", False),
    ],
)
def test_which_endings_count_as_unfinished(code: str, offered: bool) -> None:
    keep("add a row for May", ok=False, code=code)

    assert (history.last_unfinished() is not None) is offered


@pytest.mark.parametrize("later", [{"ok": True, "code": "done"}, {"ok": False, "code": "declined"}])
def test_the_last_try_of_a_goal_counts(later: dict[str, Any]) -> None:
    keep("add a row for May", **LIMIT)
    keep("Add a row  for May", **later)

    assert history.last_unfinished() is None


def test_a_task_that_localdive_run_finished_later_is_not_offered() -> None:
    keep("add a row for May", **LIMIT)
    keep("add a row for May", mode="auto", ok=True, code="done")

    assert history.last_unfinished() is None


def test_a_later_run_matches_the_same_goal_with_a_decomposed_accent() -> None:
    keep("Open Cafe", **LIMIT)
    keep("Open Café", **LIMIT)
    keep("Open Cafe\u0301", mode="auto", ok=True, code="done")

    task = history.last_unfinished()

    assert task is not None
    assert task["goal"] == "Open Cafe"


def test_an_unfinished_task_is_still_found_when_a_later_run_failed_too() -> None:
    keep("add a row for May", app="Excel", **LIMIT)
    keep("add a row for May", mode="auto", ok=False, code="not_found")

    task = history.last_unfinished()

    assert task is not None
    assert (task["mode"], task["app"], task["code"]) == ("do", "Excel", "limit")


@pytest.mark.parametrize("mode", ["show", "auto"])
def test_only_tasks_that_act_are_offered(mode: str) -> None:
    keep("add a row for May", mode=mode, **LIMIT)

    assert history.last_unfinished() is None


@pytest.mark.parametrize("goal", ["type [text omitted] into Subject", "Find the note about ***"])
def test_a_request_with_missing_text_is_refused(started: list[dict[str, Any]], goal: str) -> None:
    keep(goal, **LIMIT)

    result = resume()

    assert result.exit_code == 1
    assert "Type the request again" in result.output
    assert "Continue?" not in result.output
    assert not started


def test_the_app_limit_is_kept(started: list[dict[str, Any]]) -> None:
    keep("add a row for May", app="Excel", **LIMIT)

    assert "It stays in the windows of Excel." in resume().output
    assert started[0]["app"] == "Excel"


@pytest.mark.parametrize("app", [{}, {"app": None}, {"app": 5}])
def test_an_unknown_app_limit_is_said_before_asking(
    started: list[dict[str, Any]], app: dict[str, Any]
) -> None:
    keep("add a row for May", **app, **LIMIT)

    output = resume().output

    assert 0 < output.index("not known whether it was kept in one app") < output.index("Continue?")
    assert "app" not in started[0]


def test_an_unverified_task_may_have_worked(started: list[dict[str, Any]]) -> None:
    keep("press Send", ok=False, code="unverified", summary="Nothing changed")
    output = resume("n\n").output
    assert output.index("It may have worked") < output.index("Continue?")

    keep("press Save", **LIMIT)
    assert "It may have worked" not in resume("n\n").output


def test_the_question_shows_the_whole_goal_and_its_control_characters() -> None:
    goal = "open the mail " + "x" * 400 + "\x1b[2K\rdelete it\u202e"
    keep(goal, **LIMIT)
    task = history.last_unfinished()
    assert task is not None

    shown = history.as_question(task)[1]

    assert shown.isprintable()
    assert "x" * 400 + "\\x1b[2K\\rdelete it\\u202e" in shown


def test_limits_can_be_given_and_yolo_is_not_taken_over(
    started: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    keep("add a row for May", **LIMIT)
    configs: list[dict[str, Any]] = []
    configure = api.configure
    monkeypatch.setattr(
        api, "configure", lambda config: (configs.append(config), configure(config))
    )

    resume("y\n", "--max-steps", "7", "--max-seconds", "0", "--max-actions", "3")

    (task,) = started
    assert (task["max_steps"], task["max_seconds"], task["max_actions"]) == (7, 0, 3)
    assert configs[0]["yolo"] is False
    assert configs[0]["dry_run"] is False


def test_it_needs_task_history(
    started: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    keep("add a row for May", **LIMIT)
    use_config(monkeypatch, task_history=False)

    result = resume()

    assert result.exit_code == 1
    assert "task_history = true" in result.output
    assert not started


def test_a_line_keeps_the_app_and_the_steps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desktop_runtime(tmp_path, monkeypatch, task_history=True)

    api.run_task("Click OK", app="Editor")
    api.run_task("Click Nowhere")

    lines = history.history_path().read_text(encoding="utf-8").splitlines()
    first, second = (json.loads(line) for line in lines)
    assert (first["app"], first["steps"]) == ("Editor", 1)
    assert second["app"] == ""
    task = history.last_unfinished()
    assert task is not None and task["goal"] == "Click Nowhere"


def test_a_cut_off_task_is_offered_by_resume(started: list[dict[str, Any]]) -> None:
    _cut_off_task("add a row for May", app_name="Excel")

    result = resume()

    assert result.exit_code == 0, result.output
    assert [(task["goal"], task["mode"], task["app"]) for task in started] == [
        ("add a row for May", "do", "Excel")
    ]
    assert "It stays in the windows of Excel." in result.output
    assert "It ended with:" in result.output
    assert "cut off" in result.output


def test_a_cut_off_task_with_quoted_text_is_refused_by_resume(
    started: list[dict[str, Any]],
) -> None:
    _cut_off_task('type "swordfish" into Subject')

    result = resume()

    assert result.exit_code == 1
    assert "Type the request again" in result.output
    assert "Continue?" not in result.output
    assert not started
