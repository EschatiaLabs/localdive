from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from localdive import cli
from localdive.report import redact_paths

ROOT = Path(__file__).resolve().parents[1]


def test_windows_field_report_issue_template_covers_required_fields() -> None:
    template = ROOT / ".github" / "ISSUE_TEMPLATE" / "windows_field_report.yml"
    assert template.is_file()
    text = template.read_text(encoding="utf-8")

    for required in (
        "name: Windows field report",
        'labels: ["platform"]',
        "id: windows_build",
        "id: monitors",
        "id: hardware_audio",
        "id: app_privilege",
        "id: profile_voice",
        "id: check_results",
        "id: steps",
        "id: logs",
        "id: redaction",
        "Opening the bar",
        "Pointer alignment",
        "Click and type accuracy",
        "Escape twice",
        "Tray actions",
        "Start at login",
        "Microphone mute",
        "Interruption during speech",
        "private screen content, usernames and local file paths",
        "focused bug issue",
    ):
        assert required in text, f"missing {required!r} in windows_field_report.yml"


def test_windows_platform_matrix_records_passes_failures_and_redaction() -> None:
    doc = ROOT / "docs" / "windows-field-reports.md"
    assert doc.is_file()
    text = doc.read_text(encoding="utf-8")

    assert "## Reusable field-report template" in text
    assert "## Windows platform matrix" in text
    assert "## Turn confirmed defects into focused issues" in text
    assert "## Remove private data before sharing evidence" in text
    assert "| `pass`" in text
    assert "| `fail`" in text
    assert "Windows 11" in text
    assert "elevated" in text
    assert "localdive logs --redact" in text


def test_redact_paths_strips_windows_posix_unc_home_and_username() -> None:
    sample = (
        r'Config at C:\Users\JaneDoe\AppData\Local\localdive\config.toml '
        'and JSON "C:\\\\Users\\\\JaneDoe\\\\Documents\\\\notes.txt" '
        "and /Users/janedoe/.config/localdive and /home/janedoe/work "
        r"and \\corp-files\team_share\spec.docx "
        "and /custom/workspace/jdoe_dev/project owned by jdoe_dev "
        "with URL https://github.com/EschatiaLabs/localdive"
    )
    redacted = redact_paths(
        sample,
        home=Path("/custom/workspace/jdoe_dev"),
        user="jdoe_dev",
    )

    assert "JaneDoe" not in redacted
    assert "janedoe" not in redacted
    assert "corp-files" not in redacted
    assert "team_share" not in redacted
    assert "jdoe_dev" not in redacted
    assert r"C:\Users\<user>\AppData\Local\localdive\config.toml" in redacted
    assert r'"C:\\Users\\<user>\\Documents\\notes.txt"' in redacted
    assert "/Users/<user>/.config/localdive" in redacted
    assert "/home/<user>/work" in redacted
    assert r"\\<server>\<share>\spec.docx" in redacted
    assert "<HOME>/project owned by <user>" in redacted
    assert "https://github.com/EschatiaLabs/localdive" in redacted


def test_cli_logs_redact_flag_scrubs_paths_and_usernames(monkeypatch, tmp_path: Path) -> None:
    log_file = tmp_path / "last-run.log"
    log_file.write_text(
        "0.0  localdive 0.2.5\n"
        r"0.2  Opened C:\Users\LocalTester\Desktop\secret_plan.txt for LocalTester" + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(cli, "log_path", lambda: log_file)
    monkeypatch.setattr(cli, "load_config", lambda: {"api_key": "sk-secret-token"})
    monkeypatch.setenv("USERNAME", "LocalTester")

    runner = CliRunner()
    plain = runner.invoke(cli.app, ["logs"])
    assert plain.exit_code == 0
    assert "LocalTester" in plain.stdout

    redacted = runner.invoke(cli.app, ["logs", "--redact"])
    assert redacted.exit_code == 0
    assert "LocalTester" not in redacted.stdout
    assert r"C:\Users\<user>\Desktop\secret_plan.txt" in redacted.stdout
    assert "for <user>" in redacted.stdout
