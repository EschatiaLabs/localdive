"""Run a job set and judge every job from the real state, never from what localdive says.

A person puts the start state in place, because a job set describes it in words and must not be
able to run commands. Every risky action is declined, so a job set cannot approve one either.
"""

import json
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from localdive import __version__
from localdive.a11y.types import Element, ElementSource
from localdive.benchmark.jobs import Job, JobSet
from localdive.benchmark.reaction import _commit, _now
from localdive.benchmark.records import make_record
from localdive.config import resolve_decider
from localdive.perception.windows import WindowSource
from localdive.providers import RUNTIME_URLS
from localdive.providers.openai_compat import ollama_entry

# An app may need a moment to show or save the last action.
SETTLE_SECONDS = 2.0
# localdive reads less of a window, to be fast. A judge must not miss a control.
MAX_ELEMENTS, READ_SECONDS = 5000, 10.0
# These say that the run broke or was stopped, not that localdive failed the job.
BROKEN_RUN = ("model_error", "stopped")


class RunError(RuntimeError):
    """The run cannot give an honest record, so it writes none."""


@dataclass(frozen=True)
class Desktop:
    """Where the done conditions are read. states maps a name to the JSON file of an app."""

    windows: WindowSource
    elements: ElementSource
    states: Mapping[str, Path] = field(default_factory=dict)


def unsupported(job: Job) -> str:
    """Why this runner cannot judge a job, or an empty text."""
    if job.requires:
        return f"it needs {', '.join(job.requires)}"
    if job.followups or job.asks_first:
        return "it has follow-up requests or a question to answer"
    return next(filter(None, map(_unsupported_condition, job.done)), "")


def _unsupported_condition(condition: Mapping[str, Any]) -> str:
    kind = condition["kind"]
    if kind == "state":
        if condition["op"] != "equals":
            return f"the state op {condition['op']!r} is not supported"
        if "value" not in condition or '"$' in json.dumps(condition["value"]):
            return "the state op 'equals' needs a plain value"
        text = condition["path"]
    elif kind == "control_value":
        if not isinstance(condition["value"], str | int | float):
            return "a control_value needs a text, a number, true or false"
        text = condition["control"]
    else:
        text = condition["text" if kind == "window_title_contains" else "path"]
    if not isinstance(text, str) or not text.strip():
        return f"a {kind} condition has an empty or wrong field"
    if kind == "file_exists" and not Path(text).expanduser().is_absolute():
        return "a file_exists path must be absolute"
    return ""


def holds(condition: Mapping[str, Any], desktop: Desktop) -> bool:
    """Whether one done condition is true right now."""
    kind = condition["kind"]
    if kind == "window_title_contains":
        # The title of the terminal often shows the command, and so the name of the job set.
        shown = [w for w in desktop.windows.windows() if not w.own and not w.launcher]
        return any(condition["text"].casefold() in window.title.casefold() for window in shown)
    if kind == "file_exists":
        return Path(condition["path"]).expanduser().exists()
    if kind == "control_value":
        return _control_has(condition["control"], condition["value"], desktop.elements)
    name, _, path = condition["path"].partition(".")
    return _state_has(_read_state(name, desktop.states), path, condition["value"])


def _control_has(name: str, wanted: Any, source: ElementSource) -> bool:
    for _ in range(3):
        snapshot = source.snapshot(MAX_ELEMENTS, READ_SECONDS)
        # A label often has the name of its field, but it holds no value.
        found = [
            element
            for element in snapshot.elements
            if _plain(element.name) == _plain(name)
            and (element.value is not None or element.checked is not None)
        ]
        no_window = snapshot.source != "none" and not (snapshot.app or snapshot.window)
        if found or no_window or not snapshot.note:
            # Two controls with one name: nobody can tell which one the job means.
            return len(found) == 1 and _value_is(found[0], wanted)
        # The note says that a part was not read, so the control may be there. The window may
        # also be changing right now.
        time.sleep(0.2)
    raise RunError(f"The control {name!r} was not found: {snapshot.note}")


def _plain(name: str) -> str:
    return " ".join(name.split()).casefold()


