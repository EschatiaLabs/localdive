"""Every kind of input on a real window, with the backend that localdive chooses here.

CI runs this on X11 under Xvfb. In a GNOME or KDE session on Wayland the same command goes through
the RemoteDesktop portal, and the desktop asks for consent once:

    uv run pytest tests/integration -q
"""

import os
import sys
import time
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from localdive.actions.input import PynputActuator

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        sys.platform != "linux" or not os.environ.get("DISPLAY"),
        reason="requires an X11 display",
    ),
]


class Form:
    """A window with a text field and an area that notes what the mouse does."""

    def __init__(self, tkinter: Any) -> None:
        self.events: list[tuple[Any, ...]] = []
        self.root = tkinter.Tk()
        self.root.title("localdive integration")
        self.root.geometry("500x400+100+100")
        self.root.attributes("-topmost", True)
        self.field = tkinter.Entry(self.root, width=40)
        self.field.pack(pady=10)
        self.area = tkinter.Frame(self.root, width=460, height=300, background="white")
        self.area.pack()
        for name in ("Button-1", "Double-Button-1", "ButtonRelease-1", "B1-Motion", "Button-3"):
            self.area.bind(f"<{name}>", lambda event, name=name: self.note(name, event))
        # X11 sends one step of the wheel as one press of button 4 or 5. Tk 9 makes a MouseWheel
        # event of it, Tk 8 passes the button on.
        self.area.bind("<Button-4>", lambda event: self.note("wheel up", event))
        self.area.bind("<Button-5>", lambda event: self.note("wheel down", event))
        self.area.bind(
            "<MouseWheel>",
            lambda event: self.note("wheel up" if event.delta > 0 else "wheel down", event),
        )
        self.root.update()
        self.root.focus_force()
        # A desktop with a window manager gives no clicks to a window that is still opening.
        self.settle(seconds=0.5)

    def note(self, name: str, event: Any) -> None:
        self.events.append((name, event.x_root, event.y_root))

    def names(self) -> list[str]:
        return [event[0] for event in self.events]

    def middle(self, widget: Any) -> tuple[int, int]:
        x = widget.winfo_rootx() + widget.winfo_width() // 2
        return x, widget.winfo_rooty() + widget.winfo_height() // 2

    def settle(self, done: Callable[[], bool] = lambda: False, seconds: float = 0.3) -> None:
        """Let the window work until done, or for the given time when nothing tells the end."""
        deadline = time.monotonic() + seconds
        while not done() and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.01)


@pytest.fixture
def form(actuator: PynputActuator) -> Iterator[Form]:
    form = Form(pytest.importorskip("tkinter"))
    try:
        yield form
    finally:
        form.root.destroy()


def test_double_click(actuator: PynputActuator, form: Form) -> None:
    place = form.middle(form.area)
    actuator.click(*place, double=True)
    form.settle(lambda: form.names().count("ButtonRelease-1") == 2, 3)
    assert ("Double-Button-1", *place) in form.events


def test_right_click(actuator: PynputActuator, form: Form) -> None:
    place = form.middle(form.area)
    actuator.right_click(*place)
    form.settle(lambda: "Button-3" in form.names(), 3)
    assert ("Button-3", *place) in form.events


def test_drag(actuator: PynputActuator, form: Form) -> None:
    x, y = form.middle(form.area)
    start, end = (x - 100, y - 50), (x + 100, y + 50)
    actuator.drag(start, end)
    form.settle(lambda: "ButtonRelease-1" in form.names(), 3)
    assert form.events[0] == ("Button-1", *start)
    assert form.events[-1] == ("ButtonRelease-1", *end)
    # Tk joins the moves that wait in its queue, so their number tells nothing.
    assert "B1-Motion" in form.names()


def test_type_and_shortcuts(actuator: PynputActuator, form: Form) -> None:
    text = "Hello, World! 0123 (a_b) [c] {d} ~ @ # % & * = + ? / \\ | ; : ' \" < >"
    actuator.click(*form.middle(form.field))
    form.settle()
    actuator.type_text(text)
    form.settle(lambda: form.field.get() == text, 3)
    assert form.field.get() == text

    actuator.press_keys(["home"])
    actuator.press_keys(["shift+end"])
    actuator.press_keys(["backspace"])
    form.settle(lambda: form.field.get() == "", 3)
    assert form.field.get() == ""


@pytest.mark.parametrize("direction", ["up", "down"])
def test_scroll(actuator: PynputActuator, form: Form, direction: str) -> None:
    place = form.middle(form.area)
    actuator.scroll(direction, 3, *place)
    form.settle(lambda: len(form.events) >= 3, 3)
    form.settle()
    assert form.events == [(f"wheel {direction}", *place)] * 3
