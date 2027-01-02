import sys
import threading
import time
from pathlib import Path

import pytest
from PySide6.QtCore import QProcess, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox, QWidget

from localdive import config
from localdive.overlay import strings, theme
from localdive.overlay.model_settings import (
    _ITEM_KIND_ROLE,
    _MODEL_FAVORITE_ROLE,
    _MODEL_META_ROLE,
    _MODEL_NAME_ROLE,
    ModelCheckDialog,
    ModelSettingsDialog,
    _ModelItemDelegate,
)
from localdive.providers.detect import RuntimeInfo


def test_model_settings_saves_selected_game_model_and_adapter(qapp, monkeypatch, tmp_path) -> None:
    saved: list[dict] = []
    monkeypatch.setattr(QMessageBox, "information", lambda *args: QMessageBox.StandardButton.Ok)
    dialog = ModelSettingsDialog(
        "en",
        config=config.profile_config("balanced"),
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["qwen3.5:4b", "mertkayacs/deixis-4b-games"],
            )
        ],
        saver=lambda value: saved.append(value) or tmp_path / "config.toml",
    )

    dialog.models["eyes"].setCurrentText("mertkayacs/deixis-4b-games")
    dialog._save()

    assert dialog.runtime_labels["eyes"].text() == "ollama"
    assert dialog.result() == dialog.DialogCode.Accepted
    assert dialog.saved_path == Path(tmp_path / "config.toml")
    assert saved[0]["eyes"]["model"] == "mertkayacs/deixis-4b-games"
    assert saved[0]["eyes"]["adapter"] == "deixis"
    assert saved[0]["profile"] == "balanced"


def test_profile_change_uses_profile_models_and_preserves_user_settings(
    qapp, monkeypatch, tmp_path
) -> None:
    saved: list[dict] = []
    monkeypatch.setattr(QMessageBox, "information", lambda *args: QMessageBox.StandardButton.Ok)
    current = config.profile_config("balanced")
    current["language"] = "de"
    current["brain"]["base_url"] = "http://127.0.0.1:1234/v1"
    current["brain"]["api_key_env"] = "LOCALDIVE_TEST_KEY"
    dialog = ModelSettingsDialog(
        "de",
        config=current,
        runtimes=[RuntimeInfo("ollama", "http://127.0.0.1:11434/v1", ["qwen3.5:2b"])],
        saver=lambda value: saved.append(value) or tmp_path / "config.toml",
    )

    dialog.profile.setCurrentIndex(dialog.profile.findData("tiny"))
    assert dialog.models["brain"].currentText() == "qwen3.5:2b"
    dialog._save()

    assert saved[0]["profile"] == "tiny"
    assert saved[0]["language"] == "de"
    assert saved[0]["brain"]["base_url"] == "http://127.0.0.1:1234/v1"
    assert saved[0]["brain"]["api_key_env"] == "LOCALDIVE_TEST_KEY"


def test_profile_change_applies_new_defaults_but_keeps_custom_values(
    qapp, monkeypatch, tmp_path
) -> None:
    saved: list[dict] = []
    monkeypatch.setattr(QMessageBox, "information", lambda *args: QMessageBox.StandardButton.Ok)
    current = config.profile_config("balanced")
    current["brain"]["base_url"] = "http://127.0.0.1:1234/v1"
    dialog = ModelSettingsDialog(
        "en",
        config=current,
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["hermes3:8b", "mertkayacs/deixis-4b:q4_k_m"],
            )
        ],
        saver=lambda value: saved.append(value) or tmp_path / "config.toml",
    )

    dialog.profile.setCurrentIndex(dialog.profile.findData("hermes"))
    dialog._save()

    assert saved[0]["brain"]["model"] == "hermes3:8b"
    assert saved[0]["brain"]["vision"] is False
    assert saved[0]["brain"]["base_url"] == "http://127.0.0.1:1234/v1"


def test_save_and_check_persists_settings_and_requests_model_check(qapp, tmp_path) -> None:
    saved: list[dict] = []
    dialog = ModelSettingsDialog(
        "en",
        config=config.profile_config("tiny"),
        runtimes=[RuntimeInfo("ollama", "http://127.0.0.1:11434/v1", ["lfm3:1.7b"])],
        saver=lambda value: saved.append(value) or tmp_path / "config.toml",
    )

    dialog.models["brain"].setCurrentText("lfm3:1.7b")
    dialog._save_and_check()

    assert dialog.result() == dialog.DialogCode.Accepted
    assert dialog.quick_check_requested is True
    assert saved[0]["brain"]["model"] == "lfm3:1.7b"
    assert dialog.saved_path == tmp_path / "config.toml"


