import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner

from fake_desktop import Clock, Control, Desktop, Pane
from localdive import api
from localdive.a11y.types import Snapshot
from localdive.benchmark import reaction, runner
from localdive.benchmark.jobs import JobSet, load_jobset
from localdive.benchmark.records import RecordError, verify, write_record
from localdive.cli import app
from localdive.interfaces import BrainReply
from test_bench_records import HARDWARE, SOFTWARE

ROOT = Path(__file__).parent.parent
IS_MONDAY = {"kind": "state", "path": "signup.people.1.day", "op": "equals", "value": "Monday"}
NO_CONTROLS = Desktop(tree=False)


def job(name: str = "a", *done: dict[str, Any], **fields: Any) -> dict[str, Any]:
    return {
        "id": name,
        "title": f"title of {name}",
        "spoken": f"do {name}",
        "tags": [],
        "start": "The signup window is open.",
        "done": list(done) or [IS_MONDAY],
        "split": "practice",
        **fields,
    }


def jobset(folder: Path, *jobs: dict[str, Any]) -> JobSet:
    data = {"schema_version": 1, "name": "small", "version": "1", "jobs": list(jobs)}
    (folder / "jobs.json").write_text(json.dumps(data), encoding="utf-8")
    return load_jobset(folder)


class Signup:
    """An app with a state file, a person who resets it, and a localdive that may not tell the
    truth. says maps a spoken request to the code it ends with and whether it did the work."""

    def __init__(self, folder: Path, says: dict[str, tuple[str, bool]]) -> None:
        self.file = folder / "state.json"
        self.says = says
        self.reports: list[tuple[str, str]] = []
        self.asked: list[bool] = []
        self.save("Friday")

    def save(self, day: str) -> None:
        people = [{"name": "Lena", "day": "Friday"}, {"name": "Tom", "day": day}]
        self.file.write_text(json.dumps({"people": people}), encoding="utf-8")

    def ready(self, job: Any, already_done: bool) -> None:
        self.asked.append(already_done)
        self.save("Friday")

    def do(self, spoken: str) -> dict[str, Any]:
        code, works = self.says[spoken]
        if works:
            self.save("Monday")
        return {"ok": code == "done", "code": code, "summary": f"{code}."}

    def run(self, jobs: JobSet, split: str = "practice", **options: Any) -> dict[str, Any]:
        settings: dict[str, Any] = {
            "only": [],
            "hardware": HARDWARE,
            "software": SOFTWARE,
            "ready": self.ready,
            "do": self.do,
            "report": lambda job, result, _: self.reports.append((job.id, result)),
        }
        desktop = runner.Desktop(NO_CONTROLS, NO_CONTROLS, {"signup": self.file})
        config = {"planner": "llm", "instructions": "my private text", "brain": {"api_key": "k"}}
        return runner.run_jobset(jobs, split, config, desktop, **{**settings, **options})


@pytest.fixture(autouse=True)
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    return Clock(monkeypatch)


def outcomes(record: dict[str, Any]) -> dict[str, str]:
    return {job["id"]: job["outcome"] for job in record["jobs"]}


def test_the_real_state_decides_and_the_record_verifies(tmp_path: Path) -> None:
    jobs = jobset(tmp_path, *map(job, ("honest", "liar", "gives-up", "unsure")))
    says = {
        "do honest": ("done", True),
        "do liar": ("done", False),
        "do gives-up": ("not_found", False),
        "do unsure": ("unverified", True),
    }
    record = Signup(tmp_path, says).run(jobs)
    assert outcomes(record) == {
        "honest": "pass",
        "liar": "claimed_done_but_wrong",
        "gives-up": "fail",
        "unsure": "fail",
    }
    path = tmp_path / "record.json"
    write_record(path, record)
    verify(path, jobset=jobs)
    path.write_text(path.read_text("utf-8").replace("claimed_done_but_wrong", "pass"), "utf-8")
    with pytest.raises(RecordError, match="Checksum mismatch"):
        verify(path, jobset=jobs)


