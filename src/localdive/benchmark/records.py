"""Benchmark record files: one JSON file per run, sealed with a sha256 of its own content.

The checksum covers the canonical JSON (sorted keys, no spaces) of every field above it. It
catches an edit made without recomputing the checksum. Anyone can recompute it, so it is not a
signature: to show that a shared record is the one its author made, the author publishes the
sha256 somewhere they control, and readers pass it to `verify(..., expect=...)`. It does not
prove the run happened.
"""

import hashlib
import json
import math
import os
import platform
import re
import subprocess
import sys
from collections.abc import Iterable, Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from localdive.benchmark.jobs import JobSet

SCHEMA_VERSION = 1
OUTCOMES = ("pass", "fail", "claimed_done_but_wrong")
SPLITS = ("practice", "heldout")

HARDWARE_FIELDS = (
    "os",
    "cpu",
    "ram_gb",
    "gpu",
    "vram_gb",
    "display_width",
    "display_height",
    "display_scale",
    "refresh_hz",
)
# A machine without a discrete graphics card sets these to null. Every other field is required.
NULLABLE_HARDWARE = ("gpu", "vram_gb")
# Hardware fields that hold a number. vram_gb may also be null.
NUMERIC_HARDWARE = (
    "ram_gb",
    "vram_gb",
    "display_width",
    "display_height",
    "display_scale",
    "refresh_hz",
)
SOFTWARE_FIELDS = ("localdive_version", "localdive_commit", "models", "runtime", "brain_provider")
SETTINGS_FIELDS = ("seed", "planner_mode", "flags")
# Every field a record may have. Anything else is rejected, so nothing unchecked rides along.
RECORD_FIELDS = (
    "schema_version",
    "benchmark",
    "job_ids",
    "jobs",
    "measurements",
    "counts",
    "hardware",
    "software",
    "settings",
    "started_at",
    "ended_at",
)
BENCHMARK_FIELDS = ("name", "version", "jobset_sha256")
JOB_FIELDS = ("id", "split", "outcome", "timings_ms")
_SHA256 = re.compile(r"[0-9a-f]{64}")


class RecordError(ValueError):
    """The record is malformed, or its checksum does not match its content."""


