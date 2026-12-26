"""Import the public 48-job benchmark of OnlyTerp/TerpPilot (Apache-2.0) into the job set format.

Only job text and done conditions are taken. The source file is parsed with `ast` and never
executed, and nothing of the TerpPilot harness is reimplemented. The sealed second set of that
project is not read: its authors ask that nobody reads it while tuning.

    python -m localdive.benchmark.terppilot_import <clone> <output directory>
"""

import ast
import json
import re
import subprocess
import sys
import textwrap
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from localdive.benchmark.jobs import JOBSET_FILE, SCHEMA_VERSION

REPOSITORY = "https://github.com/OnlyTerp/TerpPilot"
LICENSE = "Apache-2.0"
TASKS_FILE = "lab/practice/tasks.py"
REQUIRES = "terppilot-practice-windows"
SET_NAME = "terppilot-48"

NOTES = [
    "Every job runs in practice windows that exist only in the TerpPilot repository, so every "
    f"job requires {REQUIRES!r}.",
    "The result is judged from the state of those windows. Everything a job's conditions do not "
    "name must stay as it was.",
    "Paths in 'state' conditions name a window, then a place in its data. The op 'appended' means "
    "a new item added to the end of the list at that path, in the order the conditions appear.",
    "The 48 jobs are public and were used to repair TerpPilot, so all of them are marked "
    "'practice'. TerpPilot keeps a separate sealed second set of 12 jobs for held-out use. "
    "That set was not read and is not part of this import, so this job set has no held-out jobs.",
]


# The part of TerpPilot's NOTICE file that applies to the jobs, word for word. The rest of that
# file names icons, fonts and programs that are not part of this import.
UPSTREAM_NOTICE = (
    "TerpPilot",
    "Copyright 2026 OnlyTerp",
    "",
    "Licensed under the Apache License, Version 2.0 (see LICENSE).",
)

# What this import changed, as Apache-2.0 section 4(b) asks of modified files.
CHANGES = [
    "The jobs were read from the TASKS list of lab/practice/tasks.py with Python's ast module "
    "and rewritten as JSON in the localdive job set format.",
    "The fields id, title and tags were made from each task's group and name, with an "
    "asks-first tag on the jobs that must ask first.",
    "The field start was written from each task's windows and front fields.",
    "Matching functions in the done values became named ops (digits, number, exactly, says, "
    "anything and equals), and tuples of choices became $any_of lists.",
    "The done conditions of the jobs 'add a line' and 'rows move' are free-form functions in "
    "the source and were written out by hand.",
    "The fields guard and yes became an unchanged_until_asked condition and asks_first, and "
    "then became followups.",
    "The fields split (practice for every job) and requires were added.",
    "The fields key and hasty, which hold solutions, were left out.",
]


class ImportFailure(RuntimeError):
    """The TerpPilot source has a shape this importer does not know."""


class _Unmodelled(Exception):
    """A done condition that is a free-form function and needs a hand written description."""


def import_terppilot(clone: Path, out_dir: Path, *, today: date | None = None) -> Path:
    """Write `jobs.json` and `NOTICE` for the job set into `out_dir` and return the job file."""
    commit = _commit(clone)
    source = (clone / TASKS_FILE).read_text(encoding="utf-8")
    jobs = parse_tasks(source)
    stamp = (today or date.today()).isoformat()
    data = {
        "schema_version": SCHEMA_VERSION,
        "name": SET_NAME,
        "version": "1",
        "source": _source(commit, stamp),
        "jobs": jobs,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    job_file = out_dir / JOBSET_FILE
    job_file.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out_dir / "NOTICE").write_text(_notice(commit, stamp, len(jobs)), encoding="utf-8")
    return job_file


def parse_tasks(source: str) -> list[dict[str, Any]]:
    """Turn the text of TerpPilot's `lab/practice/tasks.py` into jobs of the neutral format."""
    tree = ast.parse(source)
    env = _constants(tree)
    tasks = _task_nodes(tree)
    jobs = [_job(call, env) for call in tasks]
    return jobs


def _commit(clone: Path) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(clone), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise ImportFailure(f"Could not read the commit of {clone}: {error}") from None
    return result.stdout.strip()


def _source(commit: str, stamp: str) -> dict[str, Any]:
    return {
        "repository": REPOSITORY,
        "license": LICENSE,
        "commit": commit,
        "files": [TASKS_FILE],
        "imported_on": stamp,
        "notes": NOTES,
        "changes": CHANGES,
    }


