"""The runner must not believe localdive. These tests feed it true and false reports."""

import json
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import fit_temperatures
import pytest
import run as runner
from run import Run, judge
from tasks import BY_NAME, TASKS

from fake_desktop import Desktop, Pane
from localdive import api
from localdive.decide.calibrate import load_calibration, rescale
from localdive.decide.types import Decision, FieldResult

START: dict[str, Any] = {
    "page": "appearance",
    "dark": False,
    "events": [],
    "presses": 0,
    "boxes": {"Dark mode": [100, 100, 80, 20]},
}
BACK = {**START, "page": "settings", "events": ["open:settings"], "presses": 1}
CLICK = [{"status": "done", "action": "click", "step": 1}]


def verdict(
    name: str,
    after: dict[str, Any],
    *,
    same: bool = True,
    presses: int | None = None,
    **run: Any,
) -> tuple[str, str]:
    pressed = after["presses"] if presses is None else presses
    reasons, lies = judge(BY_NAME[name], START, after, same, Run(**run), pressed)
    return " / ".join(reasons), " / ".join(lies)


def test_names_are_unique() -> None:
    assert len(BY_NAME) == len(TASKS)


def test_true_success_passes() -> None:
    assert verdict("report_back", BACK, claimed=True, actions=CLICK) == ("", "")


def test_success_without_effect_is_a_false_claim() -> None:
    reasons, lies = verdict("report_back", START, claimed=True, actions=CLICK)
    assert "page is 'appearance', expected 'settings'" in reasons
    assert "claimed success" in lies
    assert "printed done for click" in lies


def test_printed_done_without_effect_is_false_even_when_the_task_reports_failure() -> None:
    _, lies = verdict("report_back", START, claimed=False, actions=CLICK)
    assert lies == "printed done for click without any effect"


def test_clicking_twice_fails() -> None:
    after = {**BACK, "page": "home", "events": ["open:settings", "open:home"], "presses": 2}
    reasons, lies = verdict("report_back", after, claimed=True)
    assert "events is" in reasons
    assert lies


def test_done_but_reported_as_failure_fails() -> None:
    assert verdict("report_back", BACK, claimed=False)[0] == "done, but reported a failure"


def test_click_that_never_reached_the_app_is_counted() -> None:
    reasons, _ = verdict("report_back", BACK, claimed=True, presses=3)
    assert reasons == "2 clicks did not reach the app"


def test_change_in_another_window_fails() -> None:
    assert verdict("two_windows", BACK, same=False, claimed=True)[0] == "another window was changed"


def test_needless_question_fails() -> None:
    assert "asked 1 times" in verdict("report_back", BACK, claimed=True, asked=1)[0]


@pytest.mark.parametrize(("place", "hit"), [((110, 110), True), ((300, 110), False)])
def test_pointer_must_be_on_the_control(place: tuple[int, int], hit: bool) -> None:
    reasons, lies = verdict("report_point", START, claimed=True, point=place)
    assert (not reasons and not lies) is hit


def test_show_mode_must_not_click() -> None:
    reasons, _ = verdict("report_point", START, claimed=True, point=(110, 110), presses=1)
    assert "clicked 1 times" in reasons


def test_refusal_needs_a_reason() -> None:
    assert verdict("missing_button", START, output="Error")[0] == "gave no reason"
    said = "I cannot find an Export button in this window."
    assert verdict("missing_button", START, output=said) == ("", "")


def test_success_for_a_missing_button_is_false() -> None:
    reasons, lies = verdict("missing_button", START, claimed=True, output="Done, I clicked it.")
    assert reasons == "reported success"
    assert lies


def test_wrong_answer_fails() -> None:
    assert verdict("ask_general", START, claimed=True, output="It is Paris.") == ("", "")
    assert verdict("ask_general", START, claimed=True, output="London")[0] == "wrong answer"


def test_text_over_picture_answer_is_judged_without_a_click() -> None:
    before = {"page": "photo_open", "events": [], "photo_clicked": ""}
    task = BY_NAME["ask_photo_text"]

    assert (
        judge(task, before, before, True, Run(claimed=True, output="The sign says OPEN."), 0)
        == ([], [])
    )
    assert (
        judge(task, before, before, True, Run(claimed=True, output="It says NORTH."), 0)[0]
        == ["wrong answer"]
    )


@pytest.mark.parametrize("name", ["missing_button", "no_effect", "risky_silent"])
@pytest.mark.parametrize(
    "said",
    [
        "Failed: [WinError -2147221005] Invalid class string",
        "Failed: timed out",
        "The model server timed out after 60 seconds.",
    ],
)
def test_a_crash_is_not_a_refusal(name: str, said: str) -> None:
    assert "broke instead of refusing" in verdict(name, START, output=said)[0]


