from __future__ import annotations

import json
import os
import signal
import stat
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from localdive.interfaces import Bar
from localdive.session import instance
from localdive.session.instance import InstanceControl, notify_instance, running_bar

HOLD = """
import sys, time
from pathlib import Path
from localdive.session.instance import InstanceControl
assert InstanceControl(Path(sys.argv[1])).start(on_show=lambda: None, on_stop=lambda: None)
print("running", flush=True)
time.sleep(60)
"""


def wait_for(event: threading.Event, timeout: float = 1.0) -> bool:
    return event.wait(timeout)


def test_second_instance_shows_the_first_and_exits(tmp_path: Path) -> None:
    shown = threading.Event()
    first = InstanceControl(tmp_path)
    second = InstanceControl(tmp_path)
    assert first.start(on_show=shown.set, on_stop=lambda: None) is True
    try:
        assert second.start(on_show=lambda: None, on_stop=lambda: None) is False
        assert wait_for(shown)
        # Windows relies on the current user's LocalAppData ACL instead of POSIX mode bits.
        if os.name == "posix":
            assert stat.S_IMODE((tmp_path / "instance.json").stat().st_mode) == 0o600
    finally:
        second.close()
        first.close()

    assert not (tmp_path / "instance.json").exists()


def test_the_next_start_works_after_the_first_one_ended(tmp_path: Path) -> None:
    for _ in range(2):
        control = InstanceControl(tmp_path)
        assert control.start(on_show=lambda: None, on_stop=lambda: None) is True
        control.close()


def test_stop_command_reaches_the_running_instance(tmp_path: Path) -> None:
    stopped = threading.Event()
    control = InstanceControl(tmp_path)
    assert control.start(on_show=lambda: None, on_stop=stopped.set) is True
    try:
        assert notify_instance("stop", directory=tmp_path) is True
        assert wait_for(stopped)
    finally:
        control.close()


@pytest.mark.parametrize("folder", ["run", "Mert Kaya/Eschatia Labs"])
def test_a_killed_instance_does_not_block_the_next_start(tmp_path: Path, folder: str) -> None:
    directory = tmp_path / folder
    killed = subprocess.Popen(
        [sys.executable, "-c", HOLD, str(directory)], stdout=subprocess.PIPE, text=True
    )
    assert killed.stdout is not None
    assert killed.stdout.readline() == "running\n"
    killed.send_signal(signal.SIGTERM if os.name == "nt" else signal.SIGKILL)
    killed.wait(10)
    # The number of the dead process can belong to any other program by now.
    state = json.loads((directory / "instance.json").read_text(encoding="utf-8"))
    state["pid"] = os.getppid()
    (directory / "instance.json").write_text(json.dumps(state), encoding="utf-8")

    control = InstanceControl(directory)
    assert control.start(on_show=lambda: None, on_stop=lambda: None) is True
    try:
        assert notify_instance("show", directory=directory) is True
    finally:
        control.close()


def test_an_instance_that_hangs_is_named(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(instance, "_PATIENCE", 0.2)
    first = InstanceControl(tmp_path)
    assert first.start(on_show=lambda: None, on_stop=lambda: None) is True
    try:
        monkeypatch.setattr(instance, "notify_instance", lambda *_, **__: False)
        with pytest.raises(OSError, match=f"process {os.getpid()}.*does not answer"):
            InstanceControl(tmp_path).start(on_show=lambda: None, on_stop=lambda: None)
    finally:
        first.close()


def test_a_start_waits_for_one_that_is_just_ending(tmp_path: Path) -> None:
    first = InstanceControl(tmp_path)
    assert first.start(on_show=lambda: None, on_stop=lambda: None) is True
    assert first._server is not None
    first._server.close()  # It does not answer any more, but its process still runs.
    threading.Timer(0.3, first.close).start()
    second = InstanceControl(tmp_path)
    assert second.start(on_show=lambda: None, on_stop=lambda: None) is True
    second.close()


def test_unknown_instance_command_is_rejected(tmp_path: Path) -> None:
    control = InstanceControl(tmp_path)
    assert control.start(on_show=lambda: None, on_stop=lambda: None) is True
    try:
        assert notify_instance("delete", directory=tmp_path) is False
    finally:
        control.close()


def test_another_process_learns_the_bar_of_the_running_instance(tmp_path: Path) -> None:
    shown: list[Bar | None] = [Bar((1, 2, 800, 640), ((1, 562, 800, 80), (370, 500, 60, 60)))]
    control = InstanceControl(tmp_path)
    control.bar = lambda: shown[0]
    assert control.start(on_show=lambda: None, on_stop=lambda: None) is True
    try:
        assert running_bar(directory=tmp_path) == shown[0]
        shown[0] = None
        assert running_bar(directory=tmp_path) is None
    finally:
        control.close()
    assert running_bar(directory=tmp_path) is None


@pytest.mark.parametrize(
    "reply",
    [
        {"ok": False},
        {"ok": True},
        {"ok": True, "window": [0, 0, 800], "parts": []},
        {"ok": True, "window": [0, 0, 800, 640], "parts": [["a", 0, 1, 1]]},
        {"ok": True, "window": [0, 0, 800, 640], "parts": 5},
    ],
    ids=["older instance", "no bar", "short window", "not numbers", "not a list"],
)
def test_a_reply_that_does_not_describe_a_bar_counts_as_no_bar(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, reply: dict[str, object]
) -> None:
    monkeypatch.setattr(instance, "_ask_instance", lambda command, directory: reply)

    assert running_bar(directory=tmp_path) is None
