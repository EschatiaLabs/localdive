import copy
import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from localdive.benchmark.records import (
    RecordError,
    checksum,
    detect_hardware,
    make_record,
    percentile,
    summarize,
    verify,
    write_record,
)
from localdive.cli import app

HARDWARE = {
    "os": "TestOS 1",
    "cpu": "Test CPU",
    "ram_gb": 16.0,
    "gpu": "Test GPU",
    "vram_gb": 8.0,
    "display_width": 1920,
    "display_height": 1080,
    "display_scale": 1.0,
    "refresh_hz": 60.0,
}
SOFTWARE = {
    "localdive_version": "0.0.0",
    "localdive_commit": "abc1234",
    "models": [{"role": "brain", "name": "fake-model", "quantization": "q4"}],
    "runtime": {"name": "fake-runtime", "version": "1.0"},
    "brain_provider": "fake",
}
SETTINGS = {"seed": 7, "planner_mode": "decision", "flags": {}}


def jobs() -> list[dict[str, Any]]:
    return [
        {"id": "a", "split": "practice", "outcome": "pass", "timings_ms": {"total": 100.0}},
        {"id": "b", "split": "practice", "outcome": "fail", "timings_ms": {"total": 300.0}},
        {
            "id": "c",
            "split": "heldout",
            "outcome": "claimed_done_but_wrong",
            "timings_ms": {"total": 200.0},
        },
        {"id": "d", "split": "heldout", "outcome": "pass", "timings_ms": {"total": 400.0}},
    ]


def one_job(**fields: Any) -> list[dict[str, Any]]:
    job = {"id": "a", "split": "practice", "outcome": "pass", "timings_ms": {}}
    return [{**job, **fields}]


def record(**changes: Any) -> dict[str, Any]:
    args: dict[str, Any] = {
        "benchmark": "fake",
        "benchmark_version": "1",
        "jobset_sha256": "f" * 64,
        "jobs": jobs(),
        "hardware": copy.deepcopy(HARDWARE),
        "software": copy.deepcopy(SOFTWARE),
        "settings": copy.deepcopy(SETTINGS),
        "started_at": "2026-01-01T10:00:00+00:00",
        "ended_at": "2026-01-01T10:05:00+00:00",
    }
    args.update(changes)
    return make_record(**args)


def written(tmp_path: Path, **changes: Any) -> Path:
    path = tmp_path / "record.json"
    write_record(path, record(**changes))
    return path


def test_a_written_record_verifies(tmp_path: Path) -> None:
    path = written(tmp_path)
    loaded = verify(path)
    assert loaded["sha256"] == checksum(loaded)
    assert loaded["job_ids"] == ["a", "b", "c", "d"]
    assert path.read_text(encoding="utf-8").index('"sha256"') > path.read_text().index('"ended_at"')


def test_changing_an_outcome_after_writing_fails_verification(tmp_path: Path) -> None:
    path = written(tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["jobs"][1]["outcome"] = "pass"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(RecordError, match="Checksum mismatch"):
        verify(path)


def test_the_checksum_ignores_formatting_and_key_order(tmp_path: Path) -> None:
    path = written(tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(dict(reversed(list(data.items())))), encoding="utf-8")
    assert verify(path)["sha256"] == data["sha256"]


def test_a_missing_checksum_fails(tmp_path: Path) -> None:
    path = written(tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["sha256"]
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(RecordError, match="no sha256"):
        verify(path)


def test_write_refuses_a_record_edited_after_sealing(tmp_path: Path) -> None:
    sealed = record()
    sealed["jobs"][0]["outcome"] = "fail"
    with pytest.raises(RecordError, match="Checksum mismatch"):
        write_record(tmp_path / "x.json", sealed)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"hardware": {**HARDWARE, "refresh_hz": None}}, "refresh_hz"),
        ({"hardware": {k: v for k, v in HARDWARE.items() if k != "ram_gb"}}, "ram_gb"),
        ({"software": {**SOFTWARE, "models": [{"role": "brain", "name": "m"}]}}, "quantization"),
        ({"software": {**SOFTWARE, "runtime": {"name": "r"}}}, "runtime"),
        ({"software": {k: v for k, v in SOFTWARE.items() if k != "brain_provider"}}, "brain_prov"),
        ({"settings": {"seed": 1}}, "planner_mode"),
        ({"jobs": one_job(split="train")}, "split"),
        ({"jobs": one_job(outcome="ok")}, "outcome"),
        ({"jobs": one_job(timings_ms={"t": "x"})}, "timings_ms"),
        ({"started_at": "yesterday"}, "started_at"),
        ({"started_at": "2026-01-01T10:00:00"}, "time zone"),
        ({"ended_at": "2026-01-01T09:00:00+00:00"}, "earlier"),
        ({"counts": {"hits": 1.5}}, "counts"),
        ({"measurements": {"x": ["a"]}}, "measurements"),
    ],
)
def test_make_record_rejects_incomplete_data(changes: dict[str, Any], message: str) -> None:
    with pytest.raises(RecordError, match=message):
        record(**changes)