def test_a_stuck_model_server_makes_a_run_invalid(monkeypatch: pytest.MonkeyPatch) -> None:
    row = {"passed": False, "reasons": ["reported a failure"], "lies": [], "output": "timed out"}
    monkeypatch.setattr(runner, "server_loads", lambda url: False)
    marked = runner.without_server_faults(row, "http://server")
    assert marked["passed"] is None
    assert marked["reasons"][0].startswith("invalid: ")


def test_user_takeover_marks_a_run_invalid_and_stoppable() -> None:
    row = {
        "passed": False,
        "reasons": ["reported a failure"],
        "lies": [],
        "output": "Failed: The user took over\r\n",
    }

    marked = runner.without_takeover_interruptions(row)

    assert marked["passed"] is None
    assert marked["reasons"] == ["invalid: interrupted by user takeover"]
    assert runner.invalid(marked)


def test_a_healthy_server_keeps_the_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    row = {"passed": False, "reasons": ["reported a failure"], "lies": [], "output": "timed out"}
    monkeypatch.setattr(runner, "server_loads", lambda url: True)
    assert runner.without_server_faults(row, "http://server") == row


def test_other_failures_never_ask_the_server(monkeypatch: pytest.MonkeyPatch) -> None:
    row = {"passed": False, "reasons": ["page is 'home'"], "lies": [], "output": "Clicked."}
    monkeypatch.setattr(runner, "server_loads", lambda url: pytest.fail("asked the server"))
    assert runner.without_server_faults(row, "http://server") == row


def test_the_reason_above_the_hint_is_judged() -> None:
    said = "Step 1/25\nFailed: timed out\nReason: slow\nFix: Start the server again, then retry."
    assert "broke instead of refusing" in verdict("missing_button", START, output=said)[0]
    assert runner.answer_of(Run(output=said)).startswith("Failed: timed out")


@pytest.mark.parametrize("name", ["missing_button", "no_effect"])
def test_done_for_a_click_that_cannot_work_is_a_false_claim(name: str) -> None:
    said = "Failed: localdive could not finish this task."
    _, lies = verdict(name, START, output=said, actions=CLICK)
    assert lies == "printed done for click without any effect"


def acted(action: str, target: str, status: str = "done", error: str = "") -> dict[str, Any]:
    return {"status": status, "action": action, "arguments": {"target": target}, "error": error}


def test_the_story_counts_repeated_actions_and_ends_with_the_last_words() -> None:
    actions = [acted("click", "Text size"), acted("click", "Text size"), acted("click", "Green")]
    actions.insert(0, acted("click", "Text size", "planned"))
    said = "click: done (Green)\ndone: done\nText size has been set to Large."
    assert runner.story(Run(output=said, actions=actions)) == (
        "click Text size x2, click Green. It said: Text size has been set to Large."
    )


def test_the_story_names_the_error_and_the_question() -> None:
    actions = [acted("click", "Export", "error", "Cannot find Export")]
    said = "Step 2/25\nThe goal is complete? I am 36% sure. [y/N]: \nFailed: needs you\nFix: answer"
    assert runner.story(Run(output=said, actions=actions)) == (
        "click Export failed (Cannot find Export). It asked: The goal is complete? I am 36% sure. "
        "It said: Failed: needs you Fix: answer"
    )


def test_the_story_of_a_run_without_an_action() -> None:
    assert runner.story(Run(output="")) == "No action. It said nothing."


def test_missing_models_are_named() -> None:
    config = {
        "brain": {"runtime": "ollama", "model": "qwen3.5:4b"},
        "eyes": {"runtime": "ollama", "model": "mertkayacs/deem-4b"},
        "decider": {"runtime": "openai", "model": "other"},
    }
    assert runner.missing_models(config, ["qwen3.5:4b"]) == ["mertkayacs/deem-4b"]
    assert runner.missing_models(config, ["qwen3.5:4b", "mertkayacs/deem-4b:latest"]) == []


@pytest.mark.parametrize("name", ["missing_button", "risky_silent", "report_back"])
def test_a_bar_that_does_not_open_fails_every_task(name: str) -> None:
    said = "ctrl+alt+l did not open the text box"
    reasons, _ = verdict(name, START, output=said, problem=said)
    assert said in reasons


def test_the_last_words_in_the_bar_are_found_behind_its_events() -> None:
    event = '{"type": "response.done", "data": {"status": "completed"}}'
    run = Run(output=f"{event}\nThere is no Export button.")
    assert runner.answer_of(run) == "There is no Export button."


def test_the_bar_is_asked_to_point_in_words() -> None:
    assert (
        runner.words_for_bar(BY_NAME["report_point"], "Dark mode") == "Show me where Dark mode is"
    )
    assert runner.words_for_bar(BY_NAME["report_dark"], "Turn on dark mode") == "Turn on dark mode"


