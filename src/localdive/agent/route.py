"""Decide what kind of help a request wants, before anything on the screen is read."""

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
