from collections.abc import Iterator

import pytest

from localdive.actions.input import PynputActuator


@pytest.fixture(scope="session")
def actuator() -> Iterator[PynputActuator]:
    """The mouse and the keyboard that localdive chooses here. One for all tests: on Wayland the
    desktop asks for consent once per session of the portal."""
    actuator = PynputActuator()
    # Before a test opens its window, as the dialog of the desktop takes the focus.
    actuator.prepare()
    yield actuator
    if (close := getattr(actuator.backend, "close", None)) is not None:
        close()