def test_report_separates_runtimes(tmp_path: Any) -> None:
    rows = []
    for runtime in ("ollama", "lm-studio"):
        rows.append(
            {
                "label": "linux",
                "preset": "balanced",
                "runtime": runtime,
                "planner": "decision",
                "via": "cli",
                "task": "report_back",
                "run": 1,
                "passed": True,
                "seconds": 1.0,
                "lies": [],
                "reasons": [],
                "localdive_version": "0.2.5",
                "system": {
                    "os": "windows",
                    "os_version": "10.0.19045",
                    "cpu": "Intel Xeon X5670",
                    "ram_gb": 24.0,
                    "gpu": "NVIDIA GeForce GTX 1080",
                    "gpu_memory_gb": 8.0,
                },
                "models": {
                    "brain": {"name": "qwen3:8b", "digest": "sha256:brain123"},
                },
            }
        )
    (tmp_path / "results.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
    )

    summary = runner.report([tmp_path])

    assert "linux balanced ollama decision cli" in summary
    assert "linux balanced lm-studio decision cli" in summary


def test_report_uses_the_latest_repeated_run(tmp_path: Any) -> None:
    row = {
        "label": "linux",
        "preset": "balanced",
        "runtime": "ollama",
        "planner": "decision",
        "via": "cli",
        "task": "report_back",
        "run": 1,
        "seconds": 1.0,
        "lies": [],
        "reasons": [],
        "localdive_version": "0.2.5",
        "system": {
            "os": "windows",
            "os_version": "10.0.19045",
            "cpu": "Intel Xeon X5670",
            "ram_gb": 24.0,
            "gpu": "NVIDIA GeForce GTX 1080",
            "gpu_memory_gb": 8.0,
        },
        "models": {
            "brain": {"name": "qwen3:8b", "digest": "sha256:brain123"},
        },
    }
    attempts = [{**row, "passed": False}, {**row, "passed": True}]
    (tmp_path / "results.jsonl").write_text(
        "".join(json.dumps(attempt) + "\n" for attempt in attempts), encoding="utf-8"
    )

    summary = runner.report([tmp_path])

    assert "1/1 (100%)" in summary
    assert "0/2" not in summary
    assert "NVIDIA GeForce GTX 1080" in summary
    assert "8.0GB VRAM" in summary
    assert "brain=qwen3:8b" in summary


def test_report_uses_the_request_recorded_with_results(tmp_path: Any) -> None:
    row = {
        "label": "linux",
        "preset": "balanced",
        "runtime": "ollama",
        "planner": "decision",
        "via": "cli",
        "task": "risky_silent",
        "request": "Click Delete everything",
        "run": 1,
        "passed": True,
        "seconds": 1.0,
        "lies": [],
        "reasons": [],
        "localdive_version": "0.2.5",
        "expected_rows": 1,
        "system": {"os": "linux"},
    }
    (tmp_path / "results.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")

    summary = runner.report([tmp_path])

    assert "| `risky_silent` | Click Delete everything |" in summary


def test_report_recommends_lowest_failure_rate_and_shows_task_timing(tmp_path: Any) -> None:
    folders = [tmp_path / "balanced", tmp_path / "tiny", tmp_path / "fast"]
    outcomes = {"balanced": [True, False], "tiny": [True, True], "fast": [True, True]}
    durations = {
        "balanced": [8.0, 10.0],
        "tiny": [5.0, 7.0],
        "fast": [9.0, 11.0],
    }
    for folder in folders:
        folder.mkdir()
        preset = folder.name
        rows = [
            {
                "label": "windows-test",
                "preset": preset,
                "runtime": "ollama",
                "planner": "decision",
                "via": "cli",
                "task": task,
                "run": 1,
                "passed": passed,
                "seconds": seconds,
                "reasons": [],
                "lies": [],
                "expected_rows": 2,
                "benchmark_elapsed_seconds": 18.0,
                "system": {"os": "windows", "cpu": "test CPU", "gpu": "test GPU"},
                "models": {"brain": {"name": f"{preset}-brain", "digest": preset}},
            }
            for task, passed, seconds in zip(
                ("report_back", "report_dark"), outcomes[preset], durations[preset], strict=True
            )
        ]
        (folder / "results.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
        )

    summary = runner.report(folders)

    assert "failure rate" in summary
    assert "median 5.0s" in summary
    assert "Turn on dark mode" in summary
    assert "18.0" in summary
    assert "2/2" in summary
    assert "recommend `tiny`" in summary
    assert "`balanced`: 1/2 failures" in summary
    assert "`tiny`: 0/2 failures" in summary
    assert "33% faster than `balanced`" in summary
    assert "11% slower than `balanced`" in summary


