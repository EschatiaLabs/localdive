"""Lip reading: a hold of the key, the download, the camera, the practice and the setup.

The model itself is too large for a test. What needs PyTorch or OpenCV is skipped without them.
"""

from __future__ import annotations

import io
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from typer.testing import CliRunner

from localdive import cli, config, lips
from localdive.config import load_config
from localdive.lips import weights
from localdive.lips.check import Check, Guess, choose, yes

runner = CliRunner()


def until(check: Callable[[], bool], message: str) -> None:
    deadline = time.monotonic() + 5
    while not check():
        assert time.monotonic() < deadline, message
        time.sleep(0.005)


# ---------------------------------------------------------------- a hold


class FakeCall:
    """A camera that starts when the test says so."""

    def __init__(self, readings: list[str] | Exception, ready: bool = True) -> None:
        self.readings = readings
        self.ready = threading.Event()
        self.closed = threading.Event()
        self.started = threading.Event()
        if ready:
            self.ready.set()

    def start(self) -> None:
        self.started.set()
        while not self.ready.wait(0.005):
            if self.closed.is_set():
                raise lips.LipError("cancelled")

    def stop(self) -> list[Guess]:
        if isinstance(self.readings, Exception):
            raise self.readings
        return [Guess(text, -0.1 * rank) for rank, text in enumerate(self.readings, 1)]

    def close(self) -> None:
        self.closed.set()


class Hold:
    def __init__(self, call: FakeCall, check: Check | None = None) -> None:
        self.told: list[tuple[str, str]] = []
        self.hold = lips.LipHold(
            lambda kind, text: self.told.append((kind, text)),
            lambda: call,  # type: ignore[arg-type, return-value]
            check,
        )

    def wait(self, kind: str) -> None:
        until(lambda: kind in [told for told, _ in self.told], f"no {kind} in {self.told}")


def test_a_hold_tells_the_best_reading_and_turns_the_camera_off() -> None:
    call = FakeCall(["open safari", "open so far"])
    hold = Hold(call)
    hold.hold.press()
    hold.hold.press()
    hold.wait("recording")
    hold.hold.release()
    hold.wait("idle")

    assert hold.told == [
        ("starting", ""),
        ("recording", ""),
        ("reading", ""),
        ("text", "open safari"),
        ("idle", ""),
    ]
    assert call.closed.is_set()


def test_letting_go_before_the_camera_sees_says_nothing() -> None:
    call = FakeCall([], ready=False)
    hold = Hold(call)
    hold.hold.press()
    assert call.started.wait(5)
    hold.hold.release()
    hold.wait("idle")

    assert hold.told == [("starting", ""), ("idle", "")]
    assert call.closed.is_set()


def test_cancel_turns_the_camera_off_and_drops_the_reading() -> None:
    call = FakeCall(["open safari"])
    hold = Hold(call)
    hold.hold.press()
    hold.wait("recording")
    hold.hold.cancel()
    hold.wait("idle")

    assert not {"text", "problem"} & {kind for kind, _ in hold.told}
    assert call.closed.is_set()


def test_a_problem_is_told_and_the_next_hold_works() -> None:
    call = FakeCall(RuntimeError("no face was seen"))
    hold = Hold(call)
    hold.hold.press()
    hold.wait("recording")
    hold.hold.release()
    hold.wait("idle")
    assert ("problem", "No face was seen") in hold.told

    call.readings = ["go back"]
    hold.hold.press()
    until(lambda: hold.told[-1] == ("recording", ""), "the second hold did not start")
    hold.hold.release()
    hold.wait("text")


# ---------------------------------------------------------------- the second check


def test_the_sentence_that_makes_sense_wins_a_close_race() -> None:
    guesses = [
        Guess("find a resume for apple pie", -0.50),
        Guess("find a recipe for apple pie", -0.55),
    ]
    assert choose(guesses, lambda texts: [0.2, 0.999]) == ("find a recipe for apple pie", True)
    assert choose(guesses, lambda texts: [0.2, 0.3]) == ("find a recipe for apple pie", False)


