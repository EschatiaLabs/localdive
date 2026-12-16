import asyncio
import json
from collections.abc import Callable
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import Context, Elicit, ElicitationResult, MCPServer, Resolve
from mcp.types import ImageContent, TextContent
from pydantic import BaseModel

from localdive import api
from localdive.agent.decision import ConfirmationUnavailable
from localdive.perception.screen import active_window
from localdive.safety.policy import SafetyPolicy


class RiskConfirmation(BaseModel):
    approved: bool


# Plain resolver outcome for "the client cannot be asked" (no form elicitation
# capability). It is not schema-validated, unlike an elicited RiskConfirmation,
# and lets run_task keep its ConfirmationUnavailable behaviour instead of
# treating an unaskable client as a decline.
_UNAVAILABLE = "confirmation-unavailable"

Confirmation = ElicitationResult[RiskConfirmation]
ConfirmationOutcome = RiskConfirmation | Elicit[RiskConfirmation] | str


def _can_elicit(ctx: Context) -> bool:
    try:
        capabilities = ctx.client_capabilities
    except Exception:
        return False
    elicitation = capabilities.elicitation if capabilities is not None else None
    # A bare elicitation capability counts as form support; url-only does not.
    return elicitation is not None and (elicitation.form is not None or elicitation.url is None)


def _approved(confirmation: Confirmation) -> bool:
    return (
        confirmation.action == "accept"
        and isinstance(confirmation.data, RiskConfirmation)
        and confirmation.data.approved
    )


def _policy(allow_risky: bool) -> SafetyPolicy:
    runtime = api._get_runtime()
    return SafetyPolicy(
        yolo=allow_risky or bool(runtime.config.get("allow_risky") or runtime.config.get("yolo")),
        dry_run=bool(runtime.config.get("dry_run")),
    )


async def _run_action(
    confirmation: Confirmation,
    allow_risky: bool,
    action: str,
    arguments: dict[str, Any],
    call: Callable[[], dict[str, Any]],
) -> dict[str, Any]:
    runtime = api._get_runtime()
    decision = _policy(allow_risky).evaluate(action, arguments, active_window().title)
    if not decision.confirmation_required or runtime.overlay is not None:
        return call()
    if not _approved(confirmation):
        return {
            "ok": False,
            "error": (
                "Risky action refused. The client must support elicitation and approve "
                "the action, or the server must allow risky actions."
            ),
        }
    with api._approved_risk():
        return call()


