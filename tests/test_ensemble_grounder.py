"""Tests for multi-model EnsembleGrounder (fallback, parallel consensus, visual A/B referee)."""

from __future__ import annotations

import threading
from typing import Any

import pytest
from PIL import Image

from localdive.api import Runtime
from localdive.grounding.ensemble import EnsembleGrounder
from localdive.interfaces import BrainReply, ModelError, Point, Shot


def _shot(
    size: tuple[int, int] = (400, 300),
    *,
    scale: float = 1.0,
    display_scale: float = 1.0,
) -> Shot:
    return Shot(
        Image.new("RGB", size, (240, 240, 240)),
        monitor=1,
        origin=(0, 0),
        scale=scale,
        display_scale=display_scale,
    )


class StubGrounder:
    def __init__(self, result: Point | Exception, *, barrier: threading.Barrier | None = None):
        self.result = result
        self.barrier = barrier
        self.calls = 0

    def locate(self, shot: Shot, target: str, window: Any = None) -> Point:
        self.calls += 1
        if self.barrier is not None:
            self.barrier.wait(timeout=2)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class StubReferee:
    def __init__(self, reply: str, *, vision: bool = True) -> None:
        self.reply = reply
        self.vision = vision
        self.calls = 0
        self.prompts: list[str] = []

    def step(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        *,
        schema: dict[str, Any] | None = None,
        max_tokens: int | None = None,
    ) -> BrainReply:
        self.calls += 1
        for part in messages[0]["content"]:
            if part.get("type") == "text":
                self.prompts.append(part["text"])
        return BrainReply(content=self.reply)


def test_fallback_mode_skips_advisor_when_primary_finds_target() -> None:
    primary = StubGrounder(Point(100, 120, found=True))
    advisor = StubGrounder(Point(200, 220, found=True))
    ensemble = EnsembleGrounder(primary, advisor, mode="fallback")

    result = ensemble.locate(_shot(), "Submit")

    assert result == Point(100, 120, found=True)
    assert primary.calls == 1
    assert advisor.calls == 0


def test_fallback_mode_uses_advisor_on_miss_or_error() -> None:
    miss = StubGrounder(Point(0, 0, found=False))
    advisor = StubGrounder(Point(240, 180, found=True))
    ensemble = EnsembleGrounder(miss, advisor, mode="fallback")
    assert ensemble.locate(_shot(), "Settings") == Point(240, 180, found=True)

    failing = StubGrounder(ModelError("local timeout", "timeout"))
    ensemble_err = EnsembleGrounder(failing, advisor, mode="fallback")
    assert ensemble_err.locate(_shot(), "Settings") == Point(240, 180, found=True)


def test_parallel_mode_runs_both_models_concurrently_and_uses_primary_on_consensus() -> None:
    # Barrier proves both grounders actually execute concurrently rather than sequentially.
    gate = threading.Barrier(2)
    primary = StubGrounder(Point(150, 120, found=True), barrier=gate)
    advisor = StubGrounder(Point(168, 130, found=True), barrier=gate)
    referee = StubReferee('{"choice": "B"}')
    ensemble = EnsembleGrounder(primary, advisor, mode="parallel", agree_px=40.0, referee=referee)

    result = ensemble.locate(_shot(), "Save")

    assert result == Point(150, 120, found=True)
    assert primary.calls == 1
    assert advisor.calls == 1
    assert referee.calls == 0


def test_parallel_mode_arbitrates_disagreement_with_visual_ab_referee() -> None:
    primary = StubGrounder(Point(80, 90, found=True))
    advisor = StubGrounder(Point(310, 220, found=True))

    ref_b = StubReferee('{"choice": "B"}')
    res_b = EnsembleGrounder(
        primary, advisor, mode="parallel", agree_px=32.0, referee=ref_b
    ).locate(_shot(), "VS Code")
    assert res_b == Point(310, 220, found=True)
    assert ref_b.calls == 1
    assert "VS Code" in ref_b.prompts[0]

    ref_a = StubReferee('{"choice": "A"}')
    res_a = EnsembleGrounder(
        primary, advisor, mode="parallel", agree_px=32.0, referee=ref_a
    ).locate(_shot(), "VS Code")
    assert res_a == Point(80, 90, found=True)

    ref_none = StubReferee('{"choice": "neither"}')
    res_none = EnsembleGrounder(
        primary, advisor, mode="parallel", agree_px=32.0, referee=ref_none
    ).locate(_shot(), "VS Code")
    assert res_none.found is False


def test_parallel_mode_recovers_when_one_model_errors_or_misses() -> None:
    failing = StubGrounder(ModelError("remote unreachable", "unreachable"))
    primary = StubGrounder(Point(110, 140, found=True))
    res = EnsembleGrounder(primary, failing, mode="parallel").locate(_shot(), "Close")
    assert res == Point(110, 140, found=True)