def test_model_check_launches_unbuffered_non_desktop_doctor_command(qapp, monkeypatch) -> None:
    started: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(
        QProcess,
        "start",
        lambda _process, program, arguments: started.append((program, arguments)),
    )

    dialog = ModelCheckDialog("en")

    assert started == [(sys.executable, ["-u", "-m", "localdive", "doctor", "--models-only"])]
    assert dialog._process is not None
    assert dialog._process.processEnvironment().value("PYTHONUNBUFFERED") == "1"
    assert dialog.windowTitle() == "Quick model check"
    assert not dialog.windowIcon().isNull()
    dialog.close()


@pytest.mark.parametrize("locale", ["en", "de"])
def test_model_check_finished_updates_localized_status_without_key_error(
    qapp, monkeypatch, locale: str
) -> None:
    monkeypatch.setattr(QProcess, "start", lambda *_args: None)

    passed = ModelCheckDialog(locale)
    passed._finished(0, QProcess.ExitStatus.NormalExit)
    assert strings.text(locale, "settings_check_passed") in passed.status.text()
    assert not passed.cancel_button.isEnabled()
    passed.close()

    failed = ModelCheckDialog(locale)
    failed._finished(1, QProcess.ExitStatus.NormalExit)
    assert strings.text(locale, "settings_check_failed") in failed.status.text()
    assert not failed.cancel_button.isEnabled()
    failed.close()

    crashed = ModelCheckDialog(locale)
    crashed._finished(0, QProcess.ExitStatus.CrashExit)
    assert strings.text(locale, "settings_check_failed") in crashed.status.text()
    crashed.close()


def test_model_check_cancel_and_close_terminate_running_process(qapp, monkeypatch) -> None:
    monkeypatch.setattr(QProcess, "start", lambda *_args: None)
    dialog = ModelCheckDialog("en")
    events: list[str] = []

    class FakeProcess:
        def state(self) -> QProcess.ProcessState:
            return QProcess.ProcessState.Running

        def terminate(self) -> None:
            events.append("terminate")

        def waitForFinished(self, _ms: int) -> bool:  # noqa: N802
            events.append("wait")
            return False

        def kill(self) -> None:
            events.append("kill")

        def blockSignals(self, _blocked: bool) -> bool:  # noqa: N802
            return True

        def deleteLater(self) -> None:  # noqa: N802
            events.append("deleteLater")

        readyReadStandardOutput = type("S", (), {"disconnect": staticmethod(lambda: None)})()
        readyReadStandardError = type("S", (), {"disconnect": staticmethod(lambda: None)})()
        finished = type("S", (), {"disconnect": staticmethod(lambda: None)})()
        errorOccurred = type("S", (), {"disconnect": staticmethod(lambda: None)})()

    dialog._process = FakeProcess()  # type: ignore[assignment]
    dialog._cancel_check()

    assert strings.text("en", "settings_check_cancelled") == dialog.status.text()
    assert not dialog.cancel_button.isEnabled()
    assert events[:3] == ["terminate", "wait", "kill"]

    # A late CrashExit or ProcessError after cancel must not overwrite the cancelled state.
    dialog._process_error(QProcess.ProcessError.Crashed)
    assert strings.text("en", "settings_check_cancelled") == dialog.status.text()

    dialog.done(0)
    assert "deleteLater" in events
    assert dialog._process is None


def test_model_check_of_unsaved_settings_reports_what_save_and_check_reports(
    tmp_path, monkeypatch, capsys
) -> None:
    from localdive import cli, doctor
    from localdive.overlay import model_settings

    candidate = config.profile_config("tiny")
    saved = config.save_config(candidate, tmp_path / "config.toml")
    seen: list[dict] = []

    def checks(runtime):
        seen.append(runtime.config)
        return iter([doctor.Check("Wake word", "ok", "'hey computer' can be spoken")])

    monkeypatch.setattr(cli, "settings_checks", checks)
    monkeypatch.setattr(sys, "argv", ["-c", str(saved)])

    exec(model_settings._CANDIDATE_CHECK_SCRIPT, {})

    assert seen[0]["brain"]["model"] == candidate["brain"]["model"]
    assert "OK Wake word: 'hey computer' can be spoken" in capsys.readouterr().out


def test_model_check_closing_real_subprocess_leaves_no_running_process(qapp) -> None:
    dialog = ModelCheckDialog("en", config=config.profile_config("tiny"))
    # Replace with a quiet sleeping python child to test real OS teardown cleanly.
    dialog._teardown_process()
    process = QProcess(dialog)
    dialog._process = process
    process.start(sys.executable, ["-u", "-c", "import time; time.sleep(30)"])
    assert process.waitForStarted(3000)
    assert process.state() == QProcess.ProcessState.Running

    dialog.reject()

    assert dialog._process is None
    assert process.state() == QProcess.ProcessState.NotRunning


