import json

import pytest
from PIL import Image

from localdive.interfaces import Shot
from localdive.omni import tools
from localdive.omni.tools import DesktopTools, box_to_point, from_api, grid_to_screen


class FakeApi:
    """localdive.api as the tools use it. answers maps a call to its answer."""

    def __init__(self, **answers):
        self.calls = []
        self.answers = answers

    def _answer(self, name, *args, **kwargs):
        self.calls.append((name, args, kwargs))
        answer = self.answers.get(name, {"ok": True, "summary": f"{name} done"})
        return answer(*args, **kwargs) if callable(answer) else answer

    def click(self, target=None, x=None, y=None, button="left", double=False):
        return self._answer("click", target, x=x, y=y, button=button, double=double)

    def type_text(self, text, target=None, enter=False):
        return self._answer("type_text", text, target, enter)

    def press_keys(self, keys):
        return self._answer("press_keys", keys)

    def scroll(self, direction, amount=5, target=None):
        return self._answer("scroll", direction, amount, target)

    def open(self, what):
        return self._answer("open", what)

    def point(self, target, note=""):
        return self._answer("point", target, note=note)

    def locate(self, target, **how):
        return self._answer("locate", target, **how)

    def controls(self):
        # Only read, so it is not one of the calls the tests compare.
        return self.answers.get("controls", {"ok": True, "controls": []})


class FakeOverlay:
    def __init__(self):
        self.points = []
        self.cleared = 0

    def show_point(self, point, label=""):
        self.points.append((point, label))

    def clear(self):
        self.cleared += 1


def _retina_shot():
    # A 2880 x 1800 capture of a 1440 x 900 point display, second monitor at x = 1440 points.
    return Shot(Image.new("RGB", (2880, 1800)), 2, (2880, 0), 2.0)


def test_the_schema_matches_the_research_notes():
    names = [tool["function"]["name"] for tool in tools.TOOLS]
    assert names == [
        "annotate_screen",
        "click",
        "double_click",
        "right_click",
        "type_text",
        "press_keys",
        "scroll",
        "open_app",
        "open_url",
        "wait",
        "control_task",
    ]
    for name in ("click", "double_click", "right_click", "type_text"):
        schema = next(tool for tool in tools.TOOLS if tool["function"]["name"] == name)
        box = schema["function"]["parameters"]["properties"]["box"]
        assert "only when the element has no readable text" in box["description"]
        assert "box" not in schema["function"]["parameters"]["required"]
    assert [t["function"]["name"] for t in tools.tool_schemas("show")] == list(tools.SHOW_TOOLS)
    assert tools.tool_schemas("observe") == []
    json.dumps(tools.TOOLS)


def _properties(schemas, name):
    return next(t for t in schemas if t["function"]["name"] == name)["function"]["parameters"][
        "properties"
    ]


def test_click_boxes_are_offered_only_when_turned_on():
    off = tools.tool_schemas("do")
    on = tools.tool_schemas("do", click_boxes=True)
    for name in tools.BOX_TOOLS:
        assert "box" not in _properties(off, name)
        assert "box" in _properties(on, name)
    assert "box" in _properties(off, "annotate_screen")["items"]["items"]["properties"]
    assert "box" in _properties(tools.TOOLS, "click")  # the shared schema is left alone


def test_prompts_per_mode():
    assert "annotate_screen" in tools.system_prompt("do")
    assert tools.system_prompt("show").endswith(tools.SHOW_PROMPT)
    assert "no tools" in tools.system_prompt("observe")


def test_grid_points_land_on_the_desktop_of_a_retina_monitor():
    shot = _retina_shot()
    assert grid_to_screen(shot, 0, 0) == (1440, 0)
    assert grid_to_screen(shot, 1000, 1000) == (2880, 900)
    assert grid_to_screen(shot, 500, 500) == (2160, 450)
    assert grid_to_screen(shot, -5, 2000) == (1440, 900)
    point = box_to_point(shot, [400, 400, 600, 600], "here")
    assert (point.x, point.y, point.note) == (2160, 450, "here")
    assert point.box == (2016, 360, 288, 180)


@pytest.mark.parametrize(
    ("answer", "status"),
    [
        ({"ok": True, "summary": "Clicked"}, "done"),
        ({"ok": False, "code": "declined", "error": "You said no"}, "declined"),
        ({"ok": False, "code": "needs_user", "error": "waiting", "reason": "policy"}, "blocked"),
        ({"ok": False, "code": "stopped", "error": "Task stopped"}, "cancelled"),
        ({"ok": False, "code": "not_found", "error": "No Send button"}, "failed"),
    ],
)
def test_api_answers_become_the_statuses_of_the_notes(answer, status):
    assert from_api(answer)["status"] == status


def test_result_content_stays_small():
    text = tools.result_content({"status": "failed", "reason": "x" * 5000})
    assert len(text.encode()) <= tools.RESULT_BYTES
    assert json.loads(text)["status"] == "failed"


def test_click_tools_use_the_resolver_first():
    api = FakeApi()
    desktop = DesktopTools(api)
    assert desktop.run("click", {"target": "Send button"}, None)["status"] == "done"
    desktop.run("double_click", {"target": "file"}, None)
    desktop.run("right_click", {"target": "file"}, None)
    assert [call[2]["double"] for call in api.calls] == [False, True, False]
    assert [call[2]["button"] for call in api.calls] == ["left", "left", "right"]
    assert all(call[1] == (call[1][0],) and call[2]["x"] is None for call in api.calls)


def test_the_box_is_the_last_fallback_of_a_click():
    def click(target=None, **kwargs):
        if target:
            return {"ok": False, "code": "not_found", "error": "not found"}
        return {"ok": True, "summary": "Clicked"}

    api = FakeApi(click=click)
    result = DesktopTools(api, click_boxes=True).run(
        "click", {"target": "icon", "box": [400, 400, 600, 600]}, _retina_shot()
    )
    assert result["status"] == "done"
    assert "box" in result["note"]
    assert api.calls[1][2]["x"] == 2160 and api.calls[1][2]["y"] == 450


