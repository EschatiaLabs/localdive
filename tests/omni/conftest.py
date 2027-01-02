from functools import partial
from importlib.util import find_spec
from pathlib import Path

import pytest

collect_ignore = []

# websockets comes with localdive[omni], so a plain install has none. The fake server needs it.
if find_spec("websockets") is None:
    collect_ignore += ["test_omni_client.py", "test_omni_cli.py", "test_omni_engine.py"]


@pytest.fixture(autouse=True)
def _omni_data_of_the_test(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The reference voices land in the folder of the test, never in the one of the user."""

    def folder(appname: str, *_: object, **__: object) -> str:
        return str(tmp_path / "home" / "data" / appname)

    monkeypatch.setattr("localdive.omni.units.user_data_dir", partial(folder))
