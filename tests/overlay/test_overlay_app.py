import gc
import threading
import time

from PySide6.QtCore import QCoreApplication, QEvent, QPointF, QRect, Qt
from PySide6.QtGui import QCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from conftest import wait_for  # same directory, placed on sys.path by pytest
from localdive.events import EventBus as ApplicationEventBus
from localdive.interfaces import Point
from localdive.overlay import model_settings, strings, theme
from localdive.overlay.app import NOTICE_HOLD_MS, FakeSession, OverlayApp, SessionOverlay
from localdive.overlay.pill import ActionState, Pill
from localdive.overlay.pointer import PointerOverlay


class FakeScreen:
    def __init__(self, name: str = "screen", rect: QRect | None = None) -> None:
        self._name = name
        self._rect = rect if rect is not None else QRect(0, 0, 800, 500)

    def name(self) -> str:
        return self._name

    def geometry(self) -> QRect:
        return QRect(self._rect)

    def devicePixelRatio(self) -> float:
        return 1.0


class FakeAutostart:
    def __init__(self) -> None:
        self.enabled = False
        self.calls: list[str] = []

    def status(self) -> bool:
        return self.enabled

    def enable(self) -> None:
        self.enabled = True
        self.calls.append("enable")

    def disable(self) -> None:
        self.enabled = False
        self.calls.append("disable")


REPLACED = "ctrl+alt+l is not free on this computer, so localdive uses ctrl+shift+space"


class FakeHotkeys:
    def __init__(self, toggle, cancel) -> None:
        self.toggle = toggle
        self.cancel = cancel
        self.started = False
        self.stopped = False
        self.active = {
            "push_to_talk": "ctrl+alt+shift+space",
            "text_box": "ctrl+shift+space",
            "stop": "escape",
        }

    def start(self) -> list[str]:
        self.started = True
        return [REPLACED]

    def stop(self) -> None:
        self.stopped = True


def make_app(backdrop, *, locale: str | None = None) -> tuple[OverlayApp, FakeSession]:
    session = FakeSession()
    pill = Pill(palette=theme.Palette.for_mode("dark"))
    pointer = PointerOverlay(screens=[FakeScreen()], parent=backdrop)
    app = OverlayApp(
        session, pill=pill, pointer=pointer, hotkeys_factory=FakeHotkeys, locale=locale
    )
    app.start()
    return app, session


def test_notices_replace_the_bar_message_and_leave_text_input_usable(qapp, backdrop, pump) -> None:
    app, session = make_app(backdrop)
    try:
        session.emit("notice", message="Microphone lost. Reconnect it.")
        wait_for(
            lambda: app.pill._transcript.text() == "Microphone lost. Reconnect it.",
            pump,
            "microphone notice did not reach the bar",
        )
        session.emit("notice", message="The speaker is unavailable.")
        wait_for(
            lambda: app.pill._transcript.text() == "The speaker is unavailable.",
            pump,
            "the second notice did not replace the first",
        )
        assert app.pill._last_request == ""
        session.emit("input_text", text="Open the editor")
        wait_for(
            lambda: app.pill._transcript.text() == "Open the editor",
            pump,
            "text input did not replace the notice",
        )
        assert app.pill._last_request == "Open the editor"
    finally:
        app.close()


def test_a_notice_preserves_the_running_reply_and_action_chips(qapp, backdrop, pump) -> None:
    app, session = make_app(backdrop)
    try:
        session.emit("input_text", text="Click Send")
        session.emit("response.created", response_id="notice-r1", route="act")
        session.emit("response.text.delta", response_id="notice-r1", delta="Finding Send.")
        session.emit(
            "computer.commands",
            response_id="notice-r1",
            commands=[{"id": "notice-c1", "kind": "click", "label": "Click Send"}],
        )
        wait_for(
            lambda: "notice-c1" in app.pill.reply.action_chips,
            pump,
            "the running action was not displayed",
        )
        chip = app.pill.reply.action_chips["notice-c1"]
        session.emit("notice", message="Microphone lost. You can still type.")
        wait_for(
            lambda: app.pill._transcript.text() == "Microphone lost. You can still type.",
            pump,
            "the notice was not displayed during the task",
        )
        assert app.pill.reply.current_text == "Finding Send."
        assert app.pill.reply.action_chips["notice-c1"] is chip
        assert app.pill._last_request == "Click Send"
        assert app.pill.state == "acting"
    finally:
        app.close()


def test_scripted_events_drive_every_overlay_surface(qapp, backdrop, pump) -> None:
    theme.set_reduced_motion(True)
    app, session = make_app(backdrop)

    session.emit(
        "session.state",
        listening=True,
        speaking=False,
        acting=False,
        mic_muted=False,
        reply_voice=True,
    )
    session.emit("input_audio.level", rms=0.42)
    session.emit("transcript.partial", item_id="i1", text="click the")
    session.emit("transcript.final", item_id="i1", text="click the Send button")
    session.emit("response.created", response_id="r1", item_id="i1", route="act")
    session.emit("response.text.delta", response_id="r1", delta="Finding Send. ")
    session.emit(
        "computer.commands",
        response_id="r1",
        commands=[{"id": "c1", "kind": "click", "label": "Click Send"}],
    )
    session.emit("pointer.show", x=690, y=80, label="Send")
    session.emit(
        "computer.command.results", response_id="r1", results=[{"id": "c1", "ok": True}]
    )
    session.emit("response.text.done", response_id="r1", text="Clicked Send.")
    session.emit("response.done", response_id="r1", status="completed")
    wait_for(
        lambda: app.pill.state == "listening"
        and app.pill._mic.level == 0.42
        and app.pill._transcript.text() == "click the Send button"
        and app.pill.reply.current_text == "Clicked Send."
        and app.pill.reply.action_chips.get("c1") is not None
        and app.pill.reply.action_chips["c1"].state is ActionState.DONE
        and app.pointer.layers[0]._ring is not None,
        pump,
        "scripted events were not handled",
    )

    assert app.pill.state == "listening"
    assert app.pill._mic.level == 0.42
    assert app.pill._transcript.text() == "click the Send button"
    assert app.pill.reply.current_text == "Clicked Send."
    assert app.pill.reply.action_chips["c1"].state is ActionState.DONE
    assert app.pointer.layers[0]._ring is not None

    session.emit("pointer.hide")
    deadline = time.monotonic() + 1
    while app.pointer.layers[0]._ring is not None and time.monotonic() < deadline:
        pump(0.01)
    assert app.pointer.layers[0]._ring is None, "pointer hide event was not handled"
    app.close()
    theme.set_reduced_motion(None)


def _glide_on_a_worker(overlay: SessionOverlay, point: Point, returned: list[bool]) -> None:
    worker = threading.Thread(
        target=lambda: (overlay.glide_to(point), returned.append(True)), daemon=True
    )
    worker.start()
    return worker


def test_session_overlay_reports_the_arrival_of_the_ghost(qapp, backdrop, pump) -> None:
    theme.set_reduced_motion(False)
    pointer = PointerOverlay(screens=[FakeScreen()], parent=backdrop)
    overlay = SessionOverlay(pointer, parent=backdrop)
    returned: list[bool] = []

    worker = _glide_on_a_worker(overlay, Point(690, 80), returned)
    layer = pointer.layers[0]
    wait_for(lambda: layer._glide is not None, pump, "the glide did not start")
    assert not returned

    layer._glide.setCurrentTime(theme.GHOST_GLIDE_MS)
    worker.join(1)

    assert returned == [True]
    assert layer._ghost == QPointF(690, 80)
    theme.set_reduced_motion(None)


def test_session_overlay_glide_jumps_at_once_under_reduced_motion(qapp, backdrop, pump) -> None:
    theme.set_reduced_motion(True)
    pointer = PointerOverlay(screens=[FakeScreen()], parent=backdrop)
    overlay = SessionOverlay(pointer, parent=backdrop)
    returned: list[bool] = []

    worker = _glide_on_a_worker(overlay, Point(690, 80), returned)
    wait_for(lambda: returned == [True], pump, "the jump was not reported")
    worker.join(1)

    layer = pointer.layers[0]
    assert layer._glide is None
    assert layer._ghost == QPointF(690, 80)
    theme.set_reduced_motion(None)