def test_no_box_fallback_when_boxes_are_off_or_the_click_was_refused():
    def not_found(target=None, **kwargs):
        return {"ok": False, "code": "not_found", "error": "not found"}

    api = FakeApi(click=not_found)
    off = DesktopTools(api)  # boxes are off by default
    assert (
        off.run("click", {"target": "i", "box": [0, 0, 10, 10]}, _retina_shot())["status"]
        == "failed"
    )
    assert len(api.calls) == 1
    declined = FakeApi(click={"ok": False, "code": "declined"})
    on = DesktopTools(declined, click_boxes=True)
    result = on.run("click", {"target": "i", "box": [0, 0, 10, 10]}, _retina_shot())
    assert result["status"] == "declined" and len(declined.calls) == 1


def test_type_text_clicks_the_box_when_the_field_is_not_found():
    def type_text(text, target=None, enter=False):
        if target:
            return {"ok": False, "code": "not_found", "error": "no field"}
        return {"ok": True, "summary": "Typed"}

    api = FakeApi(type_text=type_text)
    arguments = {"text": "hi", "target": "search", "enter": True, "box": [0, 0, 100, 100]}
    desktop = DesktopTools(api, click_boxes=True)
    assert desktop.run("type_text", arguments, _retina_shot())["status"] == "done"
    assert [call[0] for call in api.calls] == ["type_text", "click", "type_text"]
    assert api.calls[2][1] == ("hi", None, True)


def test_other_tools_map_to_their_actions():
    api = FakeApi()
    desktop = DesktopTools(api)
    desktop.run("press_keys", {"keys": ["ctrl", "l"]}, None)
    desktop.run("press_keys", {"keys": "ctrl+l"}, None)
    desktop.run("scroll", {"direction": "down", "amount": 99}, None)
    desktop.run("open_app", {"name": "Firefox"}, None)
    desktop.run("open_url", {"url": "https://example.com"}, None)
    assert api.calls == [
        ("press_keys", (["ctrl", "l"],), {}),
        ("press_keys", (["ctrl", "l"],), {}),
        ("scroll", ("down", 20, None), {}),
        ("open", ("Firefox app",), {}),
        ("open", ("https://example.com",), {}),
    ]
    assert desktop.run("open_url", {"url": "file:///etc/passwd"}, None)["status"] == "failed"
    assert desktop.run("open_app", {"name": "https://x"}, None)["status"] == "failed"
    assert desktop.run("scroll", {"direction": "sideways"}, None)["status"] == "failed"
    assert desktop.run("nope", {}, None)["status"] == "failed"
    assert desktop.run("click", {}, None)["status"] == "failed"


def test_wait_clamps_and_can_be_cancelled():
    waited = []
    desktop = DesktopTools(FakeApi(), sleep=lambda seconds: waited.append(seconds) or True)
    assert desktop.run("wait", {"seconds": 99}, None)["status"] == "done"
    assert desktop.run("wait", {"seconds": 0}, None)["status"] == "done"
    assert waited == [10.0, 0.5]
    cancelled = DesktopTools(FakeApi(), sleep=lambda seconds: False)
    assert cancelled.run("wait", {"seconds": 1}, None)["status"] == "cancelled"


def test_annotate_screen_draws_boxes_and_asks_the_resolver_for_the_rest():
    overlay = FakeOverlay()
    api = FakeApi(point={"ok": True, "summary": "Pointed"})
    desktop = DesktopTools(api, overlay=lambda: overlay)
    result = desktop.run(
        "annotate_screen",
        {
            "action": "show",
            "items": [
                {"target": "icon", "label": "here", "box": [400, 400, 600, 600]},
                {"target": "Send button", "label": "then here"},
            ],
        },
        _retina_shot(),
    )
    assert result == {"status": "done", "note": "marked 2 of 2"}
    assert overlay.points[0][0].x == 2160 and overlay.points[0][1] == "here"
    assert api.calls == [("point", ("Send button",), {"note": "then here"})]
    assert desktop.run("annotate_screen", {"action": "clear"}, None)["status"] == "done"
    assert overlay.cleared == 1


def test_annotate_screen_without_an_overlay_reports_why():
    api = FakeApi(point={"ok": False, "code": "error", "error": "The overlay is not running"})
    result = DesktopTools(api).run(
        "annotate_screen", {"action": "show", "items": [{"target": "x", "box": [1, 1, 2, 2]}]}, None
    )
    assert result["status"] == "failed"
    assert "overlay is not running" in result["reason"]


UNFOUND = {"ok": False, "code": "not_found", "error": "I could not find Download."}
SCROLL_HINT = "{} was not found on the screen; if it may be further down, scroll and try again"

#: What the model hears when the eyes model cannot look: scroll, or ask the user.
EYES_MISS = (
    "localdive cannot find {0} by its name, and the eyes model is not answering, so it cannot "
    "look at the screen; scroll if {0} may be further down, or ask the user"
)


# What localdive.api answered in the real-model run when Ollama was not running.
EYES_DOWN = {
    "ok": False,
    "code": "model_error",
    "summary": "Cannot connect to Ollama at http://127.0.0.1:11434.",
    "error": "Cannot connect to Ollama at http://127.0.0.1:11434.",
    "reason": "",
    "fix": "Start it, or set base_url if it runs on another address.",
}


@pytest.mark.parametrize(
    "name, arguments",
    [
        ("click", {"target": "Download"}),
        ("double_click", {"target": "Download"}),
        ("right_click", {"target": "Download"}),
        ("type_text", {"text": "hello", "target": "Download"}),
        ("scroll", {"direction": "down", "target": "Download"}),
        ("annotate_screen", {"items": [{"target": "Download"}]}),
    ],
)
def test_a_target_the_eyes_model_could_not_look_for_says_so(name, arguments):
    api = FakeApi(click=EYES_DOWN, type_text=EYES_DOWN, scroll=EYES_DOWN, point=EYES_DOWN)
    result = DesktopTools(api).run(name, arguments, None)
    local = result.pop("local")
    reason = EYES_MISS.format("Download")
    assert result == {"status": "failed", "reason": reason}
    # The model gets no address of a model server. The terminal and the log get all of it.
    assert "Ollama" not in tools.result_content(result)
    assert local == {
        "target": "Download",
        "error": "Cannot connect to Ollama at http://127.0.0.1:11434.",
        "fix": "Run 'localdive doctor' to check the model server and the models.",
    }


