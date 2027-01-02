from functools import partial
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _omni_data_of_the_test(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The reference voices land in the folder of the test, never in the one of the user."""

    def folder(appname: str, *_: object, **__: object) -> str:
        return str(tmp_path / "home" / "data" / appname)

    monkeypatch.setattr("localdive.omni.units.user_data_dir", partial(folder))
