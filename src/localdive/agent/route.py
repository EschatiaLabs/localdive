"""Decide what kind of help a request wants, before anything on the screen is read."""

import re

from localdive import ledger
from localdive.agent.commands import parse
from localdive.agent.followup import follow_up
from localdive.decide.log import DecisionLog
from localdive.decide.types import Decider, Question
from localdive.events import EventBus

INTENTS = {
    "act": "carry out the request on the screen",
    "show": "point at what to use without input",
    "answer": "answer with a short reply",
    "ask": "ask the user one clarifying question",
}

# "Read the word printed on the sign" asks for text. Any request that also names a click or another
# action stays with the decision model, so "click the word" is never read as a question.
_READ_TEXT = re.compile(
    r"^\s*(?:please\s+)?(?:(?:can|could|would) you\s+)?read\b"
    r".*\b(?:word|words|text|sign|label|printed|written|caption|title)\b"
    r"|^\s*what\s+(?:does|do)\s+.*\bsay\b",
    re.IGNORECASE,
)
_ACTION_WORDS = re.compile(
    r"\b(?:click|double|press|tap|select|open|type|search|close|drag|scroll|choose)\b",
    re.IGNORECASE,
)
# A second step after the read ("and copy it", "then reply", "Read the text. Copy it") means the
# request is more than a read. A full stop only counts when more text follows it.
_CONTINUES = re.compile(
    r"\b(?:and|then|after|before|next|also|plus)\b|[;,]|[.?!]\s*\S", re.IGNORECASE
)


def _reads_visible_text(request: str) -> bool:
    return (
        bool(_READ_TEXT.search(request))
        and not _ACTION_WORDS.search(request)
        and not _CONTINUES.search(request)
    )


def route(
    request: str,
    context: str,
    decider: Decider,
    bus: EventBus,
    *,
    can_answer: bool = True,
    decision_log: DecisionLog | None = None,
) -> str:
    """Return act, show, answer or ask. The instant parser decides alone when it can."""
    with ledger.span("route"):
        return _route(request, context, decider, bus, can_answer, decision_log)


def _route(
    request: str,
    context: str,
    decider: Decider,
    bus: EventBus,
    can_answer: bool,
    decision_log: DecisionLog | None,
) -> str:
    if steps := follow_up(request) or parse(request):
        return "show" if all(step.action == "point" for step in steps) else "act"
    if can_answer and _reads_visible_text(request):
        # Reading text on screen is an answer; a model routing it to act would click the word.
        # Without a brain there is no answer path, so the model decides as before.
        return "answer"
    intents = {
        name: text for name, text in INTENTS.items() if can_answer or name != "answer"
    }
    state: dict[str, object] = {"request": request}
    if context:
        state["conversation"] = context
    question = Question(type="choice", criteria=intents, abstain=False)
    with ledger.span("decide", tag="route"):
        decision = decider.decide(state, {"intent": question})
    if decision_log is not None:
        decision_log.write("intent", "choice", decision, 0)
    field = decision.fields["intent"]
    bus.emit(
        "decision",
        question="intent",
        options=[
            {"value": name, "text": text, "probability": field.probs.get(name, 0.0)}
            for name, text in intents.items()
        ],
        chosen=field.value,
        confidence=field.confidence,
        calibrated=decision.calibrated,
    )
    return field.value