def test_a_target_the_tree_does_not_have_is_not_found_on_the_screen():
    missing = {"ok": False, "code": "not_found", "error": "I could not find Download."}
    result = DesktopTools(FakeApi(click=missing)).run("click", {"target": "Download"}, None)
    assert result == {"status": "failed", "reason": SCROLL_HINT.format("Download")}


def test_other_failures_keep_their_reason():
    failed = {"ok": False, "code": "unverified", "error": "Nothing changed on the screen."}
    result = DesktopTools(FakeApi(click=failed)).run("click", {"target": "Download"}, None)
    assert result == {"status": "failed", "reason": "Nothing changed on the screen."}


def test_a_real_click_with_the_eyes_model_down_says_why(tmp_path, monkeypatch):
    from localdive import api
    from localdive.a11y.types import Snapshot
    from localdive.perception.windows import NoWindows

    class Screen:
        def capture(self, monitor=None):
            return Shot(Image.new("RGB", (1600, 1000), "white"), 1, (0, 0), 1.0)

    class Actuator:
        def move(self, x, y, **kwargs):
            raise AssertionError("nothing was found, so the mouse must not move")

        def click(self, x, y, button="left", double=False):
            raise AssertionError("nothing was found, so nothing is clicked")

    class Elements:
        def snapshot(self, max_elements=200, timeout_s=1.5, window=None):
            return Snapshot("Browser", "Downloads", (), "fake")

    # An eyes model on a port where nothing listens, as Ollama when it is not running.
    eyes = {"runtime": "ollama", "base_url": "http://127.0.0.1:9", "model": "deixis"}
    runtime = api.Runtime(
        {"action_log": str(tmp_path / "actions.jsonl"), "takeover": False, "eyes": eyes},
        screen=Screen(),
        actuator=Actuator(),
        elements=Elements(),
        windows=NoWindows("no desktop in tests"),
    )
    monkeypatch.setattr(api, "_runtime", runtime)
    result = DesktopTools(api).run("click", {"target": "Download"}, None)
    local = result.pop("local")
    reason = EYES_MISS.format("Download")
    assert result == {"status": "failed", "reason": reason}
    assert local["error"] == "Cannot connect to Ollama at http://127.0.0.1:9."


@pytest.mark.parametrize(
    "name, arguments",
    [("click", {"target": "Save"}), ("annotate_screen", {"items": [{"target": "Save"}]})],
)
def test_with_the_eyes_down_a_nameless_control_in_view_is_not_called_off_the_screen(
    tmp_path, monkeypatch, name, arguments
):
    from localdive.a11y.types import Element
    from localdive.interfaces import ModelError

    # The Save icon is in view with no accessible name, and the eyes model is down.
    tree = [Element(1, "button", "", "", (700, 300, 20, 32))]
    api, _, hands, _ = _typing_runtime(tmp_path, monkeypatch, tree)

    def down(shot, target, window=None):
        raise ModelError("Cannot connect to Ollama at http://127.0.0.1:11434")

    monkeypatch.setattr(api._runtime._grounder, "locate", down)
    result = DesktopTools(api, on_screen=lambda x, y: True).run(name, arguments, None)
    assert (result["status"], result["reason"]) == ("failed", EYES_MISS.format("Save"))
    assert hands == []


def test_open_app_takes_the_path_for_apps_and_names_a_missing_app():
    # "<name> app" goes to an open window of the app or starts it, and asks no model.
    missing = {"ok": False, "code": "not_found", "error": "There is no app named Calculator."}
    api = FakeApi(open=missing)
    result = DesktopTools(api).run("open_app", {"name": "Calculator"}, None)
    assert api.calls == [("open", ("Calculator app",), {})]
    assert result == {"status": "failed", "reason": "No app named Calculator was found"}


def test_open_app_says_app_once():
    api = FakeApi()
    DesktopTools(api).run("open_app", {"name": "calculator App"}, None)
    assert api.calls == [("open", ("calculator app",), {})]


def test_open_app_never_passes_on_the_text_of_a_model_server():
    api = FakeApi(open=EYES_DOWN)
    result = DesktopTools(api).run("open_app", {"name": "calculator"}, None)
    assert "Ollama" not in tools.result_content(result)


# The accessibility match for "install" on a GitHub page, below a 1080 px screen.
BELOW_THE_SCREEN = {"ok": True, "x": 400, "y": 1504, "found": True, "note": "install"}


def _one_screen(x, y):
    return 0 <= x < 1920 and 0 <= y < 1080


@pytest.mark.parametrize(
    "name, arguments",
    [
        ("click", {"target": "install"}),
        ("double_click", {"target": "install"}),
        ("right_click", {"target": "install"}),
        ("type_text", {"text": "hello", "target": "install"}),
        ("annotate_screen", {"items": [{"target": "install"}]}),
    ],
)
def test_a_match_off_the_screen_is_not_visible(name, arguments):
    api = FakeApi(locate=BELOW_THE_SCREEN)
    desktop = DesktopTools(api, overlay=lambda: FakeOverlay(), on_screen=_one_screen)
    result = desktop.run(name, arguments, None)
    reason = "install is not visible on the screen; scroll first"
    assert result == {"status": "failed", "reason": reason}
    assert [call[0] for call in api.calls] == ["locate"]  # nothing was clicked, typed or marked


def test_a_match_on_the_screen_goes_ahead():
    api = FakeApi(locate={"ok": True, "x": 400, "y": 500, "found": True})
    desktop = DesktopTools(api, on_screen=_one_screen)
    assert desktop.run("click", {"target": "install"}, None)["status"] == "done"
    assert [call[0] for call in api.calls] == ["locate", "click"]