def test_model_settings_detects_runtimes_off_main_thread_and_supports_refresh(qapp) -> None:
    started = threading.Event()
    release = threading.Event()
    calls = 0

    def slow_detector() -> list[RuntimeInfo]:
        nonlocal calls
        calls += 1
        started.set()
        assert release.wait(5)
        if calls == 1:
            return [
                RuntimeInfo(
                    "ollama",
                    "http://127.0.0.1:11434/v1",
                    ["qwen3.5:4b"],
                    {"qwen3.5:4b": 3_400_000_000},
                )
            ]
        return [
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["qwen3.5:4b", "gemma4:e2b"],
                {"qwen3.5:4b": 3_400_000_000, "gemma4:e2b": 5_100_000_000},
            )
        ]

    t0 = time.monotonic()
    dialog = ModelSettingsDialog(
        "en",
        config=config.profile_config("balanced"),
        runtimes=None,
        detector=slow_detector,
        hardware=(16.0, 8.0, False),
    )
    elapsed = time.monotonic() - t0
    assert elapsed < 4.0
    assert started.wait(2)
    assert not dialog.refresh_button.isEnabled()
    assert dialog.runtime_status.text() == strings.text("en", "settings_detecting")

    # User custom text typed before scan completes must be preserved.
    dialog.models["brain"].setCurrentText("custom-local:7b")
    release.set()

    deadline = time.monotonic() + 2.0
    while not dialog.refresh_button.isEnabled() and time.monotonic() < deadline:
        QTest.qWait(10)

    assert dialog.refresh_button.isEnabled()
    assert dialog.models["brain"].currentText() == "custom-local:7b"
    assert "ollama (1)" in dialog.runtime_status.text()

    # Clicking Refresh rescans in background and adds newly discovered models.
    dialog.refresh_runtimes()
    deadline = time.monotonic() + 2.0
    while "ollama (2)" not in dialog.runtime_status.text() and time.monotonic() < deadline:
        QTest.qWait(10)
    assert "ollama (2)" in dialog.runtime_status.text()
    dialog.close()


def test_closing_model_settings_mid_scan_ignores_late_detection_result(qapp) -> None:
    started = threading.Event()
    release = threading.Event()
    finished = threading.Event()

    def slow_detector() -> list[RuntimeInfo]:
        started.set()
        assert release.wait(5)
        try:
            return [RuntimeInfo("ollama", "http://127.0.0.1:11434/v1", ["qwen3.5:4b"])]
        finally:
            finished.set()

    dialog = ModelSettingsDialog(
        "en",
        config=config.profile_config("balanced"),
        runtimes=None,
        detector=slow_detector,
        hardware=(16.0, 8.0, False),
    )
    assert started.wait(2)
    dialog.reject()
    dialog.deleteLater()
    QTest.qWait(20)
    release.set()
    assert finished.wait(2)
    QTest.qWait(50)


def test_dynamic_tooltip_only_warns_when_selected_model_is_missing(qapp) -> None:
    dialog = ModelSettingsDialog(
        "en",
        config=config.profile_config("balanced"),
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["qwen3.5:4b", "mertkayacs/deixis-4b:q4_k_m"],
            )
        ],
        hardware=(16.0, 8.0, False),
    )

    assert dialog.warnings["brain"].isHidden()
    assert dialog.models["brain"].toolTip() == strings.text("en", "settings_brain_desc")
    assert dialog.models["brain"].toolTip() != strings.text("en", "settings_not_installed")

    dialog.models["brain"].setCurrentText("not-pulled:9b")
    assert not dialog.warnings["brain"].isHidden()
    assert dialog.models["brain"].toolTip() == strings.text("en", "settings_not_installed")

    dialog.models["brain"].setCurrentText("qwen3.5:4b")
    assert dialog.warnings["brain"].isHidden()
    assert dialog.models["brain"].toolTip() == strings.text("en", "settings_brain_desc")
    dialog.close()


