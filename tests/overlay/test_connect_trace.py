"""The Connect Trace row of Model settings."""

from __future__ import annotations

import threading
from collections.abc import Callable

import pytest

from conftest import wait_for  # same directory, placed on sys.path by pytest
from localdive import config
from localdive.overlay import strings
from localdive.overlay.model_settings import ModelSettingsDialog
from localdive.providers import trace_engine
from localdive.providers.detect import RuntimeInfo

URL = "http://127.0.0.1:4100/v1"
CONNECTION = trace_engine.TraceEngineConnection(URL, "issued-key", ["default", "gemma4:e4b"])


@pytest.fixture
def dialog(qapp, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv(config.TRACE_ENGINE_KEY_ENV, raising=False)
    made = ModelSettingsDialog(
        "en",
        config=config.profile_config("balanced"),
        runtimes=[RuntimeInfo("ollama", "http://127.0.0.1:11434/v1", ["qwen3.5:4b"])],
    )
    made.api_toggle.setChecked(True)
    made.provider_preset.setCurrentIndex(made.provider_preset.findData("trace-engine"))
    yield made
    made.close()
    made.deleteLater()


def test_approval_fills_in_the_settings(
    dialog, pump: Callable[[float], None], monkeypatch: pytest.MonkeyPatch
) -> None:
    approve = threading.Event()

    def connect(on_code, _cancel):
        on_code("TULIP-42")
        approve.wait(5)
        return CONNECTION

    monkeypatch.setattr(trace_engine, "connect", connect)
    assert not dialog.trace_row.isHidden()
    dialog.trace_button.click()
    wait_for(lambda: "TULIP-42" in dialog.trace_status.text(), pump, "The row did not change")
    approve.set()
    wait_for(lambda: dialog.trace_button.text() == "Connect Trace", pump, "The row did not change")

    assert dialog.trace_status.text() == strings.text("en", "settings_trace_connected")
    assert config.env_api_key(config.TRACE_ENGINE_KEY_ENV) == "issued-key"
    updated = dialog._updated_config()
    for role in (updated["brain"], updated["eyes"], config.resolve_decider(updated)):
        assert (role["runtime"], role["base_url"], role["model"]) == (
            "trace-engine",
            URL,
            "default",
        )
        assert role["api_key_env"] == config.TRACE_ENGINE_KEY_ENV
    assert "issued-key" not in str(updated)


@pytest.mark.parametrize("with_code", [False, True])
@pytest.mark.parametrize("stop", ["button", "provider", "window"])
def test_nothing_is_saved_after_a_stop(
    dialog,
    pump: Callable[[float], None],
    monkeypatch: pytest.MonkeyPatch,
    stop: str,
    with_code: bool,
) -> None:
    started, finished = threading.Event(), threading.Event()

    def connect(on_code, cancel):
        if with_code:
            on_code("TULIP-42")
        started.set()
        assert cancel.wait(5)
        finished.set()
        return CONNECTION  # The approval crossed the stop.

    monkeypatch.setattr(trace_engine, "connect", connect)
    dialog.trace_button.click()
    assert started.wait(5)
    if with_code:
        wait_for(lambda: "TULIP-42" in dialog.trace_status.text(), pump, "The row did not change")
    if stop == "button":
        dialog.trace_button.click()
    elif stop == "provider":
        dialog.provider_preset.setCurrentIndex(0)
    else:
        dialog.reject()

    assert finished.wait(5)
    dialog._poll_trace()
    assert not config.trace_engine_key_path().exists()
    assert dialog.trace_status.text() == ""


def test_a_missing_app_says_where_to_get_it(
    dialog, pump: Callable[[float], None], monkeypatch: pytest.MonkeyPatch
) -> None:
    def connect(_on_code, _cancel):
        raise trace_engine.TraceEngineError("missing")

    monkeypatch.setattr(trace_engine, "connect", connect)
    dialog.trace_button.click()
    wait_for(
        lambda: trace_engine.DOWNLOAD_URL in dialog.trace_status.text(),
        pump,
        "The row did not change",
    )
    assert dialog.trace_button.text() == "Connect Trace"