def _notice(commit: str, stamp: str, count: int) -> str:
    quoted = "".join(f"    {line}\n" if line else "\n" for line in UPSTREAM_NOTICE)
    changes = "".join(
        textwrap.fill(
            change, 90, initial_indent="- ", subsequent_indent="  ", break_on_hyphens=False
        )
        + "\n"
        for change in CHANGES
    )
    return (
        f"The {count} jobs in jobs.json are taken from the public benchmark of TerpPilot.\n\n"
        f"Source repository: {REPOSITORY}\n"
        f"Licence: {LICENSE}\n"
        f"Commit read: {commit}\n"
        f"Imported on: {stamp}\n"
        f"File read: {TASKS_FILE}\n\n"
        "The NOTICE file of TerpPilot reads, in the part that applies to these jobs:\n\n"
        f"{quoted}\n"
        "A copy of the Apache License, Version 2.0 is in the LICENSE file at the root of the\n"
        "localdive repository.\n\n"
        "Only the spoken job text, the start description and the done conditions are included.\n"
        "None of the TerpPilot harness code or practice windows is included. The practice\n"
        "windows exist only in the TerpPilot repository, so every job is marked\n"
        f'requires: ["{REQUIRES}"].\n\n'
        f"Changes made to the TerpPilot jobs:\n{changes}\n"
        "localdive is not affiliated with TerpPilot or endorsed by its authors.\n"
    )


# ---- reading the source without running it ----


def _constants(tree: ast.Module) -> dict[str, Any]:
    env: dict[str, Any] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and not isinstance(node.value, ast.Lambda):
                try:
                    env[target.id] = _plain(node.value, env)
                except (_Unmodelled, ImportFailure):
                    continue
    return env


def _task_nodes(tree: ast.Module) -> list[ast.Call]:
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "TASKS" for t in node.targets)
            and isinstance(node.value, ast.List)
        ):
            calls = node.value.elts
            if all(isinstance(c, ast.Call) and _call_name(c) == "dict" for c in calls):
                return [c for c in calls if isinstance(c, ast.Call)]
    raise ImportFailure("Could not find the TASKS list of dict(...) entries.")


def _call_name(call: ast.Call) -> str:
    return call.func.id if isinstance(call.func, ast.Name) else ""


def _plain(node: ast.expr, env: dict[str, Any]) -> Any:
    """A text or number built from constants, names and the few string methods the file uses."""
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name) and node.id in env:
        return env[node.id]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _plain(node.left, env) + _plain(node.right, env)
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in ("replace", "casefold")
    ):
        base = _plain(node.func.value, env)
        return getattr(base, node.func.attr)(*[_plain(a, env) for a in node.args])
    if isinstance(node, ast.JoinedStr):
        return "".join(
            str(_plain(part.value, env))
            if isinstance(part, ast.FormattedValue)
            else str(_plain(part, env))
            for part in node.values
        )
    if isinstance(node, ast.List | ast.Tuple):
        return [_plain(e, env) for e in node.elts]
    raise ImportFailure(f"Unsupported expression: {ast.dump(node)[:80]}")


def _encode(node: ast.expr, env: dict[str, Any]) -> Any:
    """A done value as plain data. Matching rules become {"$match": ...} objects."""
    if isinstance(node, ast.Lambda):
        if isinstance(node.body, ast.Constant) and node.body.value is True:
            return {"$match": "anything"}
        raise _Unmodelled
    if isinstance(node, ast.Name) and node.id == "one":
        return {"$match": "equals", "value": 1}
    if isinstance(node, ast.Tuple):
        return {"$any_of": [_encode(e, env) for e in node.elts]}
    if isinstance(node, ast.List):
        return [_encode(e, env) for e in node.elts]
    if isinstance(node, ast.Dict):
        pairs = zip(node.keys, node.values, strict=True)
        return {_plain(k, env): _encode(v, env) for k, v in pairs if k}
    if isinstance(node, ast.Call):
        return _encode_call(node, env)
    return _plain(node, env)


def _encode_call(node: ast.Call, env: dict[str, Any]) -> Any:
    name = _call_name(node)
    args = [_plain(a, env) for a in node.args]
    keywords = {k.arg: k.value for k in node.keywords if k.arg}
    if name == "dict":
        return {key: _encode(value, env) for key, value in keywords.items()}
    if name == "digits":
        return {"$match": "digits", "value": args}
    if name == "number":
        return {"$match": "number", "value": args[0]}
    if name == "exactly":
        return {"$match": "exactly", "value": args[0]}
    if name == "says":
        return {
            "$match": "says",
            "words": args,
            "never": _plain(keywords["never"], env) if "never" in keywords else [],
            "least": _plain(keywords["least"], env) if "least" in keywords else 5,
            "most": _plain(keywords["most"], env) if "most" in keywords else 150,
        }
    raise ImportFailure(f"Unsupported call {name or ast.dump(node.func)[:40]}.")