def test_grouped_dropdowns_sizes_embedding_order_and_decider_reuse(qapp) -> None:
    dialog = ModelSettingsDialog(
        "en",
        config=config.profile_config("balanced"),
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                [
                    "qwen3.5:4b",
                    "nomic-embed-text:latest",
                    "alpha-chat:7b",
                    "zebra-chat:3b",
                    "mertkayacs/deixis-4b:q4_k_m",
                ],
                {
                    "qwen3.5:4b": int(3.4 * 1024**3),
                    "alpha-chat:7b": int(4.2 * 1024**3),
                    "nomic-embed-text:latest": 274 * 1024**2,
                },
            )
        ],
        hardware=(16.0, 8.0, False),
    )

    brain = dialog.models["brain"]
    items = [
        (
            brain.itemText(i),
            brain.itemData(i, _ITEM_KIND_ROLE),
            brain.itemData(i, _MODEL_NAME_ROLE),
            brain.itemData(i, _MODEL_META_ROLE),
        )
        for i in range(brain.count())
    ]

    headers = [text for text, kind, _name, _meta in items if kind == "header"]
    assert headers == [
        strings.text("en", "settings_group_recommended_installed"),
        strings.format_text("en", "settings_group_installed", runtime="ollama"),
        strings.text("en", "settings_group_recommended_missing"),
    ]

    # Headers must have NoItemFlags so Qt skips them in selection.
    model = brain.model()
    for idx, (_text, kind, _name, _meta) in enumerate(items):
        if kind == "header":
            assert model.item(idx).flags() == Qt.ItemFlag.NoItemFlags

    # Size metadata preserved cleanly without polluting item text.
    qwen_entry = next(item for item in items if item[0] == "qwen3.5:4b")
    assert qwen_entry[3] == "3.4 GB"

    # Non-recommended installed models sorted alphabetically with embedding models last.
    installed_header_idx = next(
        i for i, (t, k, _, _) in enumerate(items) if k == "header" and "ollama" in t
    )
    missing_header_idx = next(
        i for i, (t, k, _, _) in enumerate(items) if k == "header" and "not installed" in t
    )
    installed_names = [
        name for _, _, name, _ in items[installed_header_idx + 1 : missing_header_idx]
    ]
    assert installed_names.index("alpha-chat:7b") < installed_names.index("zebra-chat:3b")
    assert installed_names[-1] == "nomic-embed-text:latest"

    # Decider starts with the explicit reuse-brain option selected on balanced profile.
    decider = dialog.models["decider"]
    assert decider.itemData(0, _ITEM_KIND_ROLE) == "reuse"
    assert decider.currentIndex() == 0
    assert decider.currentText() == strings.text("en", "settings_decider_reuse")
    assert dialog._selected_model("decider") == ""
    dialog.close()


def test_config_carryover_adapter_decider_calibration_and_brain_vision(qapp) -> None:
    # Start from a config with a calibrated catalog decider and deixis eyes.
    initial = config.profile_config("balanced")
    initial["decider"] = {
        "runtime": "ollama",
        "model": "mertkayacs/deem-4b",
        "calibration": "builtin:deem-4b",
        "prompt": "jev",
    }
    dialog = ModelSettingsDialog(
        "en",
        config=initial,
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                [
                    "qwen3.5:4b",
                    "hermes3:8b",
                    "mertkayacs/deixis-4b:q4_k_m",
                    "mertkayacs/deem-4b",
                    "mertkayacs/karar-4b",
                    "gemma4:e2b",
                    "holo1.5-7b",
                ],
            )
        ],
        hardware=(16.0, 8.0, False),
    )

    # 1. Two-way adapter matching on eyes model switch (no sticky deixis).
    assert dialog.adapters["eyes"].currentText() == "deixis"
    dialog.models["eyes"].setCurrentText("qwen3.5:4b")
    assert dialog.adapters["eyes"].currentText() == "generic-json"
    dialog.models["eyes"].setCurrentText("holo1.5-7b")
    assert dialog.adapters["eyes"].currentText() == "holo"
    dialog.models["eyes"].setCurrentText("mertkayacs/deixis-4b:q4_k_m")
    assert dialog.adapters["eyes"].currentText() == "deixis"

    # 2. Switching decider away from calibrated model clears stale calibration & prompt.
    dialog.models["decider"].setCurrentText("gemma4:e2b")
    updated = dialog._updated_config()
    assert updated["decider"]["model"] == "gemma4:e2b"
    assert "calibration" not in updated["decider"]
    assert "prompt" not in updated["decider"]

    # 3. Switching decider to a calibrated catalog model applies its calibration & prompt.
    dialog.models["decider"].setCurrentText("mertkayacs/karar-4b")
    updated_karar = dialog._updated_config()
    assert updated_karar["decider"]["model"] == "mertkayacs/karar-4b"
    assert updated_karar["decider"]["calibration"] == "builtin:karar-4b"
    assert updated_karar["decider"]["prompt"] == "jev"

    # 4. Switching decider back to reuse drops explicit decider on balanced profile.
    dialog.models["decider"].setCurrentIndex(0)
    updated_reuse = dialog._updated_config()
    assert "decider" not in updated_reuse

    # 5. Switching brain to text-only updates vision=False; switching back sets vision=True.
    dialog.models["brain"].setCurrentText("hermes3:8b")
    assert dialog._updated_config()["brain"]["vision"] is False
    dialog.models["brain"].setCurrentText("qwen3.5:4b")
    assert dialog._updated_config()["brain"]["vision"] is True
    dialog.close()