@pytest.mark.parametrize(
    "name, arguments",
    [
        ("click", {"target": "Download"}),
        ("double_click", {"target": "Download"}),
        ("right_click", {"target": "Download"}),
        ("type_text", {"text": "hello", "target": "Download"}),
        ("annotate_screen", {"items": [{"target": "Download"}]}),
    ],
)
@pytest.mark.parametrize(
    "located, reason",
    [
        (EYES_DOWN, EYES_MISS.format("Download")),
        (UNFOUND, SCROLL_HINT.format("Download")),
    ],
)
def test_a_target_the_screen_check_could_not_find_is_looked_up_once(
    name, arguments, located, reason
):
    # A second lookup would ask the eyes model again, and wait out its timeout again.
    api = FakeApi(locate=located)
    desktop = DesktopTools(api, overlay=lambda: FakeOverlay(), on_screen=_one_screen)
    result = desktop.run(name, arguments, None)
    result.pop("local", None)
    assert result == {"status": "failed", "reason": reason}
    assert [call[0] for call in api.calls] == ["locate"]


def test_a_box_still_clicks_when_the_screen_check_could_not_find_the_target():
    api = FakeApi(locate=UNFOUND)
    desktop = DesktopTools(api, click_boxes=True, on_screen=lambda x, y: True)
    arguments = {"target": "Download", "box": [100, 100, 200, 200]}
    result = desktop.run("click", arguments, _retina_shot())
    assert result["status"] == "done"
    assert [(call[0], call[1]) for call in api.calls] == [
        ("locate", ("Download",)),
        ("click", (None,)),
    ]


def _typing_runtime(tmp_path, monkeypatch, elements=()):
    """A real Runtime whose eyes count their calls and whose hands record what they do."""
    from localdive import api
    from localdive.a11y.types import Snapshot
    from localdive.interfaces import Point
    from localdive.perception.windows import NoWindows

    class Screen:
        def capture(self, monitor=None):
            return Shot(Image.new("RGB", (1600, 1000), "white"), 1, (0, 0), 1.0)

    class Hands:
        done = []

        def __getattr__(self, name):
            return lambda *args, **kwargs: Hands.done.append((name, args))

    class Elements:
        def snapshot(self, max_elements=200, timeout_s=1.5, window=None):
            return Snapshot("Browser", "Downloads", tuple(elements), "fake")

    class Eyes:
        asked = []

        def locate(self, shot, target, window=None):
            Eyes.asked.append(target)
            return Point(800, 500, found=True)

    runtime = api.Runtime(
        {"action_log": str(tmp_path / "actions.jsonl"), "takeover": False},
        screen=Screen(),
        actuator=Hands(),
        elements=Elements(),
        windows=NoWindows("no desktop in tests"),
        grounder=Eyes(),
    )
    monkeypatch.setattr(api, "_runtime", runtime)
    typed = []
    normal = api.type_text
    monkeypatch.setattr(
        api,
        "type_text",
        lambda text, target=None, enter=False: typed.append(target) or normal(text, target, enter),
    )
    return api, Eyes.asked, Hands.done, typed


@pytest.mark.parametrize(
    "name, arguments",
    [
        ("click", {"target": "Settings"}),
        ("annotate_screen", {"items": [{"target": "Settings"}]}),
    ],
)
def test_a_target_only_the_eyes_model_sees_is_asked_for_once(
    tmp_path, monkeypatch, name, arguments
):
    api, asked, _, _ = _typing_runtime(tmp_path, monkeypatch)
    DesktopTools(api, overlay=lambda: FakeOverlay(), on_screen=lambda x, y: True).run(
        name, arguments, None
    )
    assert asked == ["Settings"]


def test_a_field_only_the_eyes_model_sees_is_typed_into_by_the_typing_path(tmp_path, monkeypatch):
    api, asked, hands, typed = _typing_runtime(tmp_path, monkeypatch)
    DesktopTools(api, on_screen=lambda x, y: True).run(
        "type_text", {"text": "hello", "target": "Settings"}, None
    )
    # The screen check asks in the words of the typing path, which then finds the answer cached.
    assert asked == ["the text field for Settings"]
    assert typed == ["Settings"]
    assert ("type_text", ("hello",)) in hands


def test_a_field_in_the_accessibility_tree_is_typed_into_without_the_eyes(tmp_path, monkeypatch):
    from localdive.a11y.types import Element

    field = Element(1, "textbox", "Search", "", (100, 100, 400, 40))
    api, asked, hands, typed = _typing_runtime(tmp_path, monkeypatch, [field])
    DesktopTools(api, on_screen=lambda x, y: True).run(
        "type_text", {"text": "hello", "target": "Search"}, None
    )
    assert asked == []
    assert typed == ["Search"]
    assert ("type_text", ("hello",)) in hands


def _tree(*names):
    """What api.controls answers for a front window with these links."""
    controls = [{"id": i, "role": "link", "name": name} for i, name in enumerate(names)]
    return {"ok": True, "controls": controls}


def test_targets_are_asked_for_by_their_exact_name_with_an_optional_description():
    for name in ("click", "double_click", "right_click"):
        properties = _properties(tools.TOOLS, name)
        assert "exact visible text or accessible name" in properties["target"]["description"]
        assert "description" in properties
    item = _properties(tools.TOOLS, "annotate_screen")["items"]["items"]
    assert "exact visible text or accessible name" in item["properties"]["target"]["description"]
    assert "description" in item["properties"] and item["required"] == ["target"]
    assert "description" in _properties(tools.TOOLS, "type_text")
    prompt = tools.system_prompt("do")
    assert "exact visible text or accessible name" in prompt
    assert '"Releases"' in prompt and "description field" in prompt


@pytest.mark.parametrize(
    "target, looked_up",
    [
        ("Go to Releases", "Releases"),
        ("the Releases count", "Releases"),
        ('Go to "Releases"', "Releases"),
        # The finder reads this one as Releases by itself, so it stays as the model said it.
        ('the "Releases" entry', 'the "Releases" entry'),
        # The kind word steers the lookup to the link of that name.
        ("Releases link in the top navigation bar", "Releases"),
        # Two names inside are both in the tree: localdive does not choose between them.
        ("Code and Releases", "Code and Releases"),
        # No name inside is in the tree.
        ("the Tags count", "the Tags count"),
    ],
)
def test_a_described_target_is_looked_up_by_the_name_inside_it(target, looked_up):
    api = FakeApi(controls=_tree("Code", "Releases"))
    DesktopTools(api).run("click", {"target": target}, None)
    assert api.calls[-1][:2] == ("click", (looked_up,))