def test_every_condition_has_to_hold(tmp_path: Path) -> None:
    parking = {"kind": "state", "path": "signup.people.1.parking", "op": "equals", "value": True}
    signup = Signup(tmp_path, {"do a": ("done", True)})
    record = signup.run(jobset(tmp_path, job("a", IS_MONDAY, parking)))
    assert outcomes(record) == {"a": "claimed_done_but_wrong"}


@pytest.mark.parametrize(
    ("actual", "wanted", "outcome"),
    [
        ([{"parking": 1}], [{"parking": True}], "claimed_done_but_wrong"),
        ({"seats": [False]}, {"seats": [0]}, "claimed_done_but_wrong"),
        ([{"parking": True, "seats": 1}], [{"seats": 1.0, "parking": True}], "pass"),
    ],
)
def test_state_equals_distinguishes_nested_booleans_from_numbers(
    tmp_path: Path, actual: object, wanted: object, outcome: str
) -> None:
    signup = Signup(tmp_path, {})
    condition = {"kind": "state", "path": "signup.booking", "op": "equals", "value": wanted}

    def book(spoken: str) -> dict[str, bool]:
        signup.file.write_text(json.dumps({"booking": actual}), encoding="utf-8")
        return {"ok": True}

    record = signup.run(jobset(tmp_path, job("a", condition)), do=book)
    assert outcomes(record) == {"a": outcome}


def test_a_job_that_is_already_done_is_prepared_again(tmp_path: Path) -> None:
    signup = Signup(tmp_path, {"do a": ("done", False)})
    prepare = signup.ready

    def forgets_once(job: Any, already_done: bool) -> None:
        prepare(job, already_done)
        signup.save("Friday" if already_done else "Monday")

    record = signup.run(jobset(tmp_path, job()), ready=forgets_once)
    assert signup.asked == [False, True]
    assert outcomes(record) == {"a": "claimed_done_but_wrong"}


def test_an_app_that_saves_a_moment_later_still_passes(tmp_path: Path, clock: Clock) -> None:
    signup = Signup(tmp_path, {})

    def slow(spoken: str) -> dict[str, Any]:
        clock.after(1.0, lambda: signup.save("Monday"))
        return {"ok": True}

    assert outcomes(signup.run(jobset(tmp_path, job()), do=slow)) == {"a": "pass"}


@pytest.mark.parametrize("code", ["model_error", "stopped"])
def test_a_broken_run_is_no_result(tmp_path: Path, code: str) -> None:
    signup = Signup(tmp_path, {"do a": ("done", True), "do b": (code, False)})
    with pytest.raises(runner.RunError, match="'b'"):
        signup.run(jobset(tmp_path, job("a"), job("b")))


def test_each_split_has_its_own_record(tmp_path: Path) -> None:
    jobs = jobset(tmp_path, job("a"), job("b", split="heldout"))
    signup = Signup(tmp_path, {"do a": ("done", True), "do b": ("done", True)})
    assert list(outcomes(signup.run(jobs))) == ["a"]
    assert list(outcomes(signup.run(jobs, "heldout"))) == ["b"]
    with pytest.raises(runner.RunError, match="No practice job is called b"):
        signup.run(jobs, only=["b"])


def test_the_record_names_every_job_that_did_not_run(tmp_path: Path) -> None:
    jobs = jobset(
        tmp_path,
        job("a"),
        job("b"),
        job("needs", requires=["other-windows"]),
        job("talks", followups=["Yes."]),
        job("asks", asks_first=True),
        job("says", {**IS_MONDAY, "op": "says"}),
        job("matches", {**IS_MONDAY, "value": {"$any_of": ["Monday", "Mon"]}}),
        job("no-value", {"kind": "state", "path": "signup.people", "op": "equals"}),
        job("relative", {"kind": "file_exists", "path": "notes.txt"}),
        job("empty", {"kind": "window_title_contains", "text": " "}),
    )
    signup = Signup(tmp_path, {"do a": ("done", True)})
    record = signup.run(jobs, only=["a", *jobs.ids()[2:]])
    assert list(outcomes(record)) == ["a"]
    assert record["counts"] == {"jobs_in_split": 10, "jobs_not_run": 9}
    assert set(record["settings"]["flags"]["not_run"]) == set(jobs.ids()) - {"a"}
    # The job that was not asked for is in the record, but it is no news to the person.
    assert ("b", "skipped") not in signup.reports
    assert ("needs", "skipped") in signup.reports