def test_hardware_recommendation_and_too_large_warning(qapp) -> None:
    dialog = ModelSettingsDialog(
        "en",
        config=config.profile_config("tiny"),
        runtimes=[RuntimeInfo("ollama", "http://127.0.0.1:11434/v1", ["qwen3.5:2b"])],
        hardware=(8.0, 0.0, False),
    )

    assert not dialog.hardware_hint.isHidden()
    assert "tiny" in dialog.hardware_hint.text()
    assert dialog.hardware_hint.objectName() == "hardwareOk"

    dialog.profile.setCurrentIndex(dialog.profile.findData("max"))
    assert dialog.hardware_hint.objectName() == "warningLabel"
    assert "max" in dialog.hardware_hint.text()
    assert "tiny" in dialog.hardware_hint.text()
    dialog.close()


def test_non_destructive_test_models_uses_temp_config_without_saving(
    qapp, monkeypatch, tmp_path
) -> None:
    saved: list[dict] = []
    started: list[tuple[str, list[str]]] = []
    candidate_contents: list[str] = []

    def fake_start(_process, program, arguments) -> None:
        started.append((program, arguments))
        candidate_path = Path(arguments[-1])
        assert candidate_path.exists()
        candidate_contents.append(candidate_path.read_text(encoding="utf-8"))

    monkeypatch.setattr(QProcess, "start", fake_start)
    monkeypatch.setattr(ModelCheckDialog, "exec", lambda self: (self.reject(), 0)[1])

    dialog = ModelSettingsDialog(
        "en",
        config=config.profile_config("balanced"),
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["qwen3.5:4b", "gemma4:e2b", "mertkayacs/deixis-4b:q4_k_m"],
            )
        ],
        saver=lambda value: saved.append(value) or tmp_path / "config.toml",
        hardware=(16.0, 8.0, False),
    )

    dialog.models["brain"].setCurrentText("gemma4:e2b")
    dialog._test_models()

    assert saved == []
    assert dialog.saved_path is None
    assert dialog.result() == 0
    assert len(started) == 1
    assert started[0][1][:2] == ["-u", "-c"]
    assert "gemma4:e2b" in candidate_contents[0]
    # Temporary candidate config file is cleaned up after dialog closes.
    assert not Path(started[0][1][-1]).exists()
    dialog.close()


@pytest.mark.parametrize("mode", ["dark", "light"])
def test_dialogs_apply_theme_palette_and_window_icon(qapp, monkeypatch, mode: str) -> None:
    monkeypatch.setattr(QProcess, "start", lambda *_args: None)
    palette = theme.Palette.for_mode(mode)
    settings_dlg = ModelSettingsDialog(
        "en",
        config=config.profile_config("balanced"),
        runtimes=[RuntimeInfo("ollama", "http://127.0.0.1:11434/v1", ["qwen3.5:4b"])],
        hardware=(16.0, 8.0, False),
        palette=palette,
    )
    check_dlg = ModelCheckDialog("en", palette=palette)

    for dlg in (settings_dlg, check_dlg):
        assert not dlg.windowIcon().isNull()
        assert dlg.styleSheet()
        bg = dlg.palette().color(dlg.backgroundRole())
        fg = dlg.palette().color(dlg.foregroundRole())
        assert bg.name() == palette.panel_opaque.name()
        assert fg.name() == palette.text.name()
        dlg.close()


def test_saving_settings_keeps_local_decider_when_brain_is_hosted(
    qapp, monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(QMessageBox, "information", lambda *args: QMessageBox.StandardButton.Ok)
    path = tmp_path / "config.toml"
    path.write_text(
        'profile = "balanced"\n\n'
        "[brain]\n"
        'runtime = "openai"\n'
        'base_url = "https://openrouter.ai/api/v1"\n'
        'api_key_env = "OPENROUTER_API_KEY"\n'
        'model = "qwen/qwen2.5-vl-72b-instruct"\n\n'
        "[decider]\n"
        'runtime = "ollama"\n'
        'model = "qwen3.5:4b"\n',
        encoding="utf-8",
    )
    loaded = config.load_config(path)
    saved: list[dict] = []
    dialog = ModelSettingsDialog(
        "en",
        config=loaded,
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["qwen3.5:4b", "mertkayacs/deixis-4b:q4_k_m"],
            )
        ],
        saver=lambda value: (
            saved.append(value) or config.save_config(value, tmp_path / "saved.toml")
        ),
    )

    dialog._save()
    dialog.close()
    dialog.deleteLater()

    assert len(saved) == 1
    assert saved[0]["decider"]["runtime"] == "ollama"
    assert saved[0]["decider"]["model"] == "qwen3.5:4b"
    assert "base_url" not in saved[0]["decider"]

    reloaded = config.resolve_decider(config.load_config(tmp_path / "saved.toml"))
    assert reloaded["runtime"] == "ollama"
    assert reloaded["model"] == "qwen3.5:4b"
    assert "base_url" not in reloaded