def test_a_description_goes_with_a_name_the_tree_does_not_have():
    arguments = {"target": "Releases", "description": "link in the top navigation bar"}
    api = FakeApi(controls=_tree("Code", "Releases"))
    DesktopTools(api).run("click", arguments, None)
    assert api.calls[-1][:2] == ("click", ("Releases",))
    api = FakeApi(controls=_tree("Code"))
    DesktopTools(api).run("click", arguments, None)
    assert api.calls[-1][:2] == ("click", ("Releases link in the top navigation bar",))


@pytest.mark.parametrize(
    "target",
    ["Go to Releases", "the Releases count", "Releases link in the top navigation bar"],
)
def test_a_name_in_the_tree_is_found_without_the_eyes_model(tmp_path, monkeypatch, target):
    from localdive.a11y.types import Element

    tree = [
        Element(1, "link", "Code", "", (10, 100, 80, 20)),
        Element(2, "link", "Releases", "", (100, 100, 80, 20)),
    ]
    api, asked, hands, _ = _typing_runtime(tmp_path, monkeypatch, tree)
    DesktopTools(api, on_screen=lambda x, y: True).run("click", {"target": target}, None)
    assert asked == []
    assert ("click", (140, 110)) in [(name, args[:2]) for name, args in hands]


# The Wikipedia main page in Chromium on the box (staging-r3), with the browser's own controls.
WIKIPEDIA = [
    {"role": "textbox", "name": "Address and search bar", "box": [166, 51, 1560, 24]},
    {"role": "button", "name": "Tab search", "box": [14, 6, 28, 28]},
    {"role": "textbox", "name": "Search Wikipedia", "box": [340, 108, 498, 41], "in_page": True},
    {"role": "button", "name": "Search", "box": [836, 108, 98, 41]},
]


@pytest.mark.parametrize(
    "name, arguments, looked_up",
    [
        ("click", {"target": "search box"}, "Search Wikipedia"),
        ("click", {"target": "search field"}, "Search Wikipedia"),
        ("click", {"target": "search input"}, "Search Wikipedia"),
        ("click", {"target": "the search bar"}, "Search Wikipedia"),
        ("click", {"target": "Search button"}, "Search"),
        ("click", {"target": "Search"}, "Search"),
        ("click", {"target": "Address and search bar"}, "Address and search bar"),
        ("type_text", {"text": "Ankara", "target": "Search"}, "Search Wikipedia"),
        ("type_text", {"text": "Ankara", "target": "search field"}, "Search Wikipedia"),
    ],
)
def test_kind_words_steer_the_role_of_the_control(name, arguments, looked_up):
    api = FakeApi(controls={"ok": True, "controls": WIKIPEDIA})
    DesktopTools(api).run(name, arguments, None)
    done = [call for call in api.calls if call[0] in {"click", "type_text"}][-1]
    assert done[1][1 if name == "type_text" else 0] == looked_up


def test_a_focused_search_field_is_still_a_field():
    field = {"role": "combobox", "name": "Search Wikipedia", "in_page": True}
    focused = [*WIKIPEDIA[:2], field, WIKIPEDIA[3]]
    api = FakeApi(controls={"ok": True, "controls": focused})
    DesktopTools(api).run("type_text", {"text": "Ankara", "target": "search box"}, None)
    assert api.calls[-1] == ("type_text", ("Ankara", "Search Wikipedia", False), {})


def test_a_search_box_on_the_real_finder_is_the_field_and_not_the_button(tmp_path, monkeypatch):
    from localdive.a11y.types import Element

    tree = [
        Element(
            index, item["role"], item["name"], "", tuple(item["box"]), in_page="in_page" in item
        )
        for index, item in enumerate(WIKIPEDIA, start=1)
    ]
    api, asked, hands, _ = _typing_runtime(tmp_path, monkeypatch, tree)
    DesktopTools(api, on_screen=lambda x, y: True).run("click", {"target": "search box"}, None)
    assert asked == []
    clicks = {args[:2] for name, args in hands if name == "click"}
    assert clicks == {(589, 128)}  # the middle of Search Wikipedia, not of the Search button


def test_not_found_says_to_scroll_when_it_may_be_further_down():
    result = DesktopTools(FakeApi(click=UNFOUND)).run("click", {"target": "Releases"}, None)
    reason = "Releases was not found on the screen; if it may be further down, scroll and try again"
    assert result == {"status": "failed", "reason": reason}


# Hugging Face in Chromium after a click on its search field: the field has the focus.
HUGGING_FACE = {
    "ok": True,
    "controls": [
        {"role": "textbox", "name": "Address and search bar", "state": {"focused": False}},
        {"role": "button", "name": "Tab search", "state": {"focused": False}},
        {
            "role": "textbox",
            "name": "Search models, datasets, users...",
            "state": {"focused": True},
            "in_page": True,
        },
    ],
}


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


@pytest.mark.parametrize("typed_target", ["search field", "", None])
def test_typing_after_a_click_on_a_field_goes_into_that_field(typed_target):
    api, clock = FakeApi(controls=HUGGING_FACE), Clock()
    desktop = DesktopTools(api, clock=clock, on_screen=lambda x, y: True)
    assert desktop.run("click", {"target": "search field"}, None)["status"] == "done"
    clock.now += 9.5
    arguments = {"text": "llama", "enter": True}
    if typed_target is not None:
        arguments["target"] = typed_target
    assert desktop.run("type_text", arguments, None)["status"] == "done"
    # No second lookup: nothing can pick the address bar or the Tab search button now.
    assert api.calls[-1] == ("type_text", ("llama", None, True), {})
    assert [call[0] for call in api.calls].count("locate") == 1


