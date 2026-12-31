import pytest

pytest.importorskip("PySide6")

from localdive import config as config_module
from localdive.overlay import theme


@pytest.fixture
def square():
    theme.set_square_corners(True)
    yield
    theme.set_square_corners(False)


def test_rounded_is_the_default(tmp_path):
    assert config_module.load_config(tmp_path / "config.toml")["square_corners"] is False
    assert theme.corner(theme.CARD_RADIUS) == theme.CARD_RADIUS
    assert theme.stylesheet("border-radius: 8px;") == "border-radius: 8px;"


def test_square_corners_zero_painted_and_styled_radii(square):
    assert theme.corner(theme.PILL_RADIUS) == 0
    qss = "a { border-radius: 8px; } b { border-top-left-radius: 6px } c { padding: 2px; }"
    assert theme.stylesheet(qss) == (
        "a { border-radius: 0px; } b { border-top-left-radius: 0px} c { padding: 2px; }"
    )


def test_setting_is_saved(tmp_path):
    path = tmp_path / "config.toml"
    config = config_module.load_config(path)
    config["square_corners"] = True
    config_module.save_config(config, path)
    assert config_module.load_config(path)["square_corners"] is True