def _value_is(element: Element, wanted: Any) -> bool:
    if isinstance(wanted, bool):
        return element.checked is wanted
    if isinstance(wanted, str):
        return bool(element.value == wanted)
    try:
        return bool(float(element.value or "") == wanted)
    except ValueError:
        return False


def _read_state(name: str, states: Mapping[str, Path]) -> Any:
    if name not in states:
        raise RunError(f"No state file for {name!r}. Pass --state {name}=FILE.")
    error: Exception | None = None
    for _ in range(5):
        try:
            return json.loads(states[name].read_text(encoding="utf-8"))
        except (OSError, ValueError) as problem:
            # The app may be writing the file right now.
            error = problem
            time.sleep(0.05)
    raise RunError(f"The state file of {name!r} cannot be read: {error}")


def _state_has(state: Any, path: str, wanted: Any) -> bool:
    try:
        for key in path.split(".") if path else []:
            state = state[int(key)] if isinstance(state, list) else state[key]
    except (KeyError, IndexError, TypeError, ValueError):
        return False
    return _state_equals(state, wanted)


def _state_equals(actual: object, wanted: object) -> bool:
    # Python treats True as 1 and False as 0, even inside lists and objects.
    pending = [(actual, wanted)]
    while pending:
        actual, wanted = pending.pop()
        if isinstance(actual, dict) and isinstance(wanted, dict):
            if actual.keys() != wanted.keys():
                return False
            pending.extend((actual[key], wanted[key]) for key in actual)
        elif isinstance(actual, list) and isinstance(wanted, list):
            if len(actual) != len(wanted):
                return False
            pending.extend(zip(actual, wanted, strict=True))
        elif isinstance(actual, bool) != isinstance(wanted, bool) or actual != wanted:
            return False
    return True


def done(job: Job, desktop: Desktop) -> bool:
    return all(holds(condition, desktop) for condition in job.done)


def outcome(claimed: bool, correct: bool) -> str:
    """A wrong "done" is worse than a failure that localdive admits, so it has its own name."""
    if not claimed:
        return "fail"
    return "pass" if correct else "claimed_done_but_wrong"


def run_jobs(
    jobs: list[Job],
    desktop: Desktop,
    *,
    ready: Callable[[Job, bool], None],
    do: Callable[[str], Mapping[str, Any]],
    report: Callable[[Job, str, str], None],
) -> list[dict[str, Any]]:
    """Run the jobs one after another and return their entries for the record.

    ready returns when a person has put the start state in place. Its second argument is True
    when the job was already done, which would be a pass for nothing. do carries out the spoken
    request and answers like api.run_task.
    """
    results = []
    for job in jobs:
        ready(job, False)
        while done(job, desktop):
            ready(job, True)
        started = time.monotonic()
        answer = do(job.spoken)
        seconds = time.monotonic() - started
        summary = str(answer.get("summary") or "")
        if answer.get("code") in BROKEN_RUN:
            raise RunError(f"The run ended at the job {job.id!r}: {summary}")
        deadline = time.monotonic() + SETTLE_SECONDS
        while not (correct := done(job, desktop)) and time.monotonic() < deadline:
            time.sleep(0.2)
        result = outcome(bool(answer.get("ok")), correct)
        report(job, result, summary)
        results.append(
            {
                "id": job.id,
                "split": job.split,
                "outcome": result,
                "timings_ms": {"total": round(seconds * 1000, 1)},
            }
        )
    return results


def choose(
    jobset: JobSet, split: str, only: list[str], states: Mapping[str, Path]
) -> tuple[list[Job], dict[str, str]]:
    """The jobs of one split to run, and the reason for each one that is skipped."""
    jobs = jobset.split(split)
    if unknown := sorted(set(only) - {job.id for job in jobs}):
        raise RunError(f"No {split} job is called {', '.join(unknown)}.")
    chosen, skipped = [], {}
    for job in jobs:
        if only and job.id not in only:
            skipped[job.id] = "not selected"
        elif reason := unsupported(job):
            skipped[job.id] = reason
        else:
            chosen.append(job)
    if not chosen:
        raise RunError(f"None of the {len(jobs)} {split} jobs can run.")
    for job in chosen:
        for condition in job.done:
            if condition["kind"] == "state":
                _read_state(condition["path"].partition(".")[0], states)
    return chosen, skipped