def test_a_clear_first_guess_is_one_question() -> None:
    asked: list[list[str]] = []

    def sense(texts: Any) -> list[float]:
        asked.append(list(texts))
        return [1.0] * len(texts)

    guesses = [Guess("scroll up", -0.1), Guess("scroll out", -0.9)]
    assert choose(guesses, sense) == ("scroll up", True)
    assert asked == [["scroll up"]]


def test_without_a_model_the_first_request_wins() -> None:
    guesses = [Guess("oh but the mail", -0.3), Guess("open the mail", -0.4)]
    assert choose(guesses) == ("open the mail", True)
    assert choose(guesses, lambda texts: None) == ("open the mail", True)
    assert choose([Guess("what time is it", -0.3)]) == ("what time is it", True)


def test_yes_is_read_from_all_its_spellings() -> None:
    assert yes({"Yes": -0.7, " yes": -0.7, "No": -50.0}) == pytest.approx(1.0)
    assert yes({"No": -0.1, "Maybe": -3.0}) == 0.0
    assert yes({"Maybe": -0.1}) is None
    assert yes({}) is None


def test_nobody_waits_for_a_model_that_loads() -> None:
    loaded = threading.Event()

    def ask(texts: Any) -> Iterator[float]:
        loaded.wait(5)
        yield from [0.1] * len(texts)

    check = Check(ask, patience=0.05)
    check.warm()
    assert check(["open safari"]) is None
    loaded.set()
    until(lambda: check(["open safari"]) == [0.1], "the check did not come back")


def test_a_slow_model_decides_with_the_answers_that_came() -> None:
    def ask(texts: Any) -> Iterator[float]:
        yield 0.2
        yield 0.999
        time.sleep(1)
        yield 1.0

    guesses = [Guess("open the manor", -0.5), Guess("open the manual", -0.52), Guess("a", -0.53)]
    assert choose(guesses, Check(ask, patience=0.2)) == ("open the manual", True)


def test_a_check_that_fails_leaves_the_reading() -> None:
    def ask(texts: Any) -> Iterator[float]:
        raise OSError("no server")

    call = FakeCall(["open safari"])
    hold = Hold(call, Check(ask))
    hold.hold.press()
    hold.wait("recording")
    hold.hold.release()
    hold.wait("idle")
    assert ("text", "open safari") in hold.told


def test_a_doubted_reading_is_told_as_a_doubt() -> None:
    call = FakeCall(["bring a throw up"])
    hold = Hold(call, Check(lambda texts: iter([0.1] * len(texts))))
    hold.hold.press()
    hold.wait("recording")
    hold.hold.release()
    hold.wait("idle")
    assert ("doubt", "bring a throw up") in hold.told


# ---------------------------------------------------------------- the download


def checkpoint(torch: Any) -> tuple[bytes, dict[str, Any]]:
    """What the authors publish, in small: more than is needed, and objects of their programs."""
    source = torch.Generator().manual_seed(1)
    kept = {
        "encoder.w2v_model.feature_extractor_video_lip.proj.weight": torch.randn(
            40, 30, generator=source
        ),
        "encoder.w2v_model.encoder.layers.0.count": torch.arange(5),
        "decoder.layer_norm.bias": torch.randn(7, generator=source),
    }
    model = {"encoder.w2v_model.mask_emb": torch.zeros(9000), **kept}
    file = io.BytesIO()
    torch.save({"args": Path("theirs"), "model": model, "optimizer": torch.zeros(9000)}, file)
    return file.getvalue(), kept