def test_session_overlay_glide_off_every_screen_returns_at_once(qapp, backdrop, pump) -> None:
    theme.set_reduced_motion(False)
    pointer = PointerOverlay(screens=[FakeScreen()], parent=backdrop)
    overlay = SessionOverlay(pointer, parent=backdrop)
    returned: list[bool] = []

    worker = _glide_on_a_worker(overlay, Point(9000, 80), returned)
    wait_for(lambda: returned == [True], pump, "the miss was not reported")
    worker.join(1)

    assert pointer.layers[0]._ghost is None
    theme.set_reduced_motion(None)


def test_session_overlay_drops_every_arrival_after_it_fires(
    qapp, backdrop, pump, monkeypatch
) -> None:
    """The layers live for the whole session: a later glide must not fire an earlier arrival."""
    theme.set_reduced_motion(False)

    class CountedEvent(threading.Event):
        def __init__(self) -> None:
            super().__init__()
            self.sets = 0

        def set(self) -> None:
            self.sets += 1
            super().set()

    monkeypatch.setattr(threading, "Event", CountedEvent)
    try:
        pointer = PointerOverlay(screens=[FakeScreen()], parent=backdrop)
        overlay = SessionOverlay(pointer, parent=backdrop)
        layer = pointer.layers[0]
        arrivals: list[CountedEvent] = []

        for _ in range(3):
            returned: list[bool] = []
            before = layer._glide
            worker = _glide_on_a_worker(overlay, Point(690, 80), returned)
            wait_for(
                lambda before=before: layer._glide is not None and layer._glide is not before,
                pump,
                "the glide did not start",
            )
            assert isinstance(overlay._state.active_arrival, CountedEvent)
            arrivals.append(overlay._state.active_arrival)
            layer._glide.setCurrentTime(theme.GHOST_GLIDE_MS)
            worker.join(1)
            assert returned == [True]

        assert [event.sets for event in arrivals] == [1, 1, 1]
    finally:
        theme.set_reduced_motion(None)


def test_session_overlay_superseded_glide_wakes_prior_worker(
    qapp, backdrop, pump, monkeypatch
) -> None:
    """Starting a second glide while one is in flight wakes the earlier worker at once."""
    theme.set_reduced_motion(False)

    class CountedEvent(threading.Event):
        def __init__(self) -> None:
            super().__init__()
            self.sets = 0

        def set(self) -> None:
            self.sets += 1
            super().set()

    monkeypatch.setattr(threading, "Event", CountedEvent)
    try:
        pointer = PointerOverlay(screens=[FakeScreen()], parent=backdrop)
        overlay = SessionOverlay(pointer, parent=backdrop)
        layer = pointer.layers[0]

        first_returned: list[bool] = []
        first_worker = _glide_on_a_worker(overlay, Point(200, 80), first_returned)
        wait_for(lambda: layer._glide is not None, pump, "first glide did not start")
        first_glide = layer._glide
        first_arrival = overlay._state.active_arrival
        assert isinstance(first_arrival, CountedEvent)

        second_returned: list[bool] = []
        second_worker = _glide_on_a_worker(overlay, Point(690, 80), second_returned)
        wait_for(
            lambda: layer._glide is not None and layer._glide is not first_glide,
            pump,
            "second glide did not supersede first",
        )
        second_arrival = overlay._state.active_arrival
        assert isinstance(second_arrival, CountedEvent)

        first_worker.join(0.2)
        assert first_returned == [True]
        assert not second_returned

        layer._glide.setCurrentTime(theme.GHOST_GLIDE_MS)
        second_worker.join(1)
        assert second_returned == [True]
        assert [first_arrival.sets, second_arrival.sets] == [1, 1]
    finally:
        theme.set_reduced_motion(None)


def test_session_overlay_ignores_stale_layer_finish_after_switching_screens(
    qapp, backdrop, pump
) -> None:
    """A lingering glide on another screen must not wake the active screen's worker."""
    theme.set_reduced_motion(False)
    try:
        screens = [
            FakeScreen("left", QRect(0, 0, 800, 500)),
            FakeScreen("right", QRect(800, 0, 800, 500)),
        ]
        pointer = PointerOverlay(screens=screens, parent=backdrop)
        overlay = SessionOverlay(pointer, parent=backdrop)
        left, right = pointer.layers

        left_returned: list[bool] = []
        left_worker = _glide_on_a_worker(overlay, Point(200, 80), left_returned)
        wait_for(lambda: left._glide is not None, pump, "left glide did not start")

        right_returned: list[bool] = []
        right_worker = _glide_on_a_worker(overlay, Point(1000, 80), right_returned)
        wait_for(lambda: right._glide is not None, pump, "right glide did not start")
        left_worker.join(0.2)
        assert left_returned == [True]
        assert not right_returned

        # Finishing the old left-screen glide must not wake the right-screen worker.
        left._glide.setCurrentTime(theme.GHOST_GLIDE_MS)
        pump(0.02)
        assert not right_returned

        right._glide.setCurrentTime(theme.GHOST_GLIDE_MS)
        right_worker.join(1)
        assert right_returned == [True]
    finally:
        theme.set_reduced_motion(None)


def test_session_overlay_close_wakes_worker_and_ignores_future_glides(
    qapp, backdrop, pump
) -> None:
    """Closing the overlay unblocks any waiting worker immediately without waiting for timeout."""
    theme.set_reduced_motion(False)
    try:
        pointer = PointerOverlay(screens=[FakeScreen()], parent=backdrop)
        overlay = SessionOverlay(pointer, parent=backdrop)
        layer = pointer.layers[0]

        returned: list[bool] = []
        worker = _glide_on_a_worker(overlay, Point(690, 80), returned)
        wait_for(lambda: layer._glide is not None, pump, "the glide did not start")
        assert not returned

        overlay.close()
        worker.join(0.2)
        assert returned == [True]

        after_close: list[bool] = []
        later_worker = _glide_on_a_worker(overlay, Point(120, 80), after_close)
        later_worker.join(0.2)
        assert after_close == [True]
    finally:
        theme.set_reduced_motion(None)


def test_session_overlay_concurrent_teardown_raises_no_runtime_error(qapp, pump) -> None:
    """Destroying the overlay parent while workers call glide_to must not raise RuntimeError."""
    theme.set_reduced_motion(True)
    errors: list[BaseException] = []
    try:
        for _ in range(30):
            parent = QWidget()
            pointer = PointerOverlay(screens=[FakeScreen()], parent=parent)
            overlay = SessionOverlay(pointer, parent=parent)
            barrier = threading.Barrier(4)

            def run(ov: SessionOverlay = overlay, gate: threading.Barrier = barrier) -> None:
                try:
                    gate.wait(timeout=2)
                    ov.glide_to(Point(690, 80))
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)

            workers = [threading.Thread(target=run, daemon=True) for _ in range(3)]
            for worker in workers:
                worker.start()
            barrier.wait(timeout=2)
            parent.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            qapp.processEvents()
            for worker in workers:
                worker.join(1)
                assert not worker.is_alive()

        assert errors == []
    finally:
        theme.set_reduced_motion(None)


def test_controls_call_the_duplex_session(qapp, backdrop, pump) -> None:
    app, session = make_app(backdrop)

    app.pill._field.setText("open settings")
    app.pill._field.returnPressed.emit()
    app.pill._mic.click()
    app.pill._voice.click()
    app.pill.cancel_requested.emit()
    session.emit(
        "confirm.request",
        response_id="r2",
        prompt="Send this message?",
        options=["Allow", "Deny"],
    )
    wait_for(lambda: app.pill.reply.confirm is not None, pump, "confirmation card never arrived")
    app.pill.reply.confirm.buttons[0].click()

    assert session.submitted_text == ["open settings"]
    assert session.mic_muted == [True]
    assert session.reply_voice == [False]
    assert session.cancel_count == 1
    assert session.confirm_answers == [("r2", "Allow")]

    app.close()
    assert session.stop_count == 1


def test_fake_session_replays_a_script_in_order(qapp, backdrop, pump) -> None:
    session = FakeSession(
        [
            (0, "transcript.partial", {"item_id": "i1", "text": "hello"}),
            (10, "transcript.final", {"item_id": "i1", "text": "hello world"}),
        ]
    )
    pill = Pill()
    app = OverlayApp(
        session,
        pill=pill,
        pointer=PointerOverlay(screens=[FakeScreen()], parent=backdrop),
        hotkeys_factory=FakeHotkeys,
    )
    app.start()
    wait_for(
        lambda: pill._transcript.text() == "hello world"
        and pill._transcript.property("partial") is False,
        pump,
        "scripted transcript was not replayed",
    )

    assert pill._transcript.text() == "hello world"
    assert pill._transcript.property("partial") is False
    app.close()


