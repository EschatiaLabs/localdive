"""Fit decider temperatures on the decisions of judged desktop runs.

  python tests/desktop/fit_temperatures.py results/linux results/windows --out my-decider.json

Set <profile>.decider.calibration to the written file to use it. Every decision of a passed task
counts as right and every decision of a failed task as wrong, because only whole tasks are judged.
Invalid runs, abstentions and answers without token probabilities are left out. A group gets a
temperature when it has enough decisions, with right and wrong ones among them: passed tasks alone
would push every probability to 100 %.
"""

import argparse
import json
import math
import sys
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from run import load

from localdive.decide.calibrate import EPS, load_calibration, rescale
from localdive.decide.types import UNKNOWN

LOWEST, HIGHEST = 0.1, 10.0
# The probabilities of one decision, the place of the chosen option, and whether it was right.
Sample = tuple[list[float], int, bool]


def judged(folders: Sequence[Path]) -> list[dict[str, Any]]:
    """Return the usable decisions, each with the verdict on its task as "right"."""
    found = []
    for folder in folders:
        verdicts = {
            row["attempt"]: row["passed"]
            for row in load(folder)
            if row.get("attempt") and row["passed"] is not None
        }
        file = folder / "decisions.jsonl"
        if not file.exists():
            continue
        for line in file.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if (
                row["attempt"] in verdicts
                and row["source"] == "tokens"
                and row["chosen"] != UNKNOWN
            ):
                found.append({**row, "right": verdicts[row["attempt"]]})
    return found


def loss(samples: Sequence[Sample], temperature: float) -> float:
    """Return the mean log loss of the confidence in the chosen option."""
    total = 0.0
    for probs, chosen, right in samples:
        confidence = rescale(probs, temperature)[chosen]
        total -= math.log(max(confidence if right else 1 - confidence, EPS))
    return total / len(samples)


def fit(samples: Sequence[Sample]) -> float:
    """Return the temperature with the lowest loss, from a coarse and then a fine search."""
    low, high = math.log(LOWEST), math.log(HIGHEST)
    best = 0.0
    for _ in range(2):
        width = (high - low) / 60
        places = [low + width * index for index in range(61)]
        best = min(places, key=lambda place: loss(samples, math.exp(place)))
        low, high = max(best - width, math.log(LOWEST)), min(best + width, math.log(HIGHEST))
    return math.exp(best)


def calibration(
    rows: Sequence[dict[str, Any]], minimum: int
) -> tuple[dict[str, object], list[str]]:
    """Return the calibration and one line per group about what was fitted or why it was not."""
    groups: dict[str, list[Sample]] = defaultdict(list)
    for row in rows:
        values = list(row["probs"])
        sample = (list(row["probs"].values()), values.index(row["chosen"]), row["right"])
        groups[f"{row['kind']}:{row['language']}"].append(sample)
    temperatures: dict[str, float] = {}
    used = 0
    notes = []
    for name, samples in sorted(groups.items()):
        right = sum(sample[2] for sample in samples)
        counts = f"{name}: {len(samples)} decisions, {right} right"
        if len(samples) < minimum:
            notes.append(f"{counts}, skipped: fewer than {minimum}")
        elif right in (0, len(samples)):
            notes.append(f"{counts}, skipped: needs right and wrong decisions")
        elif not LOWEST * 1.01 < (best := fit(samples)) < HIGHEST * 0.99:
            notes.append(f"{counts}, skipped: no temperature from {LOWEST} to {HIGHEST} fits")
        else:
            temperatures[name] = round(best, 4)
            used += len(samples)
            before, after = loss(samples, 1.0), loss(samples, best)
            notes.append(f"{counts}, temperature {best:.4f}, log loss {before:.3f} -> {after:.3f}")
    fitted_on = f"localdive desktop runs, {used} decisions"
    return {"temperatures": temperatures, "fitted_on": fitted_on}, notes


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("folders", nargs="+", type=Path, help="result folders of run.py")
    parser.add_argument("--out", type=Path, required=True, help="calibration file to write")
    parser.add_argument("--model", help="use only the decisions of this decider model")
    parser.add_argument("--minimum", type=int, default=100, help="decisions a group needs")
    options = parser.parse_args(arguments)

    rows = judged(options.folders)
    models = sorted({row["model"] for row in rows})
    if options.model:
        rows = [row for row in rows if row["model"] == options.model]
    elif len(models) > 1:
        print(f"the runs used several deciders, choose one with --model: {', '.join(models)}")
        return 1
    result, notes = calibration(rows, options.minimum)
    print("\n".join(notes) or "no judged decisions found")
    if not result["temperatures"]:
        print("no temperature was fitted, nothing was written")
        return 1
    options.out.parent.mkdir(parents=True, exist_ok=True)
    options.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    load_calibration(options.out)
    print(f"wrote {options.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