def test_runtime_wires_ensemble_grounder_reusing_brain_when_advisor_omits_model() -> None:
    runtime = Runtime(
        {
            "brain": {
                "runtime": "openai",
                "base_url": "https://api.example.test/v1",
                "model": "vision-big",
                "vision": True,
            },
            "eyes": {
                "runtime": "ollama",
                "model": "mertkayacs/deixis-4b:q4_k_m",
                "adapter": "deixis",
                "advisor": {
                    "mode": "parallel",
                    "agree_px": 48,
                },
            },
        }
    )
    grounder = runtime.get_grounder()
    assert isinstance(grounder, EnsembleGrounder)
    assert grounder.mode == "parallel"
    assert grounder.agree_px == 48.0
    assert grounder.advisor.brain.model == "vision-big"
    assert grounder.referee is not None


def test_ensemble_rejects_invalid_mode() -> None:
    g = StubGrounder(Point(0, 0, found=False))
    with pytest.raises(ValueError, match="Unknown advisor mode"):
        EnsembleGrounder(g, g, mode="bogus")  # type: ignore[arg-type]


def test_parallel_mode_scales_agree_radius_with_display_scale() -> None:
    primary = StubGrounder(Point(100, 100, found=True))
    advisor_100 = StubGrounder(Point(200, 100, found=True))

    # At 100% scaling, 100 px > 64 px so the referee arbitrates.
    ref_100 = StubReferee('{"choice": "B"}')
    res_100 = EnsembleGrounder(
        primary, advisor_100, mode="parallel", agree_px=64.0, referee=ref_100
    ).locate(_shot(scale=1.0, display_scale=1.0), "Save")
    assert res_100 == Point(200, 100, found=True)
    assert ref_100.calls == 1

    # At 200% Windows/X11 scaling (scale=1.0, display_scale=2.0), agree radius grows to 128 px.
    ref_200 = StubReferee('{"choice": "B"}')
    res_200 = EnsembleGrounder(
        primary, advisor_100, mode="parallel", agree_px=64.0, referee=ref_200
    ).locate(_shot(scale=1.0, display_scale=2.0), "Save")
    assert res_200 == Point(100, 100, found=True)
    assert ref_200.calls == 0

    # Still arbitrates past the 128 px scaled radius.
    advisor_140 = StubGrounder(Point(240, 100, found=True))
    ref_200_far = StubReferee('{"choice": "B"}')
    res_200_far = EnsembleGrounder(
        primary, advisor_140, mode="parallel", agree_px=64.0, referee=ref_200_far
    ).locate(_shot(scale=1.0, display_scale=2.0), "Save")
    assert res_200_far == Point(240, 100, found=True)
    assert ref_200_far.calls == 1

    # At 150% scaling (agree radius = 96 px): 90 px agrees, 100 px arbitrates.
    advisor_90 = StubGrounder(Point(190, 100, found=True))
    ref_150_near = StubReferee('{"choice": "B"}')
    res_150_near = EnsembleGrounder(
        primary, advisor_90, mode="parallel", agree_px=64.0, referee=ref_150_near
    ).locate(_shot(scale=1.0, display_scale=1.5), "Save")
    assert res_150_near == Point(100, 100, found=True)
    assert ref_150_near.calls == 0

    ref_150_far = StubReferee('{"choice": "B"}')
    res_150_far = EnsembleGrounder(
        primary, advisor_100, mode="parallel", agree_px=64.0, referee=ref_150_far
    ).locate(_shot(scale=1.0, display_scale=1.5), "Save")
    assert res_150_far == Point(200, 100, found=True)
    assert ref_150_far.calls == 1


def test_parallel_mode_does_not_double_scale_macos_retina() -> None:
    primary = StubGrounder(Point(100, 100, found=True))
    advisor_100 = StubGrounder(Point(200, 100, found=True))
    advisor_50 = StubGrounder(Point(150, 100, found=True))

    # Both default display_scale and explicit display_scale=2.0 on scale=2.0 Retina stay 64 pt.
    retina_default = Shot(Image.new("RGB", (800, 600)), monitor=1, origin=(0, 0), scale=2.0)
    retina_explicit = _shot((800, 600), scale=2.0, display_scale=2.0)
    assert retina_default.display_scale == 2.0

    for retina_shot in (retina_default, retina_explicit):
        ref_far = StubReferee('{"choice": "B"}')
        res_far = EnsembleGrounder(
            primary, advisor_100, mode="parallel", agree_px=64.0, referee=ref_far
        ).locate(retina_shot, "Save")
        assert res_far == Point(200, 100, found=True)
        assert ref_far.calls == 1

        ref_near = StubReferee('{"choice": "B"}')
        res_near = EnsembleGrounder(
            primary, advisor_50, mode="parallel", agree_px=64.0, referee=ref_near
        ).locate(retina_shot, "Save")
        assert res_near == Point(100, 100, found=True)
        assert ref_near.calls == 0
