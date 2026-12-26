"""Job sets for the benchmark harness: the file format, the loader and the checksum.

A job set is one JSON file. Every job carries its split (`practice` or `heldout`) inside the
file, and the sha256 of the file bytes goes into every record. Changing which jobs are held out,
or editing a held-out job, therefore changes the checksum and shows up in the records.
"""

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
JOBSET_FILE = "jobs.json"
SPLITS = ("practice", "heldout")

# Each condition kind and the fields it needs. `state` reads a named value from an app that
# keeps its own data, which is how imported job sets describe their practice windows.
CONDITION_FIELDS: dict[str, tuple[str, ...]] = {
    "window_title_contains": ("text",),
    "control_value": ("control", "value"),
    "file_exists": ("path",),
    "state": ("path", "op"),
}
# The ops a `state` condition may use. A misspelt op would otherwise pass and mean nothing.
STATE_OPS = (
    "anything",
    "appended",
    "custom",
    "digits",
    "equals",
    "exactly",
    "fields",
    "number",
    "says",
    "unchanged_until_asked",
)


class JobSetError(ValueError):
    """The job set file is missing, unreadable or does not follow the format."""


@dataclass(frozen=True)
class Job:
    id: str
    title: str
    spoken: str
    tags: tuple[str, ...]
    start: str
    done: tuple[dict[str, Any], ...]
    split: str
    requires: tuple[str, ...] = ()
    followups: tuple[str, ...] = ()
    asks_first: bool | None = None


@dataclass(frozen=True)
class JobSet:
    name: str
    version: str
    jobs: tuple[Job, ...]
    sha256: str
    source: dict[str, Any] = field(default_factory=dict)

    def ids(self) -> list[str]:
        return [job.id for job in self.jobs]

    def split(self, name: str) -> tuple[Job, ...]:
        return tuple(job for job in self.jobs if job.split == name)


def load_jobset(path: Path | str) -> JobSet:
    """Load and validate a job set from a file, or from a directory holding `jobs.json`."""
    target = Path(path)
    if target.is_dir():
        target = target / JOBSET_FILE
    try:
        raw = target.read_bytes()
    except OSError as error:
        raise JobSetError(f"Could not read the job set {target}: {error}") from None
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise JobSetError(f"The job set {target} is not valid JSON: {error}") from None
    return parse_jobset(data, hashlib.sha256(raw).hexdigest())


def parse_jobset(data: object, sha256: str) -> JobSet:
    if not isinstance(data, dict):
        raise JobSetError("The job set must be a JSON object.")
    version = data.get("schema_version")
    if type(version) is not int or version != SCHEMA_VERSION:
        raise JobSetError(
            f"Unsupported job set schema_version {version!r}, "
            f"expected {SCHEMA_VERSION}."
        )
    name = _text(data, "name", "job set")
    version = _text(data, "version", "job set")
    source = data.get("source", {})
    if not isinstance(source, dict):
        raise JobSetError("The job set field 'source' must be an object.")
    raw_jobs = data.get("jobs")
    if not isinstance(raw_jobs, list) or not raw_jobs:
        raise JobSetError("The job set needs a non-empty 'jobs' list.")
    jobs: list[Job] = []
    seen: set[str] = set()
    for index, entry in enumerate(raw_jobs):
        job = _parse_job(entry, index)
        if job.id in seen:
            raise JobSetError(f"Duplicate job id {job.id!r}.")
        seen.add(job.id)
        jobs.append(job)
    return JobSet(name, version, tuple(jobs), sha256, source)


def _parse_job(entry: object, index: int) -> Job:
    if not isinstance(entry, dict):
        raise JobSetError(f"Job {index} must be an object.")
    label = f"job {entry.get('id', index)!r}"
    job_id = _text(entry, "id", label)
    split = entry.get("split")
    if split not in SPLITS:
        raise JobSetError(f"The {label} needs 'split' to be one of {', '.join(SPLITS)}.")
    done = entry.get("done")
    if not isinstance(done, list) or not done:
        raise JobSetError(f"The {label} needs a non-empty 'done' list.")
    for condition in done:
        _check_condition(condition, label)
    asks_first = entry.get("asks_first")
    if asks_first is not None and not isinstance(asks_first, bool):
        raise JobSetError(f"The {label} field 'asks_first' must be true or false.")
    return Job(
        id=job_id,
        title=_text(entry, "title", label),
        spoken=_text(entry, "spoken", label),
        tags=_strings(entry, "tags", label, required=True),
        start=_text(entry, "start", label),
        done=tuple(done),
        split=split,
        requires=_strings(entry, "requires", label),
        followups=_strings(entry, "followups", label),
        asks_first=asks_first,
    )


def _check_condition(condition: object, label: str) -> None:
    if not isinstance(condition, dict):
        raise JobSetError(f"Every done condition of the {label} must be an object.")
    kind = condition.get("kind")
    if kind not in CONDITION_FIELDS:
        raise JobSetError(
            f"The {label} has a done condition of unknown kind {kind!r}. "
            f"Known kinds: {', '.join(CONDITION_FIELDS)}."
        )
    for name in CONDITION_FIELDS[kind]:
        if name not in condition:
            raise JobSetError(f"A {kind} condition of the {label} needs the field {name!r}.")
    if kind == "state" and condition["op"] not in STATE_OPS:
        raise JobSetError(
            f"A state condition of the {label} has the unknown op {condition['op']!r}. "
            f"Known ops: {', '.join(STATE_OPS)}."
        )


def _text(data: dict[str, Any], key: str, label: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise JobSetError(f"The {label} needs a non-empty text field {key!r}.")
    return value


def _strings(
    data: dict[str, Any], key: str, label: str, *, required: bool = False
) -> tuple[str, ...]:
    value = data.get(key, None if required else [])
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise JobSetError(f"The {label} field {key!r} must be a list of text values.")
    return tuple(value)
