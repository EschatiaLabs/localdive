"""Run and score configured grounding eyes on labeled screenshots."""

from __future__ import annotations

import json
import statistics
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image

from localdive import __version__, api
from localdive.benchmark.duplex import environment
from localdive.config import resolve_model
from localdive.interfaces import Grounder, Point, Shot

IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".bmp"})


@dataclass(frozen=True)
class LabeledTarget:
    """One named control and its labeled pixel bounding box ``(x, y, width, height)``."""

    target: str
    box: tuple[int, int, int, int]


def default_dataset_dir() -> Path:
    """Return the bundled grounding benchmark directory."""
    local = Path("benchmarks") / "grounding"
    if local.is_dir():
        return local
    return Path(__file__).resolve().parents[3] / "benchmarks" / "grounding"


def point_in_box(point: Point, box: tuple[int, int, int, int]) -> bool:
    """Return True only when ``point`` was found inside the labeled ``(x, y, w, h)`` box."""
    if not point.found:
        return False
    left, top, width, height = box
    return left <= point.x <= left + width and top <= point.y <= top + height


def _parse_box(raw: Any, source: str) -> tuple[int, int, int, int]:
    if not isinstance(raw, list) or len(raw) != 4:
        raise ValueError(f"{source}: 'box' must be a 4-element [x, y, width, height] list")
    values: list[int] = []
    for item in raw:
        if isinstance(item, bool) or not isinstance(item, int | float):
            raise ValueError(f"{source}: box values must be numbers")
        values.append(round(float(item)))
    left, top, width, height = values
    if width <= 0 or height <= 0:
        raise ValueError(f"{source}: box width and height must be positive")
    return left, top, width, height


def load_grounding_dataset(folder: Path) -> list[tuple[Path, list[LabeledTarget]]]:
    """Load sorted screenshots and their ``<image_stem>.json`` labeled control boxes."""
    if not folder.is_dir():
        raise FileNotFoundError(f"Grounding dataset folder not found: {folder}")

    images = sorted(
        path
        for path in folder.iterdir()
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    )
    if not images:
        raise ValueError(f"No screenshots found in {folder}")

    samples: list[tuple[Path, list[LabeledTarget]]] = []
    for image_path in images:
        label_path = image_path.with_suffix(".json")
        if not label_path.is_file():
            raise FileNotFoundError(f"Missing label file for screenshot: {label_path}")
        try:
            payload = json.loads(label_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Cannot read label file {label_path}: {exc}") from exc

        raw_targets = payload.get("targets") if isinstance(payload, dict) else None
        if not isinstance(raw_targets, list) or not raw_targets:
            raise ValueError(f"{label_path}: 'targets' must be a non-empty list")

        targets: list[LabeledTarget] = []
        for idx, item in enumerate(raw_targets):
            where = f"{label_path} targets[{idx}]"
            if not isinstance(item, dict):
                raise ValueError(f"{where}: target entry must be an object")
            target_text = str(item.get("target") or "").strip()
            if not target_text:
                raise ValueError(f"{where}: 'target' must be a non-empty string")
            box = _parse_box(item.get("box"), where)
            targets.append(LabeledTarget(target=target_text, box=box))
        samples.append((image_path, targets))
    return samples


def resolve_eyes_info(config: dict[str, Any]) -> tuple[str, str]:
    """Return ``(model_tag, adapter_name)`` matching ``Runtime.get_grounder`` resolution."""
    if config.get("eyes") or config.get("brain"):
        eyes = resolve_model(config, "eyes")
        model_tag = str(eyes.get("model") or "")
        adapter_name = str(eyes.get("adapter") or "generic-json")
        if adapter_name == "deixis" and "deixis-0.8b" in model_tag.lower():
            adapter_name = "deixis-0.8b"
        return model_tag, adapter_name
    brain = config.get("brain") or {}
    return str(brain.get("model") or ""), "generic-json"


def run_grounding_benchmark(
    dataset: Path,
    config: dict[str, Any],
    *,
    grounder: Grounder | None = None,
    model: str | None = None,
    adapter: str | None = None,
) -> dict[str, Any]:
    """Evaluate a configured grounder against every labeled control in ``dataset``."""
    samples = load_grounding_dataset(dataset)
    active_grounder = grounder or api.Runtime(config).get_grounder()
    configured_model, configured_adapter = resolve_eyes_info(config)
    model_tag = model if model is not None else configured_model
    adapter_name = adapter if adapter is not None else configured_adapter

    rows: list[dict[str, Any]] = []
    per_image: list[dict[str, Any]] = []

    for image_path, targets in samples:
        image_rel = image_path.relative_to(dataset).as_posix()
        image_times: list[float] = []
        image_hits = 0

        with Image.open(image_path) as opened:
            shot = Shot(opened.convert("RGB"), monitor=1, origin=(0, 0), scale=1.0)

        for item in targets:
            started = time.perf_counter()
            point = active_grounder.locate(shot, item.target)
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
            hit = point_in_box(point, item.box)
            if hit:
                image_hits += 1
            image_times.append(elapsed_ms)
            rows.append(
                {
                    "image": image_rel,
                    "target": item.target,
                    "box": list(item.box),
                    "found": point.found,
                    "hit": hit,
                    "point": {"x": point.x, "y": point.y} if point.found else None,
                    "ms": elapsed_ms,
                }
            )

        per_image.append(
            {
                "image": image_rel,
                "targets": len(targets),
                "hits": image_hits,
                "misses": len(targets) - image_hits,
                "hit_rate": round(image_hits / len(targets), 4),
                "median_ms": round(statistics.median(image_times), 3),
            }
        )

    all_times = [row["ms"] for row in rows]
    total_targets = len(rows)
    total_hits = sum(1 for row in rows if row["hit"])
    return {
        "schema_version": 1,
        "localdive_version": __version__,
        "model": model_tag,
        "adapter": adapter_name,
        "system": environment(),
        "dataset": dataset.as_posix(),
        "summary": {
            "targets": total_targets,
            "hits": total_hits,
            "misses": total_targets - total_hits,
            "hit_rate": round(total_hits / total_targets, 4) if total_targets else 0.0,
            "median_ms": round(statistics.median(all_times), 3) if all_times else None,
        },
        "images": per_image,
        "rows": rows,
    }