def test_tray_controls_resident_session_lifecycle(qapp, backdrop, pump, monkeypatch) -> None:
    session = FakeSession()
    autostart = FakeAutostart()
    hotkeys: list[FakeHotkeys] = []
    settings_opened: list[bool] = []
    monkeypatch.setattr(
        OverlayApp,
        "_open_model_settings",
        lambda _self: settings_opened.append(True),
    )

    def make_hotkeys(toggle, cancel):
        instance = FakeHotkeys(toggle, cancel)
        hotkeys.append(instance)
        return instance

    pill = Pill()
    app = OverlayApp(
        session,
        pill=pill,
        pointer=PointerOverlay(screens=[FakeScreen()], parent=backdrop),
        autostart=autostart,
        hotkeys_factory=make_hotkeys,
    )
    app.start()
    pump(0.05)

    assert hotkeys[0].started is True
    assert app.tray.show_action.text() == strings.text(app.locale, "show_bar")
    assert app.tray.settings_action.text() == strings.text(app.locale, "settings_models")
    assert app.tray.mute_action.isCheckable()
    assert app.tray.voice_action.isChecked()
    wait_for(lambda: bool(session.shortcuts), pump, "shortcut registration never arrived")
    assert session.shortcuts == [(hotkeys[0].active, [REPLACED])]
    session.emit("shortcuts", text_box="ctrl+shift+space")
    shortcut_tip = f'{strings.text(app.locale, "show_localdive")} (Ctrl+Shift+Space)'
    wait_for(lambda: pill._orb.toolTip() == shortcut_tip, pump, "the new key was not shown")
    assert app.tray.show_action.toolTip() == shortcut_tip
    if app.tray.icon is not None:
        assert app.tray.icon.toolTip() == shortcut_tip

    app.tray.mute_action.trigger()
    pill._settings.click()
    app.tray.settings_action.trigger()
    app.tray.voice_action.trigger()
    app.tray.autostart_action.trigger()
    assert session.mic_muted == [True]
    assert session.reply_voice == [False]
    assert autostart.calls == ["enable"]
    assert settings_opened == [True, True]

    pill._close.click()
    assert not pill.isVisible()
    assert session.stop_count == 0

    app.tray.show_action.trigger()
    assert pill.isVisible()

    hotkeys[0].toggle()
    wait_for(lambda: not pill.isVisible(), pump, "the key did not hide the bar")
    hotkeys[0].toggle()
    wait_for(pill.isVisible, pump, "the key did not show the bar")

    app.tray.quit_action.trigger()
    assert session.stop_count == 1
    assert hotkeys[0].stopped is True


def test_stop_action_tracks_a_running_task_and_cancels_it(qapp, backdrop, pump) -> None:
    session = FakeSession()
    pill = Pill()
    app = OverlayApp(
        session,
        pill=pill,
        pointer=PointerOverlay(screens=[FakeScreen()], parent=backdrop),
        hotkeys_factory=FakeHotkeys,
    )
    app.start()
    pump(0.05)

    assert app.tray.stop_action.text() == strings.text(app.locale, "stop_task")
    assert app.tray.stop_action.isEnabled() is False
    assert pill._stop.isHidden()

    session.emit("session.state", acting=True)
    wait_for(lambda: app.tray.stop_action.isEnabled(), pump, "stop enabled while acting")
    assert pill._stop.isHidden() is False

    app.tray.stop_action.trigger()
    wait_for(lambda: session.cancel_count == 1, pump, "cancel reached the session")

    session.emit("session.state", acting=False, speaking=True)
    wait_for(lambda: app.tray.stop_action.isEnabled(), pump, "stop enabled while speaking")

    session.emit("session.state", speaking=False)
    wait_for(
        lambda: not app.tray.stop_action.isEnabled(), pump, "stop disabled when idle"
    )
    assert pill._stop.isHidden()
    app.close()


def test_stop_button_cancels_the_running_task_from_the_bar(qapp, backdrop, pump) -> None:
    session = FakeSession()
    pill = Pill()
    app = OverlayApp(
        session,
        pill=pill,
        pointer=PointerOverlay(screens=[FakeScreen()], parent=backdrop),
        hotkeys_factory=FakeHotkeys,
    )
    app.start()
    try:
        session.emit("session.state", acting=True)
        wait_for(lambda: not pill._stop.isHidden(), pump, "stop button shown while acting")
        QTest.mouseClick(pill._stop, Qt.MouseButton.LeftButton)
        assert session.cancel_count == 1
    finally:
        app.close()


def test_model_settings_dialog_is_parented_to_the_pill(qapp, backdrop, monkeypatch) -> None:
    session = FakeSession()
    pill = Pill()
    app = OverlayApp(
        session,
        pill=pill,
        pointer=PointerOverlay(screens=[FakeScreen()], parent=backdrop),
        hotkeys_factory=FakeHotkeys,
    )
    parents: list[QWidget | None] = []

    class SettingsDialog:
        quick_check_requested = False

        def __init__(self, _locale: str, parent: QWidget) -> None:
            parents.append(parent)

        def exec(self) -> int:
            return 0

    monkeypatch.setattr(model_settings, "ModelSettingsDialog", SettingsDialog)

    app._open_model_settings()

    assert parents == [pill]
    app.deleteLater()
    pill.deleteLater()


def test_open_model_settings_guards_reentrancy_closing_pill_collapse_and_cleanup(
    qapp, backdrop, monkeypatch
) -> None:
    app, _session = idle_app(backdrop)
    opened: list[str] = []
    deleted: list[str] = []
    in_use_during_settings: list[bool] = []
    collapsed_during_settings: list[bool] = []

    class StubSettings:
        quick_check_requested = True

        def __init__(self, _locale: str, _parent: QWidget) -> None:
            opened.append("settings")

        def exec(self) -> int:
            in_use_during_settings.append(app.pill.in_use)
            # Re-entrant call while settings is open must be ignored.
            app._open_model_settings()
            app._fold_when_unused()
            collapsed_during_settings.append(app.pill.is_collapsed)
            return 1

        def deleteLater(self) -> None:  # noqa: N802
            deleted.append("settings")

    class StubCheck:
        def __init__(self, _locale: str, _parent: QWidget) -> None:
            opened.append("check")

        def exec(self) -> int:
            in_use_during_settings.append(app.pill.in_use)
            return 0

        def deleteLater(self) -> None:  # noqa: N802
            deleted.append("check")

    monkeypatch.setattr(model_settings, "ModelSettingsDialog", StubSettings)
    monkeypatch.setattr(model_settings, "ModelCheckDialog", StubCheck)

    app._open_model_settings()

    assert opened == ["settings", "check"]
    assert deleted == ["settings", "check"]
    assert in_use_during_settings == [True, True]
    assert collapsed_during_settings == [False]
    assert app._settings_open is False

    # Closing aborts opening settings and prevents follow-up check launch.
    opened.clear()
    app.close()
    app._open_model_settings()
    assert opened == []


def test_cross_thread_hotkey_and_bus_callbacks_drain_safely(qapp, backdrop, pump) -> None:
    bus = ApplicationEventBus()
    session = FakeSession()
    hotkeys: list[FakeHotkeys] = []

    def make_hotkeys(toggle, cancel):
        instance = FakeHotkeys(toggle, cancel)
        hotkeys.append(instance)
        return instance

    pill = Pill()
    app = OverlayApp(
        session,
        pill=pill,
        pointer=PointerOverlay(screens=[FakeScreen()], parent=backdrop),
        application_bus=bus,
        hotkeys_factory=make_hotkeys,
    )
    app.start()
    pump(0.05)

    worker_errors: list[BaseException] = []

    def fire_from_worker() -> None:
        try:
            hotkeys[0].toggle()
            hotkeys[0].cancel()
            bus.emit("instance.show")
        except BaseException as exc:  # noqa: BLE001
            worker_errors.append(exc)

    thread = threading.Thread(target=fire_from_worker, daemon=True)
    thread.start()
    thread.join(2)
    wait_for(
        lambda: session.cancel_count == 1 and pill.isVisible(),
        pump,
        "cross-thread control actions were not drained",
    )
    assert worker_errors == []

    app.close()
    # Late worker callbacks after close must be safely ignored.
    late = threading.Thread(target=hotkeys[0].cancel, daemon=True)
    late.start()
    late.join(2)
    assert session.cancel_count == 1