def create_server(
    *,
    allow_risky: bool = False,
    config: dict[str, Any] | None = None,
) -> MCPServer:
    if config is not None:
        api.configure(config)
    server = MCPServer("localdive")

    # Confirmation goes through Resolve so it works on the 2026-07-28
    # protocol, where elicitation rides InputRequiredResult instead of a
    # server-to-client back-channel. A resolver that returns a plain
    # RiskConfirmation(approved=False) did not ask (no confirmation needed,
    # or the overlay will ask); the tool body re-checks the policy before
    # treating anything as approved.
    def _action_confirmation(
        ctx: Context, action: str, arguments: dict[str, Any]
    ) -> ConfirmationOutcome:
        runtime = api._get_runtime()
        decision = _policy(allow_risky).evaluate(action, arguments, active_window().title)
        if not decision.confirmation_required or runtime.overlay is not None:
            return RiskConfirmation(approved=False)
        if not _can_elicit(ctx):
            return _UNAVAILABLE
        return Elicit(f"Allow {action}? {decision.reason}", RiskConfirmation)

    def _click_confirmation(
        ctx: Context,
        target: str | None = None,
        x: int | None = None,
        y: int | None = None,
        button: str = "left",
        double: bool = False,
    ) -> ConfirmationOutcome:
        arguments = {"target": target, "x": x, "y": y, "button": button, "double": double}
        return _action_confirmation(ctx, "click", arguments)

    def _type_text_confirmation(
        ctx: Context, text: str, target: str | None = None, enter: bool = False
    ) -> ConfirmationOutcome:
        arguments = {"text": text, "target": target, "enter": enter}
        return _action_confirmation(ctx, "type_text", arguments)

    def _press_keys_confirmation(ctx: Context, keys: list[str]) -> ConfirmationOutcome:
        return _action_confirmation(ctx, "press_keys", {"keys": keys})

    def _scroll_confirmation(
        ctx: Context, direction: str, amount: int = 5, target: str | None = None
    ) -> ConfirmationOutcome:
        arguments = {"direction": direction, "amount": amount, "target": target}
        return _action_confirmation(ctx, "scroll", arguments)

    def _open_confirmation(ctx: Context, what: str) -> ConfirmationOutcome:
        return _action_confirmation(ctx, "open", {"what": what})

    def _run_task_confirmation(
        ctx: Context,
        goal: str,
        mode: Literal["do", "show", "auto"] = "do",
        max_steps: int = 25,
    ) -> ConfirmationOutcome:
        # Confirmations arise mid-task, after Resolve has run, so run_task
        # asks once up front: approving covers the risky and low-confidence
        # confirmations for this goal, declining runs the task with those
        # confirmations refused.
        runtime = api._get_runtime()
        if allow_risky or runtime.overlay is not None:
            return RiskConfirmation(approved=False)
        if not _can_elicit(ctx):
            return _UNAVAILABLE
        return Elicit(
            "Approve the confirmations that arise during this run_task goal "
            f"(risky or low-confidence actions) without being asked again? Goal: {goal}",
            RiskConfirmation,
        )

    @server.tool()
    def screenshot(
        monitor: int | None = None,
        max_side: int = 1280,
    ) -> list[TextContent | ImageContent] | dict[str, Any]:
        result = api.screenshot(monitor, max_side)
        if not result.get("ok"):
            return result
        metadata = {
            "ok": True,
            "width": result["width"],
            "height": result["height"],
            "monitor": result["monitor"],
        }
        return [
            TextContent(type="text", text=json.dumps(metadata)),
            ImageContent(type="image", data=result["png_base64"], mimeType="image/png"),
        ]

    @server.tool()
    def locate(target: str) -> dict[str, Any]:
        return api.locate(target)

    @server.tool()
    async def click(
        confirmation: Annotated[Confirmation, Resolve(_click_confirmation)],
        target: str | None = None,
        x: int | None = None,
        y: int | None = None,
        button: str = "left",
        double: bool = False,
    ) -> dict[str, Any]:
        arguments = {"target": target, "x": x, "y": y, "button": button, "double": double}
        return await _run_action(
            confirmation,
            allow_risky,
            "click",
            arguments,
            lambda: api.click(target, x, y, button, double),
        )

    @server.tool()
    async def type_text(
        confirmation: Annotated[Confirmation, Resolve(_type_text_confirmation)],
        text: str,
        target: str | None = None,
        enter: bool = False,
    ) -> dict[str, Any]:
        arguments = {"text": text, "target": target, "enter": enter}
        return await _run_action(
            confirmation,
            allow_risky,
            "type_text",
            arguments,
            lambda: api.type_text(text, target, enter),
        )

    @server.tool()
    async def press_keys(
        confirmation: Annotated[Confirmation, Resolve(_press_keys_confirmation)],
        keys: list[str],
    ) -> dict[str, Any]:
        return await _run_action(
            confirmation,
            allow_risky,
            "press_keys",
            {"keys": keys},
            lambda: api.press_keys(keys),
        )

    @server.tool()
    async def scroll(
        confirmation: Annotated[Confirmation, Resolve(_scroll_confirmation)],
        direction: str,
        amount: int = 5,
        target: str | None = None,
    ) -> dict[str, Any]:
        arguments = {"direction": direction, "amount": amount, "target": target}
        return await _run_action(
            confirmation,
            allow_risky,
            "scroll",
            arguments,
            lambda: api.scroll(direction, amount, target),
        )

    @server.tool()
    async def open(
        confirmation: Annotated[Confirmation, Resolve(_open_confirmation)],
        what: str,
    ) -> dict[str, Any]:
        return await _run_action(
            confirmation,
            allow_risky,
            "open",
            {"what": what},
            lambda: api.open(what),
        )

    @server.tool()
    def point(target: str, note: str = "") -> dict[str, Any]:
        return api.point(target, note)

    @server.tool()
    def say(text: str) -> dict[str, Any]:
        return api.say(text)

    @server.tool()
    def listen(seconds: float = 8.0) -> dict[str, Any]:
        return api.listen(seconds)

    @server.tool()
    async def run_task(
        confirmation: Annotated[Confirmation, Resolve(_run_task_confirmation)],
        goal: str,
        mode: Literal["do", "show", "auto"] = "do",
        max_steps: int = 25,
    ) -> dict[str, Any]:
        runtime = api._get_runtime()
        if allow_risky:
            with api._approved_risk():
                return await asyncio.to_thread(api.run_task, goal, mode, max_steps)
        if runtime.overlay is not None:
            return await asyncio.to_thread(api.run_task, goal, mode, max_steps)

        def confirm(prompt: str) -> bool:
            if confirmation.action == "accept" and confirmation.data == _UNAVAILABLE:
                raise ConfirmationUnavailable
            return _approved(confirmation)

        with api._with_task_confirmer(confirm):
            return await asyncio.to_thread(api.run_task, goal, mode, max_steps)

    @server.tool()
    def status() -> dict[str, Any]:
        return api.status()

    return server


# Only the hosts the SDK's DNS-rebinding protection covers; other loopback
# addresses (the rest of 127.0.0.0/8) would bind without that protection.
_HTTP_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _http_bind(http: str) -> tuple[str, int]:
    host, separator, port_text = http.rpartition(":")
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    if not separator or host not in _HTTP_HOSTS:
        raise ValueError("MCP HTTP only binds 127.0.0.1, localhost or ::1")
    port = int(port_text)
    if not 1 <= port <= 65535:
        raise ValueError("Port must be between 1 and 65535")
    return host, port


def main(http: str | None = None, allow_risky: bool = False) -> None:
    if http is None:
        create_server(allow_risky=allow_risky).run()
        return
    host, port = _http_bind(http)
    create_server(allow_risky=allow_risky).run("streamable-http", host=host, port=port)


if __name__ == "__main__":
    main()