def test_the_download_takes_only_the_weights_and_goes_on_after_a_stop(tmp_path: Path) -> None:
    torch = pytest.importorskip("torch")
    data, kept = checkpoint(torch)
    path = tmp_path / "flare.safetensors"
    fetched: list[tuple[int, int]] = []

    def fetch(start: int, end: int) -> bytes:
        fetched.append((start, end))
        return data[start:end]

    wanted = weights.plan(fetch, len(data))
    assert [tensor.name for tensor in wanted] == [
        "encoder.lip.proj.weight",
        "encoder.layers.0.count",
        "decoder.layer_norm.bias",
    ]
    with pytest.raises(weights.WeightsError, match="checksum"):
        weights.download(path, fetch=fetch, size=len(data), sha256="0" * 64)
    assert list(tmp_path.iterdir()) == []

    # Each tensor on its own, and the connection breaks at the second one.
    def breaks(start: int, end: int) -> bytes:
        if start == wanted[1].start:
            raise weights.WeightsError("the connection failed")
        return fetch(start, end)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(weights, "_GAP", -1)
        with pytest.raises(weights.WeightsError, match="connection"):
            weights.download(path, fetch=breaks, size=len(data))
        fetched.clear()
        # The checksum is that of the finished file, so ask for the real one.
        with pytest.raises(weights.WeightsError, match="checksum"):
            weights.download(path, fetch=fetch, size=len(data))
    assert (wanted[0].start, wanted[0].end) not in fetched
    assert (wanted[1].start, wanted[1].end) in fetched


def test_the_finished_file_has_the_same_numbers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    torch = pytest.importorskip("torch")
    data, kept = checkpoint(torch)
    path = tmp_path / "flare.safetensors"

    monkeypatch.setattr(weights, "sha256_file", lambda _: "right")
    steps: list[tuple[int, int]] = []
    weights.download(
        path,
        lambda done, total: steps.append((done, total)),
        fetch=lambda start, end: data[start:end],
        size=len(data),
        sha256="right",
    )
    assert steps[-1][0] == steps[-1][1]
    assert [file.name for file in tmp_path.iterdir()] == ["flare.safetensors"]
    loaded = weights.load(path)
    for (_, before), name in zip(
        kept.items(),
        ("encoder.lip.proj.weight", "encoder.layers.0.count", "decoder.layer_norm.bias"),
        strict=True,
    ):
        expected = before.half() if before.is_floating_point() else before
        assert np.array_equal(loaded[name], expected.numpy())


def test_a_checkpoint_cannot_run_anything(tmp_path: Path) -> None:
    torch = pytest.importorskip("torch")
    mark = tmp_path / "ran"

    class Evil:
        def __reduce__(self) -> tuple[Any, tuple[Any, ...]]:
            return Path.touch, (mark,)

    file = io.BytesIO()
    name = "decoder.layer_norm.bias"
    torch.save({"args": Evil(), "model": {name: torch.zeros(3)}}, file)
    data = file.getvalue()
    assert len(weights.plan(lambda start, end: data[start:end], len(data))) == 1
    assert not mark.exists()


# ---------------------------------------------------------------- the camera


class FakeCamera:
    def __init__(self, pictures: int | None = None) -> None:
        self.left = pictures
        self.released = threading.Event()

    def isOpened(self) -> bool:  # noqa: N802 - the name in OpenCV
        return self.left != 0

    def read(self) -> tuple[bool, np.ndarray | None]:
        time.sleep(0.01)
        if self.left == 0:
            return False, None
        if self.left is not None:
            self.left -= 1
        return True, np.zeros((48, 64, 3), np.uint8)

    def release(self) -> None:
        self.released.set()


@pytest.fixture
def make_clip() -> Callable[..., Any]:
    pytest.importorskip("cv2")
    from localdive.lips.camera import Clip
    from localdive.lips.face import Frame

    points = np.array([[24, 18], [40, 18], [32, 30], [32, 36]], np.float32)

    class Finder:
        def __init__(self, face: bool) -> None:
            self.face = face

        def look(self, picture: np.ndarray, now: float) -> Frame:
            return Frame(now, picture[:, :, 0], (0, 0), points if self.face else None)

    def make(camera: FakeCamera, face: bool = True, longest: float = 10.0) -> Clip:
        return Clip(Finder(face), lambda: camera, longest)  # type: ignore[arg-type]

    return make