def test_late_hotkey_start_does_not_touch_a_closed_overlay(
    qapp, backdrop, monkeypatch
) -> None:
    start_entered = threading.Event()
    release_start = threading.Event()
    delivery_entered = threading.Event()
    release_delivery = threading.Event()
    threads: list[threading.Thread] = []

    class BlockingHotkeys(FakeHotkeys):
        @property
        def active(self):
            delivery_entered.set()
            assert release_delivery.wait(5), "hotkey result was never released"
            return self._active

        @active.setter
        def active(self, value) -> None:
            self._active = value

        def start(self) -> list[str]:
            start_entered.set()
            assert release_start.wait(5), "hotkey start was never released"
            return [REPLACED]

    real_thread = threading.Thread

    def capture_thread(*args, **kwargs):
        thread = real_thread(*args, **kwargs)
        threads.append(thread)
        return thread

    monkeypatch.setattr("localdive.overlay.app.threading.Thread", capture_thread)
    session = FakeSession()
    app = OverlayApp(
        session,
        pill=Pill(),
        pointer=PointerOverlay(screens=[FakeScreen()], parent=backdrop),
        hotkeys_factory=BlockingHotkeys,
    )
    app.start()
    assert start_entered.wait(5), "hotkey start never began"
    release_start.set()
    assert delivery_entered.wait(5), "hotkey result delivery never began"

    app.close()
    del app
    gc.collect()
    release_delivery.set()
    threads[0].join(5)

    assert not threads[0].is_alive(), "hotkey worker did not stop"
    assert session.shortcuts == []


def test_the_key_of_the_bar_opens_a_folded_bar_at_once(qapp, backdrop, pump) -> None:
    """A folded bar is shown, so the key used to hide it first (#84)."""
    app, _session = idle_app(backdrop)
    wait_for(lambda: app.pill.is_collapsed, pump, "the bar did not fold")
    assert app.pill.isVisible()

    app._toggle_requested.emit()
    wait_for(
        lambda: app.pill.isVisible() and not app.pill.is_collapsed,
        pump,
        "the key did not open the folded bar",
    )

    app._toggle_requested.emit()
    wait_for(lambda: not app.pill.isVisible(), pump, "the key did not hide the open bar")
    app.close()


def test_arabic_startup_applies_rtl_to_every_overlay_surface(
    qapp, backdrop, monkeypatch
) -> None:
    monkeypatch.setattr(strings, "system_locale", lambda: "ar")
    app, _session = make_app(backdrop)

    assert app.pill.layoutDirection() is Qt.LayoutDirection.RightToLeft
    assert app.tray.menu.layoutDirection() is Qt.LayoutDirection.RightToLeft
    assert all(
        layer.layoutDirection() is Qt.LayoutDirection.RightToLeft
        for layer in app.pointer.layers
    )

    app.close()


def test_idle_session_collapses_then_speech_expands(qapp, backdrop, pump) -> None:
    app, session = make_app(backdrop)
    app._idle_timer.setInterval(10)

    session.emit(
        "session.state",
        listening=True,
        speaking=False,
        acting=False,
        mic_muted=False,
        reply_voice=True,
    )
    wait_for(lambda: app.pill.is_collapsed, pump, "bar did not collapse while idle")
    assert app.pill.is_collapsed is True

    session.emit("input_audio.speech_started", item_id="i1")
    wait_for(lambda: not app.pill.is_collapsed, pump, "bar did not expand for the speech")
    assert app.pill.is_collapsed is False
    app.close()


def idle_app(backdrop) -> tuple[OverlayApp, FakeSession]:
    """An app whose bar folds 10 ms after the session goes idle."""
    app, session = make_app(backdrop)
    app._idle_timer.setInterval(10)
    session.emit(
        "session.state",
        listening=False,
        speaking=False,
        acting=False,
        mic_muted=False,
        reply_voice=False,
    )
    return app, session


def test_typing_past_the_idle_limit_still_submits_the_request(qapp, backdrop, pump) -> None:
    app, session = idle_app(backdrop)
    app.show_bar()

    for character in "open the settings":
        QTest.keyClicks(app.pill._field, character)
        pump(0.02)
        assert app.pill.is_collapsed is False
    QTest.keyClick(app.pill._field, Qt.Key.Key_Return)

    assert session.submitted_text == ["open the settings"]
    app.close()


def test_unsent_text_keeps_the_bar_open_after_the_focus_left(qapp, backdrop, pump) -> None:
    app, _session = idle_app(backdrop)
    app.pill._field.setText("open the")
    app.pill._field.clearFocus()
    pump(0.1)
    assert app.pill.is_collapsed is False

    app.pill._field.clear()
    wait_for(lambda: app.pill.is_collapsed, pump, "the empty bar did not fold")
    app.close()


def test_the_bar_stays_open_under_the_mouse(qapp, backdrop, pump) -> None:
    app, _session = make_app(backdrop)
    pump(0.05)
    QCursor.setPos(app.pill._bar.mapToGlobal(app.pill._bar.rect().center()))
    pump(0.05)
    app._idle_timer.setInterval(10)
    pump(0.1)
    assert app.pill.is_collapsed is False

    QCursor.setPos(0, 239)
    wait_for(lambda: app.pill.is_collapsed, pump, "the bar did not fold after the mouse left")
    app.close()


def test_an_open_question_keeps_the_bar_open(qapp, backdrop, pump) -> None:
    app, session = idle_app(backdrop)
    session.emit(
        "confirm.request", response_id="r1", prompt="Send it?", options=["Allow", "Deny"]
    )
    session.emit("input_audio.speech_stopped", item_id="i1")
    wait_for(
        lambda: app.pill.reply.confirm is not None
        and app.pill.is_collapsed is False,
        pump,
        "open question was not shown",
    )

    assert app.pill.is_collapsed is False
    assert app.pill.reply.confirm is not None
    app.close()


def test_a_question_answered_by_voice_closes_its_card(qapp, backdrop, pump) -> None:
    app, session = idle_app(backdrop)
    session.emit(
        "confirm.request", response_id="r1", prompt="Send it?", options=["Allow", "Deny"]
    )
    wait_for(lambda: app.pill.reply.confirm is not None, pump, "question was not shown")

    # A closed event for another question leaves this card alone.
    session.emit("confirm.closed", response_id="r9", choice="Allow")
    pump(0.05)
    assert app.pill.reply.confirm is not None
    assert app.pill.reply.confirm.response_id == "r1"

    session.emit("confirm.closed", response_id="r1", choice="Allow")
    wait_for(lambda: app.pill.reply.confirm is None, pump, "answered card stayed open")
    assert app.pill.reply.confirm is None

    # A later question still opens, and its buttons still answer.
    session.emit(
        "confirm.request", response_id="r2", prompt="Delete it?", options=["Allow", "Deny"]
    )
    wait_for(lambda: app.pill.reply.confirm is not None, pump, "next question was not shown")
    assert app.pill.reply.confirm is not None
    app.pill.reply.confirm.buttons[1].click()
    assert session.confirm_answers[-1] == ("r2", "Deny")
    app.close()


def test_an_answer_stays_until_its_own_time_is_over(qapp, backdrop, pump) -> None:
    app, session = idle_app(backdrop)
    session.emit("response.created", response_id="r1", item_id="i1", route="answer")
    session.emit("response.text.done", response_id="r1", text="Four.")
    session.emit("response.done", response_id="r1", status="completed")
    wait_for(app.pill.reply.isVisible, pump, "the answer was not shown")

    app.pill.reply.retention_timer.setInterval(1)
    app.pill.reply.retention_timer.start()
    wait_for(lambda: app.pill.is_collapsed, pump, "the bar did not fold after the answer")
    app.close()