def test_gpu_and_vram_may_be_null_for_a_machine_without_a_gpu() -> None:
    sealed = record(hardware={**HARDWARE, "gpu": None, "vram_gb": None})
    assert sealed["hardware"]["gpu"] is None


def test_verify_reports_unreadable_files(tmp_path: Path) -> None:
    with pytest.raises(RecordError, match="Could not read"):
        verify(tmp_path / "missing.json")
    bad = tmp_path / "bad.json"
    bad.write_text("not json", encoding="utf-8")
    with pytest.raises(RecordError, match="not valid JSON"):
        verify(bad)
    bad.write_text("[]", encoding="utf-8")
    with pytest.raises(RecordError, match="top level"):
        verify(bad)


def test_percentile_interpolates() -> None:
    assert percentile([10.0], 0.9) == 10.0
    assert percentile([1.0, 2.0, 3.0, 4.0], 0.5) == 2.5
    assert percentile([0.0, 100.0], 0.9) == pytest.approx(90.0)
    with pytest.raises(ValueError):
        percentile([], 0.5)


def test_summary_separates_heldout_from_practice() -> None:
    text = summarize([record()])
    rows = {
        line.split()[0]: line.split()
        for line in text.splitlines()
        if line.startswith(("heldout", "practice"))
    }
    # Split, jobs, pass, fail, false done.
    assert rows["heldout"][1:5] == ["2", "1", "0", "1"]
    assert rows["practice"][1:5] == ["2", "1", "1", "0"]
    assert "total" in text
    held_timing = next(
        line.split() for line in text.splitlines() if line.startswith("total") and "heldout" in line
    )
    # Count, p50, p90 over 200 and 400.
    assert held_timing[2:5] == ["2", "300.0", "380.0"]


def test_summary_covers_measurements_counts_and_mixed_sets() -> None:
    first = record(jobs=[], measurements={"reaction_ms": [100.0, 200.0, 300.0]}, counts={"hits": 3})
    second = record(
        jobs=[], jobset_sha256=None, measurements={"reaction_ms": [400.0]}, counts={"hits": 1}
    )
    text = summarize([first, second], allow_mixed=True)
    assert "Warning: the records come from different" in text
    assert "hits: 4" in text
    assert "reaction_ms" in text
    assert summarize([]) == "No records."


def test_detect_hardware_reports_what_it_can(monkeypatch: pytest.MonkeyPatch) -> None:
    # Fixed platform values: some runners report an empty processor and machine string.
    monkeypatch.setattr("platform.system", lambda: "TestOS")
    monkeypatch.setattr("platform.release", lambda: "1")
    monkeypatch.setattr("platform.version", lambda: "2")
    monkeypatch.setattr("platform.processor", lambda: "")
    monkeypatch.setattr("platform.machine", lambda: "")
    monkeypatch.delenv("PROCESSOR_IDENTIFIER", raising=False)
    found = detect_hardware()
    assert found["os"] == "TestOS 1 2"
    assert found["cpu"] == "unknown"
    assert set(found) <= {"os", "cpu", "ram_gb"}


def test_cli_verify_accepts_a_record_and_rejects_a_tampered_copy(tmp_path: Path) -> None:
    path = written(tmp_path)
    runner = CliRunner()
    good = runner.invoke(app, ["bench", "verify", str(path)])
    assert good.exit_code == 0
    assert "OK" in good.output
    data = json.loads(path.read_text(encoding="utf-8"))
    data["jobs"][1]["outcome"] = "pass"
    tampered = tmp_path / "tampered.json"
    tampered.write_text(json.dumps(data), encoding="utf-8")
    bad = runner.invoke(app, ["bench", "verify", str(tampered)])
    assert bad.exit_code == 1
    assert "Checksum mismatch" in bad.output


def test_cli_summarize_prints_the_table_and_refuses_a_tampered_record(tmp_path: Path) -> None:
    path = written(tmp_path)
    runner = CliRunner()
    result = runner.invoke(app, ["bench", "summarize", str(path)])
    assert result.exit_code == 0
    assert "heldout" in result.output
    data = json.loads(path.read_text(encoding="utf-8"))
    data["jobs"][0]["outcome"] = "fail"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert runner.invoke(app, ["bench", "summarize", str(path)]).exit_code == 1


