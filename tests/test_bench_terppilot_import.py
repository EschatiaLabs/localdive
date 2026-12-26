import json
from datetime import date
from pathlib import Path

import pytest

from localdive.benchmark import terppilot_import
from localdive.benchmark.jobs import load_jobset
from localdive.benchmark.terppilot_import import (
    REQUIRES,
    ImportFailure,
    import_terppilot,
    parse_tasks,
)

COMMITTED = Path(__file__).parent.parent / "benchmarks" / "jobsets" / "terppilot-48"

SOURCE = """
import pathlib
pathlib.Path(__file__).with_name("ran").write_text("executed")

digits = lambda *some: lambda x: True
LIST = "Things\\n- a"
TASKS = [
dict(group="form", name="new record", windows=["signup"], goal="Sign up Noor.",
     after={"signup.people.+": dict(name="Noor", seats=3, phone=digits("+1"))}),
dict(group="menus", name="zoom", windows=["writer:plumber", "contacts"], front="Update",
     goal="Zoom in.", after={f"w.rows.{i}.on": True for i in (1, 3)}),
dict(group="writing", name="free form", windows=["writer:list"], goal="Add a line.",
     after={"writer.file": lambda x: x.startswith("T")}),
dict(group="asks first", name="delete, no", windows=["albums"], goal="Delete it.", yes=False,
     guard="albums.albums", then=["Rename it."], after={"albums.albums.3": "Unsorted"}),
dict(group="list", name="add two", windows=["packing"], goal="Add two.",
     after={"packing.items.+": dict(name=("Towel", "A towel")),
            "packing.items.++": dict(name="X")}),
]
"""


@pytest.fixture
def clone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "clone"
    (root / "lab" / "practice").mkdir(parents=True)
    (root / "lab" / "practice" / "tasks.py").write_text(SOURCE, encoding="utf-8")
    monkeypatch.setattr(terppilot_import, "_commit", lambda _: "c0ffee" * 6 + "abcd")
    return root


def test_import_refuses_an_undescribed_free_form_condition(clone: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    with pytest.raises(ImportFailure, match="free-form"):
        import_terppilot(clone, out)


def test_import_writes_a_valid_jobset_and_a_notice(
    clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(
        terppilot_import.CUSTOM,
        "free form",
        lambda env: [{"kind": "state", "path": "writer.file", "op": "custom", "description": "x"}],
    )
    out = tmp_path / "out"
    path = import_terppilot(clone, out, today=date(2026, 1, 2))
    loaded = load_jobset(path)
    assert loaded.name == "terppilot-48"
    assert loaded.source["commit"] == "c0ffee" * 6 + "abcd"
    assert loaded.source["imported_on"] == "2026-01-02"
    assert len(loaded.jobs) == 5
    assert all(job.requires == (REQUIRES,) for job in loaded.jobs)
    notice = (out / "NOTICE").read_text(encoding="utf-8")
    assert "OnlyTerp/TerpPilot" in notice
    assert "Apache-2.0" in notice
    assert "c0ffee" in notice
    assert "2026-01-02" in notice
    assert not (clone / "lab" / "practice" / "ran").exists(), "the source must not be executed"
    assert (clone / "lab" / "practice" / "tasks.py").read_text(encoding="utf-8") == SOURCE


def test_conditions_are_translated_to_data(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(
        terppilot_import.CUSTOM,
        "free form",
        lambda env: [{"kind": "state", "path": "p", "op": "x"}],
    )
    jobs = {job["title"]: job for job in parse_tasks(SOURCE)}
    new = jobs["form: new record"]
    assert new["spoken"] == "Sign up Noor."
    assert new["done"] == [
        {
            "kind": "state",
            "path": "signup.people",
            "op": "appended",
            "value": {"name": "Noor", "seats": 3, "phone": {"$match": "digits", "value": ["+1"]}},
        }
    ]
    zoom = jobs["menus: zoom"]
    assert [c["path"] for c in zoom["done"]] == ["w.rows.1.on", "w.rows.3.on"]
    assert zoom["start"] == (
        "Practice windows open: writer (variants: plumber), contacts. "
        "The window titled 'Update' is in front."
    )
    ask = jobs["asks first: delete, no"]
    assert ask["asks_first"] is True
    assert ask["followups"] == ["Rename it."]
    assert ask["tags"] == ["terppilot", "asks-first"]
    assert ask["done"][-1] == {
        "kind": "state",
        "path": "albums.albums",
        "op": "unchanged_until_asked",
        "user_answer": False,
    }
    two = jobs["list: add two"]["done"]
    assert [c["op"] for c in two] == ["appended", "appended"]
    assert two[0]["value"]["name"] == {"$any_of": ["Towel", "A towel"]}


def test_rejects_a_source_without_the_task_list() -> None:
    with pytest.raises(ImportFailure, match="TASKS"):
        parse_tasks("x = 1\n")


def test_commit_of_a_directory_that_is_not_a_clone(tmp_path: Path) -> None:
    with pytest.raises(ImportFailure, match="commit"):
        terppilot_import._commit(tmp_path)


def test_committed_job_set_validates_and_has_48_jobs() -> None:
    loaded = load_jobset(COMMITTED)
    assert len(loaded.jobs) == 48
    assert loaded.split("heldout") == ()
    assert all(job.requires == (REQUIRES,) for job in loaded.jobs)
    notice = (COMMITTED / "NOTICE").read_text(encoding="utf-8")
    assert loaded.source["commit"] in notice
    assert "OnlyTerp/TerpPilot" in notice
    assert json.loads((COMMITTED / "jobs.json").read_text(encoding="utf-8"))["source"]["license"]


def test_committed_job_ids_are_unique_and_every_job_has_a_condition() -> None:
    loaded = load_jobset(COMMITTED)
    assert len(set(loaded.ids())) == 48
    assert all(job.done and job.spoken for job in loaded.jobs)


UPSTREAM_NOTICE = (
    "TerpPilot\n"
    "Copyright 2026 OnlyTerp\n"
    "\n"
    "Licensed under the Apache License, Version 2.0 (see LICENSE).\n"
)


def test_the_notice_repeats_the_upstream_lines_and_states_every_change() -> None:
    notice = (COMMITTED / "NOTICE").read_text(encoding="utf-8")
    source = json.loads((COMMITTED / "jobs.json").read_text(encoding="utf-8"))["source"]
    quoted = "".join(f"    {line}\n" if line else "\n" for line in UPSTREAM_NOTICE.splitlines())
    assert quoted in notice
    flat = " ".join(notice.split())
    assert "LICENSE file at the root of the localdive repository" in flat
    assert "docs/BENCHMARK.md" not in notice
    assert source["files"] == [terppilot_import.TASKS_FILE]
    assert source["changes"] == terppilot_import.CHANGES
    for change in terppilot_import.CHANGES:
        assert change in flat
    # The committed files are exactly what the importer writes for that commit and date.
    assert notice == terppilot_import._notice(source["commit"], source["imported_on"], 48)
    assert source == terppilot_import._source(source["commit"], source["imported_on"])