def test_the_record_holds_no_private_settings(tmp_path: Path) -> None:
    record = Signup(tmp_path, {"do a": ("done", True)}).run(jobset(tmp_path, job()))
    assert record["settings"]["flags"]["custom_instructions"] is True
    assert "private" not in json.dumps(record)
    assert "api_key" not in json.dumps(record)


def test_problems_show_up_before_the_first_job(tmp_path: Path) -> None:
    signup = Signup(tmp_path, {})
    with pytest.raises(RecordError, match="refresh_hz"):
        signup.run(jobset(tmp_path, job()), hardware={**HARDWARE, "refresh_hz": None})
    with pytest.raises(runner.RunError, match="--state other=FILE"):
        signup.run(jobset(tmp_path, job("a", {**IS_MONDAY, "path": "other.day"})))
    with pytest.raises(runner.RunError, match="None of the 1 practice jobs"):
        signup.run(jobset(tmp_path, job(requires=["other-windows"])))
    signup.file.write_text("{half", encoding="utf-8")
    with pytest.raises(runner.RunError, match="cannot be read"):
        signup.run(jobset(tmp_path, job()))
    assert signup.asked == []


def controls() -> Desktop:
    pane = Pane(1, "Letter - Editor", app="Editor")
    box = (0, 0, 10, 10)
    pane.controls = [
        Control("text", "Subject", box),
        Control("textbox", "Subject", box, value="Hello"),
        Control("slider", "Volume", box, value="40"),
        Control("checkbox", "Dark mode", box, checked=True),
        Control("textbox", "Name", box, value="Ada"),
        Control("textbox", "Name", box, value="Ada"),
    ]
    terminal = Pane(3, "localdive bench run invoices", launcher=True)
    return Desktop(pane, Pane(2, "Hidden bar", own=True), terminal)


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        ({"kind": "window_title_contains", "text": "letter"}, True),
        ({"kind": "window_title_contains", "text": "Invoice"}, False),
        ({"kind": "window_title_contains", "text": "Hidden bar"}, False),
        ({"kind": "control_value", "control": "subject", "value": "Hello"}, True),
        ({"kind": "control_value", "control": "Subject", "value": "hello"}, False),
        ({"kind": "control_value", "control": "Volume", "value": 40}, True),
        ({"kind": "control_value", "control": "Subject", "value": 40}, False),
        ({"kind": "control_value", "control": "Dark mode", "value": True}, True),
        ({"kind": "control_value", "control": "Dark mode", "value": False}, False),
        ({"kind": "control_value", "control": "Name", "value": "Ada"}, False),
        ({"kind": "control_value", "control": "Missing", "value": "Ada"}, False),
        ({**IS_MONDAY, "path": "app.day", "value": "Monday"}, True),
        ({**IS_MONDAY, "path": "app.seats", "value": 1}, True),
        ({**IS_MONDAY, "path": "app.seats", "value": True}, False),
        ({**IS_MONDAY, "path": "app.rows.7", "value": "x"}, False),
        ({**IS_MONDAY, "path": "app.day.first", "value": "M"}, False),
    ],
)
def test_done_conditions(tmp_path: Path, condition: dict[str, Any], expected: bool) -> None:
    state = tmp_path / "app.json"
    state.write_text(json.dumps({"day": "Monday", "seats": 1, "rows": []}), encoding="utf-8")
    desk = controls()
    assert runner.holds(condition, runner.Desktop(desk, desk, {"app": state})) is expected


