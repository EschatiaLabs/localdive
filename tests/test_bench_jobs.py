import copy
import hashlib
import json
from pathlib import Path

import pytest

from localdive.benchmark.jobs import JobSetError, load_jobset

JOB = {
    "id": "open-notes",
    "title": "Open the notes app",
    "spoken": "Open notes.",
    "tags": ["launch"],
    "start": "Desktop with no windows open.",
    "done": [{"kind": "window_title_contains", "text": "Notes"}],
    "split": "practice",
}
HELD = {
    **JOB,
    "id": "name-file",
    "split": "heldout",
    "done": [{"kind": "file_exists", "path": "a"}],
}


def jobset(**changes: object) -> dict[str, object]:
    data: dict[str, object] = {
        "schema_version": 1,
        "name": "sample",
        "version": "1",
        "jobs": [copy.deepcopy(JOB), copy.deepcopy(HELD)],
    }
    data.update(changes)
    return data


def write(path: Path, data: object) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_loads_a_valid_set_and_records_the_file_checksum(tmp_path: Path) -> None:
    path = write(tmp_path / "jobs.json", jobset())
    loaded = load_jobset(path)
    assert loaded.ids() == ["open-notes", "name-file"]
    assert loaded.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
    assert [job.id for job in loaded.split("heldout")] == ["name-file"]
    assert [job.id for job in loaded.split("practice")] == ["open-notes"]


def test_loads_from_a_directory(tmp_path: Path) -> None:
    write(tmp_path / "jobs.json", jobset())
    assert load_jobset(tmp_path).name == "sample"


def test_moving_a_job_between_splits_changes_the_checksum(tmp_path: Path) -> None:
    first = load_jobset(write(tmp_path / "a.json", jobset()))
    swapped = jobset()
    swapped["jobs"][1]["split"] = "practice"  # type: ignore[index]
    second = load_jobset(write(tmp_path / "b.json", swapped))
    assert first.sha256 != second.sha256


def test_optional_fields_round_trip(tmp_path: Path) -> None:
    data = jobset()
    data["jobs"][0].update(  # type: ignore[index]
        requires=["practice-windows"], followups=["Then close it."], asks_first=True
    )
    job = load_jobset(write(tmp_path / "jobs.json", data)).jobs[0]
    assert job.requires == ("practice-windows",)
    assert job.followups == ("Then close it.",)
    assert job.asks_first is True


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda d: d.update(schema_version=2), "schema_version"),
        (lambda d: d.update(schema_version=True), "schema_version"),
        (lambda d: d.update(name=""), "'name'"),
        (lambda d: d.update(jobs=[]), "'jobs'"),
        (lambda d: d["jobs"][0].update(split="train"), "'split'"),
        (lambda d: d["jobs"][0].pop("spoken"), "'spoken'"),
        (lambda d: d["jobs"][0].update(tags="launch"), "'tags'"),
        (lambda d: d["jobs"][0].update(done=[]), "'done'"),
        (lambda d: d["jobs"][0].update(done=[{"kind": "telepathy"}]), "unknown kind"),
        (lambda d: d["jobs"][0].update(done=[{"kind": "file_exists"}]), "'path'"),
        (lambda d: d["jobs"][0].update(asks_first="yes"), "'asks_first'"),
        (lambda d: d["jobs"][1].update(id="open-notes"), "Duplicate job id"),
    ],
)
def test_rejects_a_malformed_set(tmp_path: Path, mutate, message: str) -> None:  # type: ignore[no-untyped-def]
    data = jobset()
    mutate(data)
    with pytest.raises(JobSetError, match=message):
        load_jobset(write(tmp_path / "jobs.json", data))


def test_rejects_missing_and_non_json_files(tmp_path: Path) -> None:
    with pytest.raises(JobSetError, match="Could not read"):
        load_jobset(tmp_path / "nope.json")
    broken = tmp_path / "broken.json"
    broken.write_text("{", encoding="utf-8")
    with pytest.raises(JobSetError, match="not valid JSON"):
        load_jobset(broken)
    write(tmp_path / "list.json", [])
    with pytest.raises(JobSetError, match="JSON object"):
        load_jobset(tmp_path / "list.json")


def test_a_state_condition_needs_a_known_op(tmp_path: Path) -> None:
    job = {**JOB, "done": [{"kind": "state", "path": "notes.text", "op": "equals", "value": "x"}]}
    assert load_jobset(write(tmp_path / "ok.json", jobset(jobs=[job]))).jobs[0].done
    job["done"] = [{"kind": "state", "path": "notes.text", "op": "equal", "value": "x"}]
    with pytest.raises(JobSetError, match="unknown op 'equal'"):
        load_jobset(write(tmp_path / "bad.json", jobset(jobs=[job])))