def checksum(body: Mapping[str, Any]) -> str:
    """The sha256 of the canonical JSON of a record without its own checksum field."""
    content = {key: value for key, value in body.items() if key != "sha256"}
    canonical = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def make_record(
    *,
    benchmark: str,
    benchmark_version: str,
    jobset_sha256: str | None,
    jobs: list[dict[str, Any]],
    hardware: dict[str, Any],
    software: dict[str, Any],
    settings: dict[str, Any],
    started_at: str,
    ended_at: str,
    measurements: dict[str, list[float]] | None = None,
    counts: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Build a validated, sealed record.

    `jobs` holds {"id", "split", "outcome", "timings_ms"} per job. `measurements` and `counts`
    carry data that belongs to no job, such as the reaction times of a reaction run.
    """
    body: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "benchmark": {
            "name": benchmark,
            "version": benchmark_version,
            "jobset_sha256": jobset_sha256,
        },
        "job_ids": [job.get("id") for job in jobs],
        "jobs": jobs,
        "measurements": measurements or {},
        "counts": counts or {},
        "hardware": hardware,
        "software": software,
        "settings": settings,
        "started_at": started_at,
        "ended_at": ended_at,
    }
    validate(body)
    body["sha256"] = checksum(body)
    return body


def write_record(path: Path | str, record: Mapping[str, Any]) -> None:
    """Write a record made by `make_record` after checking that its seal still matches."""
    check_seal(record)
    Path(path).write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def read_record(path: Path | str) -> dict[str, Any]:
    """Load a record file without checking it."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=_unique_keys)
    except OSError as error:
        raise RecordError(f"Could not read {path}: {error}") from None
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RecordError(f"{path} is not valid JSON: {error}") from None
    if not isinstance(data, dict):
        raise RecordError(f"{path} is not a record: the top level must be an object.")
    return data


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    # json.loads keeps the last of two equal keys, which would hide a value from the reader.
    found: dict[str, Any] = {}
    for key, value in pairs:
        if key in found:
            raise RecordError(f"The record has the key {key!r} more than once.")
        found[key] = value
    return found


def verify(
    path: Path | str, *, expect: str | None = None, jobset: JobSet | None = None
) -> dict[str, Any]:
    """Return the record if its structure and checksum are right, else raise RecordError.

    `expect` is a sha256 the author published. A record edited and then resealed passes the
    checksum but not this comparison. `jobset` checks the record's jobs against the job set.
    """
    record = read_record(path)
    validate({key: value for key, value in record.items() if key != "sha256"})
    check_seal(record)
    if expect is not None and record["sha256"] != expect.strip().lower():
        raise RecordError(
            f"The record sha256 {record['sha256']} is not the published sha256 {expect.strip()}."
        )
    if jobset is not None:
        check_jobset(record, jobset)
    return record


def check_jobset(record: Mapping[str, Any], jobset: JobSet) -> None:
    """Check the record's job set checksum, job ids and splits against the job set itself.

    A record states each job's split. Only this check ties that split to the job set, so a
    practice job relabelled held-out, or the other way round, is caught here.
    """
    stated = record["benchmark"]["jobset_sha256"]
    if stated != jobset.sha256:
        raise RecordError(
            f"benchmark.jobset_sha256 {stated} is not the sha256 of the job set {jobset.sha256}."
        )
    splits = {job.id: job.split for job in jobset.jobs}
    for job in record["jobs"]:
        if job["id"] not in splits:
            raise RecordError(f"The job {job['id']!r} is not in the job set {jobset.name}.")
        if job["split"] != splits[job["id"]]:
            raise RecordError(
                f"The job {job['id']!r} has split {job['split']!r} in the record, "
                f"but {splits[job['id']]!r} in the job set."
            )


def check_seal(record: Mapping[str, Any]) -> None:
    stored = record.get("sha256")
    if not isinstance(stored, str):
        raise RecordError("The record has no sha256 field.")
    actual = checksum(record)
    if stored != actual:
        raise RecordError(
            "Checksum mismatch: the record was changed after it was written. "
            f"Stored {stored}, recomputed {actual}."
        )


def validate(body: Mapping[str, Any]) -> None:
    """Check the structure of a record without its checksum."""
    version = body.get("schema_version")
    # type() and not isinstance: true and 1.0 compare equal to 1 but are not a version.
    if type(version) is not int or version != SCHEMA_VERSION:
        raise RecordError(
            f"Unsupported record schema_version {version!r}, expected {SCHEMA_VERSION}."
        )
    _closed(body, RECORD_FIELDS, "record")
    benchmark = _mapping(body, "benchmark")
    _closed(benchmark, BENCHMARK_FIELDS, "benchmark")
    for key in ("name", "version"):
        _require_text(benchmark, key, "benchmark")
    _check_jobs(body)
    jobset = benchmark.get("jobset_sha256")
    if jobset is None:
        if body["jobs"]:
            raise RecordError("benchmark.jobset_sha256 is required when the record has jobs.")
    elif not isinstance(jobset, str) or not _SHA256.fullmatch(jobset):
        raise RecordError("benchmark.jobset_sha256 must be 64 lowercase hex digits or null.")
    _check_numbers(body)
    _check_hardware(_check_block(body, "hardware", HARDWARE_FIELDS, NULLABLE_HARDWARE))
    _check_software(_check_block(body, "software", SOFTWARE_FIELDS, ()))
    settings = _check_block(body, "settings", SETTINGS_FIELDS, ())
    if type(settings["seed"]) is not int:
        raise RecordError("settings.seed must be a whole number.")
    _require_text(settings, "planner_mode", "settings")
    if not isinstance(settings["flags"], dict):
        raise RecordError("settings.flags must be an object.")
    started = _timestamp(body, "started_at")
    if _timestamp(body, "ended_at") < started:
        raise RecordError("ended_at is earlier than started_at.")


def _check_jobs(body: Mapping[str, Any]) -> None:
    jobs, job_ids = body.get("jobs"), body.get("job_ids")
    if not isinstance(jobs, list) or not isinstance(job_ids, list):
        raise RecordError("The record needs 'jobs' and 'job_ids' lists.")
    if job_ids != [job.get("id") if isinstance(job, dict) else None for job in jobs]:
        raise RecordError("job_ids does not match the ids in 'jobs'.")
    seen: set[str] = set()
    for job in jobs:
        label = f"job {job.get('id')!r}" if isinstance(job, dict) else "a job"
        if not isinstance(job, dict) or not isinstance(job.get("id"), str):
            raise RecordError("Every job needs a text 'id'.")
        if job["id"] in seen:
            raise RecordError(f"The {label} appears more than once.")
        seen.add(job["id"])
        _closed(job, JOB_FIELDS, label)
        if job.get("split") not in SPLITS:
            raise RecordError(f"The {label} needs 'split' to be one of {', '.join(SPLITS)}.")
        if job.get("outcome") not in OUTCOMES:
            raise RecordError(f"The {label} needs 'outcome' to be one of {', '.join(OUTCOMES)}.")
        timings = job.get("timings_ms")
        if not isinstance(timings, dict) or not all(_number(v) for v in timings.values()):
            raise RecordError(f"The {label} needs 'timings_ms' as a mapping of numbers.")
        if any(v < 0 for v in timings.values()):
            raise RecordError(f"The {label} has a timing below 0. Timings must be 0 or more.")


def _check_numbers(body: Mapping[str, Any]) -> None:
    measurements, counts = body.get("measurements"), body.get("counts")
    if not isinstance(measurements, dict) or not all(
        isinstance(values, list) and all(_number(v) for v in values)
        for values in measurements.values()
    ):
        raise RecordError("'measurements' must map names to lists of numbers.")
    if not isinstance(counts, dict) or not all(
        isinstance(v, int) and not isinstance(v, bool) for v in counts.values()
    ):
        raise RecordError("'counts' must map names to whole numbers.")
    if any(v < 0 for values in measurements.values() for v in values) or any(
        v < 0 for v in counts.values()
    ):
        raise RecordError("Measurements and counts must be 0 or more.")
    if not body["jobs"] and not any(measurements.values()):
        raise RecordError("The record has no jobs and no measurements.")


def _check_hardware(hardware: Mapping[str, Any]) -> None:
    for name in ("os", "cpu"):
        _require_text(hardware, name, "hardware")
    if hardware["gpu"] is not None:
        _require_text(hardware, "gpu", "hardware")
    for name in NUMERIC_HARDWARE:
        value = hardware[name]
        if not (value is None and name in NULLABLE_HARDWARE) and not (
            _number(value) and value >= 0
        ):
            raise RecordError(f"hardware.{name} must be a number, 0 or more.")


def _check_block(
    body: Mapping[str, Any], name: str, fields: tuple[str, ...], nullable: tuple[str, ...]
) -> Mapping[str, Any]:
    block = _mapping(body, name)
    missing = [
        field
        for field in fields
        if field not in block or (block[field] is None and field not in nullable)
    ]
    if missing:
        raise RecordError(f"The {name} block is missing: {', '.join(missing)}.")
    _closed(block, fields, f"{name} block")
    return block


def _closed(block: Mapping[str, Any], fields: tuple[str, ...], name: str) -> None:
    extra = sorted(str(key) for key in block if key not in fields)
    if extra:
        raise RecordError(f"The {name} has an unknown field: {', '.join(extra)}.")


def _check_software(software: Mapping[str, Any]) -> None:
    for name in ("localdive_version", "localdive_commit", "brain_provider"):
        _require_text(software, name, "software")
    models = software["models"]
    if not isinstance(models, list) or not all(
        isinstance(m, dict) and all(isinstance(m.get(k), str) and m[k] for k in _MODEL_KEYS)
        for m in models
    ):
        raise RecordError(
            f"software.models must be a list of entries with {', '.join(_MODEL_KEYS)}."
        )
    for model in models:
        _closed(model, _MODEL_KEYS, "software model")
    runtime = software["runtime"]
    if not isinstance(runtime, dict) or not all(
        isinstance(runtime.get(k), str) and runtime[k] for k in ("name", "version")
    ):
        raise RecordError("software.runtime needs a name and a version.")
    _closed(runtime, ("name", "version"), "software runtime")


_MODEL_KEYS = ("role", "name", "quantization")


def _mapping(body: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    value = body.get(key)
    if not isinstance(value, dict):
        raise RecordError(f"The record needs a '{key}' object.")
    return value


def _require_text(block: Mapping[str, Any], key: str, name: str) -> None:
    if not isinstance(block.get(key), str) or not block[key].strip():
        raise RecordError(f"{name}.{key} must be non-empty text.")


def _number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def _timestamp(body: Mapping[str, Any], key: str) -> datetime:
    value = body.get(key)
    try:
        parsed = datetime.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        parsed = None
    if parsed is None or parsed.tzinfo is None:
        raise RecordError(f"{key} must be an ISO 8601 timestamp with a time zone offset.")
    return parsed


def percentile(values: Iterable[float], fraction: float) -> float:
    """Linear-interpolated percentile of at least one value, `fraction` between 0 and 1."""
    ordered = sorted(values)
    if not ordered:
        raise ValueError("percentile needs at least one value")
    position = (len(ordered) - 1) * fraction
    low = math.floor(position)
    high = math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def summarize(records: Iterable[Mapping[str, Any]], *, allow_mixed: bool = False) -> str:
    """Pass counts, false "done" claims and p50 and p90 per timing, split by job set part.

    Records from different benchmark versions or job sets are refused, because their numbers
    do not measure the same thing. `allow_mixed` adds them up anyway, with a warning line.
    """
    items = list(records)
    if not items:
        return "No records."
    seals = [r["sha256"] for r in items]
    repeated = sorted({seal for seal in seals if seals.count(seal) > 1})
    if repeated:
        # The same run given twice, by path or as a copy, would count its jobs twice.
        raise RecordError(f"The record with sha256 {repeated[0]} was given more than once.")
    lines = [f"{len(items)} record(s)"]
    identities = {
        (r["benchmark"]["name"], r["benchmark"]["version"], r["benchmark"]["jobset_sha256"])
        for r in items
    }
    if len(identities) > 1:
        if not allow_mixed:
            raise RecordError(
                "The records come from different benchmark versions or job sets. "
                "Pass --allow-mixed to add them up anyway."
            )
        lines.append("Warning: the records come from different benchmark versions or job sets.")
    jobs = [job for record in items for job in record["jobs"]]
    if jobs:
        lines += ["", f"{'Split':10} {'Jobs':>5} {'Pass':>5} {'Fail':>5} {'False done':>10}"]
        for split in ("heldout", "practice"):
            chosen = [job for job in jobs if job["split"] == split]
            lines.append(
                f"{split:10} {len(chosen):5} {_count(chosen, 'pass'):5} "
                f"{_count(chosen, 'fail'):5} {_count(chosen, 'claimed_done_but_wrong'):10}"
            )
        lines += ["", f"{'Timing':28} {'Split':10} {'Count':>5} {'p50 ms':>10} {'p90 ms':>10}"]
        for split in ("heldout", "practice"):
            series: dict[str, list[float]] = {}
            for job in (job for job in jobs if job["split"] == split):
                for name, value in job["timings_ms"].items():
                    series.setdefault(name, []).append(value)
            lines += [_timing_row(name, split, values) for name, values in sorted(series.items())]
    measured: dict[str, list[float]] = {}
    for record in items:
        for name, values in record["measurements"].items():
            measured.setdefault(name, []).extend(values)
    if measured:
        lines += ["", f"{'Measurement':28} {'':10} {'Count':>5} {'p50 ms':>10} {'p90 ms':>10}"]
        lines += [_timing_row(name, "", values) for name, values in sorted(measured.items())]
    totals: dict[str, int] = {}
    for record in items:
        for name, value in record["counts"].items():
            totals[name] = totals.get(name, 0) + value
    if totals:
        lines += ["", *(f"{name}: {value}" for name, value in sorted(totals.items()))]
    return "\n".join(lines)


def _count(jobs: list[dict[str, Any]], outcome: str) -> int:
    return sum(1 for job in jobs if job["outcome"] == outcome)


def _timing_row(name: str, split: str, values: list[float]) -> str:
    p50 = f"{percentile(values, 0.5):.1f}"
    p90 = f"{percentile(values, 0.9):.1f}"
    return f"{name:28} {split:10} {len(values):5} {p50:>10} {p90:>10}"


def detect_hardware() -> dict[str, Any]:
    """The hardware fields this machine can report without extra tools. Others stay absent.

    GPU name, display size, scale and refresh rate come from the caller, because only the
    window system knows them reliably. `validate` rejects a record that lacks them.
    """
    found: dict[str, Any] = {
        "os": f"{platform.system()} {platform.release()} {platform.version()}".strip(),
        "cpu": platform.processor()
        or platform.machine()
        or os.environ.get("PROCESSOR_IDENTIFIER", "")
        or "unknown",
    }
    ram = _ram_gb()
    if ram is not None:
        found["ram_gb"] = ram
    return found


def _ram_gb() -> float | None:
    try:
        if sys.platform == "win32":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [
                    ("length", ctypes.c_ulong),
                    ("load", ctypes.c_ulong),
                    ("total", ctypes.c_ulonglong),
                    ("avail", ctypes.c_ulonglong),
                    ("page_total", ctypes.c_ulonglong),
                    ("page_avail", ctypes.c_ulonglong),
                    ("virtual_total", ctypes.c_ulonglong),
                    ("virtual_avail", ctypes.c_ulonglong),
                    ("extended", ctypes.c_ulonglong),
                ]

            status = Status()
            status.length = ctypes.sizeof(Status)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return None
            return round(status.total / 1024**3, 1)
        if sys.platform == "darwin":
            out = subprocess.run(
                ["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, check=True
            )
            return round(int(out.stdout) / 1024**3, 1)
        pages = os.sysconf("SC_PHYS_PAGES")
        return round(pages * os.sysconf("SC_PAGE_SIZE") / 1024**3, 1)
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return None