def test_file_exists_reads_and_creates_nothing(tmp_path: Path) -> None:
    file = tmp_path / "notes.txt"
    condition = {"kind": "file_exists", "path": str(file)}
    desktop = runner.Desktop(NO_CONTROLS, NO_CONTROLS)
    assert not runner.holds(condition, desktop)
    assert not file.exists()
    file.write_text("", encoding="utf-8")
    assert runner.holds(condition, desktop)


def test_controls_that_cannot_be_read_are_no_failed_job() -> None:
    condition = {"kind": "control_value", "control": "Subject", "value": "Hello"}
    with pytest.raises(runner.RunError, match="there is no accessibility here"):
        runner.holds(condition, runner.Desktop(NO_CONTROLS, NO_CONTROLS))


class Controls:
    """An accessibility source that gives these answers, the last one again and again."""

    def __init__(self, *answers: Snapshot) -> None:
        self.answers = list(answers)

    def snapshot(self, *_: Any) -> Snapshot:
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


def test_a_control_that_was_not_reached_is_no_failed_job() -> None:
    condition = {"kind": "control_value", "control": "Subject", "value": "Hello"}
    whole = controls().snapshot()
    cut = Snapshot("Editor", "Letter", (), "uia", "snapshot timed out")
    with pytest.raises(runner.RunError, match="'Subject' was not found: snapshot timed out"):
        runner.holds(condition, runner.Desktop(NO_CONTROLS, Controls(cut)))
    assert runner.holds(condition, runner.Desktop(NO_CONTROLS, Controls(cut, whole)))
    closed = Snapshot("", "", (), "uia", "no window is open")
    assert not runner.holds(condition, runner.Desktop(NO_CONTROLS, Controls(closed)))


def test_controls_far_down_in_a_large_window_are_read() -> None:
    class Limited(Desktop):
        def snapshot(self, max_elements: int = 200, *_: Any) -> Snapshot:
            whole = super().snapshot()
            return replace(whole, elements=whole.elements[:max_elements])

    pane = Pane(1, "Table", app="Editor")
    pane.controls = [Control("textbox", f"Cell {n}", (0, 0, 9, 9), value="x") for n in range(900)]
    condition = {"kind": "control_value", "control": "Cell 899", "value": "x"}
    assert runner.holds(condition, runner.Desktop(NO_CONTROLS, Limited(pane)))