def test_typing_long_after_the_click_looks_the_field_up_again():
    api, clock = FakeApi(controls=HUGGING_FACE), Clock()
    desktop = DesktopTools(api, clock=clock)
    desktop.run("click", {"target": "search field"}, None)
    clock.now += 10.5
    desktop.run("type_text", {"text": "llama", "target": "search field"}, None)
    assert api.calls[-1][0] == "type_text" and api.calls[-1][1][1] is not None


def test_typing_after_a_click_on_a_button_looks_the_field_up():
    pressed = {
        "ok": True,
        "controls": [{"role": "button", "name": "Search", "state": {"focused": True}}],
    }
    api = FakeApi(controls=pressed)
    desktop = DesktopTools(api, clock=Clock())
    desktop.run("click", {"target": "Search"}, None)
    desktop.run("type_text", {"text": "llama", "target": "Search"}, None)
    assert api.calls[-1][0] == "type_text" and api.calls[-1][1][1] == "Search"


def test_another_action_between_the_click_and_the_typing_ends_the_shortcut():
    api, clock = FakeApi(controls=HUGGING_FACE), Clock()
    desktop = DesktopTools(api, clock=clock)
    desktop.run("click", {"target": "search field"}, None)
    desktop.run("press_keys", {"keys": ["tab"]}, None)
    desktop.run("type_text", {"text": "llama", "target": "search field"}, None)
    assert api.calls[-1][1][1] is not None


@pytest.mark.parametrize("typed_target", ["", None])
def test_typing_with_no_target_asks_for_the_field_when_no_field_has_the_cursor(
    tmp_path, monkeypatch, typed_target
):
    from localdive.a11y.types import Element

    # A results page: its search box is a combobox, and no field has the focus.
    tree = [
        Element(1, "textbox", "Address and search bar", "", (166, 51, 1560, 24)),
        Element(2, "combobox", "Search docs", "", (340, 108, 498, 41)),
    ]
    api, _, hands, _ = _typing_runtime(tmp_path, monkeypatch, tree)
    arguments = {"text": "dogs", "enter": True}
    if typed_target is not None:
        arguments["target"] = typed_target
    result = DesktopTools(api, on_screen=lambda x, y: True).run("type_text", arguments, None)
    reason = "no field has the cursor; name the field you want to type into in target"
    assert result == {"status": "failed", "reason": reason}
    assert hands == []  # nothing clicked the address bar or typed into it


@pytest.mark.parametrize("typed_target", ["", None])
def test_typing_with_no_target_types_at_the_cursor_of_the_focused_field(typed_target):
    api = FakeApi(controls=HUGGING_FACE)
    arguments = {"text": "llama"}
    if typed_target is not None:
        arguments["target"] = typed_target
    assert DesktopTools(api).run("type_text", arguments, None)["status"] == "done"
    assert api.calls == [("type_text", ("llama", None, False), {})]


@pytest.mark.parametrize(
    "controls",
    [
        {"ok": True, "source": "none", "controls": []},
        {
            "ok": True,
            "controls": [
                {"role": "text", "name": "Main.java", "state": {"focused": False}},
                {"role": "button", "name": "Close", "state": {"focused": False}},
            ],
        },
    ],
    ids=["no tree", "no field"],
)
def test_typing_with_no_target_types_at_the_keyboard_focus_when_the_tree_lists_no_field(controls):
    # A terminal or an editor's canvas: the tree cannot be read, or it lists no text field.
    api = FakeApi(controls=controls)
    result = DesktopTools(api).run("type_text", {"text": "return total;", "target": ""}, None)
    assert result["status"] == "done"
    assert api.calls == [("type_text", ("return total;", None, False), {})]


def test_the_type_text_tool_says_to_name_the_field_every_time():
    schema = next(tool for tool in tools.TOOLS if tool["function"]["name"] == "type_text")
    description = schema["function"]["description"]
    assert "Name the field in target every time" in description
    assert "after a click on a field, give that same name" in description
    assert "Leave target empty only to type where the user's cursor already is" in description
    assert "leave target empty:" not in description
    assert "type into" in schema["function"]["parameters"]["properties"]["target"]["description"]


EYES_REFUSE = {
    "ok": False,
    "code": "model_error",
    "error": "Cannot connect to http://127.0.0.1:11434.",
    "fix": "Start it, or set base_url if it runs on another address.",
}


def test_without_eyes_annotate_screen_marks_the_models_box():
    overlay = FakeOverlay()
    api = FakeApi(point=EYES_REFUSE, controls={"ok": True, "controls": []})
    result = DesktopTools(api, overlay=lambda: overlay).run(
        "annotate_screen",
        {"items": [{"target": "Releases", "label": "here", "box": [400, 400, 600, 600]}]},
        _retina_shot(),
    )
    assert result == {"status": "done", "note": "marked 1 of 1"}
    assert overlay.points[0][0].x == 2160 and api.calls == []  # no eyes model was asked


@pytest.mark.parametrize(
    "name, arguments",
    [
        ("click", {"target": "Releases"}),
        ("double_click", {"target": "Releases"}),
        ("right_click", {"target": "Releases"}),
        ("type_text", {"text": "llama", "target": "search field"}),
    ],
)
def test_without_eyes_clicks_and_typing_never_use_the_box_while_boxes_are_off(name, arguments):
    api = FakeApi(click=EYES_REFUSE, type_text=EYES_REFUSE)
    arguments = {**arguments, "box": [400, 400, 600, 600]}
    result = DesktopTools(api).run(name, arguments, _retina_shot())
    assert result["status"] == "failed" and "eyes model is not answering" in result["reason"]
    assert len(api.calls) == 1 and api.calls[0][2].get("x") is None


def test_only_showing_looks_for_plain_text_on_the_screen():
    api = FakeApi(locate={"ok": True, "x": 10, "y": 10}, point={"ok": True, "summary": "Pointed"})
    desktop = DesktopTools(api, overlay=lambda: FakeOverlay(), on_screen=lambda x, y: True)
    desktop.run("annotate_screen", {"items": [{"target": "population"}]}, None)
    desktop.run("click", {"target": "population"}, None)
    looks = [call for call in api.calls if call[0] == "locate"]
    assert looks == [("locate", ("population",), {"texts": True}), ("locate", ("population",), {})]