def test_instance_show_brings_the_pill_forward(qapp, backdrop, pump) -> None:
    bus = ApplicationEventBus()
    session = FakeSession()
    pill = Pill()
    app = OverlayApp(
        session,
        pill=pill,
        pointer=PointerOverlay(screens=[FakeScreen()], parent=backdrop),
        application_bus=bus,
        hotkeys_factory=FakeHotkeys,
    )
    app.start()
    pill.hide()

    bus.emit("instance.show")
    wait_for(
        lambda: pill.isVisible() and pill._field.hasFocus(), pump, "the bar did not come forward"
    )

    bus.emit("instance.stop")
    wait_for(lambda: session.stop_count > 0, pump, "the session was not stopped")
    pump(0.05)

    assert session.stop_count == 1


def test_explicit_locale_overrides_system_locale_across_overlay_surfaces(
    qapp, backdrop, monkeypatch
) -> None:
    monkeypatch.setattr(strings, "system_locale", lambda: "en")
    session = FakeSession()
    app_de = OverlayApp(
        session,
        pill=Pill(palette=theme.Palette.for_mode("dark")),
        pointer=PointerOverlay(screens=[FakeScreen()], parent=backdrop),
        hotkeys_factory=FakeHotkeys,
        locale="de-DE",
    )
    assert app_de.locale == "de"
    assert app_de.tray.show_action.text() == strings.text("de", "show_bar")
    assert app_de.pill.layoutDirection() is Qt.LayoutDirection.LeftToRight
    app_de.close()

    app_ar = OverlayApp(
        FakeSession(),
        pill=Pill(palette=theme.Palette.for_mode("dark")),
        pointer=PointerOverlay(screens=[FakeScreen()], parent=backdrop),
        hotkeys_factory=FakeHotkeys,
        locale="ar",
    )
    assert app_ar.locale == "ar"
    assert app_ar.pill.layoutDirection() is Qt.LayoutDirection.RightToLeft
    assert app_ar.tray.menu.layoutDirection() is Qt.LayoutDirection.RightToLeft
    assert all(
        layer.layoutDirection() is Qt.LayoutDirection.RightToLeft for layer in app_ar.pointer.layers
    )
    app_ar.close()

    app_auto = OverlayApp(
        FakeSession(),
        pill=Pill(palette=theme.Palette.for_mode("dark")),
        pointer=PointerOverlay(screens=[FakeScreen()], parent=backdrop),
        hotkeys_factory=FakeHotkeys,
        locale="auto",
    )
    assert app_auto.locale == "en"
    app_auto.close()


def test_run_up_forwards_configured_language_to_overlay(monkeypatch) -> None:
    from localdive import api
    from localdive.overlay import app as overlay_app
    from localdive.session import duplex

    captured: dict[str, object] = {}

    class StubApp:
        def setQuitOnLastWindowClosed(self, value: bool) -> None:
            pass

        def setApplicationName(self, name: str) -> None:
            pass

        def exec(self) -> int:
            return 0

    class StubOverlay:
        def __init__(self, session, **kwargs) -> None:
            captured.update(kwargs)
            self.pointer = object()
            self.pill = None

        def start(self) -> None:
            pass

        def close(self) -> None:
            pass

    monkeypatch.setattr(overlay_app.QApplication, "instance", staticmethod(lambda: StubApp()))
    monkeypatch.setattr(duplex, "create_local_session", lambda config: FakeSession())
    monkeypatch.setattr(overlay_app, "OverlayApp", StubOverlay)
    monkeypatch.setattr(overlay_app, "SessionOverlay", lambda *args, **kwargs: object())
    monkeypatch.setattr(api, "attach_overlay", lambda overlay: None)

    assert overlay_app.run_up({"language": "de"}) == 0
    assert captured["locale"] == "de"
    assert overlay_app.run_up({"language": ""}) == 0
    assert captured["locale"] is None


def test_open_model_settings_requests_restart_and_quits_when_confirmed(
    qapp, backdrop, monkeypatch
) -> None:
    app, _session = idle_app(backdrop)
    quit_calls: list[bool] = []
    restart_enabled: list[bool] = []
    monkeypatch.setattr(app, "quit", lambda: quit_calls.append(True))

    class RestartingDialog:
        quick_check_requested = False
        restart_requested = True

        def __init__(self, _locale: str, _parent: QWidget) -> None:
            pass

        def set_restart_available(self, available: bool) -> None:
            restart_enabled.append(available)

        def exec(self) -> int:
            return 1

        def deleteLater(self) -> None:  # noqa: N802
            pass

    monkeypatch.setattr(model_settings, "ModelSettingsDialog", RestartingDialog)

    app._open_model_settings()

    assert restart_enabled == [True]
    assert app.restart_requested is True
    assert quit_calls == [True]
    app.close()


def test_run_up_returns_restart_exit_code_when_restart_requested(monkeypatch) -> None:
    from localdive import api
    from localdive.overlay import app as overlay_app
    from localdive.session import duplex

    deleted: list[str] = []

    class StubApp:
        def setQuitOnLastWindowClosed(self, value: bool) -> None:
            pass

        def setApplicationName(self, name: str) -> None:
            pass

        def exec(self) -> int:
            return 0

        def sendPostedEvents(self, *args: object) -> None:  # noqa: N802
            deleted.append("flushed")

    class StubLayer:
        def deleteLater(self) -> None:  # noqa: N802
            deleted.append("layer")

    class StubPill:
        def deleteLater(self) -> None:  # noqa: N802
            deleted.append("pill")

    class StubOverlay:
        restart_requested = True

        def __init__(self, session, **kwargs) -> None:
            self.pointer = type("P", (), {"layers": [StubLayer()]})()
            self.pill = StubPill()

        def start(self) -> None:
            pass

        def close(self) -> None:
            pass

        def deleteLater(self) -> None:  # noqa: N802
            deleted.append("overlay")

    monkeypatch.setattr(overlay_app.QApplication, "instance", staticmethod(lambda: StubApp()))
    monkeypatch.setattr(duplex, "create_local_session", lambda config: FakeSession())
    monkeypatch.setattr(overlay_app, "OverlayApp", StubOverlay)
    monkeypatch.setattr(overlay_app, "SessionOverlay", lambda *args, **kwargs: object())
    monkeypatch.setattr(api, "attach_overlay", lambda overlay: None)

    assert overlay_app.run_up({}) == overlay_app.RESTART_EXIT_CODE
    assert deleted == ["layer", "pill", "overlay", "flushed"]


def test_takeover_event_shows_localized_pill_and_clears_on_resume_and_completion(
    qapp, backdrop, pump
) -> None:
    theme.set_reduced_motion(True)
    session = FakeSession()
    pill = Pill(palette=theme.Palette.for_mode("dark"))
    app = OverlayApp(
        session,
        pill=pill,
        pointer=PointerOverlay(screens=[FakeScreen()], parent=backdrop),
        hotkeys_factory=FakeHotkeys,
        locale="de",
    )
    app.start()
    try:
        app._idle_timer.setInterval(10)
        session.emit(
            "session.state",
            listening=True,
            speaking=False,
            acting=True,
            mic_muted=False,
            reply_voice=True,
        )
        wait_for(lambda: pill.state == "acting", pump, "acting state was not applied")

        session.emit("takeover", active=True)
        wait_for(
            lambda: pill.takeover_active and pill.takeover_pill.isVisible(),
            pump,
            "takeover pill did not appear",
        )
        assert pill.state == "paused"
        assert pill._status_label.text() == "Pausiert"
        assert pill.takeover_pill.text == "Pausiert (Sie haben die Kontrolle)"
        assert pill._dot._color.name() == pill._p.paused.name()

        # Idle timer must not collapse the bar while human takeover is active.
        pump(0.06)
        assert not pill.is_collapsed
        assert pill.takeover_pill.isVisible()

        # Resuming control clears the pill and restores the active state.
        session.emit("takeover", active=False)
        wait_for(
            lambda: not pill.takeover_active and not pill.takeover_pill.isVisible(),
            pump,
            "takeover pill did not clear on resume",
        )
        assert pill.state == "acting"

        # A task finishing or erroring while paused also clears the takeover pill cleanly.
        session.emit("takeover", active=True)
        wait_for(lambda: pill.takeover_active, pump, "takeover did not reactivate")
        session.emit("response.done", response_id="r1", status="completed")
        wait_for(
            lambda: not pill.takeover_active and not pill.takeover_pill.isVisible(),
            pump,
            "response.done did not clear takeover pill",
        )

        # A new response or an error also resets takeover cleanly.
        session.emit("takeover", active=True)
        wait_for(lambda: pill.takeover_active, pump, "takeover did not reactivate before error")
        session.emit("error", message="Task failed")
        wait_for(
            lambda: not pill.takeover_active and pill.state == "error",
            pump,
            "error event did not clear takeover pill",
        )
    finally:
        app.close()
        theme.set_reduced_motion(None)


