"""Safety checks for the desktop integration test harness."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(sys.platform == "win32", reason="runs a Linux shell script")
def test_linux_harness_does_not_remove_an_unreachable_x11_socket(tmp_path: Path) -> None:
    script = Path(__file__).parent / "desktop" / "linux-desktop.sh"
    trace = tmp_path / "removed"
    environment = {
        **os.environ,
        "DISPLAY": ":77",
        "SCRIPT": str(script),
        "TRACE": str(trace),
        "XDG_RUNTIME_DIR": str(tmp_path / "runtime"),
    }
    shell = r'''
xdpyinfo() { return 1; }
rm() { printf '%s\n' "$*" >> "$TRACE"; }
Xvfb() { return 0; }
sleep() { :; }
dbus-launch() { printf ':\n'; }
openbox() { :; }
picom() { :; }
at-spi-bus-launcher() { :; }
source "$SCRIPT"
'''

    result = subprocess.run(
        ["bash", "-c", shell],
        env=environment,
        capture_output=True,
        text=True,
        timeout=5,
    )

    assert result.returncode == 0, result.stderr
    assert not trace.exists()