CHROMIUM_FIND = [
    {"role": "textbox", "name": "Address and search bar"},
    {"role": "button", "name": "Tab search"},
    {"role": "textbox", "name": "Find a repository…"},
]
FIREFOX_FIND = [
    {"role": "combobox", "name": "Search with Google or enter address"},
    {"role": "textbox", "name": "Find a repository…"},
]
FEEDBACK = [
    {"role": "button", "name": "Send feedback"},
    {"role": "button", "name": "Attach file"},
    {"role": "textbox", "name": "Message"},
]


@pytest.mark.parametrize(
    "controls, name, arguments, looked_up",
    [
        # The browser's bar holds "search", and Firefox's starts with it: neither is the page's.
        (
            CHROMIUM_FIND,
            "type_text",
            {"text": "notes", "target": "search field", "enter": True},
            "search field",
        ),
        (
            FIREFOX_FIND,
            "type_text",
            {"text": "notes", "target": "search field", "enter": True},
            "search field",
        ),
        (FIREFOX_FIND, "click", {"target": "search box"}, "search box"),
        # A button needs its own name: Send feedback is another button.
        (FEEDBACK, "click", {"target": "Send button"}, "Send button"),
    ],
)
def test_a_kind_word_takes_no_control_that_only_holds_its_words(
    controls, name, arguments, looked_up
):
    api = FakeApi(controls={"ok": True, "controls": controls})
    DesktopTools(api).run(name, arguments, None)
    done = [call for call in api.calls if call[0] in {"click", "type_text"}]
    assert [call[1][1 if name == "type_text" else 0] for call in done] == [looked_up]


def test_a_search_field_on_firefox_never_types_into_the_address_bar(tmp_path, monkeypatch):
    from localdive.a11y.types import Element

    tree = [
        Element(1, "combobox", "Search with Google or enter address", "", (300, 40, 900, 30)),
        Element(2, "textbox", "Find a repository…", "", (340, 300, 400, 32)),
    ]
    api, asked, hands, typed = _typing_runtime(tmp_path, monkeypatch, tree)
    DesktopTools(api, on_screen=lambda x, y: True).run(
        "type_text", {"text": "my notes", "target": "search field", "enter": True}, None
    )
    assert (
        typed == ["search field"] and asked
    )  # the target goes down the path from before the round
    assert (750, 55) not in {args[:2] for name, args in hands if name == "click"}


@pytest.mark.parametrize(
    "controls, target",
    [
        ([{"role": "button", "name": "Edit"}, {"role": "link", "name": "Issues"}], "Edit profile"),
        (FEEDBACK[1:] + [{"role": "button", "name": "Delete"}], "Delete draft button"),
    ],
)
def test_a_target_that_starts_with_the_name_of_a_control_is_looked_up_whole(controls, target):
    api = FakeApi(controls={"ok": True, "controls": controls})
    DesktopTools(api).run("click", {"target": target}, None)
    assert [call[1][0] for call in api.calls if call[0] == "click"] == [target]


SEARCH_DOCS = [
    {"role": "textbox", "name": "Address and search bar", "state": {"focused": False}},
    {"role": "combobox", "name": "Search docs", "state": {"focused": True}, "in_page": True},
]


def test_typing_again_after_enter_looks_the_field_up_again():
    api, clock = FakeApi(controls={"ok": True, "controls": SEARCH_DOCS}), Clock()
    desktop = DesktopTools(api, clock=clock)
    desktop.run("click", {"target": "Search docs"}, None)
    desktop.run("type_text", {"text": "cats", "target": "Search docs", "enter": True}, None)
    clock.now += 2
    desktop.run("type_text", {"text": "dogs", "target": "Search docs", "enter": True}, None)
    typed = [call[1] for call in api.calls if call[0] == "type_text"]
    assert typed == [("cats", None, True), ("dogs", "Search docs", True)]


def test_typing_looks_the_field_up_again_when_it_lost_the_focus():
    api = FakeApi(controls={"ok": True, "controls": SEARCH_DOCS})
    desktop = DesktopTools(api, clock=Clock())
    desktop.run("click", {"target": "Search docs"}, None)
    gone = [dict(control, state={"focused": False}) for control in SEARCH_DOCS]
    api.answers["controls"] = {"ok": True, "controls": gone}
    desktop.run("type_text", {"text": "dogs", "target": "Search docs"}, None)
    assert api.calls[-1] == ("type_text", ("dogs", "Search docs", False), {})


def test_a_click_that_leaves_another_field_focused_keeps_typing_looked_up():
    controls = [
        {"role": "button", "name": "Search", "state": {"focused": False}},
        {"role": "textbox", "name": "Address and search bar", "state": {"focused": True}},
        {"role": "textbox", "name": "Search docs", "state": {"focused": False}, "in_page": True},
    ]
    api = FakeApi(controls={"ok": True, "controls": controls})
    desktop = DesktopTools(api, clock=Clock())
    desktop.run("click", {"target": "Search"}, None)
    desktop.run("type_text", {"text": "my private note", "target": "Search"}, None)
    assert api.calls[-1] == ("type_text", ("my private note", "Search docs", False), {})


def test_forgetting_the_focus_ends_typing_into_the_clicked_field():
    api = FakeApi(controls=HUGGING_FACE)
    desktop = DesktopTools(api, clock=Clock())
    desktop.run("click", {"target": "search field"}, None)
    desktop.forget_focus()  # the engine does this on a takeover and on a pause
    desktop.run("type_text", {"text": "llama", "target": "search field"}, None)
    assert api.calls[-1][1][1] is not None


