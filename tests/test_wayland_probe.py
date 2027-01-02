import importlib.util
from pathlib import Path
from typing import Any

import pytest

from localdive import cli

path = Path(__file__).resolve().parents[1] / "scripts" / "wayland_probe.py"
spec = importlib.util.spec_from_file_location("wayland_probe", path)
assert spec and spec.loader
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


@pytest.mark.parametrize(
    ("desktop", "label"),
    [("ubuntu:GNOME", "GNOME"), ("KDE", "KDE"), ("sway", "wlroots"), ("", "unknown")],
)
@pytest.mark.parametrize("x11", [True, False])
def test_wayland_doctor(
    monkeypatch: pytest.MonkeyPatch, desktop: str, label: str, x11: bool
) -> None:
    monkeypatch.setattr(cli.sys, "platform", "linux")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", desktop)
    if x11:
        monkeypatch.setenv("DISPLAY", ":0")
    else:
        monkeypatch.delenv("DISPLAY", raising=False)
    check = next(c for c in cli._system_checks() if c.name == "Display")
    assert check.status == "note"
    assert label in check.detail
    assert "MSS" in check.detail and "pynput" in check.detail
    assert ("XWayland only" if x11 else "no X display") in check.detail


@pytest.mark.parametrize(
    "case",
    [
        "success",
        "old-frame",
        "wrong-target",
        "lost-focus",
        "no-click",
        "wrong-text",
        "draft",
        "missed-move",
        "lost-after-click",
    ],
)
def test_probe_requires_both_input_and_a_new_frame(case: str) -> None:
    calls: list[tuple] = []
    frames: list[int] = []
    text = "draft" if case == "draft" else ""

    def send(method: str, sig: str, *args: Any) -> None:
        nonlocal text
        calls.append((method, sig, *args))
        if method == "KeyboardKeysym" and args[-1] == 0:
            text += "x" if case == "wrong-text" else chr(args[0])

    def frame(index: int) -> bool:
        frames.append(index)
        return case != "wrong-target" and not (index and case == "old-frame")

    def run() -> None:
        probe.exercise(
            send,
            frame,
            lambda: (
                not (
                    (case == "lost-focus" and calls)
                    or (case == "lost-after-click" and len(calls) > 1)
                )
            ),
            lambda: case != "missed-move",
            lambda: len(calls) >= 3 and case != "no-click",
            lambda: text,
            41,
            (800, 600),
            "bb7",
        )

    if case == "success":
        run()
        assert text == "bb7"
        assert frames == [0, 1]
        assert calls[:3] == [
            ("PointerMotionAbsolute", "udd", 41, 400.0, 300.0),
            ("PointerButton", "iu", 272, 1),
            ("PointerButton", "iu", 272, 0),
        ]
    else:
        with pytest.raises(RuntimeError):
            run()
    if case in {"wrong-target", "draft"}:
        assert not calls
    if case == "missed-move":
        assert len(calls) == 1
    if case in {"lost-focus", "no-click", "missed-move", "lost-after-click"}:
        assert not any(call[0] == "KeyboardKeysym" for call in calls)
    assert len(calls) <= 9


@pytest.mark.parametrize(("layout", "scale"), [(1, 1.0), (1, 1.25), (1, 2.0), (2, 2.0)])
def test_probe_reaches_the_middle_of_a_scaled_gnome_monitor(layout: int, scale: float) -> None:
    state = (1, [], [(0, 0, scale, 0, True, [], {})], {"layout-mode": layout})
    divisor = scale if layout == 1 else 1.0
    pointer = (0.0, 0.0)

    def send(method: str, sig: str, *args: Any) -> None:
        nonlocal pointer
        if method == "PointerMotionAbsolute":
            _, x, y = args
            assert 0 <= x < 800 and 0 <= y < 600  # The portal refuses anything else.
            pointer = (x / divisor, y / divisor)
        else:
            assert method == "PointerMotion"
            pointer = (pointer[0] + args[0], pointer[1] + args[1])

    with pytest.raises(RuntimeError, match="Lost target"):
        probe.exercise(
            send,
            lambda index: True,
            lambda: True,
            lambda: False,
            lambda: False,
            str,
            41,
            (800, 600),
            "bb7",
            probe.gnome_scale(state),
        )
    assert pointer == pytest.approx((400, 300))


@pytest.mark.parametrize("scales", [(), (1.0, 2.0)])
def test_probe_needs_exactly_one_gnome_monitor(scales: tuple[float, ...]) -> None:
    state = (1, [], [(0, 0, scale, 0, True, [], {}) for scale in scales], {"layout-mode": 1})
    with pytest.raises(RuntimeError, match="Use one monitor"):
        probe.gnome_scale(state)