def test_model_settings_applies_stylesheet_once_on_open(qapp, monkeypatch) -> None:
    calls: list[QWidget] = []
    original_set_stylesheet = QWidget.setStyleSheet

    def tracked_set_stylesheet(widget: QWidget, stylesheet: str) -> None:
        calls.append(widget)
        original_set_stylesheet(widget, stylesheet)

    monkeypatch.setattr(QWidget, "setStyleSheet", tracked_set_stylesheet)
    dialog = ModelSettingsDialog(
        "en",
        config=config.profile_config("balanced"),
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["qwen3.5:4b", "mertkayacs/deixis-4b:q4_k_m"],
            )
        ],
        hardware=(16.0, 8.0, False),
    )
    try:
        assert calls == [dialog]
        assert dialog.styleSheet()
        assert dialog.audio_panel.styleSheet() == ""
        assert dialog.general_panel.styleSheet() == ""
        assert dialog.audio_panel.vad_indicator.objectName() == "audioVadIndicator"
        assert dialog.audio_panel.test_status.objectName() == "audioTestStatus"
        assert dialog.audio_panel.ptt_hotkey_error.objectName() == "audioErrorText"
        assert dialog.general_panel.textbox_hotkey_error.objectName() == "audioErrorText"
    finally:
        dialog.close()
        dialog.deleteLater()


def test_favorite_uses_installed_spelling_once_when_case_differs(qapp) -> None:
    current = config.profile_config("balanced")
    current["favorite_models"] = ["Custom:7B"]
    installed = ["custom:7b", "custom:13b"]
    sizes = {"custom:7b": 2 * 1024**3}
    dialog = ModelSettingsDialog(
        "en",
        config=current,
        runtimes=[RuntimeInfo("ollama", "http://127.0.0.1:11434/v1", installed, sizes)],
        hardware=(16.0, 8.0, False),
    )
    try:
        combo = dialog.models["brain"]
        assert combo.itemData(1, _MODEL_NAME_ROLE) == "custom:7b"
        assert combo.itemData(1, _MODEL_FAVORITE_ROLE) is True
        assert combo.itemData(1, _MODEL_META_ROLE) == "2.0 GB"
        rows = [combo.itemData(i, _MODEL_NAME_ROLE) for i in range(combo.count())]
        assert rows.count("custom:7b") == 1
        assert "Custom:7B" not in rows
        names = dialog._completer_models["brain"].stringList()
        assert names.count("custom:7b") == 1
        assert "Custom:7B" not in names
        assert "custom:13b" in names
    finally:
        dialog.close()
        dialog.deleteLater()


