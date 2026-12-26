from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import zipfile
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


def _build_wheel(repo_root: Path, out_dir: Path) -> Path:
    if (
        importlib.util.find_spec("build") is not None
        and importlib.util.find_spec("hatchling") is not None
    ):
        cmd = [
            sys.executable,
            "-m",
            "build",
            "--wheel",
            "--no-isolation",
            "--outdir",
            str(out_dir),
            str(repo_root),
        ]
    elif shutil.which("uv"):
        cmd = ["uv", "build", "--wheel", "--out-dir", str(out_dir), str(repo_root)]
    else:
        cmd = [
            sys.executable,
            "-m",
            "pip",
            "wheel",
            "--no-deps",
            "--no-build-isolation",
            "--wheel-dir",
            str(out_dir),
            str(repo_root),
        ]
    subprocess.run(cmd, cwd=repo_root, check=True, capture_output=True, text=True)
    wheels = list(out_dir.glob("localdive-*.whl"))
    assert len(wheels) == 1
    return wheels[0]


def test_built_wheel_runs_grounding_benchmark_outside_checkout(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    wheel_path = _build_wheel(repo_root, dist_dir)

    with zipfile.ZipFile(wheel_path) as zf:
        names = set(zf.namelist())
        assert "localdive/benchmark/grounding_data/01_settings_dialog.png" in names
        assert "localdive/benchmark/grounding_data/01_settings_dialog.json" in names
        site_dir = tmp_path / "site"
        zf.extractall(site_dir)

    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    out_json = outside_dir / "wheel-report.json"

    runner = "\n".join(
        [
            "import json, sys",
            "from pathlib import Path",
            f"site_dir = Path({str(site_dir)!r}).resolve()",
            f"repo_src = Path({str(repo_root / 'src')!r}).resolve()",
            f"repo_root = Path({str(repo_root)!r}).resolve()",
            "sys.path[:] = [",
            "    p for p in sys.path",
            "    if p and Path(p).resolve() not in (repo_src, repo_root)",
            "]",
            "sys.path.insert(0, str(site_dir))",
            "import localdive",
            "import localdive.api as api",
            "import localdive.cli as cli",
            "from localdive.interfaces import BrainReply",
            "from typer.testing import CliRunner",
            "assert Path(localdive.__file__).resolve().is_relative_to(site_dir)",
            "class _StubBrain:",
            "    def step(self, messages, tools, *, schema=None, max_tokens=None):",
            "        return BrainReply(content=json.dumps({'not_found': True}))",
            "api.make_brain = lambda *a, **kw: _StubBrain()",
            f"cfg_path = Path({str(outside_dir / 'config.toml')!r})",
            "cfg_path.write_text(",
            "    'profile = \"balanced\"\\n[eyes]\\nmodel = \"stub\"\\n',",
            "    encoding='utf-8',",
            ")",
            "cli.config_path = lambda: cfg_path",
            "cli.load_config = lambda: {",
            "    'profile': 'balanced',",
            "    'eyes': {'model': 'stub', 'adapter': 'deixis'},",
            "}",
            "res = CliRunner().invoke(",
            f"    cli.app, ['benchmark', 'grounding', '--output', {str(out_json)!r}]",
            ")",
            "assert res.exit_code == 0, res.output",
            "assert 'Hits: 0/11 (0.0%)' in res.stdout, res.stdout",
        ]
    )
    proc = subprocess.run(
        [sys.executable, "-c", runner],
        cwd=outside_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    report = json.loads(out_json.read_text(encoding="utf-8"))
    assert report["summary"]["targets"] == 11