def test_takeover_wakes_collapsed_pill_and_resets_on_new_run_and_close(
    qapp, backdrop, pump
) -> None:
    theme.set_reduced_motion(True)
    app, session = idle_app(backdrop)
    try:
        wait_for(lambda: app.pill.is_collapsed, pump, "idle bar did not collapse to orb")

        session.emit("takeover", active=True)
        wait_for(
            lambda: not app.pill.is_collapsed and app.pill.takeover_pill.isVisible(),
            pump,
            "takeover did not expand the collapsed orb",
        )
        assert app.pill.takeover_pill.text == strings.text(app.locale, "takeover_paused")

        session.emit("response.created", response_id="r2", route="act")
        wait_for(
            lambda: not app.pill.takeover_active and not app.pill.takeover_pill.isVisible(),
            pump,
            "new response did not reset takeover",
        )
        assert app.pill.state == "thinking"

        session.emit("session.state", acting=True, paused=True)
        wait_for(
            lambda: app.pill.takeover_active and app.pill.takeover_pill.isVisible(),
            pump,
            "session.state paused=True did not show takeover pill",
        )
    finally:
        app.close()
        theme.set_reduced_motion(None)

    assert not app.pill.takeover_active
    assert not app.pill.takeover_pill.isVisible()


def test_takeover_watcher_thread_delivers_safely_via_application_bus(qapp, backdrop, pump) -> None:
    from localdive.safety.killswitch import KillSwitch
    from localdive.safety.takeover import TakeoverWatcher

    theme.set_reduced_motion(True)
    bus = ApplicationEventBus()
    session = FakeSession()
    pill = Pill(palette=theme.Palette.for_mode("dark"))
    app = OverlayApp(
        session,
        pill=pill,
        pointer=PointerOverlay(screens=[FakeScreen()], parent=backdrop),
        application_bus=bus,
        hotkeys_factory=FakeHotkeys,
        locale="en",
    )
    app.start()
    cursor = [300, 300]
    stop = KillSwitch()
    try:
        with TakeoverWatcher(
            stop,
            lambda: (cursor[0], cursor[1]),
            bus=bus,
            poll_interval=0.01,
            resume_after=0.5,
        ):
            cursor[0] = 420
            wait_for(
                lambda: pill.takeover_active and pill.takeover_pill.isVisible(),
                pump,
                "background TakeoverWatcher did not show takeover pill",
            )
            assert pill.takeover_pill.text == "Paused (you are in control)"
            assert pill.state == "paused"

            wait_for(
                lambda: not pill.takeover_active and not pill.takeover_pill.isVisible(),
                pump,
                "TakeoverWatcher stillness resume did not hide takeover pill",
            )
    finally:
        app.close()
        theme.set_reduced_motion(None)


def test_takeover_application_bus_clears_on_done_and_survives_concurrent_close(
    qapp, backdrop, pump
) -> None:
    theme.set_reduced_motion(True)
    bus = ApplicationEventBus()
    session = FakeSession()
    pill = Pill(palette=theme.Palette.for_mode("dark"))
    app = OverlayApp(
        session,
        pill=pill,
        pointer=PointerOverlay(screens=[FakeScreen()], parent=backdrop),
        application_bus=bus,
        hotkeys_factory=FakeHotkeys,
    )
    app.start()
    errors: list[BaseException] = []
    try:
        worker = threading.Thread(
            target=lambda: bus.emit("takeover", active=True),
            daemon=True,
        )
        worker.start()
        worker.join(1)
        wait_for(lambda: pill.takeover_active, pump, "worker takeover emit did not arrive")

        bus.emit("done")
        wait_for(
            lambda: not pill.takeover_active and not pill.takeover_pill.isVisible(),
            pump,
            "done event on application bus did not clear takeover",
        )

        # Emitting from a background thread while closing must not raise RuntimeError.
        stop_emitting = threading.Event()

        def spam() -> None:
            try:
                while not stop_emitting.is_set():
                    bus.emit("takeover", active=True)
                    bus.emit("takeover", active=False)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        emitter = threading.Thread(target=spam, daemon=True)
        emitter.start()
        pump(0.02)
        app.close()
        stop_emitting.set()
        emitter.join(1)
        assert not emitter.is_alive()
        assert errors == []
    finally:
        app.close()
        theme.set_reduced_motion(None)


def test_takeover_end_to_end_from_watcher_through_duplex_session_to_overlay(
    qapp, backdrop, pump, monkeypatch
) -> None:
    from localdive import api
    from localdive.safety.killswitch import KillSwitch
    from localdive.safety.takeover import TakeoverWatcher
    from localdive.session.backend import LocalBackend
    from localdive.session.duplex import DuplexSession

    theme.set_reduced_motion(True)
    runtime_bus = ApplicationEventBus()
    stop = KillSwitch()
    cursor = [200, 200]
    task_started = threading.Event()
    finish_task = threading.Event()

    class StubRuntime:
        bus = runtime_bus
        config = {"max_steps": 5}

        def __init__(self) -> None:
            self.stop = stop

        def get_decider(self) -> None:
            return None

        def get_grounder(self) -> None:
            return None

        def get_optional_brain(self) -> None:
            return None

    def fake_run_task(goal: str, **_: object) -> dict[str, object]:
        with TakeoverWatcher(
            stop,
            lambda: (cursor[0], cursor[1]),
            bus=runtime_bus,
            poll_interval=0.01,
            resume_after=0.5,
        ):
            task_started.set()
            # The test ends the task. The limit only stops a leaked thread.
            finish_task.wait(60.0)
        return {"ok": True, "summary": "Done"}

    monkeypatch.setattr(api, "route", lambda text, context="": "act")
    monkeypatch.setattr(api, "run_task", fake_run_task)

    session = DuplexSession(
        backend=LocalBackend(StubRuntime()),
        listen_mode="off",
        reply_voice=False,
    )
    pill = Pill(palette=theme.Palette.for_mode("dark"))
    app = OverlayApp(
        session,
        pill=pill,
        pointer=PointerOverlay(screens=[FakeScreen()], parent=backdrop),
        hotkeys_factory=FakeHotkeys,
        locale="en",
    )
    app.start()
    try:
        session.submit_text("Click Save")
        assert task_started.wait(2.0)
        wait_for(lambda: pill.state == "acting", pump, "task did not reach acting state")

        cursor[0] = 320
        wait_for(
            lambda: pill.takeover_active and pill.takeover_pill.isVisible(),
            pump,
            "end-to-end TakeoverWatcher did not display takeover pill",
        )
        assert pill.state == "paused"
        assert pill.takeover_pill.text == "Paused (you are in control)"

        wait_for(
            lambda: not pill.takeover_active and not pill.takeover_pill.isVisible(),
            pump,
            "end-to-end takeover pill did not clear after cursor stillness",
        )
        assert pill.state == "acting"

        # Trigger takeover again and end the task while still paused.
        cursor[0] = 440
        wait_for(
            lambda: pill.takeover_active and pill.takeover_pill.isVisible(),
            pump,
            "second takeover did not display pill",
        )
        finish_task.set()
        wait_for(
            lambda: not pill.takeover_active and not pill.takeover_pill.isVisible(),
            pump,
            "task completion did not clear takeover pill",
        )
    finally:
        finish_task.set()
        app.close()
        theme.set_reduced_motion(None)


def test_response_done_beats_stale_application_bus_takeover_in_same_poll_batch(
    qapp, backdrop
) -> None:
    theme.set_reduced_motion(True)
    bus = ApplicationEventBus()
    session = FakeSession()
    pill = Pill(palette=theme.Palette.for_mode("dark"))
    app = OverlayApp(
        session,
        pill=pill,
        pointer=PointerOverlay(screens=[FakeScreen()], parent=backdrop),
        application_bus=bus,
        hotkeys_factory=FakeHotkeys,
    )
    app.start()
    try:
        app._poll.stop()
        # Both events arrive before the next poll tick: session response.done must win.
        bus.emit("takeover", active=True)
        session.emit("response.done", response_id="r1", status="cancelled")
        app._drain_events()

        assert not app.pill.takeover_active
        assert not app.pill.takeover_pill.isVisible()

        # Same for response.created and error in the same poll batch.
        bus.emit("takeover", active=True)
        session.emit("response.created", response_id="r2", route="act")
        app._drain_events()
        assert not app.pill.takeover_active
        assert not app.pill.takeover_pill.isVisible()

        bus.emit("takeover", active=True)
        session.emit("error", message="failed")
        app._drain_events()
        assert not app.pill.takeover_active
        assert not app.pill.takeover_pill.isVisible()
        assert app.pill.state == "error"
    finally:
        app.close()
        theme.set_reduced_motion(None)


