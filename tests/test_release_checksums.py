"""Run the step of the release workflow that writes the checksums."""

import hashlib
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

WORKFLOW = Path(__file__).parents[1] / ".github" / "workflows" / "release.yml"


def checksum_script() -> str:
    step = WORKFLOW.read_text(encoding="utf-8").split("- name: Write checksums\n")[1]
    block = step.split("run: |\n")[1].split("      - name:")[0]
    return textwrap.dedent(block)


@pytest.mark.skipif(sys.platform != "linux", reason="The release job runs on Linux")
def test_every_file_in_dist_gets_a_checksum(tmp_path: Path) -> None:
    files = {"localdive-1.0-py3-none-any.whl": b"wheel", "localdive-1.0.tar.gz": b"sdist"}
    files["a later installer.exe"] = b"installer"
    for name, content in files.items():
        (tmp_path / name).write_bytes(content)
    (tmp_path / ".gitignore").write_text("*", encoding="utf-8")  # uv build adds this one.

    subprocess.run(["bash", "-e", "-c", checksum_script()], cwd=tmp_path, check=True)
    assert not (tmp_path / ".gitignore").exists()

    lines = (tmp_path / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    assert dict(reversed(line.split("  ", 1)) for line in lines) == {
        name: hashlib.sha256(content).hexdigest() for name, content in files.items()
    }


def test_the_release_uploads_everything_that_was_hashed() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")

    assert "files: dist/*\n" in text
    assert text.index("- name: Write checksums") < text.index("- name: Create GitHub release")