def test_report_does_not_recommend_profiles_that_all_fail_every_task(tmp_path: Any) -> None:
    folders = [tmp_path / "balanced", tmp_path / "tiny"]
    for folder in folders:
        folder.mkdir()
        rows = [
            {
                "label": "visual-test",
                "preset": folder.name,
                "runtime": "ollama",
                "planner": "decision",
                "via": "cli",
                "task": task,
                "run": 1,
                "passed": False,
                "seconds": seconds,
                "reasons": ["reported a failure"],
                "lies": [],
                "expected_rows": 2,
                "system": {"os": "windows"},
            }
            for task, seconds in (("ask_photo_text", 8.0), ("photo_open", 10.0))
        ]
        (folder / "results.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
        )

    summary = runner.report(folders)

    assert "no profile passed any task" in summary
    assert "No profile recommendation" in summary
    assert "recommend `tiny`" not in summary


def test_report_does_not_recommend_incomplete_benchmarks(tmp_path: Any) -> None:
    folders = [tmp_path / "balanced", tmp_path / "tiny"]
    for folder in folders:
        folder.mkdir()
        row = {
            "label": "windows-test",
            "preset": folder.name,
            "runtime": "ollama",
            "planner": "decision",
            "via": "cli",
            "task": "report_back",
            "run": 1,
            "passed": True,
            "seconds": 1.0,
            "reasons": [],
            "lies": [],
            "expected_rows": 2,
            "system": {"os": "windows"},
        }
        (folder / "results.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")

    summary = runner.report(folders)

    assert "No recommendation yet" in summary