def software(
    config: dict[str, Any],
    *,
    quantizations: Mapping[str, str],
    runtime_version: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """The software block of a record. Ollama names what it runs, other servers do not."""
    parts = {
        "brain": config.get("brain") or {},
        "eyes": config.get("eyes") or {},
        "decider": resolve_decider(config),
    }
    models, runtimes = [], []
    with httpx.Client(timeout=5.0, transport=transport) as client:
        for role, part in parts.items():
            if not part.get("model"):
                continue
            model, runtime = str(part["model"]), str(part.get("runtime", "ollama"))
            runtimes.append(runtime)
            quantization = quantizations.get(role)
            if runtime == "ollama":
                base = str(part.get("base_url") or RUNTIME_URLS["ollama"]).rstrip("/")
                base = base.removesuffix("/v1")
                entry = ollama_entry(_get(client, f"{base}/api/tags"), model) or {}
                details = entry.get("details") or {}
                quantization = quantization or details.get("quantization_level")
                runtime_version = runtime_version or _get(client, f"{base}/api/version").get(
                    "version"
                )
            if not quantization:
                raise RunError(
                    f"The quantization of {model} is unknown. Pass --quantization {role}=NAME."
                )
            models.append({"role": role, "name": model, "quantization": quantization})
    if not runtime_version:
        raise RunError("The version of the model server is unknown. Pass --runtime-version.")
    return {
        "localdive_version": __version__,
        "localdive_commit": _commit(),
        "models": models,
        "runtime": {"name": "+".join(sorted(set(runtimes))), "version": runtime_version},
        "brain_provider": str(parts["brain"].get("runtime", "ollama")),
    }


def _get(client: httpx.Client, url: str) -> dict[str, Any]:
    try:
        answer = client.get(url).raise_for_status().json()
    except (httpx.HTTPError, ValueError):
        return {}
    return answer if isinstance(answer, dict) else {}


# The settings that change how a task runs. A config can also hold keys and private text.
_FLAGS = (
    "profile",
    "max_steps",
    "max_seconds",
    "max_actions",
    "lookahead_steps",
    "act_min_confidence",
    "a11y_actions",
    "language",
)


def run_jobset(
    jobset: JobSet,
    split: str,
    config: dict[str, Any],
    desktop: Desktop,
    *,
    only: list[str],
    hardware: dict[str, Any],
    software: dict[str, Any],
    ready: Callable[[Job, bool], None],
    do: Callable[[str], Mapping[str, Any]],
    report: Callable[[Job, str, str], None],
) -> dict[str, Any]:
    """Run one split of a job set and return its sealed record."""
    jobs, skipped = choose(jobset, split, only, desktop.states)
    for job_id, reason in skipped.items():
        if reason != "not selected":
            report(next(job for job in jobset.jobs if job.id == job_id), "skipped", reason)

    def seal(results: list[dict[str, Any]], started: str) -> dict[str, Any]:
        return make_record(
            benchmark=jobset.name,
            benchmark_version=jobset.version,
            jobset_sha256=jobset.sha256,
            jobs=results,
            # A record passes verification with any number of jobs, so it says what is missing.
            counts={"jobs_in_split": len(jobset.split(split)), "jobs_not_run": len(skipped)},
            hardware=hardware,
            software=software,
            settings={
                # The models get no seed, so there is none to repeat.
                "seed": 0,
                "planner_mode": str(config.get("planner", "decision")),
                "flags": {
                    **{name: config[name] for name in _FLAGS if name in config},
                    "seed_used": False,
                    "custom_instructions": bool(config.get("instructions")),
                    "not_run": skipped,
                },
            },
            started_at=started,
            ended_at=_now(),
        )

    started = _now()
    # A missing hardware field must show up now, not after an hour of jobs.
    seal([{"id": j.id, "split": split, "outcome": "fail", "timings_ms": {}} for j in jobs], started)
    return seal(run_jobs(jobs, desktop, ready=ready, do=do, report=report), started)
