"""The second check of a lip reading: the decider says how much sense a sentence makes.

Many words look the same on the lips, so the reader gives a few guesses. The decider is the model
that localdive uses anyway. It never writes a word, and nobody waits for one that has to load.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass

log = logging.getLogger(__name__)

PATIENCE = 3.0
"""Seconds for the model. Then the guess is chosen with the answers that are there."""
DOUBT = 0.99
"""Below this the reading is shown as unsure."""
CLEAR_LEAD = 0.2
"""A first guess this far ahead is not compared with the others: one question, not five."""
WEIGHT = 0.2
MOST = 5
INSTRUCTIONS = (
    "You check sentences written by a lip-reading model. Say yes when the sentence is correct "
    "English that a person would really say, for example a request to a computer. Say no when "
    "words are wrong, made up or do not belong together. Reply with only yes or no."
)
COMMANDS = {
    "open",
    "close",
    "quit",
    "launch",
    "start",
    "switch",
    "go",
    "show",
    "hide",
    "search",
    "find",
    "look",
    "scroll",
    "click",
    "press",
    "tap",
    "select",
    "type",
    "write",
    "send",
    "reply",
    "create",
    "make",
    "set",
    "turn",
    "play",
    "pause",
    "stop",
    "save",
    "delete",
    "copy",
    "paste",
    "undo",
    "next",
    "read",
}

Sense = Callable[[Sequence[str]], "list[float] | None"]
"""How much sense each sentence makes, 0 to 1. None when there is no model to ask, and fewer than
the sentences when it is slow."""


@dataclass(frozen=True)
class Guess:
    text: str
    score: float
    """The lip reader's own, closer to 0 is better."""


def choose(guesses: Sequence[Guess], sense: Sense | None = None) -> tuple[str, bool]:
    """The guess to show, and False when the model doubts it. ``guesses`` come best first."""
    clear = len(guesses) < 2 or guesses[0].score - guesses[1].score >= CLEAR_LEAD
    asked = guesses[: 1 if clear else MOST]
    answers = sense([guess.text for guess in asked]) if sense else None
    if not answers:
        # Without the model: the first one that starts like a request.
        likely = (g for g in guesses[:MOST] if g.text.split()[0] in COMMANDS)
        return next(likely, guesses[0]).text, True
    marks = [
        guess.score + WEIGHT * math.log(max(answer, 1e-4))
        for guess, answer in zip(asked, answers, strict=False)
    ]
    best = max(range(len(marks)), key=marks.__getitem__)
    return asked[best].text, answers[best] >= DOUBT


def yes(table: dict[str, float]) -> float | None:
    """The share of yes in the probabilities of the first token."""
    shares = {"yes": 0.0, "no": 0.0}
    for token, value in table.items():
        if (word := token.strip().lower()) in shares:
            shares[word] += math.exp(value)
    total = sum(shares.values())
    return shares["yes"] / total if total else None


def ask_decider(texts: Sequence[str]) -> Iterator[float]:
    """Load the decider and ask about each text."""
    from localdive.config import load_config, resolve_decider
    from localdive.providers import OllamaBrain, OpenAICompatBrain, make_brain

    settings = {"timeout": 60, "vision": False, **resolve_decider(load_config())}
    brain = make_brain(settings, role="decider")
    assert isinstance(brain, OllamaBrain | OpenAICompatBrain)
    try:
        brain.load()
        for text in texts:
            messages = [
                {"role": "system", "content": INSTRUCTIONS},
                {"role": "user", "content": text},
            ]
            answer = yes(brain.first_token(messages))
            if answer is None:  # The server gives no probabilities.
                return
            yield answer
    finally:
        brain.close()


class Check:
    """Asks the model on a thread of its own, about one reading at a time."""

    def __init__(
        self,
        ask: Callable[[Sequence[str]], Iterator[float]] = ask_decider,
        patience: float = PATIENCE,
    ) -> None:
        self._ask = ask
        self._patience = patience
        self._busy = threading.Lock()

    def warm(self) -> None:
        """Load the model while the user is still mouthing."""
        if self._busy.acquire(blocking=False):
            self._start([], [], threading.Event())

    def __call__(self, texts: Sequence[str]) -> list[float] | None:
        """The answers that came in time. A model that has to load goes on for the next reading."""
        deadline = time.monotonic() + self._patience
        if not self._busy.acquire(timeout=self._patience):
            return None
        answers: list[float] = []
        enough = threading.Event()
        self._start(texts, answers, enough).wait(max(0.0, deadline - time.monotonic()))
        enough.set()
        return list(answers) or None

    def _start(
        self, texts: Sequence[str], answers: list[float], enough: threading.Event
    ) -> threading.Event:
        done = threading.Event()

        def run() -> None:
            try:
                for answer in self._ask(texts):
                    answers.append(answer)
                    if enough.is_set():
                        break
            except Exception:  # No model, no server: the rules choose.
                log.debug("the lip reading was not checked", exc_info=True)
            finally:
                self._busy.release()
                done.set()

        threading.Thread(target=run, name="localdive-lips-check", daemon=True).start()
        return done