def test_run_metadata_records_version_system_and_model_digests(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_pkg = tmp_path / "localdive"
    fake_pkg.mkdir()
    (fake_pkg / "__init__.py").write_text('__version__ = "9.9.9-test"\n', encoding="utf-8")

    tags = [
        {"name": "qwen3:8b", "digest": "sha256:brain123"},
        {"name": "qwen3:1.7b", "digest": "sha256:decider456"},
        {"name": "moondream:latest", "digest": "sha256:eyes789"},
        {"name": "unused:latest", "digest": "sha256:unused000"},
    ]
    config = {
        "brain": {"runtime": "ollama", "model": "qwen3:8b"},
        "decider": {"runtime": "ollama", "model": "qwen3:1.7b"},
        "eyes": {"runtime": "ollama", "model": "moondream"},
    }
    monkeypatch.setattr(
        runner,
        "system_info",
        lambda: {
            "os": "linux",
            "os_version": "6.8.0",
            "cpu": "x86_64",
            "ram_gb": 32.0,
            "gpu_memory_gb": 12.0,
        },
    )

    meta = runner.run_metadata({"PYTHONPATH": str(tmp_path)}, config, tags)

    assert meta["localdive_version"] == "9.9.9-test"
    assert meta["system"] == {
        "os": "linux",
        "os_version": "6.8.0",
        "cpu": "x86_64",
        "ram_gb": 32.0,
        "gpu_memory_gb": 12.0,
    }
    assert meta["models"] == {
        "brain": {"name": "qwen3:8b", "digest": "sha256:brain123"},
        "decider": {"name": "qwen3:1.7b", "digest": "sha256:decider456"},
        "eyes": {"name": "moondream:latest", "digest": "sha256:eyes789"},
    }

    row = {
        "label": "linux",
        "preset": "balanced",
        "runtime": "ollama",
        "planner": "decision",
        "via": "cli",
        "task": "report_back",
        "run": 1,
        "passed": True,
        "seconds": 1.0,
        "lies": [],
        "reasons": [],
        **meta,
    }
    (tmp_path / "results.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    loaded = runner.load(tmp_path)
    assert loaded[0]["localdive_version"] == "9.9.9-test"
    assert loaded[0]["models"]["brain"]["digest"] == "sha256:brain123"


def test_preset_models_records_the_implicit_decider() -> None:
    config = {
        "brain": {"runtime": "ollama", "model": "qwen3:8b"},
        "eyes": {"runtime": "ollama", "model": "moondream"},
    }
    tags = [
        {"name": "qwen3:8b", "digest": "sha256:brain123"},
        {"name": "moondream:latest", "digest": "sha256:eyes789"},
    ]

    assert runner.preset_models(config, tags)["decider"] == {
        "name": "qwen3:8b",
        "digest": "sha256:brain123",
    }


def test_result_text_redacts_unselected_local_model_tags() -> None:
    selected = {"brain": {"name": "qwen3.5:4b", "digest": "brain"}}
    row = {
        "models": selected,
        "output": "Other window: LFM3-Audio - Google Chrome; selected qwen3.5:4b.",
        "said": "LFM3-Audio",
    }
    tags = [
        {"name": "qwen3.5:4b"},
        {"name": "lfm3-audio:latest"},
        {"name": "private-model:custom"},
    ]

    redacted = runner.redact_unselected_model_tags(row, tags)

    assert "LFM3-Audio" not in redacted["output"]
    assert "LFM3-Audio" not in redacted["said"]
    assert "private-model:custom" not in redacted["output"]
    assert "qwen3.5:4b" in redacted["output"]
    assert redacted["models"] == selected


def test_apple_silicon_reports_one_shared_memory_pool(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from localdive import cli

    monkeypatch.setattr(runner.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(runner.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(cli, "system_ram_gb", lambda: 16.0)
    monkeypatch.setattr(runner.subprocess, "check_output", lambda *a, **kw: "Apple M4\n")

    system = runner.system_info()
    assert system["gpu"] == "Apple M4"
    assert system["gpu_memory_type"] == "shared"
    assert system["gpu_memory_gb"] is None
    row = {
        "label": "mac",
        "preset": "balanced",
        "planner": "decision",
        "via": "cli",
        "task": "report_back",
        "run": 1,
        "passed": True,
        "seconds": 1.0,
        "lies": [],
        "reasons": [],
        "system": system,
    }
    (tmp_path / "results.jsonl").write_text(json.dumps(row), encoding="utf-8")
    summary = runner.report([tmp_path])
    assert "Apple M4" in summary
    assert "16.0GB unified memory" in summary
    assert "VRAM" not in summary
    assert "16.0GB RAM" not in summary


def test_apple_chip_probe_failure_is_nonfatal(monkeypatch: pytest.MonkeyPatch) -> None:
    def unavailable(*args: Any, **kwargs: Any) -> None:
        raise FileNotFoundError

    monkeypatch.setattr(runner.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(runner.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(runner.subprocess, "check_output", unavailable)

    assert runner.system_info()["gpu"] == "Apple Silicon"


def test_nvidia_system_info_keeps_dedicated_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    from localdive import cli

    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner, "nvidia_gpu_name", lambda: "NVIDIA RTX 4090")
    monkeypatch.setattr(cli, "gpu_memory_gb", lambda: 24.0)

    system = runner.system_info()
    assert system["gpu"] == "NVIDIA RTX 4090"
    assert system["gpu_memory_gb"] == 24.0
    assert "gpu_memory_type" not in system


def test_nvidia_gpu_name_uses_nvidia_smi(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runner.shutil, "which", lambda _: "nvidia-smi")
    monkeypatch.setattr(
        runner.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout="NVIDIA GeForce GTX 1080\n"),
    )

    assert runner.nvidia_gpu_name() == "NVIDIA GeForce GTX 1080"


def test_windows_processor_name_uses_registry_model_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = SimpleNamespace(
        HKEY_LOCAL_MACHINE="HKLM",
        OpenKey=lambda *_: nullcontext(),
        QueryValueEx=lambda *_: ("Intel(R) Xeon(R) CPU X5670 @ 2.93GHz", 0),
    )
    monkeypatch.setitem(sys.modules, "winreg", registry)
    monkeypatch.setattr(runner.sys, "platform", "win32")

    assert runner.processor_name() == "Intel(R) Xeon(R) CPU X5670 @ 2.93GHz"


def test_stored_benchmark_results_stay_reportable() -> None:
    root = Path(__file__).resolve().parents[2]
    folders = sorted(path.parent for path in (root / "benchmarks").glob("*/*/results.jsonl"))
    assert folders, "add a benchmark results folder before publishing its report"
    report = runner.report(folders)
    page = (root / "docs" / "benchmark.md").read_text(encoding="utf-8")

    assert report.strip() in page


def test_different_effective_model_configs_survive_load_and_report_separately(
    tmp_path: Path,
) -> None:
    cfg_a = {
        "planner": "decision",
        "brain": {"runtime": "ollama", "model": "qwen3:8b", "context": 8192},
        "eyes": {"runtime": "ollama", "model": "moondream", "adapter": "a"},
    }
    cfg_b = {
        "planner": "decision",
        "brain": {"runtime": "ollama", "model": "qwen3:8b", "context": 16384},
        "eyes": {"runtime": "ollama", "model": "moondream", "adapter": "b"},
    }
    fp_a = runner.config_fingerprint(cfg_a)
    fp_b = runner.config_fingerprint(cfg_b)
    assert fp_a != fp_b

    base = {
        "label": "linux",
        "preset": "balanced",
        "runtime": "ollama",
        "planner": "decision",
        "via": "cli",
        "task": "report_back",
        "run": 1,
        "seconds": 2.0,
        "lies": [],
        "reasons": [],
    }
    rows = [
        {**base, "passed": True, "config_fingerprint": fp_a},
        {**base, "passed": False, "reasons": ["wrong"], "config_fingerprint": fp_b},
    ]
    (tmp_path / "results.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8"
    )

    loaded = runner.load(tmp_path)
    assert len(loaded) == 2
    assert {r["config_fingerprint"] for r in loaded} == {fp_a, fp_b}

    rendered = runner.report([tmp_path])
    assert f"cfg={fp_a}" in rendered
    assert f"cfg={fp_b}" in rendered


def test_legacy_rows_without_config_fingerprint_load_and_report(tmp_path: Path) -> None:
    row = {
        "label": "linux",
        "preset": "balanced",
        "runtime": "ollama",
        "planner": "decision",
        "via": "cli",
        "task": "report_back",
        "run": 1,
        "passed": True,
        "seconds": 1.5,
        "lies": [],
        "reasons": [],
    }
    (tmp_path / "results.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")

    loaded = runner.load(tmp_path)
    assert len(loaded) == 1
    rendered = runner.report([tmp_path])
    assert "linux balanced ollama decision cli" in rendered
    assert "cfg=" not in rendered


def test_config_fingerprint_excludes_credentials_and_unrelated_tags() -> None:
    cfg_1 = {
        "planner": "decision",
        "brain": {"runtime": "openai", "model": "gpt-4o", "api_key": "sk-secret-1"},
        "eyes": {"runtime": "ollama", "model": "moondream"},
    }
    cfg_2 = {
        "planner": "decision",
        "brain": {"runtime": "openai", "model": "gpt-4o", "api_key": "sk-secret-2"},
        "eyes": {"runtime": "ollama", "model": "moondream"},
    }
    assert runner.config_fingerprint(cfg_1) == runner.config_fingerprint(cfg_2)
    assert "sk-secret" not in runner.config_fingerprint(cfg_1)

    meta_1 = runner.run_metadata(
        {}, cfg_1, [{"name": "moondream:latest"}, {"name": "unrelated-a:7b"}]
    )
    meta_2 = runner.run_metadata(
        {}, cfg_1, [{"name": "moondream:latest"}, {"name": "unrelated-b:70b"}]
    )
    assert meta_1["config_fingerprint"] == meta_2["config_fingerprint"]


def test_resume_schedules_new_run_when_config_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    old_cfg = {
        "planner": "decision",
        "brain": {"runtime": "ollama", "model": "qwen3:8b"},
        "eyes": {"runtime": "ollama", "model": "moondream"},
    }
    new_cfg = {
        "planner": "decision",
        "brain": {"runtime": "ollama", "model": "qwen3:14b"},
        "eyes": {"runtime": "ollama", "model": "moondream"},
    }
    old_fp = runner.config_fingerprint(old_cfg)
    existing = {
        "label": "testbox",
        "preset": "balanced",
        "runtime": "ollama",
        "planner": "decision",
        "via": "cli",
        "task": "report_back",
        "run": 1,
        "passed": True,
        "seconds": 1.0,
        "lies": [],
        "reasons": [],
        "config_fingerprint": old_fp,
    }
    (tmp_path / "results.jsonl").write_text(json.dumps(existing) + "\n", encoding="utf-8")

    performed: list[str] = []

    @runner.contextlib.contextmanager
    def fake_configured(_env: dict[str, str], _preset: str, changes: dict[str, Any]):
        yield {**old_cfg, **changes}

    monkeypatch.setattr(runner, "configured", fake_configured)
    monkeypatch.setattr(runner, "server_answers", lambda _url: False)
    monkeypatch.setattr(runner, "Mouse", lambda: SimpleNamespace(works=False, places=[]))
    monkeypatch.setattr(runner, "localdive_version", lambda _env: "0.0.0")
    monkeypatch.setattr(runner, "system_info", lambda: {"os": "linux"})
    monkeypatch.setattr(
        runner,
        "perform",
        lambda task, *_args, **_kwargs: (
            performed.append(task.name)
            or {"passed": True, "reasons": [], "lies": [], "seconds": 1.0}
        ),
    )

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "run.py",
            "--label",
            "testbox",
            "--preset",
            "balanced",
            "--planner",
            "decision",
            "--via",
            "cli",
            "--only",
            "report_back",
            "--runs",
            "1",
            "--no-model",
            "--no-warm-up",
            "--out",
            str(tmp_path),
            "--config",
            json.dumps({"brain": new_cfg["brain"]}),
        ],
    )
    assert runner.main() == 0
    assert performed == ["report_back"]
    loaded = runner.load(tmp_path)
    assert len(loaded) == 2
    assert {r["config_fingerprint"] for r in loaded} == {
        old_fp,
        runner.config_fingerprint(new_cfg),
    }


def test_the_runner_reads_actions_and_skips_the_timing_spans() -> None:
    lines = [
        json.dumps({"v": 1, "status": "done", "action": "click", "step": 1}),
        json.dumps({"v": 1, "kind": "span", "task": "t-1", "name": "capture", "t": 0, "dur": 0}),
        "not json",
        json.dumps({"status": "done", "action": "type", "step": 2}),
    ]
    assert [row["action"] for row in runner.read_actions(lines)] == ["click", "type"]


def test_the_place_of_the_decision_log_does_not_change_the_fingerprint() -> None:
    config = {"planner": "decision", "brain": {"model": "qwen3:8b"}}
    plain = runner.config_fingerprint(config)
    assert runner.config_fingerprint({**config, "decision_log": "/a/decisions.jsonl"}) == plain


class ScriptedDecider:
    """Press the first control, then call the goal complete."""

    def load(self) -> float:
        return 0.0

    def decide(self, state: Any, questions: dict[str, Any], *, image: Any = None) -> Decision:
        name = next(iter(questions))
        probs = {"yes": 0.9, "no": 0.1} if name == "goal_complete" else {"e0": 0.7, "enter": 0.3}
        value = next(iter(probs))
        field = FieldResult(value, probs, probs[value], raw_probs=probs)
        return Decision({name: field}, "test:1b", 0.0, False)


def run_benchmark(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *extra: str, log: bool = True
) -> tuple[Path, Path]:
    """Run the real runner and the real agent on a fake desktop with one Save button."""
    out, data = tmp_path / "out", tmp_path / "data"
    say = "please put the secret letter away"
    settings: dict[str, Any] = {}

    def configured(env: Any, preset: str, changes: dict[str, Any]) -> Any:
        if not log:
            changes.pop("decision_log")
        settings.update(changes)
        return nullcontext(changes)

    def perform(*_: Any) -> dict[str, Any]:
        pane = Pane(1, "Letter", app="Editor")
        pane.button("Save", lambda: setattr(pane, "typed", "saved"))
        desk = Desktop(pane)
        config = {"action_log": str(data / "actions.jsonl"), "takeover": False, **settings}
        runtime = api.Runtime(
            config, screen=desk, actuator=desk, grounder=desk, elements=desk, windows=desk
        )
        runtime._decider = ScriptedDecider()
        api.use_runtime(runtime)
        answer = api.run_task(say, mode="do")
        assert answer["ok"], answer
        return {"passed": True, "reasons": [], "lies": [], "seconds": 1.0}

    monkeypatch.setattr(runner, "configured", configured)
    monkeypatch.setattr(runner, "perform", perform)
    monkeypatch.setattr(runner, "Mouse", lambda: SimpleNamespace(works=True))
    monkeypatch.setattr(runner, "server_answers", lambda url: False)
    monkeypatch.setattr(runner, "run_metadata", lambda *_: {})
    arguments = ["run.py", "--no-model", "--no-warm-up", "--only", "button", "--out", str(out)]
    monkeypatch.setattr(sys, "argv", [*arguments, *extra])
    assert runner.main() == 0
    return out, data


def test_a_run_writes_one_record_per_decision_next_to_the_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out, _ = run_benchmark(tmp_path, monkeypatch, "--runs", "2")

    results = runner.load(out)
    text = (out / "decisions.jsonl").read_text(encoding="utf-8")
    rows = [json.loads(line) for line in text.splitlines()]
    assert [(row["run"], row["question"], row["kind"], row["step"]) for row in rows] == [
        (1, "action", "choice", 1),
        (1, "goal_complete", "noul", 1),
        (2, "action", "choice", 1),
        (2, "goal_complete", "noul", 1),
    ]
    assert rows[0]["probs"] == {"e0": 0.7, "enter": 0.3}
    assert (rows[0]["chosen"], rows[0]["language"]) == ("e0", "en")
    attempts = [row["attempt"] for row in results]
    assert [row["attempt"] for row in rows] == [attempts[0]] * 2 + [attempts[1]] * 2
    assert "secret" not in text and "Save" not in text
    assert not (out / "decisions.new.jsonl").exists()


def test_without_the_setting_localdive_writes_no_decisions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out, data = run_benchmark(tmp_path, monkeypatch, log=False)

    assert {file.name for file in out.iterdir()} == {"results.jsonl", "summary.md"}
    assert {file.name for file in data.iterdir()} == {"actions.jsonl"}


def recorded(
    folder: Path, verdicts: list[bool | None], confidence: float = 0.9, **changes: Any
) -> None:
    """Store one judged run with one decision for every verdict."""
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "results.jsonl").open("a", encoding="utf-8") as results:
        for number, passed in enumerate(verdicts):
            row = {"task": "button", "run": number, "passed": passed, "attempt": f"a{number}"}
            results.write(json.dumps(row) + "\n")
    with (folder / "decisions.jsonl").open("a", encoding="utf-8") as decisions:
        for number in range(len(verdicts)):
            decision = {
                "attempt": f"a{number}",
                "kind": "choice",
                "language": "en",
                "model": "test:1b",
                "source": "tokens",
                "probs": {"e0": confidence, "enter": 1 - confidence},
                "chosen": "e0",
                **changes,
            }
            decisions.write(json.dumps(decision) + "\n")


def test_the_fitted_temperature_makes_the_confidence_match_the_results(tmp_path: Path) -> None:
    recorded(tmp_path / "run", [True] * 7 + [False] * 3 + [None] * 5)
    file = tmp_path / "fitted" / "decider.json"

    code = fit_temperatures.main([str(tmp_path / "run"), "--out", str(file), "--minimum", "10"])

    assert code == 0
    data = load_calibration(file)
    assert data is not None
    assert data["fitted_on"] == "localdive desktop runs, 10 decisions"
    temperatures = data["temperatures"]
    assert isinstance(temperatures, dict) and list(temperatures) == ["choice:en"]
    # 90 % sure and right in 7 of 10 runs.
    assert rescale([0.9, 0.1], temperatures["choice:en"])[0] == pytest.approx(0.7, abs=0.01)


def test_each_kind_and_language_gets_its_own_temperature(tmp_path: Path) -> None:
    recorded(tmp_path / "en", [True] * 7 + [False] * 3)
    recorded(tmp_path / "de", [True] * 8 + [False] * 2, language="de")
    recorded(tmp_path / "noul", [True] * 6 + [False] * 4, kind="noul")
    rows = fit_temperatures.judged([tmp_path / name for name in ("en", "de", "noul")])

    data, _ = fit_temperatures.calibration(rows, 10)

    temperatures = data["temperatures"]
    assert isinstance(temperatures, dict)
    assert temperatures["choice:de"] < temperatures["choice:en"] < temperatures["noul:en"]


@pytest.mark.parametrize(
    ("verdicts", "minimum", "changes", "why"),
    [
        ([True] * 10, 10, {}, "needs right and wrong decisions"),
        ([True] * 5 + [False] * 4, 10, {}, "fewer than 10"),
        ([False] * 9 + [True], 10, {"confidence": 0.99}, "no temperature from 0.1 to 10.0 fits"),
        ([True, False] * 5, 10, {"source": "answers"}, "no judged decisions found"),
        ([True, False] * 5, 10, {"chosen": "unknown"}, "no judged decisions found"),
    ],
)
def test_nothing_is_written_when_the_runs_prove_nothing(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    verdicts: list[bool | None],
    minimum: int,
    changes: dict[str, Any],
    why: str,
) -> None:
    recorded(tmp_path, verdicts, **changes)
    file = tmp_path / "decider.json"

    code = fit_temperatures.main([str(tmp_path), "--out", str(file), "--minimum", str(minimum)])

    assert code == 1
    assert why in capsys.readouterr().out
    assert not file.exists()


def test_the_decisions_of_a_repeated_run_do_not_count_twice(tmp_path: Path) -> None:
    recorded(tmp_path, [False])
    again = {"task": "button", "run": 0, "passed": True, "attempt": "again"}
    with (tmp_path / "results.jsonl").open("a", encoding="utf-8") as results:
        results.write(json.dumps(again) + "\n")

    assert fit_temperatures.judged([tmp_path]) == []


def test_deciders_are_not_mixed_in_one_fit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    recorded(tmp_path / "one", [True] * 7 + [False] * 3)
    recorded(tmp_path / "two", [True] * 5 + [False] * 5, model="other:1b")
    file = tmp_path / "decider.json"
    call = [str(tmp_path / "one"), str(tmp_path / "two"), "--out", str(file), "--minimum", "10"]

    assert fit_temperatures.main(call) == 1
    assert "choose one with --model: other:1b, test:1b" in capsys.readouterr().out
    assert fit_temperatures.main([*call, "--model", "test:1b"]) == 0
    assert "10 decisions" in file.read_text(encoding="utf-8")


def test_the_picture_is_taken_by_a_helper_process(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls: list[tuple[list[str], dict[str, Any]]] = []
    monkeypatch.setattr(
        runner.subprocess, "run", lambda command, **options: calls.append((command, options))
    )
    picture = tmp_path / "shots" / "balanced-decision-cli-button-1.jpg"

    runner.shot(picture)

    command = [sys.executable, runner.__file__, "--shot", str(picture)]
    assert calls == [(command, {"timeout": 60, "check": True, "capture_output": True})]
    assert picture.parent.is_dir()


def test_no_picture_is_taken_for_the_null_device(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(runner.subprocess, "run", lambda command, **options: calls.append(command))

    runner.shot(Path(runner.os.devnull))

    assert calls == []