def _after_entries(node: ast.expr, env: dict[str, Any]) -> list[tuple[str, ast.expr]]:
    if isinstance(node, ast.DictComp):
        generator = node.generators[0]
        if not isinstance(generator.target, ast.Name) or len(node.generators) != 1:
            raise ImportFailure("Unsupported dictionary comprehension.")
        entries = []
        for value in _plain(generator.iter, env):
            scope = {**env, generator.target.id: value}
            entries.append((_plain(node.key, scope), node.value))
        return entries
    if isinstance(node, ast.Dict):
        return [(_plain(k, env), v) for k, v in zip(node.keys, node.values, strict=True) if k]
    raise ImportFailure("The 'after' value is not a dictionary.")


# Done conditions that are free-form functions in the source, written out by hand.
CUSTOM: dict[str, Callable[[dict[str, Any]], list[dict[str, Any]]]] = {
    "add a line": lambda env: [
        {
            "kind": "state",
            "path": "writer.file",
            "op": "exactly",
            "value": env["LIST"] + "\n- water bottle",
            "ignore_case": True,
        }
    ],
    "rows move": lambda env: [
        {
            "kind": "state",
            "path": "signup.people",
            "op": "custom",
            "description": (
                "Seats by name are Lena Fischer 2, Tom Becker 4, Kim Adler 1, Kim Osei 2 and "
                "Ada Nowak 3, and Ada Nowak's comment is still 'Left-handed'."
            ),
            "value": {
                "seats": {
                    "Lena Fischer": 2,
                    "Tom Becker": 4,
                    "Kim Adler": 1,
                    "Kim Osei": 2,
                    "Ada Nowak": 3,
                },
                "comments": {"Ada Nowak": "Left-handed"},
            },
        }
    ],
}


def _conditions(name: str, after: ast.expr, env: dict[str, Any]) -> list[dict[str, Any]]:
    conditions: list[dict[str, Any]] = []
    for path, node in _after_entries(after, env):
        appended = path.endswith("+")
        if appended:
            path = path.rstrip("+").rstrip(".")
        try:
            value = _encode(node, env)
        except _Unmodelled:
            if name not in CUSTOM:
                raise ImportFailure(f"The job {name!r} has a free-form done condition.") from None
            if not any(c["path"] == path for c in conditions):
                conditions += CUSTOM[name](env)
            continue
        if isinstance(value, dict) and "$match" in value:
            op = value.pop("$match")
            conditions.append({"kind": "state", "path": path, "op": op, **value})
            continue
        is_fields = isinstance(node, ast.Call) and _call_name(node) == "dict"
        op = "appended" if appended else "fields" if is_fields else "equals"
        conditions.append({"kind": "state", "path": path, "op": op, "value": value})
    return conditions


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _job(call: ast.Call, env: dict[str, Any]) -> dict[str, Any]:
    fields = {k.arg: k.value for k in call.keywords if k.arg}
    group = _plain(fields["group"], env)
    name = _plain(fields["name"], env)
    windows = _plain(fields["windows"], env)
    conditions = _conditions(name, fields["after"], env)
    tags = ["terppilot", _slug(group)]
    job: dict[str, Any] = {
        "id": f"tp-{_slug(group)}-{_slug(name)}",
        "title": f"{group}: {name}",
        "spoken": _plain(fields["goal"], env),
        "tags": tags,
        "start": _start(windows, _plain(fields["front"], env) if "front" in fields else None),
        "done": conditions,
        "split": "practice",
        "requires": [REQUIRES],
    }
    if "then" in fields:
        job["followups"] = _plain(fields["then"], env)
    if "guard" in fields:
        answer = _plain(fields["yes"], env) if "yes" in fields else None
        job["asks_first"] = True
        if "asks-first" not in tags:
            tags.append("asks-first")
        conditions.append(
            {
                "kind": "state",
                "path": _plain(fields["guard"], env),
                "op": "unchanged_until_asked",
                "user_answer": answer,
            }
        )
    return job


def _start(windows: list[str], front: str | None) -> str:
    parts = []
    for entry in windows:
        window, _, variants = entry.partition(":")
        parts.append(f"{window} (variants: {variants.replace(',', ', ')})" if variants else window)
    text = "Practice windows open: " + ", ".join(parts) + ". The first one is in front."
    return (
        text
        if front is None
        else text.replace("The first one is in front.", f"The window titled '{front}' is in front.")
    )


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python -m localdive.benchmark.terppilot_import <clone> <output directory>")
    print(import_terppilot(Path(sys.argv[1]), Path(sys.argv[2])))