def test_model_settings_favorites_pin_group_and_persist(qapp, monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(QMessageBox, "information", lambda *args: QMessageBox.StandardButton.Ok)
    runtimes = [
        RuntimeInfo(
            "ollama",
            "http://127.0.0.1:11434/v1",
            ["qwen3.5:4b", "gemma4:12b", "mertkayacs/deixis-4b:q4_k_m"],
            {"gemma4:12b": 8_500_000_000},
        )
    ]
    saved_path = tmp_path / "config.toml"
    dialog = ModelSettingsDialog(
        "en",
        config=config.profile_config("balanced"),
        runtimes=runtimes,
        saver=lambda value: config.save_config(value, saved_path),
    )
    try:
        # Decider starts on "Same as language model", so its star button is disabled.
        assert not dialog.favorite_buttons["decider"].isEnabled()
        assert dialog.favorite_buttons["brain"].isEnabled()
        assert not dialog.favorite_buttons["brain"].isChecked()

        dialog.models["brain"].setCurrentText("gemma4:12b")
        dialog.favorite_buttons["brain"].click()

        assert dialog.favorite_buttons["brain"].isChecked()
        assert dialog.favorite_buttons["brain"].text() == "★"

        brain_combo = dialog.models["brain"]
        assert brain_combo.itemData(0, _ITEM_KIND_ROLE) == "header"
        assert brain_combo.itemText(0) == strings.text("en", "settings_group_favorites")
        assert brain_combo.itemData(1, _MODEL_NAME_ROLE) == "gemma4:12b"
        assert brain_combo.itemData(1, _MODEL_FAVORITE_ROLE) is True
        # Favorites are not duplicated in the other groups.
        model_names = [
            brain_combo.itemData(i, _MODEL_NAME_ROLE)
            for i in range(brain_combo.count())
            if brain_combo.itemData(i, _ITEM_KIND_ROLE) == "model"
        ]
        assert model_names.count("gemma4:12b") == 1

        dialog._save()
    finally:
        dialog.close()
        dialog.deleteLater()

    reloaded = config.load_config(saved_path)
    assert reloaded["favorite_models"] == ["gemma4:12b"]

    reopened = ModelSettingsDialog(
        "en",
        config=reloaded,
        runtimes=runtimes,
        saver=lambda value: config.save_config(value, saved_path),
    )
    try:
        assert reopened.favorite_buttons["brain"].isChecked()
        assert reopened.models["brain"].itemText(0) == strings.text(
            "en", "settings_group_favorites"
        )
        assert reopened.models["brain"].itemData(1, _MODEL_NAME_ROLE) == "gemma4:12b"

        # Unpinning removes the Favorites group and omits favorite_models on save.
        reopened.favorite_buttons["brain"].click()
        assert not reopened.favorite_buttons["brain"].isChecked()
        assert reopened.models["brain"].itemText(0) != strings.text(
            "en", "settings_group_favorites"
        )
        reopened._save()
    finally:
        reopened.close()
        reopened.deleteLater()

    assert "favorite_models" not in saved_path.read_text(encoding="utf-8")


def test_model_settings_substring_completer_and_smart_role_sorting(qapp) -> None:
    installed = [
        "llama3.1:70b",
        "qwen3.5:4b",
        "llama3.1:8b",
        "deepseek-coder:6.7b",
        "llava:13b",
        "qwen2.5vl:7b",
        "nomic-embed-text:latest",
        "mertkayacs/deixis-4b:q4_k_m",
    ]
    dialog = ModelSettingsDialog(
        "en",
        config=config.profile_config("balanced"),
        runtimes=[RuntimeInfo("ollama", "http://127.0.0.1:11434/v1", installed)],
        hardware=(16.0, 8.0, False),
    )
    try:
        # Natural sort on brain: 8b precedes 70b, embedding sinks to bottom.
        brain_combo = dialog.models["brain"]
        brain_installed_start = next(
            i
            for i in range(brain_combo.count())
            if brain_combo.itemData(i, _ITEM_KIND_ROLE) == "header"
            and brain_combo.itemText(i)
            == strings.format_text("en", "settings_group_installed", runtime="ollama")
        )
        brain_installed: list[str] = []
        for i in range(brain_installed_start + 1, brain_combo.count()):
            if brain_combo.itemData(i, _ITEM_KIND_ROLE) == "header":
                break
            brain_installed.append(str(brain_combo.itemData(i, _MODEL_NAME_ROLE)))
        assert brain_installed.index("llama3.1:8b") < brain_installed.index("llama3.1:70b")
        assert brain_installed[-1] == "nomic-embed-text:latest"

        # Role-aware sort on eyes: vision models precede text-only, embedding last.
        eyes_combo = dialog.models["eyes"]
        eyes_installed_start = next(
            i
            for i in range(eyes_combo.count())
            if eyes_combo.itemData(i, _ITEM_KIND_ROLE) == "header"
            and eyes_combo.itemText(i)
            == strings.format_text("en", "settings_group_installed", runtime="ollama")
        )
        eyes_installed: list[str] = []
        for i in range(eyes_installed_start + 1, eyes_combo.count()):
            if eyes_combo.itemData(i, _ITEM_KIND_ROLE) == "header":
                break
            eyes_installed.append(str(eyes_combo.itemData(i, _MODEL_NAME_ROLE)))
        assert eyes_installed.index("llava:13b") < eyes_installed.index("deepseek-coder:6.7b")
        assert eyes_installed.index("qwen2.5vl:7b") < eyes_installed.index("deepseek-coder:6.7b")
        assert eyes_installed[-1] == "nomic-embed-text:latest"

        # Substring QCompleter matches anywhere in model name and excludes headers.
        completer = eyes_combo.completer()
        assert completer is not None
        assert completer.filterMode() == Qt.MatchFlag.MatchContains
        assert completer.caseSensitivity() == Qt.CaseSensitivity.CaseInsensitive
        completer.setCompletionPrefix("DEIXIS")
        matches = [
            completer.completionModel().index(row, 0).data()
            for row in range(completer.completionCount())
        ]
        assert "mertkayacs/deixis-4b:q4_k_m" in matches
        completer_items = dialog._completer_models["eyes"].stringList()
        assert strings.text("en", "settings_group_recommended_installed") not in completer_items
    finally:
        dialog.close()
        dialog.deleteLater()


@pytest.mark.parametrize("mode", ["dark", "light"])
def test_model_settings_completer_popup_matches_dialog_theme_and_row_height(
    qapp, mode: str
) -> None:
    palette = theme.Palette.for_mode(mode)
    # Force an opposite application palette so dark mode on a light OS is explicitly tested.
    previous_app_palette = qapp.palette()
    light_app = QPalette()
    light_app.setColor(QPalette.ColorRole.Base, QColor("#FFFFFF"))
    light_app.setColor(QPalette.ColorRole.Window, QColor("#FFFFFF"))
    light_app.setColor(QPalette.ColorRole.Text, QColor("#000000"))
    qapp.setPalette(light_app)

    dialog = ModelSettingsDialog(
        "en",
        config=config.profile_config("balanced"),
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["qwen3.5:4b", "gemma4:31b", "mertkayacs/deixis-4b:q4_k_m"],
            )
        ],
        hardware=(16.0, 8.0, False),
        palette=palette,
    )
    try:
        combo = dialog.models["brain"]
        completer = combo.completer()
        assert completer is not None
        popup = completer.popup()
        assert popup is not None

        expected_bg = "#191e27" if mode == "dark" else "#ffffff"
        expected_highlight = "#2d5aa6" if mode == "dark" else "#1d5fbf"

        assert popup.autoFillBackground()
        assert popup.palette().color(QPalette.ColorRole.Base).name() == expected_bg
        assert popup.palette().color(QPalette.ColorRole.Window).name() == expected_bg
        assert popup.palette().color(QPalette.ColorRole.Text).name() == palette.text.name()
        assert popup.palette().color(QPalette.ColorRole.Highlight).name() == expected_highlight
        viewport = popup.viewport()
        assert viewport is not None
        assert viewport.autoFillBackground()
        assert viewport.palette().color(QPalette.ColorRole.Base).name() == expected_bg
        assert isinstance(popup.itemDelegate(), _ModelItemDelegate)

        completer.setCompletionPrefix("31b")
        completer.complete()
        qapp.processEvents()

        # Search popup rows match the height of normal dropdown rows.
        model_row = next(
            i for i in range(combo.count()) if combo.itemData(i, _ITEM_KIND_ROLE) == "model"
        )
        assert popup.sizeHintForRow(0) >= 26
        assert popup.sizeHintForRow(0) == combo.view().sizeHintForRow(model_row)

        # Rendered pixels reflect the dialog theme even on a light QApplication palette.
        popup_img = popup.grab().toImage()
        bg_pixel = popup_img.pixelColor(popup_img.width() - 3, popup_img.height() - 3)
        if mode == "dark":
            assert bg_pixel.red() < 50 and bg_pixel.green() < 55 and bg_pixel.blue() < 65
        else:
            assert bg_pixel.red() > 220 and bg_pixel.green() > 220 and bg_pixel.blue() > 220
    finally:
        dialog.close()
        dialog.deleteLater()
        qapp.setPalette(previous_app_palette)