def test_a_clip_gives_mouths_and_releases_the_camera(make_clip: Callable[..., Any]) -> None:
    camera = FakeCamera()
    clip = make_clip(camera)
    clip.start()
    time.sleep(0.7)
    mouth = clip.stop()
    assert mouth.shape[0] >= 12 and mouth.shape[1:] == (96, 96)
    assert camera.released.is_set()


def test_a_clip_without_a_face_says_so(make_clip: Callable[..., Any]) -> None:
    clip = make_clip(FakeCamera(), face=False)
    clip.start()
    with pytest.raises(RuntimeError, match="no face"):
        clip.stop()


def test_the_camera_turns_itself_off(make_clip: Callable[..., Any]) -> None:
    camera = FakeCamera()
    clip = make_clip(camera, longest=0.05)
    clip.start()
    assert camera.released.wait(5)
    with pytest.raises(RuntimeError, match="fewer words"):
        clip.stop()


def test_a_dead_camera_is_a_problem_at_the_start(make_clip: Callable[..., Any]) -> None:
    camera = FakeCamera(pictures=0)
    with pytest.raises(RuntimeError, match="no picture"):
        make_clip(camera).start()
    assert camera.released.is_set()


def test_a_turned_face_is_lined_up_like_a_straight_one() -> None:
    cv2 = pytest.importorskip("cv2")
    from localdive.lips.face import _AVERAGE, Frame, mouths

    picture = np.zeros((400, 400), np.uint8)
    straight = _AVERAGE + 60
    x, y = (int(v) for v in straight[3])
    cv2.ellipse(picture, (x, y), (24, 9), 0, 0, 360, 200, -1)
    turn = cv2.getRotationMatrix2D((200, 200), 15, 0.9)
    turned = cv2.warpAffine(picture, turn, (400, 400))
    there = (straight @ turn[:, :2].T + turn[:, 2]).astype(np.float32)

    def cut(image: np.ndarray, points: np.ndarray, corner: tuple[int, int]) -> np.ndarray:
        left, top = corner
        frames = [Frame(i / 25, image[top:, left:], corner, points) for i in range(5)]
        return mouths(frames)[0][2]

    first, second = cut(picture, straight, (0, 0)), cut(turned, there, (30, 50))
    assert first[48, 48] == 200
    assert np.abs(first.astype(int) - second).mean() < 3


# ---------------------------------------------------------------- learning and reading


def test_words_that_are_wrong_are_counted() -> None:
    pytest.importorskip("torch")
    pytest.importorskip("sentencepiece")
    from localdive.lips.reader import Words, wrong_words

    assert wrong_words("open the photos app", "open the photos app") == 0
    assert wrong_words("open the photos app", "open photos up") == 2
    assert wrong_words("go back", "") == 2
    words = Words()
    assert words.decode(words.encode("Open the photos app!")) == "open the photos app"


def test_practice_clips_are_kept_until_they_are_deleted(tmp_path: Path) -> None:
    pytest.importorskip("torch")
    pytest.importorskip("sentencepiece")
    from localdive.lips.practice import Clips, sentences

    both = [name.split("-")[0] for name, _ in sentences()]
    assert (both.count("train"), both.count("test")) == (48, 12)
    clips = Clips(tmp_path / "practice")
    name, text = sentences()[0]
    clips.save(name, text, np.ones((20, 96, 96), np.uint8))
    assert len(clips.missing()) == 59
    assert [take.text for take in clips.takes("train")] == [text]
    (tmp_path / "practice" / f"{sentences()[1][0]}.npz").write_bytes(b"half a file")
    assert len(clips.missing()) == 59
    assert clips.load(name, "another sentence") is None
    assert clips.delete() == 2
    assert len(clips.missing()) == 60


# ---------------------------------------------------------------- the setup


