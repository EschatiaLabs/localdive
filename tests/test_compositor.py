import pytest

from localdive.overlay.compositor import _screen_number, x11_compositor_running


@pytest.mark.parametrize(
    ("display", "screen"),
    [(":0", 0), (":99", 0), (":0.1", 1), ("host.example:10.2", 2), ("", 0), ("nonsense", 0)],
)
def test_screen_number_parses_display(display: str, screen: int) -> None:
    assert _screen_number(display) == screen


def test_compositor_unknown_without_display(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DISPLAY", raising=False)
    assert x11_compositor_running() is None
    assert x11_compositor_running("") is None
