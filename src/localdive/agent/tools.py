from copy import deepcopy
from typing import Any


def _schema(
    name: str,
    description: str,
    properties: dict[str, Any],
    required: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required or [],
                "additionalProperties": False,
            },
        },
    }


TOOLS = [
    _schema(
        "click",
        "Click a visible interface element.",
        {
            "target": {"type": "string", "description": "Visible element to click."},
            "button": {"type": "string", "enum": ["left", "right", "middle"], "default": "left"},
            "double": {"type": "boolean", "default": False},
        },
        ["target"],
    ),
    _schema(
        "type_text",
        "Type text, optionally after clicking a target field.",
        {
            "text": {"type": "string"},
            "target": {"type": "string", "description": "Optional field to focus first."},
            "enter": {"type": "boolean", "default": False},
        },
        ["text"],
    ),
    _schema(
        "press_keys",
        "Press a keyboard shortcut.",
        {"keys": {"type": "array", "items": {"type": "string"}, "minItems": 1}},
        ["keys"],
    ),
    _schema(
        "scroll",
        "Scroll at the pointer or a visible target.",
        {
            "direction": {"type": "string", "enum": ["up", "down", "left", "right"]},
            "amount": {"type": "integer", "minimum": 1, "default": 5},
            "target": {"type": "string"},
        },
        ["direction"],
    ),
    _schema(
        "drag",
        "Drag one visible element to another.",
        {
            "from_target": {"type": "string"},
            "to_target": {"type": "string"},
        },
        ["from_target", "to_target"],
    ),
    _schema(
        "drag_between",
        "Drag between two points on the screenshot. Coordinates run from 0 to 1000 from "
        "the screenshot's left and top edges. Both points must be inside the active window.",
        {
            "from_x": {"type": "integer", "minimum": 0, "maximum": 1000},
            "from_y": {"type": "integer", "minimum": 0, "maximum": 1000},
            "to_x": {"type": "integer", "minimum": 0, "maximum": 1000},
            "to_y": {"type": "integer", "minimum": 0, "maximum": 1000},
        },
        ["from_x", "from_y", "to_x", "to_y"],
    ),
    _schema(
        "open",
        "Open an app, URL or local path.",
        {"what": {"type": "string"}},
        ["what"],
    ),
    _schema(
        "point",
        "Draw a pointer at a visible element without clicking.",
        {
            "target": {"type": "string"},
            "note": {"type": "string", "default": ""},
        },
        ["target"],
    ),
    _schema(
        "wait",
        "Wait before taking another screenshot.",
        {"seconds": {"type": "number", "minimum": 0, "exclusiveMaximum": 60}},
        ["seconds"],
    ),
    _schema(
        "say",
        "Say a short message to the user.",
        {"text": {"type": "string"}},
        ["text"],
    ),
    _schema(
        "ask_user",
        "Ask the user a yes or no question.",
        {"question": {"type": "string"}},
        ["question"],
    ),
    _schema(
        "done",
        "Finish a successful task.",
        {"summary": {"type": "string"}},
        ["summary"],
    ),
    _schema(
        "fail",
        "Finish a task that cannot be completed.",
        {"reason": {"type": "string"}},
        ["reason"],
    ),
]

#: Only offered when the configuration names a Playwright MCP server.
BROWSER_TOOLS = [
    _schema(
        "browser_navigate",
        "Open a web page in the automated browser. Use the browser tools for tasks on web pages.",
        {"url": {"type": "string", "description": "Whole address, starting with https://."}},
        ["url"],
    ),
    _schema(
        "browser_click",
        "Click a control of the page in the automated browser.",
        {"target": {"type": "string", "description": "Name or ref of the control."}},
        ["target"],
    ),
    _schema(
        "browser_type",
        "Replace the text of a field of the page in the automated browser.",
        {
            "text": {"type": "string"},
            "target": {"type": "string", "description": "Name or ref of the field."},
            "enter": {"type": "boolean", "default": False},
        },
        ["text", "target"],
    ),
]

SHOW_TOOLS = {"point", "wait", "say", "ask_user", "done", "fail"}


def normalize_mode(mode: str) -> str:
    normalized = mode.strip().lower().replace("_", " ")
    if normalized in {"show", "show me"}:
        return "show"
    if normalized == "do":
        return "do"
    raise ValueError("Mode must be 'do' or 'show'")


def tool_schemas(mode: str = "do", *, browser: bool = False) -> list[dict[str, Any]]:
    normalized = normalize_mode(mode)
    if normalized == "do":
        selected = [*TOOLS, *BROWSER_TOOLS] if browser else TOOLS
    else:
        selected = [tool for tool in TOOLS if tool["function"]["name"] in SHOW_TOOLS]
    return deepcopy(selected)


def tool_names(mode: str = "do", *, browser: bool = False) -> set[str]:
    return {tool["function"]["name"] for tool in tool_schemas(mode, browser=browser)}