def test_typing_again_after_a_search_goes_to_the_search_field_on_the_real_finder(
    tmp_path, monkeypatch
):
    from localdive.a11y.types import Element

    elements = [
        Element(1, "textbox", "Address and search bar", "", (166, 51, 1560, 24)),
        Element(2, "combobox", "Search docs", "", (340, 108, 498, 41), focused=True),
    ]
    api, asked, hands, typed = _typing_runtime(tmp_path, monkeypatch, elements)
    desktop = DesktopTools(api, on_screen=lambda x, y: True)
    desktop.run("click", {"target": "Search docs"}, None)
    desktop.run("type_text", {"text": "cats", "target": "Search docs", "enter": True}, None)
    # Enter searched: the results page has the same box, and nothing has the focus.
    elements[1] = Element(2, "combobox", "Search docs", "", (340, 108, 498, 41))
    hands.clear()
    desktop.run("type_text", {"text": "dogs", "target": "Search docs", "enter": True}, None)
    # The fake screen never changes, so the click here is not done and the check is on the end:
    # the second search goes into Search docs, not the address bar at (946, 63).
    assert typed[-1] == "Search docs"
    assert {args[:2] for name, args in hands if name == "click"} == {(589, 128)}


GITHUB_TOP = {
    "ok": True,
    "controls": [
        {"role": "link", "name": name} for name in ("Code", "Issues", "Pull requests", "Actions")
    ]
    + [{"role": "button", "name": "Star"}],
}


def test_showing_a_target_the_eyes_model_cannot_look_for_says_to_scroll_or_ask():
    # Clip 8: Releases is further down the repo page, and the eyes model refuses the connection.
    api = FakeApi(point=EYES_REFUSE, controls=GITHUB_TOP)
    result = DesktopTools(api, overlay=lambda: FakeOverlay()).run(
        "annotate_screen", {"items": [{"target": "Releases"}]}, None
    )
    result.pop("local")
    assert result == {"status": "failed", "reason": EYES_MISS.format("Releases")}


#: Firefox's address bar in Spanish, French and Italian (browser.ftl, urlbar-placeholder-with-name).
FOREIGN_BARS = [
    "Buscar con Google o introducir una dirección",
    "Rechercher avec Google ou saisir une adresse",
    "Cerca con Google o inserisci un indirizzo",
]


@pytest.mark.parametrize("bar", FOREIGN_BARS)
def test_a_kind_word_never_takes_the_browsers_bar_in_another_language(bar):
    word = bar.split()[0]
    controls = [{"role": "combobox", "name": bar}, {"role": "button", "name": word}]
    api = FakeApi(controls={"ok": True, "controls": controls})
    DesktopTools(api).run("type_text", {"text": "zapatos", "target": word, "enter": True}, None)
    assert [call[1] for call in api.calls if call[0] == "type_text"] == [("zapatos", word, True)]


def test_a_kind_word_takes_the_field_inside_the_page():
    controls = [
        {"role": "textbox", "name": "Search with Google or enter address"},
        {"role": "textbox", "name": "Search Wikipedia", "in_page": True},
    ]
    api = FakeApi(controls={"ok": True, "controls": controls})
    DesktopTools(api).run("type_text", {"text": "Ankara", "target": "search field"}, None)
    assert [call[1][1] for call in api.calls if call[0] == "type_text"] == ["Search Wikipedia"]


@pytest.mark.parametrize(
    "target, looked_up", [("search field", "search field"), ("Search docs", "Search docs")]
)
def test_a_field_outside_the_page_is_taken_only_by_its_exact_name(target, looked_up):
    # No in_page: the field is the browser's own, or the platform cannot tell.
    api = FakeApi(controls={"ok": True, "controls": [{"role": "textbox", "name": "Search docs"}]})
    DesktopTools(api).run("type_text", {"text": "cats", "target": target}, None)
    assert [call[1][1] for call in api.calls if call[0] == "type_text"] == [looked_up]


def test_a_spanish_search_button_never_types_into_the_bar_on_the_real_finder(tmp_path, monkeypatch):
    from localdive.a11y.types import Element

    elements = [
        Element(1, "combobox", FOREIGN_BARS[0], "", (300, 40, 900, 30)),
        Element(2, "button", "Buscar", "", (1000, 300, 80, 32)),
    ]
    api, asked, hands, typed = _typing_runtime(tmp_path, monkeypatch, elements)
    DesktopTools(api, on_screen=lambda x, y: True).run(
        "type_text", {"text": "zapatos", "target": "Buscar", "enter": True}, None
    )
    assert typed == ["Buscar"]
    assert (750, 55) not in {args[:2] for name, args in hands if name == "click"}


def test_a_text_that_is_shown_comes_back_with_its_sentence_and_the_next_one(tmp_path, monkeypatch):
    from localdive.a11y.types import Element

    konya = (
        "Konya is a major city in central , on the southwestern edge of the Central Anatolian "
        "Plateau. As of 2024, the population of the Metropolitan Province was 2,330,024, making "
        "it the sixth most populous city in the country. It has been an important city since the "
        "time of the Seljuks. The old town lies around a hill."
    )
    elements = [
        Element(1, "text", konya, "", (334, 707, 1185, 261)),
        Element(2, "button", "Save", "", (100, 100, 80, 30)),
    ]
    api, asked, _, _ = _typing_runtime(tmp_path, monkeypatch, elements)

    class Overlay:
        def __getattr__(self, name):
            return lambda *args, **kwargs: None

    monkeypatch.setattr(api._runtime, "overlay", Overlay())
    tools = DesktopTools(api, on_screen=lambda x, y: True, overlay=lambda: FakeOverlay())
    target = "the population of the Metropolitan Province"

    shown = tools.run("annotate_screen", {"items": [{"target": target}]}, None)
    control = tools.run("annotate_screen", {"items": [{"target": "Save"}]}, None)

    assert shown["status"] == "done" and asked == [], shown
    assert "2,330,024" in shown["text"] and "The old town" not in shown["text"]
    assert "links may be missing" in shown["text"]
    assert "text" not in control and control["status"] == "done"


def test_the_show_tool_says_to_answer_after_the_mark_from_the_text_it_hands_back():
    # D3 take 2: the model spoke before the mark and never after it; take 1 read 2,330,024 off
    # a frame as 2,024,000.
    schema = next(tool for tool in tools.TOOLS if tool["function"]["name"] == "annotate_screen")
    description = schema["function"]["description"]
    assert "Show first, then answer" in description
    # A control or the eyes hand back no text, so the image stays a source then.
    assert "When the result hands back text, read figures and names from that text." in description
    assert "Never" not in description
