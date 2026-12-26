"""Opt-in log of what the decider answered, without anything the user said or saw."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from .types import Decision


class DecisionLog:
    """Append one JSON line per decision. Option values are ids such as e3, never their text."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def write(
        self,
        question: str,
        kind: Literal["choice", "score", "noul"],
        decision: Decision,
        step: int,
    ) -> None:
        """Record the probabilities before calibration, which is what a temperature is fitted on.

        source is "answers" when the server gave no token probabilities. The probabilities are then
        shares of equal answers, and no temperature applies to them.
        """
        field = decision.fields[question]
        record = {
            "time": datetime.now(timezone.utc).isoformat(),
            "question": question,
            "kind": kind,
            "language": decision.language,
            "model": decision.model,
            "source": "answers" if field.raw_probs is None else "tokens",
            "probs": field.probs if field.raw_probs is None else field.raw_probs,
            "chosen": field.value,
            "step": step,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
