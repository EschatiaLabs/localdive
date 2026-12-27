"""The keyboard layout is read on the main thread, from the backend and from the hotkeys.

A task from the bar runs on a worker thread. AppKit ends the process when the characters of an
event are read there. The frameworks exist only on macOS, so this test puts stand-ins in their
place and runs everywhere.
"""

import ctypes
import importlib
import queue
import sys
import threading
import time
from collections.abc import Callable
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock

import pytest

import localdive.actions
import localdive.hotkeys


@pytest.fixture
def keyboard(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    reads: list[bool] = []
    calls: queue.Queue[Callable[[], None]] = queue.Queue()
    loop = {"running": True}

    def characters_of(event: SimpleNamespace) -> SimpleNamespace:
        def characters() -> str:
            reads.append(threading.current_thread() is threading.main_thread())
            return "c" if event.code == 8 else ""

        return SimpleNamespace(characters=characters)

    # Constants are 0 and every other attribute is a mock, which is enough for the code under test.
    quartz = ModuleType("Quartz")
    quartz.__getattr__ = lambda name: 0 if name.startswith("k") else MagicMock()  # type: ignore[attr-defined]
    quartz.CGEventCreateKeyboardEvent = lambda source, code, down: SimpleNamespace(code=code)  # type: ignore[attr-defined]
    appkit = ModuleType("AppKit")
    appkit.NSEvent = SimpleNamespace(eventWithCGEvent_=characters_of)  # type: ignore[attr-defined]
    # Whether an AppKit event loop runs on the main thread; the overlay runs one, MCP does not.
    shared = SimpleNamespace(isRunning=lambda: loop["running"])
    appkit.NSApplication = SimpleNamespace(sharedApplication=lambda: shared)  # type: ignore[attr-defined]
    helper = ModuleType("PyObjCTools")
    helper.AppHelper = SimpleNamespace(callAfter=calls.put)  # type: ignore[attr-defined]
    for name, module in {"Quartz": quartz, "AppKit": appkit, "PyObjCTools": helper}.items():
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setitem(sys.modules, "objc", ModuleType("objc"))
    # Carbon is loaded when the hotkeys module is imported; it does not exist here.
    monkeypatch.setattr(ctypes, "CDLL", lambda *args, **kwargs: MagicMock())

    actions = _import_fresh(monkeypatch, localdive.actions, "macos")
    hotkeys = _import_fresh(monkeypatch, localdive.hotkeys, "macos")
    return SimpleNamespace(
        actions=actions, hotkeys=hotkeys, reads=reads, calls=calls, loop=loop
    )


def _import_fresh(monkeypatch: pytest.MonkeyPatch, package: ModuleType, name: str) -> ModuleType:
    """Import a module of the package again, and undo that afterwards for the other tests."""
    full_name = f"{package.__name__}.{name}"
    monkeypatch.delitem(sys.modules, full_name, raising=False)
    module = importlib.import_module(full_name)
    monkeypatch.setitem(sys.modules, full_name, module)
    monkeypatch.setattr(package, name, module, raising=False)
    return module


def _from_worker(keyboard: SimpleNamespace, work: Callable[[], object]) -> int:
    """Run work on a worker thread, as a bar task does, and serve the main thread until it ends.

    Returns how many calls the worker made to the main thread.
    """
    served = 0
    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    deadline = time.monotonic() + 10
    while worker.is_alive():
        if time.monotonic() > deadline:
            raise AssertionError("the worker waited for the main thread for too long")
        try:
            keyboard.calls.get(timeout=0.05)()
        except queue.Empty:
            continue
        served += 1
    worker.join()
    return served


def test_keyboard_layout_is_read_on_the_main_thread(keyboard: SimpleNamespace) -> None:
    backend = keyboard.actions.MacBackend()
    layout: dict[str, tuple[int, int]] = {}

    _from_worker(keyboard, lambda: layout.update(backend._layout()))

    assert keyboard.reads
    assert all(keyboard.reads), "keyboard layout was read off the main thread"
    assert layout["c"] == (8, 0)


def test_worker_reads_the_layout_itself_when_no_app_loop_runs(
    keyboard: SimpleNamespace,
) -> None:
    # MCP runs asyncio on the main thread, so nothing there would serve a call from the worker.
    keyboard.loop["running"] = False
    backend = keyboard.actions.MacBackend()
    layout: dict[str, tuple[int, int]] = {}

    served = _from_worker(keyboard, lambda: layout.update(backend._layout()))

    assert served == 0
    assert layout["c"] == (8, 0)
    assert keyboard.reads
    assert not any(keyboard.reads), "the read went to the main thread although no loop runs"


def test_shortcut_key_outside_the_table_is_looked_up_on_the_main_thread(
    keyboard: SimpleNamespace,
) -> None:
    _from_worker(keyboard, lambda: keyboard.hotkeys.key_state("c"))

    assert keyboard.reads
    assert all(keyboard.reads), "keyboard layout was read off the main thread"


def test_key_state_of_a_fixed_key_does_not_wait_for_the_main_thread(
    keyboard: SimpleNamespace,
) -> None:
    assert _from_worker(keyboard, lambda: keyboard.hotkeys.key_state("enter")) == 0
    assert keyboard.reads == []
