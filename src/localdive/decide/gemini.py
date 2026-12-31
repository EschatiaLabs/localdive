"""Decisions from Gemini Decision, which returns a calibrated probability for every option."""

from __future__ import annotations

import math
import time
from typing import Any

from PIL import Image

from localdive.providers.gemini import GeminiDecisions
from localdive.providers.openai_compat import ProviderError

from .prompt import CompiledField, Language, compile_request
from .types import Decision, FieldResult, Question


class GeminiDecider:
    """Ask every field in one request. Only text is sent, never the screenshot."""

    def __init__(self, client: GeminiDecisions, *, language: Language = "en") -> None:
        self.client = client
        self.model = client.model
        self.language = language

    def load(self) -> float:
        return self.client.load()

    def decide(
        self,
        state: dict[str, object],
        questions: dict[str, Question],
        *,
        image: Image.Image | None = None,
    ) -> Decision:
        started = time.perf_counter()
        fields = compile_request(state, questions, language=self.language).fields
        asked = {f"q{index}": _question(field) for index, field in enumerate(fields)}
        answers = self.client.answers(f"State:\n{fields[0].state}", asked)
        results: dict[str, FieldResult] = {}
        for key, field in zip(asked, fields, strict=True):
            probs = _probabilities(field, answers[key])
            if probs is None:
                raise ProviderError(
                    f"{self.model} gave no probabilities for {field.name}.",
                    "invalid",
                    "Try again. If it repeats, choose another decision model.",
                )
            selected = max(range(len(probs)), key=probs.__getitem__)
            by_value = dict(zip(field.values, probs, strict=True))
            results[field.name] = FieldResult(
                value=field.values[selected],
                probs=by_value,
                confidence=probs[selected],
                raw_probs=by_value,
            )
        return Decision(
            fields=results,
            model=self.model,
            latency_s=time.perf_counter() - started,
            calibrated=True,
            language=self.language,
        )


def _question(field: CompiledField) -> dict[str, Any]:
    """The model never sees the key of a question, so the instructions name the field.

    Letters are the option keys because the API limits what a key may contain and sorts them.
    """
    name = field.name.replace("_", " ")
    if field.kind == "noul":
        return {
            "type": "noul",
            "instructions": f"{name.capitalize()}? Judge only from the state of the desktop.",
        }
    return {
        "type": "choice",
        "instructions": (
            "You choose the right answer for a desktop assistant. "
            f"Which option is the best {name} for this state?"
        ),
        "criteria": dict(zip(field.symbols, field.lines, strict=True)),
    }


def _probabilities(field: CompiledField, answer: Any) -> list[float] | None:
    if not isinstance(answer, dict):
        return None
    if field.kind == "noul":
        yes = answer.get("noul")
        listed = {"no": 1 - yes, "yes": yes} if _is_share(yes) else {}
        values = [listed.get(value) for value in field.values]
    else:
        table = answer.get("probabilities")
        # An option may be left out when its probability rounds to zero.
        values = (
            [table.get(symbol, 0.0) for symbol in field.symbols] if isinstance(table, dict) else []
        )
    shares = [float(value) for value in values if _is_share(value)]
    total = sum(shares)
    if len(shares) != len(field.values) or total <= 0:
        return None
    return [share / total for share in shares]


def _is_share(value: Any) -> bool:
    return (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and math.isfinite(value)
        and 0 <= value <= 1
    )
