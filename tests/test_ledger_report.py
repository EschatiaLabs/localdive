from __future__ import annotations

import json
from pathlib import Path

from localdive.ledger import Ledger


def test_the_report_command_prints_the_table_and_the_json(tmp_path: Path) -> None:
    from typer.testing import CliRunner

    from localdive.cli import app

    now = [100.0]
    path = tmp_path / "actions.jsonl"
    led = Ledger(clock=lambda: now[0], path=path)
    for _ in range(2):
        with led.task():
            with led.span("capture"):
                now[0] += 0.1
            now[0] += 0.4
    runner = CliRunner()
    shown = runner.invoke(app, ["report", "--log", str(path), "--last", "1"])
    assert shown.exit_code == 0
    assert "p95 ms" in shown.output and "capture" in shown.output
    assert shown.output.count("Task ") == 1
    assert "All 2 tasks" in shown.output
    data = json.loads(runner.invoke(app, ["report", "--log", str(path), "--json"]).output)
    assert len(data["tasks"]) == 2
    assert data["overall"]["stages"]["capture"]["count"] == 2


def test_the_report_command_says_so_when_nothing_was_run(tmp_path: Path) -> None:
    from typer.testing import CliRunner

    from localdive.cli import app

    shown = CliRunner().invoke(app, ["report", "--log", str(tmp_path / "none.jsonl")])
    assert shown.exit_code == 1
    assert "Nothing has been run yet" in shown.output
