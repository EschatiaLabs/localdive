"""The Raycast commands, run by a real shell with a fake localdive and a fake osascript."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

FOLDER = Path(__file__).resolve().parents[1] / "launchers" / "raycast"
COMMANDS = sorted(FOLDER.glob("localdive-*.sh"))

shell = pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("bash") is None, reason="Raycast runs on macOS"
)


def start(home: Path, command: str, *arguments: str, fake: str) -> subprocess.CompletedProcess[str]:
    """Run a command. Its home holds the only localdive, which comes first in the PATH."""
    programs = home / ".local" / "bin"
    programs.mkdir(parents=True)
    for name, text in {
        "localdive": f'printf "%s\\n" "$@" > "$HOME/arguments"\n{fake}',
        "osascript": 'for last; do :; done; printf "%s\\n" "$last" >> "$HOME/notes"',
    }.items():
        program = programs / name
        program.write_text(f"#!/bin/bash\n{text}\n", encoding="utf-8")
        program.chmod(0o755)
    return subprocess.run(
        ["bash", str(FOLDER / command), *arguments],
        env={"HOME": str(home), "PATH": os.environ["PATH"]},
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


@pytest.mark.parametrize("path", COMMANDS, ids=lambda path: path.stem)
def test_every_command_has_the_metadata_that_raycast_needs(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    fields = dict(re.findall(r"^# @raycast\.(\w+) (.+)$", text, re.MULTILINE))

    assert text.startswith("#!/bin/bash\n")
    assert fields["schemaVersion"] == "1"
    assert fields["title"]
    # The other modes keep Raycast open, and localdive would work on Raycast itself.
    assert fields["mode"] == "silent"
    if "argument1" in fields:
        assert json.loads(fields["argument1"])["type"] == "text"


@shell
@pytest.mark.parametrize("name", ["do", "point"])
@pytest.mark.parametrize("task", ["Click \"Save\"; it's $HOME", "--help"])
def test_a_finished_task_is_shown_as_done(tmp_path: Path, name: str, task: str) -> None:
    result = start(tmp_path, f"localdive-{name}.sh", task, fake="echo Clicked Save.")

    assert (result.returncode, result.stdout) == (0, f"Done: {task}\n")
    assert (tmp_path / "arguments").read_text(encoding="utf-8") == f"{name}\n--\n{task}\n"
    notes = (tmp_path / "notes").read_text(encoding="utf-8").splitlines()
    assert notes == [f"Running: {task}", f"Done: {task}"]


@shell
def test_a_failed_task_shows_the_reason_and_keeps_the_exit_code(tmp_path: Path) -> None:
    fake = 'printf "Failed: I found no Save button.\\nFix: Open the window.\\n" >&2; exit 3'

    result = start(tmp_path, "localdive-do.sh", "Click Save", fake=fake)

    assert (result.returncode, result.stdout) == (3, "Error: I found no Save button.\n")
    notes = (tmp_path / "notes").read_text(encoding="utf-8").splitlines()
    assert notes[-1] == "Error: I found no Save button."


@shell
def test_open_reports_an_instance_that_runs_already(tmp_path: Path) -> None:
    said = "localdive is already running; brought its bar forward."

    result = start(tmp_path, "localdive-open.sh", fake=f'echo "{said}"')

    assert (result.returncode, result.stdout) == (0, f"{said}\n")
    assert (tmp_path / "arguments").read_text(encoding="utf-8") == "up\n"


@shell
def test_open_passes_on_why_localdive_did_not_start(tmp_path: Path) -> None:
    result = start(tmp_path, "localdive-open.sh", fake="echo no display >&2; exit 1")

    assert (result.returncode, result.stdout) == (1, "Error: no display\n")
