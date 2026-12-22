from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from PIL import Image
from typer.testing import CliRunner

import localdive
from localdive.benchmark.grounding import (
    default_dataset_dir,
    load_grounding_dataset,
    point_in_box,
    run_grounding_benchmark,
)
from localdive.cli import app
from localdive.interfaces import BrainReply, Point, Shot


class _FakeEyesBrain:
    def __init__(self, *answers: str) -> None:
        self._answers = list(answers)
        self.calls: list[dict[str, Any]] = []

    def step(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        *,
        schema: dict[str, Any] | None = None,
        max_tokens: int | None = None,
    ) -> BrainReply:
        assert tools == []
        self.calls.append({"messages": messages, "schema": schema, "max_tokens": max_tokens})
        return BrainReply(content=self._answers.pop(0))


def _write_labeled_sample(
    folder: Path,
    stem: str,
    size: tuple[int, int],
    targets: list[dict[str, Any]],
) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (240, 240, 240)).save(folder / f"{stem}.png")
    (folder / f"{stem}.json").write_text(
        json.dumps({"targets": targets}),
        encoding="utf-8",
    )


def test_cli_benchmark_grounding_runs_with_fake_brain_and_writes_json(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dataset = tmp_path / "dataset"
    _write_labeled_sample(
        dataset,
        "01_first",
        (1000, 500),
        [
            {"target": "Save", "box": [100, 100, 200, 100]},
            {"target": "Cancel", "box": [500, 100, 200, 100]},
        ],
    )
    _write_labeled_sample(
        dataset,
        "02_second",
        (1000, 500),
        [
            {"target": "Delete", "box": [300, 200, 120, 60]},
        ],
    )

    config_file = tmp_path / "home" / "config" / "localdive" / "config.toml"
    config_file.parent.mkdir(parents=True, exist_ok=True)
    config_file.write_text(
        'profile = "balanced"\n\n[eyes]\nmodel = "fake/eyes:1b"\nadapter = "deixis"\n',
        encoding="utf-8",
    )

    # Save -> inside [100..300, 100..200] (200, 150) -> hit
    # Cancel -> (10, 10) outside [500..700, 100..200] -> miss
    # Delete -> refusal {"not_found": true} -> miss
    fake_brain = _FakeEyesBrain(
        '{"x": 200, "y": 300}',
        '{"x": 10, "y": 20}',
        '{"not_found": true}',
    )
    monkeypatch.setattr("localdive.api.make_brain", lambda *a, **kw: fake_brain)

    out_json = tmp_path / "report.json"
    result = CliRunner().invoke(
        app,
        ["benchmark", "grounding", "--dataset", str(dataset), "--output", str(out_json)],
    )

    assert result.exit_code == 0, result.output
    assert "Hits: 1/3 (33.3%)" in result.stdout
    assert "Median time:" in result.stdout
    assert len(fake_brain.calls) == 3

    report = json.loads(out_json.read_text(encoding="utf-8"))
    assert report["model"] == "fake/eyes:1b"
    assert report["adapter"] == "deixis"
    assert report["localdive_version"] == localdive.__version__
    assert "os" in report["system"]
    assert "packages" in report["system"]

    assert report["summary"]["targets"] == 3
    assert report["summary"]["hits"] == 1
    assert report["summary"]["misses"] == 2
    assert report["summary"]["hit_rate"] == pytest.approx(1 / 3, abs=1e-3)
    assert report["summary"]["median_ms"] >= 0

    assert [row["hit"] for row in report["rows"]] == [True, False, False]
    assert [row["found"] for row in report["rows"]] == [True, True, False]
    assert report["images"][0]["hits"] == 1
    assert report["images"][1]["hits"] == 0


def test_bundled_dataset_loads_and_scores_with_fake_grounder() -> None:
    dataset = default_dataset_dir()
    samples = load_grounding_dataset(dataset)
    assert len(samples) >= 3

    boxes_by_target = {target.target: target.box for _, targets in samples for target in targets}

    class _CenterGrounder:
        def locate(self, shot: Shot, target: str, window: object = None) -> Point:
            left, top, width, height = boxes_by_target[target]
            return Point(left + width // 2, top + height // 2, found=True)

    report = run_grounding_benchmark(
        dataset,
        {"eyes": {"model": "test-eyes", "adapter": "deixis"}},
        grounder=_CenterGrounder(),
    )
    assert report["summary"]["targets"] == len(boxes_by_target)
    assert report["summary"]["hits"] == report["summary"]["targets"]
    assert report["summary"]["hit_rate"] == 1.0


def test_point_in_box_and_dataset_validation(tmp_path: Path) -> None:
    box = (10, 20, 100, 50)
    assert point_in_box(Point(10, 20, found=True), box) is True
    assert point_in_box(Point(110, 70, found=True), box) is True
    assert point_in_box(Point(111, 70, found=True), box) is False
    assert point_in_box(Point(50, 40, found=False), box) is False

    missing_res = CliRunner().invoke(
        app,
        ["benchmark", "grounding", "--dataset", str(tmp_path / "missing")],
    )
    assert missing_res.exit_code == 2

    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    assert (
        CliRunner().invoke(app, ["benchmark", "grounding", "--dataset", str(empty_dir)]).exit_code
        == 2
    )
