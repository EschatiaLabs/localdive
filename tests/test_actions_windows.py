"""Pointer moves on Windows: SendInput first, the plain position as the fallback."""

import ctypes
import enum
import sys
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from localdive.actions import input as input_module


class FakeKey(enum.Enum):
    shift = 1


class FakeKeyCode:
    @staticmethod
    def from_char(character: str) -> tuple[str, str]:
        return ("character", character)


class FakeMouse:
    """Records every place the plain position setter was sent to."""

    def __init__(self) -> None:
        self.moved: list[tuple[int, int]] = []
        self.where = (0, 0)

    @property
    def position(self) -> tuple[int, int]:
        return self.where

    @position.setter
    def position(self, value: tuple[int, int]) -> None:
        self.where = value
        self.moved.append((round(value[0]), round(value[1])))


def fake_backend(monkeypatch: pytest.MonkeyPatch, mouse: FakeMouse) -> input_module.PynputBackend:
    package = ModuleType("pynput")
    package.keyboard = ModuleType("pynput.keyboard")
    package.keyboard.Key = FakeKey
    package.keyboard.KeyCode = FakeKeyCode
    package.keyboard.Controller = SimpleNamespace
    package.mouse = ModuleType("pynput.mouse")
    package.mouse.Button = enum.IntEnum("Button", {"left": 0, "middle": 1, "right": 2})
    package.mouse.Controller = lambda: mouse
    for name, module in (
        ("pynput", package),
        ("pynput.keyboard", package.keyboard),
        ("pynput.mouse", package.mouse),
    ):
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(input_module, "_x11_keyboard", lambda: None)
    return input_module.PynputBackend()


def fake_windll(
    monkeypatch: pytest.MonkeyPatch,
    sent: int,
    events: list,
    metrics: tuple[int, ...] = (0, 0, 2561, 1081),
) -> None:
    left, top, width, height = metrics

    def get_system_metrics(index: int) -> int:
        return (left, top, width, height)[index - 76]

    def send_input(count: int, pointer: Any, size: int) -> int:
        # The event dies with _send_move, so keep the fields it carried, not the memory.
        event = ctypes.cast(pointer, ctypes.POINTER(input_module._InputEvent)).contents
        events.append((event.type, event.mi.dx, event.mi.dy, event.mi.dwFlags))
        return sent

    user32 = SimpleNamespace(GetSystemMetrics=get_system_metrics, SendInput=send_input)
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(user32=user32), raising=False)


def test_the_move_travels_the_whole_virtual_desktop(monkeypatch: pytest.MonkeyPatch) -> None:
    events: list = []
    fake_windll(monkeypatch, sent=1, events=events, metrics=(-1280, 0, 2561, 1081))

    assert input_module._send_move(640, 270) is True

    (kind, dx, dy, flags) = events[0]
    assert kind == 0
    assert flags == 0x0001 | 0x8000 | 0x4000
    assert dx == round((640 - -1280) * 65535 / 2560)
    assert dy == round((270 - 0) * 65535 / 1080)


def test_a_move_the_desktop_refuses_is_false(monkeypatch: pytest.MonkeyPatch) -> None:
    events: list = []
    fake_windll(monkeypatch, sent=0, events=events)

    assert input_module._send_move(640, 270) is False


def test_a_desktop_too_small_to_scale_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    events: list = []
    fake_windll(monkeypatch, sent=1, events=events, metrics=(0, 0, 1, 1))

    assert input_module._send_move(640, 270) is False
    assert events == []


def test_without_windows_there_is_no_input_queue(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(ctypes, "windll", raising=False)

    assert input_module._send_move(640, 270) is False


def test_on_windows_the_move_goes_first_through_the_input_queue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mouse = FakeMouse()
    backend = fake_backend(monkeypatch, mouse)
    monkeypatch.setattr(sys, "platform", "win32")

    def send(x: int, y: int) -> bool:
        mouse.where = (x, y)
        return True

    monkeypatch.setattr(input_module, "_send_move", send)
    backend.move_to(640, 270)

    assert mouse.moved == []


def test_the_plain_position_takes_over_when_the_queue_says_no(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mouse = FakeMouse()
    backend = fake_backend(monkeypatch, mouse)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(input_module, "_send_move", lambda x, y: False)

    backend.move_to(640, 270)

    assert mouse.moved == [(640, 270)]


def test_a_move_the_queue_misplaces_goes_through_the_plain_position(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mouse = FakeMouse()
    backend = fake_backend(monkeypatch, mouse)
    monkeypatch.setattr(sys, "platform", "win32")

    def send(x: int, y: int) -> bool:
        mouse.where = (99, 99)
        return True

    monkeypatch.setattr(input_module, "_send_move", send)
    backend.move_to(640, 270)

    assert mouse.moved == [(640, 270)]


def test_elsewhere_the_pointer_moves_the_plain_way(monkeypatch: pytest.MonkeyPatch) -> None:
    mouse = FakeMouse()
    backend = fake_backend(monkeypatch, mouse)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(input_module, "_send_move", lambda x, y: pytest.fail("not on Windows"))

    backend.move_to(640, 270)

    assert mouse.moved == [(640, 270)]