def test_model_settings_completer_and_sizeless_rows_respect_rtl_alignment(qapp) -> None:
    palette = theme.Palette.for_mode("dark")
    dialog = ModelSettingsDialog(
        "ar",
        config=config.profile_config("balanced"),
        runtimes=[
            RuntimeInfo(
                "ollama",
                "http://127.0.0.1:11434/v1",
                ["qwen3.5:4b", "gemma4:31b"],
            )
        ],
        hardware=(16.0, 8.0, False),
        palette=palette,
    )
    try:
        combo = dialog.models["brain"]
        completer = combo.completer()
        assert completer is not None
        popup = completer.popup()
        assert popup is not None
        assert popup.layoutDirection() == Qt.LayoutDirection.RightToLeft

        # Paint an RTL row with no size and verify painted text lands on the right side.
        combo.showPopup()
        qapp.processEvents()
        view_img = combo.view().grab().toImage()
        bg = QColor("#191E27")
        left_ink = sum(
            1
            for y in range(28, min(54, view_img.height()))
            for x in range(10, view_img.width() // 3)
            if view_img.pixelColor(x, y) != bg
        )
        right_ink = sum(
            1
            for y in range(28, min(54, view_img.height()))
            for x in range(view_img.width() * 2 // 3, view_img.width() - 10)
            if view_img.pixelColor(x, y) != bg
        )
        assert right_ink > left_ink
        combo.hidePopup()
    finally:
        dialog.close()
        dialog.deleteLater()