def test_pointer_show_forwards_detail_and_hide_clears_it(qapp, backdrop, pump) -> None:
    theme.set_reduced_motion(True)
    session = FakeSession()
    app = OverlayApp(
        session,
        pill=Pill(palette=theme.Palette.for_mode("dark")),
        pointer=PointerOverlay(screens=[FakeScreen()], parent=backdrop),
        hotkeys_factory=FakeHotkeys,
    )
    app.start()
    try:
        session.emit(
            "pointer.show",
            x=120,
            y=80,
            label="Click: Performance",
            detail='click tab "Performance" (84%)',
        )
        wait_for(
            lambda: app.pointer.layers[0]._label == "Click: Performance"
            and app.pointer.layers[0]._detail == 'click tab "Performance" (84%)',
            pump,
            "pointer detail was not forwarded",
        )
        session.emit("pointer.hide")
        wait_for(
            lambda: app.pointer.layers[0]._ring is None and app.pointer.layers[0]._detail == "",
            pump,
            "pointer hide did not clear detail",
        )
    finally:
        app.close()
        theme.set_reduced_motion(None)


def test_point_lasts_for_the_reply_but_click_hides_immediately(qapp, backdrop, pump) -> None:
    app, session = make_app(backdrop)
    layer = app.pointer.layers[0]

    def finish(route: str) -> None:
        session.emit("response.created", response_id=route, route=route)
        session.emit("pointer.show", x=120, y=80, label="Open File")
        app._drain_events()
        assert layer._ring is not None
        session.emit("pointer.hide")
        app._drain_events()
        assert (layer._ring is not None) == (route == "show")
        session.emit("response.done", response_id=route, status="completed")
        app._drain_events()

    try:
        finish("show")
        assert layer._ring is not None and layer._label == "Open File"
        assert app.pill.reply.retention_timer.isActive()
        app.pill.reply.retention_timer.start(1)
        wait_for(lambda: layer._ring is None, pump, "point outlived the reply")

        finish("act")
        assert layer._ring is None and layer._label == ""
    finally:
        app.close()


def test_point_clears_on_the_next_request_or_an_unsuccessful_reply(qapp, backdrop) -> None:
    app, session = make_app(backdrop)
    layer = app.pointer.layers[0]
    try:
        for status in ("completed", "cancelled", "failed"):
            session.emit("response.created", response_id=status, route="show")
            session.emit("pointer.show", x=120, y=80, label="Open File")
            session.emit("pointer.hide")
            session.emit("response.done", response_id=status, status=status)
            app._drain_events()
            if status == "completed":
                assert layer._ring is not None
                session.emit("input_text", text="Find Save")
                app._drain_events()
            assert layer._ring is None
    finally:
        app.close()


def test_model_download_unpack_and_load_progress_is_shown_and_cleared(qapp, backdrop) -> None:
    app, session = make_app(backdrop, locale="de")
    notices: list[str] = []
    original_set_notice = app.pill.set_notice

    def record_notice(text: str) -> None:
        notices.append(text)
        original_set_notice(text)

    app.pill.set_notice = record_notice  # type: ignore[method-assign]
    try:
        # Two chunks with the same rounded percentage only update the bar once.
        session.emit(
            "model",
            role="listen",
            model="Whisper tiny",
            phase="download",
            done=50_000,
            total=100_000,
        )
        session.emit(
            "model",
            role="listen",
            model="Whisper tiny",
            phase="download",
            done=50_400,
            total=100_000,
        )
        app._drain_events()
        assert app.pill._transcript.text() == "Lade Whisper tiny herunter (50 %)…"
        assert notices == ["Lade Whisper tiny herunter (50 %)…"]

        # Unknown total falls back to the non-percentage download string.
        session.emit(
            "model",
            role="reply",
            model="Supertonic 3",
            phase="download",
            done=1024,
            total=None,
        )
        app._drain_events()
        assert app.pill._transcript.text() == "Lade Supertonic 3 herunter…"

        session.emit("model", role="reply", model="Supertonic 3", phase="unpacking")
        app._drain_events()
        assert app.pill._transcript.text() == "Entpacke Supertonic 3…"

        session.emit("model", role="reply", model="Supertonic 3", phase="loading")
        app._drain_events()
        assert app.pill._transcript.text() == "Lade Supertonic 3…"

        session.emit("model", role="reply", model="Supertonic 3", phase="ready", seconds=1.2)
        app._drain_events()
        assert app.pill._transcript.text() == ""
    finally:
        app.close()


def test_model_progress_waits_during_request_and_running_task(qapp, backdrop) -> None:
    app, session = make_app(backdrop, locale="en")
    try:
        # Exact sequence: download 50 -> request -> download 51 -> running + download 52 -> ready.
        session.emit(
            "model",
            role="listen",
            model="Whisper tiny",
            phase="download",
            done=50_000,
            total=100_000,
        )
        app._drain_events()
        assert app.pill._transcript.text() == "Downloading Whisper tiny (50%)…"

        session.emit("input_text", text="Open Notepad")
        app._drain_events()
        assert app.pill._transcript.text() == "Open Notepad"

        session.emit(
            "model",
            role="listen",
            model="Whisper tiny",
            phase="download",
            done=51_000,
            total=100_000,
        )
        app._drain_events()
        assert app.pill._transcript.text() == "Open Notepad"

        session.emit("response.created", response_id="r1", route="act")
        session.emit("session.state", acting=True)
        session.emit(
            "model",
            role="listen",
            model="Whisper tiny",
            phase="download",
            done=52_000,
            total=100_000,
        )
        app._drain_events()
        assert app.pill._transcript.text() == "Open Notepad"

        # When the model finishes while the task is still running, the request stays in the bar.
        session.emit("model", role="listen", model="Whisper tiny", phase="ready")
        app._drain_events()
        assert app.pill._transcript.text() == "Open Notepad"
    finally:
        app.close()


def test_model_progress_waits_while_speaking_and_resumes_after_answer(qapp, backdrop) -> None:
    app, session = make_app(backdrop, locale="en")
    try:
        session.emit(
            "model",
            role="listen",
            model="Whisper tiny",
            phase="download",
            done=40_000,
            total=100_000,
        )
        app._drain_events()
        assert app.pill._transcript.text() == "Downloading Whisper tiny (40%)…"

        # While the user speaks, neither download nor unpacking overwrites the bar.
        session.emit("input_audio.speech_started")
        session.emit("transcript.partial", text="What time")
        session.emit(
            "model",
            role="listen",
            model="Whisper tiny",
            phase="download",
            done=45_000,
            total=100_000,
        )
        session.emit("model", role="listen", model="Whisper tiny", phase="unpacking")
        app._drain_events()
        assert app.pill._transcript.text() == "What time"

        # Speech ends and becomes a final request + answer; progress still waits while speaking.
        session.emit("input_audio.speech_stopped")
        session.emit("transcript.final", text="What time is it?")
        session.emit("response.created", response_id="r2", route="answer")
        session.emit("response.audio.started")
        session.emit("session.state", speaking=True)
        session.emit("model", role="listen", model="Whisper tiny", phase="loading")
        app._drain_events()
        assert app.pill._transcript.text() == "What time is it?"

        # Answer text finishes, but spoken audio is still playing -> still waits.
        session.emit("response.done", response_id="r2", status="completed")
        app._drain_events()
        assert app.pill._transcript.text() == "What time is it?"

        # Once speaking finishes too, the latest in-flight model progress comes back.
        session.emit("response.audio.stopped")
        session.emit("session.state", speaking=False)
        app._drain_events()
        assert app.pill._transcript.text() == "Loading Whisper tiny…"

        # Now ready clears the restored progress cleanly.
        session.emit("model", role="listen", model="Whisper tiny", phase="ready")
        app._drain_events()
        assert app.pill._transcript.text() == ""
    finally:
        app.close()


