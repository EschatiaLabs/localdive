"""Google's Gemini API: what differs from other OpenAI-compatible servers, and its Decisions API."""

from __future__ import annotations

import time
from typing import Any

import httpx

from localdive import ledger
from localdive.providers.openai_compat import OpenAICompatBrain


def is_decision_model(model: object) -> bool:
    """Whether the model answers on the Decisions API, which has no chat endpoint."""
    name = str(model or "").lower().removeprefix("models/")
    return name.startswith("gemini-decision")


class GeminiDecisions(OpenAICompatBrain):
    """The Decisions API. It returns a probability for every option and writes no text.

    The address may be the OpenAI-compatible one of the other roles, so that all of them can
    share one base_url and one key.
    """

    def __init__(self, base_url: str, model: str, **options: Any) -> None:
        super().__init__(base_url.rstrip("/").removesuffix("/openai"), model, **options)
        self.vision = False
        # Google reads a Bearer token on this address as OAuth, so the key has its own header.
        scheme, _, key = self._client.headers.pop("Authorization", "").partition(" ")
        if scheme and key:
            self._client.headers["x-goog-api-key"] = key

    def load(self) -> float:
        """Nothing to load: Google keeps the model ready."""
        return 0.0

    def answers(self, text: str, questions: dict[str, dict[str, Any]]) -> dict[str, Any]:
        """Answer all questions about the text in one request, under the same keys."""
        body = {"model": self.model, "input": text, "questions": questions}
        started = time.monotonic()
        with self._errors(f"waiting for {self.model} to answer", self.timeout):
            response: httpx.Response = self._client.post(f"{self.base_url}/decisions", json=body)
            response.raise_for_status()
            data = response.json()
            ledger.note_usage(data)
            found = {name: data["answers"][name] for name in questions}
        self._emit("call", time.monotonic() - started)
        return found


__all__ = ["GeminiDecisions", "is_decision_model"]