def ollama(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/api/version":
        return httpx.Response(200, json={"version": "0.12.11"})
    details = {"quantization_level": "Q4_K_M"}
    return httpx.Response(200, json={"models": [{"name": "small:latest", "details": details}]})


def test_the_software_block_names_the_models_and_their_quantization() -> None:
    config = {
        "brain": {"runtime": "ollama", "model": "small"},
        "eyes": {"runtime": "ollama", "model": "eyes:1b"},
    }
    transport = httpx.MockTransport(ollama)
    with pytest.raises(runner.RunError, match="--quantization eyes=NAME"):
        runner.software(config, quantizations={}, transport=transport)
    block = runner.software(config, quantizations={"eyes": "q8"}, transport=transport)
    assert block["runtime"] == {"name": "ollama", "version": "0.12.11"}
    assert {m["role"]: (m["name"], m["quantization"]) for m in block["models"]} == {
        "brain": ("small", "Q4_K_M"),
        "eyes": ("eyes:1b", "q8"),
        "decider": ("small", "Q4_K_M"),
    }


def test_a_server_that_does_not_tell_its_version_needs_the_option() -> None:
    config = {"brain": {"runtime": "lmstudio", "model": "small"}}
    names = {"brain": "q4", "decider": "q4"}
    with pytest.raises(runner.RunError, match="--runtime-version"):
        runner.software(config, quantizations=names)
    assert runner.software(config, quantizations=names, runtime_version="1")["runtime"] == {
        "name": "lmstudio",
        "version": "1",
    }


def test_the_practice_app_set_can_run(tmp_path: Path) -> None:
    jobs = load_jobset(ROOT / "benchmarks" / "jobsets" / "practice-app")
    state = tmp_path / "state.json"
    state.write_text("{}", encoding="utf-8")
    chosen, skipped = runner.choose(jobs, "practice", [], {"practice": state})
    assert len(chosen) == 3
    assert skipped == {}


class Brain:
    """Clicks one button, then says that it is done."""

    vision = True

    def __init__(self, button: str) -> None:
        self.calls = [("click", {"target": button}), ("done", {"summary": "Finished"})]

    def step(self, messages: list[dict], tools: list[dict], **_: Any) -> BrainReply:
        name, arguments = self.calls.pop(0)
        return BrainReply(
            tool_calls=[{"function": {"name": name, "arguments": json.dumps(arguments)}}]
        )


Bench = Callable[..., Any]


@pytest.fixture
def bench(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Bench:
    """localdive bench run on an in-memory desktop, with a brain that clicks one button."""

    def run(button: str, *options: str, entered: str = "\n") -> Any:
        file = tmp_path / "state.json"
        file.write_text('{"sent": false}', encoding="utf-8")
        letter = Pane(1, "Letter", app="Editor")

        def press() -> None:
            file.write_text('{"sent": true}', encoding="utf-8")
            letter.title = "Letter was sent"

        for name in ("Stamp", "Delete"):
            letter.button(name, press)
        desk = Desktop(letter)

        def configure(config: dict[str, Any]) -> None:
            config = {**config, "action_log": str(tmp_path / "actions.jsonl")}
            hands = {"screen": desk, "actuator": desk, "grounder": desk, "windows": desk}
            api.use_runtime(api.Runtime(config, brain=Brain(button), elements=desk, **hands))

        sent = {"kind": "state", "path": "letter.sent", "op": "equals", "value": True}
        jobset(tmp_path, job("send", sent, spoken="Get the letter out"))
        monkeypatch.setattr(api, "configure", configure)
        monkeypatch.setattr(reaction, "qt_screen_info", lambda: dict(HARDWARE))
        monkeypatch.setattr(runner, "software", lambda *_, **__: SOFTWARE)
        arguments = ["bench", "run", str(tmp_path), "--state", f"letter={file}", "--gpu", "none"]
        output = ["--planner", "llm", "--output", str(tmp_path / "record.json")]
        return CliRunner().invoke(app, [*arguments, *output, *options], input=entered)

    return run


def test_the_command_runs_localdive_and_writes_a_record(bench: Bench, tmp_path: Path) -> None:
    result = bench("Stamp")
    assert result.exit_code == 0, result.output
    assert "send: pass" in result.output
    record = verify(tmp_path / "record.json", jobset=load_jobset(tmp_path))
    assert record["settings"]["planner_mode"] == "llm"
    assert record["hardware"]["gpu"] is None


def test_the_configuration_cannot_approve_risky_actions_or_keep_history(
    bench: Bench, tmp_path: Path
) -> None:
    config = tmp_path / "home" / "config" / "localdive" / "config.toml"
    config.parent.mkdir(parents=True)
    config.write_text("allow_risky = true\ntask_history = true\n", encoding="utf-8")
    result = bench("Delete")
    assert result.exit_code == 0, result.output
    assert "send: fail (You said no" in result.output
    assert json.loads((tmp_path / "state.json").read_text("utf-8")) == {"sent": False}
    # A model that is told about the jobs before has an easier task.
    assert api._get_runtime().config["task_history"] is False


def test_the_command_needs_a_person(bench: Bench, tmp_path: Path) -> None:
    result = bench("Stamp", entered="")
    assert result.exit_code == 1
    assert "A person has to prepare each job" in result.output
    assert not (tmp_path / "record.json").exists()


@pytest.mark.parametrize(
    "options", [("--split", "all"), ("--state", "letter"), ("--planner", "fast")]
)
def test_the_command_refuses_wrong_options(bench: Bench, options: tuple[str, str]) -> None:
    assert bench("Stamp", *options).exit_code == 2