def test_model_progress_returns_after_answerless_requests(qapp, backdrop, pump) -> None:
    from localdive.session.duplex import DuplexSession

    app, session = make_app(backdrop, locale="en")
    try:
        session.emit(
            "model",
            role="listen",
            model="Whisper tiny",
            phase="download",
            done=50_000,
            total=100_000,
        )
        app._drain_events()
        assert app.pill._transcript.text() == "Downloading Whisper tiny (50%)…"

        # "new conversation", "stop", and "clear" return in DuplexSession._accept without
        # response.created/response.done; progress must come back at 51, 70, and 99 percent.
        for phrase, percent in (
            ("new conversation", 51),
            ("stop", 70),
            ("clear", 99),
        ):
            session.emit("input_text", text=phrase)
            if phrase in {"new conversation", "clear"}:
                session.emit("drawings.clear")
            app._drain_events()
            assert app._request_active is False

            session.emit(
                "model",
                role="listen",
                model="Whisper tiny",
                phase="download",
                done=percent * 1_000,
                total=100_000,
            )
            app._drain_events()
            assert app.pill._transcript.text() == f"Downloading Whisper tiny ({percent}%)…"

        # "clear" during a running task leaves that task active until response.done.
        session.emit("input_text", text="Open Notepad")
        session.emit("response.created", response_id="r3", route="act")
        session.emit("session.state", acting=True)
        session.emit("input_text", text="clear")
        session.emit("drawings.clear")
        session.emit("model", role="listen", model="Whisper tiny", phase="unpacking")
        app._drain_events()
        assert app._request_active is True
        assert app.pill._transcript.text() == "clear"

        session.emit("response.done", response_id="r3", status="completed")
        session.emit("session.state", acting=False)
        app._drain_events()
        assert app.pill._transcript.text() == "Unpacking Whisper tiny…"

        session.emit("model", role="listen", model="Whisper tiny", phase="ready")
        app._drain_events()
        assert app.pill._transcript.text() == ""

        # Typing a confirmation option (e.g. "Download") also ends without response.done.
        session.emit(
            "confirm.request",
            response_id="question-1",
            prompt="Voice needs its speech models. Download them now (142 MB)?",
            options=["Download", "Not now"],
        )
        app._drain_events()
        session.emit("input_text", text="Download")
        session.emit("confirm.closed", response_id="question-1", choice="Download")
        session.emit(
            "model",
            role="reply",
            model="Supertonic 3",
            phase="download",
            done=25_000,
            total=100_000,
        )
        app._drain_events()
        assert app._request_active is False
        assert app.pill._transcript.text() == "Downloading Supertonic 3 (25%)…"
    finally:
        app.close()

    # End-to-end check against real DuplexSession._accept for "new conversation", "stop", "clear".
    on_model_ready = threading.Event()
    emit_model: list[object] = []

    class StubBackend:
        def preload(self, on_model) -> None:
            emit_model.append(on_model)
            on_model_ready.set()

        def route(self, text, turns) -> str:
            return "answer"

        def run(self, text, route, turns, emit, confirm, cancelled) -> dict[str, object]:
            return {"ok": True, "summary": "Done"}

        def answer(self, text, route, turns, cancelled):
            yield "Done."

        def cancel(self) -> None:
            pass

    class QuietHotkeys(FakeHotkeys):
        """Return no shortcut conflicts so startup emits no notice that holds the bar."""

        def start(self) -> list[str]:
            self.started = True
            return []

    live_session = DuplexSession(backend=StubBackend(), listen_mode="off", reply_voice=False)
    live_app = OverlayApp(
        live_session,
        pill=Pill(palette=theme.Palette.for_mode("dark")),
        pointer=PointerOverlay(screens=[FakeScreen()], parent=backdrop),
        hotkeys_factory=QuietHotkeys,
        locale="en",
    )
    live_app.start()
    try:
        assert on_model_ready.wait(2.0)
        on_model = emit_model[0]
        assert callable(on_model)
        on_model(
            {
                "role": "listen",
                "model": "Whisper tiny",
                "phase": "download",
                "done": 50_000,
                "total": 100_000,
            }
        )
        wait_for(
            lambda: live_app.pill._transcript.text() == "Downloading Whisper tiny (50%)…",
            pump,
            "initial download progress was not shown",
        )
        for phrase, percent in (("new conversation", 51), ("stop", 70), ("clear", 99)):
            live_session.submit_text(phrase)
            on_model(
                {
                    "role": "listen",
                    "model": "Whisper tiny",
                    "phase": "download",
                    "done": percent * 1_000,
                    "total": 100_000,
                }
            )
            wait_for(
                lambda pct=percent: (
                    live_app.pill._transcript.text() == f"Downloading Whisper tiny ({pct}%)…"
                ),
                pump,
                f"progress did not return at {percent}% after {phrase!r}",
            )
        on_model({"role": "listen", "model": "Whisper tiny", "phase": "ready"})
        wait_for(
            lambda: live_app.pill._transcript.text() == "",
            pump,
            "progress did not clear on ready",
        )
    finally:
        live_app.close()


def test_model_progress_holds_notice_before_returning(qapp, backdrop, pump) -> None:
    app, session = make_app(backdrop, locale="en")
    try:
        assert app._notice_timer.interval() == NOTICE_HOLD_MS
        assert NOTICE_HOLD_MS >= 3000
        app._idle_timer.setInterval(10)
        app._notice_timer.setInterval(10_000)

        session.emit(
            "model",
            role="listen",
            model="Whisper tiny",
            phase="download",
            done=50_000,
            total=100_000,
        )
        app._drain_events()
        assert app.pill._transcript.text() == "Downloading Whisper tiny (50%)…"

        # A notice stays visible for its hold window even while new percent events arrive,
        # and keeps the bar expanded while the user reads it.
        session.emit("notice", message="Microphone lost. Reconnect it.")
        session.emit("session.state", listening=False, speaking=False, acting=False)
        app._drain_events()
        assert app.pill._transcript.text() == "Microphone lost. Reconnect it."

        session.emit(
            "model",
            role="listen",
            model="Whisper tiny",
            phase="download",
            done=51_000,
            total=100_000,
        )
        session.emit(
            "model",
            role="listen",
            model="Whisper tiny",
            phase="download",
            done=52_000,
            total=100_000,
        )
        app._drain_events()
        pump(0.05)
        assert app.pill._transcript.text() == "Microphone lost. Reconnect it."
        assert app.pill.is_collapsed is False

        # Once the notice hold finishes, the latest in-flight model progress returns.
        app._notice_timer.start(1)
        wait_for(
            lambda: app.pill._transcript.text() == "Downloading Whisper tiny (52%)…",
            pump,
            "model progress did not return after the notice hold",
        )

        # If the model finishes while a later notice is held, ready does not clear that notice.
        session.emit("notice", message="The speaker is unavailable.")
        app._drain_events()
        assert app.pill._transcript.text() == "The speaker is unavailable."
        session.emit("model", role="listen", model="Whisper tiny", phase="ready")
        app._drain_events()
        assert app.pill._transcript.text() == "The speaker is unavailable."
    finally:
        app.close()


def test_a_lip_reading_waits_in_the_field_for_the_user(qapp, backdrop, pump) -> None:
    app, session = make_app(backdrop)
    try:
        app._lip_news.put(("starting", ""))
        wait_for(lambda: session.mic_muted == [True], pump, "the microphone was not muted")
        app._lip_news.put(("text", "open safari"))
        app._lip_news.put(("idle", ""))
        wait_for(lambda: session.mic_muted == [True, False], pump, "the microphone stayed muted")
        assert app.pill._field.text() == "open safari"
        assert app.pill._field.selectedText() == "open safari"
        assert not app.pill._field.property("doubtful")
        assert session.submitted_text == []

        app._lip_news.put(("doubt", "open so far"))
        wait_for(lambda: app.pill._field.text() == "open so far", pump, "no second reading")
        assert app.pill._field.property("doubtful")
        app.pill._field.setText("open safari")
        assert not app.pill._field.property("doubtful")

        app._lip_news.put(("problem", "The camera gives no picture."))
        wait_for(
            lambda: app.pill._transcript.text() == "The camera gives no picture.",
            pump,
            "the problem did not reach the bar",
        )
    finally:
        app.close()