@pytest.fixture
def ready(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[bool]:
    pulled: list[bool] = []
    monkeypatch.setattr(config, "config_path", lambda: tmp_path / "config.toml")
    monkeypatch.setattr(lips, "available", lambda: True)
    monkeypatch.setattr(lips, "installed", lambda: True)
    monkeypatch.setattr(lips, "home", lambda: tmp_path / "home")
    monkeypatch.setattr(lips, "model_path", lambda: tmp_path / "model")
    monkeypatch.setattr(lips, "download", lambda show: (show(1, 2), pulled.append(True)))
    return pulled


def test_it_is_off_until_the_user_turns_it_on(ready: list[bool]) -> None:
    assert load_config()["hotkeys"]["lips"] == ""

    assert runner.invoke(cli.app, ["setup", "--lips"]).exit_code == 0
    assert load_config()["hotkeys"]["lips"] == lips.DEFAULT_HOTKEY
    assert ready == [True]

    assert runner.invoke(cli.app, ["setup", "--no-lips"]).exit_code == 0
    assert load_config()["hotkeys"]["lips"] == ""
    assert ready == [True]


def test_without_the_packages_it_stays_off_and_says_the_command(
    ready: list[bool], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(lips, "installed", lambda: False)
    result = runner.invoke(cli.app, ["setup", "--lips"])
    assert result.exit_code == 1
    assert "localdive[all,lips]" in result.output
    assert load_config()["hotkeys"]["lips"] == ""


class Terminal:
    def __init__(self, yes: bool) -> None:
        self.yes = yes

    def isatty(self) -> bool:
        return self.yes


@pytest.mark.parametrize(("terminal", "answers"), [(True, [False]), (False, [])])
def test_the_practice_can_be_skipped(
    ready: list[bool],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    terminal: bool,
    answers: list[bool],
) -> None:
    def confirm(question: str, default: bool) -> bool:
        assert default is False
        return answers.pop(0)

    monkeypatch.setattr(cli.sys, "stdin", Terminal(terminal))
    monkeypatch.setattr(cli.typer, "confirm", confirm)
    cli._set_lips(True)

    assert answers == []
    assert load_config()["hotkeys"]["lips"] == lips.DEFAULT_HOTKEY
    assert "lips practice" in capsys.readouterr().out


def test_setup_yes_leaves_lips_alone_unless_asked_for(
    ready: list[bool], monkeypatch: pytest.MonkeyPatch
) -> None:
    turned: list[bool] = []
    monkeypatch.setattr(cli, "_computer", lambda: (15.6, 0.0, False))
    monkeypatch.setattr(cli, "detect_runtimes", list)
    monkeypatch.setattr(cli, "_install", lambda profile, whole: None)
    monkeypatch.setattr(cli, "_set_lips", turned.append)

    result = runner.invoke(cli.app, ["setup", "--yes"])
    assert result.exit_code == 0
    assert "lip" not in result.output.lower()
    assert load_config()["hotkeys"]["lips"] == ""
    assert turned == []

    assert runner.invoke(cli.app, ["setup", "--yes", "--lips"]).exit_code == 0
    assert turned == [True]


def test_intel_macs_cannot_turn_it_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lips, "available", lambda: False)
    assert runner.invoke(cli.app, ["setup", "--lips"]).exit_code == 1


def test_the_doctor_says_what_is_missing(ready: list[bool]) -> None:
    on = {"hotkeys": {"lips": "ctrl+alt+m"}}
    assert list(cli._lip_check({"hotkeys": {"lips": ""}})) == []
    (check,) = cli._lip_check(on)
    assert check.status == "note" and "models pull lips" in check.detail
    lips.model_path().touch()
    (check,) = cli._lip_check(on)
    assert check.status == "ok" and "practice" in check.fix
    lips.learnt_path().parent.mkdir()
    lips.learnt_path().touch()
    (check,) = cli._lip_check(on)
    assert check.status == "ok" and "knows your face" in check.detail