def resealed_edit(tmp_path: Path) -> tuple[Path, str]:
    """A record whose outcome was edited and whose checksum was recomputed afterwards."""
    path = written(tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    original = data["sha256"]
    data["jobs"][1]["outcome"] = "pass"
    data["sha256"] = checksum(data)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path, original


def test_a_resealed_edit_passes_the_checksum_because_it_is_not_a_signature(
    tmp_path: Path,
) -> None:
    path, original = resealed_edit(tmp_path)
    assert verify(path)["sha256"] != original


def test_verify_against_a_published_checksum_catches_a_resealed_edit(tmp_path: Path) -> None:
    path, original = resealed_edit(tmp_path)
    with pytest.raises(RecordError, match="published"):
        verify(path, expect=original)
    runner = CliRunner()
    bad = runner.invoke(app, ["bench", "verify", "--expect", original, str(path)])
    assert bad.exit_code == 1
    (tmp_path / "good").mkdir()
    good_path = written(tmp_path / "good")
    good_sha = json.loads(good_path.read_text(encoding="utf-8"))["sha256"]
    good = runner.invoke(app, ["bench", "verify", "--expect", good_sha.upper(), str(good_path)])
    assert good.exit_code == 0, good.output


def test_docs_do_not_claim_the_checksum_proves_a_record_was_not_edited() -> None:
    root = Path(__file__).parent.parent
    texts = [
        (root / "docs" / "benchmark.md").read_text(encoding="utf-8"),
        (root / "src" / "localdive" / "benchmark" / "records.py").read_text(encoding="utf-8"),
    ]
    for text in texts:
        assert "was not edited after it was written" not in text
        assert "anyone can recompute" in text.lower()


def _set(path: list[Any], value: Any) -> Any:
    def mutate(data: dict[str, Any]) -> None:
        target: Any = data
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value

    return mutate


def _duplicate_first_job(data: dict[str, Any]) -> None:
    data["jobs"][1]["id"] = "a"
    data["job_ids"][1] = "a"


def _empty(data: dict[str, Any]) -> None:
    data["jobs"], data["job_ids"], data["measurements"] = [], [], {}


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (_duplicate_first_job, "more than once"),
        (_set(["benchmark", "jobset_sha256"], "not-hex"), "jobset_sha256"),
        (_set(["benchmark", "jobset_sha256"], "F" * 64), "jobset_sha256"),
        (_set(["benchmark", "jobset_sha256"], None), "jobset_sha256"),
        (_set(["jobs", 0, "timings_ms", "total"], -1.0), "0 or more"),
        (_set(["measurements"], {"x": [-5.0]}), "0 or more"),
        (_set(["counts"], {"hits": -1}), "0 or more"),
        (_set(["extra"], 1), "unknown field"),
        (_set(["benchmark", "extra"], 1), "unknown field"),
        (_set(["jobs", 0, "extra"], 1), "unknown field"),
        (_set(["hardware", "extra"], 1), "unknown field"),
        (_set(["software", "extra"], 1), "unknown field"),
        (_set(["software", "localdive_version"], None), "localdive_version"),
        (_set(["software", "models", 0, "extra"], 1), "unknown field"),
        (_set(["software", "runtime", "extra"], 1), "unknown field"),
        (_set(["settings", "extra"], 1), "unknown field"),
        (_set(["settings", "seed"], True), "settings.seed"),
        (_set(["settings", "planner_mode"], None), "planner_mode"),
        (_empty, "no jobs and no measurements"),
        (_set(["schema_version"], True), "schema_version"),
        (_set(["schema_version"], 1.0), "schema_version"),
        (_set(["hardware", "ram_gb"], "16"), "ram_gb"),
        (_set(["hardware", "refresh_hz"], True), "refresh_hz"),
        (_set(["hardware", "cpu"], 5), "cpu"),
        (_set(["settings", "flags"], []), "flags"),
    ],
)
def test_verify_rejects_a_resealed_record_with_bad_content(
    tmp_path: Path, mutate: Any, message: str
) -> None:
    path = written(tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    mutate(data)
    data["sha256"] = checksum(data)
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(RecordError, match=message):
        verify(path)


def test_verify_rejects_a_duplicate_json_key(tmp_path: Path) -> None:
    path = written(tmp_path)
    text = path.read_text(encoding="utf-8")
    # A second "ended_at" would win in json.loads and replace the sealed value unseen.
    path.write_text(text.replace('"ended_at"', '"ended_at": "x", "ended_at"', 1), encoding="utf-8")
    with pytest.raises(RecordError, match="more than once"):
        verify(path)


def test_a_record_without_jobs_but_with_measurements_may_omit_the_job_set() -> None:
    sealed = record(jobs=[], jobset_sha256=None, measurements={"reaction_ms": [1.0]})
    assert sealed["benchmark"]["jobset_sha256"] is None


def jobset_dir(tmp_path: Path, splits: dict[str, str]) -> tuple[Path, str]:
    """A job set file with the given id to split mapping. Returns its directory and sha256."""
    import hashlib

    folder = tmp_path / "set"
    folder.mkdir()
    entries = [
        {
            "id": job_id,
            "title": job_id,
            "spoken": "do it",
            "tags": [],
            "start": "start",
            "done": [{"kind": "file_exists", "path": "x"}],
            "split": split,
        }
        for job_id, split in splits.items()
    ]
    data = {"schema_version": 1, "name": "fake", "version": "1", "jobs": entries}
    raw = json.dumps(data).encode("utf-8")
    (folder / "jobs.json").write_bytes(raw)
    return folder, hashlib.sha256(raw).hexdigest()


MATCHING = {"a": "practice", "b": "practice", "c": "heldout", "d": "heldout"}


def test_verify_against_the_job_set_accepts_matching_splits(tmp_path: Path) -> None:
    from localdive.benchmark.jobs import load_jobset

    folder, sha = jobset_dir(tmp_path, MATCHING)
    path = written(tmp_path, jobset_sha256=sha)
    assert verify(path, jobset=load_jobset(folder))["benchmark"]["jobset_sha256"] == sha
    result = CliRunner().invoke(app, ["bench", "verify", "--jobset", str(folder), str(path)])
    assert result.exit_code == 0, result.output


@pytest.mark.parametrize(
    ("splits", "use_set_sha", "message"),
    [
        ({**MATCHING, "c": "practice"}, True, "split"),
        ({"a": "practice", "b": "practice", "c": "heldout"}, True, "not in the job set"),
        (MATCHING, False, "jobset_sha256"),
    ],
)
def test_verify_against_the_job_set_rejects_a_wrong_split_or_set(
    tmp_path: Path, splits: dict[str, str], use_set_sha: bool, message: str
) -> None:
    from localdive.benchmark.jobs import load_jobset

    folder, sha = jobset_dir(tmp_path, splits)
    path = written(tmp_path, jobset_sha256=sha if use_set_sha else "e" * 64)
    with pytest.raises(RecordError, match=message):
        verify(path, jobset=load_jobset(folder))
    for command in ("verify", "summarize"):
        result = CliRunner().invoke(app, ["bench", command, "--jobset", str(folder), str(path)])
        assert result.exit_code == 1, result.output


def test_summarize_says_splits_are_unchecked_without_a_job_set(tmp_path: Path) -> None:
    path = written(tmp_path)
    result = CliRunner().invoke(app, ["bench", "summarize", str(path)])
    assert result.exit_code == 0
    assert "--jobset" in result.output


def test_docs_say_heldout_jobs_must_not_be_used() -> None:
    text = (Path(__file__).parent.parent / "docs" / "benchmark.md").read_text(encoding="utf-8")
    assert "are never used for prompt tuning" not in text
    assert "must not be used for prompt tuning" in text


def test_summarize_refuses_mixed_benchmark_versions_unless_allowed(tmp_path: Path) -> None:
    first = record(jobs=[], jobset_sha256=None, measurements={"reaction_ms": [1.0]})
    second = record(
        jobs=[], jobset_sha256=None, benchmark_version="2", measurements={"reaction_ms": [2.0]}
    )
    with pytest.raises(RecordError, match="allow-mixed"):
        summarize([first, second])
    paths = []
    for index, sealed in enumerate((first, second)):
        paths.append(tmp_path / f"r{index}.json")
        write_record(paths[-1], sealed)
    runner = CliRunner()
    refused = runner.invoke(app, ["bench", "summarize", *map(str, paths)])
    assert refused.exit_code == 1
    assert "--allow-mixed" in refused.output
    allowed = runner.invoke(app, ["bench", "summarize", "--allow-mixed", *map(str, paths)])
    assert allowed.exit_code == 0, allowed.output
    assert "Warning" in allowed.output


def test_docs_describe_no_job_runner_that_does_not_exist() -> None:
    text = (Path(__file__).parent.parent / "docs" / "benchmark.md").read_text(encoding="utf-8")
    assert "A runner judges each job" not in text
    assert "cannot be mixed up unnoticed" not in text
    assert "--allow-mixed" in text


def test_summarize_refuses_the_same_record_twice(tmp_path: Path) -> None:
    sealed = record()
    with pytest.raises(RecordError, match="more than once"):
        summarize([sealed, copy.deepcopy(sealed)])
    path = written(tmp_path)
    copied = tmp_path / "copy.json"
    copied.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    runner = CliRunner()
    for args in ([str(path), str(path)], [str(path), str(copied)]):
        result = runner.invoke(app, ["bench", "summarize", *args])
        assert result.exit_code == 1
        assert "more than once" in result.output
