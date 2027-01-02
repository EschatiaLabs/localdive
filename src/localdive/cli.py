from __future__ import annotations

import importlib
import importlib.util
import math
import os
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, TextIO

import typer

from localdive import __version__

if TYPE_CHECKING:
    from localdive import api as api_module
    from localdive.doctor import Check
    from localdive.install import NoRuntime
    from localdive.interfaces import Point
    from localdive.session.autostart import AutostartManager
    from localdive.session.instance import InstanceControl

_MISSING = object()
_LAZY_IMPORTS: dict[str, tuple[str, str | None]] = {
    "api": ("localdive.api", None),
    "ledger": ("localdive.ledger", None),
    "ConfirmationUnavailable": ("localdive.agent.result", "ConfirmationUnavailable"),
    "available_profiles": ("localdive.config", "available_profiles"),
    "config_path": ("localdive.config", "config_path"),
    "configured_secrets": ("localdive.config", "configured_secrets"),
    "hosted_banner": ("localdive.config", "hosted_banner"),
    "hosted_config": ("localdive.config", "hosted_config"),
    "hosted_host": ("localdive.config", "hosted_host"),
    "load_config": ("localdive.config", "load_config"),
    "profile_config": ("localdive.config", "profile_config"),
    "redact_secrets": ("localdive.config", "redact_secrets"),
    "redact_text": ("localdive.config", "redact_text"),
    "require_hosted_consent": ("localdive.config", "require_hosted_consent"),
    "resolve_decider": ("localdive.config", "resolve_decider"),
    "resolve_voice": ("localdive.config", "resolve_voice"),
    "save_config": ("localdive.config", "save_config"),
    "Check": ("localdive.doctor", "Check"),
    "ping_models": ("localdive.doctor", "ping_models"),
    "prove": ("localdive.doctor", "prove"),
    "prove_models": ("localdive.doctor", "prove_models"),
    "adapter_memory_gb": ("localdive.gpu", "adapter_memory_gb"),
    "as_question": ("localdive.history", "as_question"),
    "can_repeat": ("localdive.history", "can_repeat"),
    "clear": ("localdive.history", "clear"),
    "describe": ("localdive.history", "describe"),
    "history_path": ("localdive.history", "history_path"),
    "last_unfinished": ("localdive.history", "last_unfinished"),
    "read_tasks": ("localdive.history", "read_tasks"),
    "NoRuntime": ("localdive.install", "NoRuntime"),
    "keep_settings": ("localdive.install", "keep_settings"),
    "models_of": ("localdive.install", "models_of"),
    "plan": ("localdive.install", "plan"),
    "recommend_profile": ("localdive.install", "recommend_profile"),
    "too_large": ("localdive.install", "too_large"),
    "Point": ("localdive.interfaces", "Point"),
    "NO_DESKTOP": ("localdive.linux_session", "NO_DESKTOP"),
    "x11_compositor_running": ("localdive.overlay.compositor", "x11_compositor_running"),
    "OllamaClient": ("localdive.providers", "OllamaClient"),
    "ProviderError": ("localdive.providers", "ProviderError"),
    "detect_runtimes": ("localdive.providers.detect", "detect_runtimes"),
    "describe_error": ("localdive.report", "describe_error"),
    "failure": ("localdive.report", "failure"),
    "last_run": ("localdive.report", "last_run"),
    "log_path": ("localdive.report", "log_path"),
    "logged_run": ("localdive.report", "logged_run"),
    "print_events": ("localdive.report", "print_events"),
    "redact_paths": ("localdive.report", "redact_paths"),
    "use_safe_output": ("localdive.report", "use_safe_output"),
    "AutostartManager": ("localdive.session.autostart", "AutostartManager"),
    "InstanceControl": ("localdive.session.instance", "InstanceControl"),
    "notify_instance": ("localdive.session.instance", "notify_instance"),
}


def __getattr__(name: str) -> Any:
    target = _LAZY_IMPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attr_name = target
    module = importlib.import_module(module_name)
    return module if attr_name is None else getattr(module, attr_name)


def __dir__() -> list[str]:
    return sorted({*globals(), *_LAZY_IMPORTS})


def _attr(name: str) -> Any:
    value = globals().get(name, _MISSING)
    if value is not _MISSING:
        return value
    return __getattr__(name)


def _check_type() -> type[Check]:
    check_cls: type[Check] = _attr("Check")
    return check_cls


def _describe_error(error: BaseException) -> str:
    describe_fn: Callable[[BaseException], str] = _attr("describe_error")
    return describe_fn(error)

app = typer.Typer(
    help="A fully local, free and open source alternative to OpenAI Skydive.",
    no_args_is_help=False,
)
models_app = typer.Typer(help="List and install local models.")
config_app = typer.Typer(help="Inspect and edit the configuration.")
autostart_app = typer.Typer(help="Start localdive automatically after login.")
app.add_typer(models_app, name="models")
lips_app = typer.Typer(help="Practice lip reading, so that it learns your face.")
app.add_typer(lips_app, name="lips")
app.add_typer(config_app, name="config")
app.add_typer(autostart_app, name="autostart")
history_app = typer.Typer(
    help="See and clear the past tasks that localdive keeps.", invoke_without_command=True
)
app.add_typer(history_app, name="history")
benchmark_app = typer.Typer(help="Measure localdive latency.")
app.add_typer(benchmark_app, name="benchmark")
bench_app = typer.Typer(help="Checksummed benchmark records and tools.")
app.add_typer(bench_app, name="bench")
_INSTALL_URL = "https://github.com/EschatiaLabs/localdive#install"


def _config_error(error: OSError | ValueError) -> Check:
    return _check_type()(
        "Configuration",
        "fix",
        f"{_attr('config_path')()} cannot be read: {_describe_error(error)}",
        "Correct the file, or run 'localdive setup --yes' to write a new one.",
    )


def _load_cli_config() -> dict[str, Any]:
    try:
        load_fn: Callable[[], dict[str, Any]] = _attr("load_config")
        return load_fn()
    except (OSError, ValueError) as error:
        check = _config_error(error)
        typer.echo(f"{check.detail}\n  Fix: {check.fix}", err=True)
        raise typer.Exit(1) from None


def _instance_control() -> InstanceControl:
    control_cls: type[InstanceControl] = _attr("InstanceControl")
    return control_cls()


def _autostart_manager() -> AutostartManager:
    manager_cls: type[AutostartManager] = _attr("AutostartManager")
    return manager_cls()


def _start_hosted(config: dict[str, Any], *, err: bool = False) -> None:
    try:
        _attr("require_hosted_consent")(config)
    except ValueError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from None
    if banner := _attr("hosted_banner")(config):
        typer.echo(banner, err=err)


def run_headless(
    session: Any,
    *,
    stream: TextIO | None = None,
    until: Callable[[Any], bool] | None = None,
    stop_requested: threading.Event | None = None,
) -> None:
    """Print the duplex event stream as one JSON object per line."""
    import json
    import queue

    output = stream or sys.stdout
    subscriber = session.bus.subscribe()
    try:
        session.start()
        while stop_requested is None or not stop_requested.is_set():
            try:
                event = subscriber.get(timeout=0.2)
            except queue.Empty:
                continue
            output.write(
                json.dumps(
                    {"type": event.type, "data": event.data, "ts": event.ts},
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                + "\n"
            )
            output.flush()
            if until is not None and until(event):
                return
    except KeyboardInterrupt:
        return
    finally:
        session.stop()


def up(
    *,
    headless: bool = False,
    listen: str | None = None,
    voice: bool | None = None,
) -> None:
    if listen is not None and listen not in {"always", "push_to_talk", "off"}:
        raise typer.BadParameter(
            "listen mode must be always, push_to_talk, or off",
            param_hint="--listen",
        )
    from localdive.events import bus as application_bus

    stop_requested = threading.Event()
    control = _instance_control()

    def show_existing() -> None:
        application_bus.emit("instance.show")

    def stop_existing() -> None:
        stop_requested.set()
        application_bus.emit("instance.stop")

    try:
        owned = control.start(
            on_show=show_existing,
            on_stop=stop_existing,
        )
    except OSError as error:
        typer.echo(_describe_error(error), err=True)
        raise typer.Exit(1) from None
    if not owned:
        typer.echo("localdive is already running; brought its bar forward.", err=headless)
        return

    def apply_up_overrides(cfg: dict[str, Any]) -> None:
        if listen is not None:
            cfg["listen"]["mode"] = listen
        if voice is not None:
            cfg["reply"]["voice"] = voice
            if not voice and listen is None:
                cfg["listen"]["mode"] = "off"

    try:
        config = _load_cli_config()
        # An old login entry must not keep localdive from starting.
        with suppress(OSError):
            _autostart_manager().refresh()
        _start_hosted(config, err=headless)
        apply_up_overrides(config)
        _attr("api").configure(config)
        control.bar = lambda: _attr("api").shown_bar()

        if headless:
            from localdive.session.duplex import create_local_session

            session = create_local_session(
                config,
                listen_mode=str(config["listen"]["mode"]),
                reply_voice=voice,
                can_ask=False,
            )
            run_headless(session, stop_requested=stop_requested)
            return

        if not _display_available():
            typer.echo(
                "The overlay needs a desktop display. On Linux, use an X11 session or set DISPLAY."
            )
            raise typer.Exit(1)
        try:
            _qt_application()
            overlay_app = importlib.import_module("localdive.overlay.app")
            run_up = overlay_app.run_up
            restart_code = getattr(overlay_app, "RESTART_EXIT_CODE", 75)
        except Exception as error:
            _warn_qt(error)
            raise typer.Exit(1) from None

        while True:
            code = run_up(config)
            if code != restart_code or stop_requested.is_set():
                break
            config = _load_cli_config()
            _start_hosted(config, err=False)
            apply_up_overrides(config)
            _attr("api").configure(config)
    except typer.Exit:
        raise
    except Exception as error:
        typer.echo(_describe_error(error), err=True)
        raise typer.Exit(1) from None
    finally:
        control.close()


@app.callback(invoke_without_command=True)
def root(
    ctx: typer.Context,
    show_version: bool = typer.Option(
        False,
        "--version",
        help="Print the localdive version and exit.",
        is_eager=True,
    ),
) -> None:
    if show_version:
        version()
        raise typer.Exit
    if ctx.invoked_subcommand is None:
        up()


@benchmark_app.command("duplex")
def benchmark_duplex(
    real: bool = typer.Option(False, "--real", help="Use configured models and microphone."),
    warmup: int = typer.Option(1, "--warmup", min=0, help="Warm-up cycles."),
    runs: int = typer.Option(3, "--runs", min=1, help="Measured cycles."),
    timeout: float = typer.Option(60.0, "--timeout", min=0.1, help="Seconds per phase."),
    output: Annotated[Path, typer.Option("--output", "-o", help="Destination JSON report.")] = (
        Path("duplex-benchmark.json")
    ),
) -> None:
    """Benchmark a duplex session with fake components or guided live input."""
    import json

    from localdive.benchmark.duplex import METRICS, fake_run

    if real:
        from localdive.benchmark.live import live_run

        config = _load_cli_config()
        try:
            data = live_run(warmup, runs, timeout, typer.echo, config=config)
        except (RuntimeError, ImportError, OSError) as exc:
            typer.echo(f"Could not run the live benchmark: {exc}", err=True)
            from localdive.benchmark.duplex import report

            data = report("real", [], [])
            data["startup_error"] = "session_start_failed"
    else:
        data = fake_run(warmup, runs)
    try:
        output.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        typer.echo(f"Could not write the report: {exc}", err=True)
        raise typer.Exit(1) from None
    for group in ("warmup", "measured"):
        typer.echo(f"\n{group}")
        typer.echo(
            f"{'Metric':32} {'Count':>5} {'Median ms':>10} {'p90 ms':>10} "
            f"{'Failed':>6} {'Timeout':>7}"
        )
        for name in METRICS:
            row = data[group]["summary"][name]
            median = f"{row['median_ms']:.2f}" if row["median_ms"] is not None else "-"
            p90 = f"{row['p90_ms']:.2f}" if row["p90_ms"] is not None else "-"
            typer.echo(
                f"{name:32} {row['count']:5} {median:>10} {p90:>10} "
                f"{row['failed']:6} {row['timeouts']:7}"
            )
        for phase, counts in data[group]["phase_status"].items():
            typer.echo(
                f"{phase} attempts  completed={counts['completed']} "
                f"failed={counts['failed']} timeout={counts['timeout']}"
            )
    typer.echo(f"Report written to {output}")
    if (
        data.get("startup_error")
        or any(attempt["status"] != "completed" for attempt in data["measured"]["attempts"])
        or any(r["failed"] or r["timeouts"] for r in data["measured"]["summary"].values())
    ):
        raise typer.Exit(1)


@benchmark_app.command("grounding")
def benchmark_grounding(
    dataset: Annotated[
        Path | None,
        typer.Option(
            "--dataset",
            "-d",
            help="Folder of screenshots and <image>.json box labels.",
        ),
    ] = None,
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Destination JSON report."),
    ] = Path("grounding-benchmark.json"),
) -> None:
    """Score the configured eyes model against a folder of labeled screenshots."""
    import json

    from localdive.benchmark.grounding import default_dataset_dir, run_grounding_benchmark

    config = _load_cli_config()
    folder = dataset if dataset is not None else default_dataset_dir()
    try:
        data = run_grounding_benchmark(folder, config)
    except (FileNotFoundError, ValueError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from None
    except _attr("ProviderError") as exc:
        typer.echo(_attr("describe_error")(exc), err=True)
        raise typer.Exit(7) from None
    except OSError as exc:
        typer.echo(_attr("describe_error")(exc), err=True)
        raise typer.Exit(1) from None

    try:
        output.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        typer.echo(f"Could not write the report: {exc}", err=True)
        raise typer.Exit(1) from None

    typer.echo(f"Model: {data['model'] or '(none)'} (adapter: {data['adapter']})")
    typer.echo(f"{'Image':26} {'Target':24} {'Result':6} {'Time ms':>10}")
    for row in data["rows"]:
        status = "hit" if row["hit"] else "miss"
        typer.echo(f"{row['image'][:26]:26} {row['target'][:24]:24} {status:6} {row['ms']:>10.2f}")

    summary = data["summary"]
    rate_pct = summary["hit_rate"] * 100
    median = f"{summary['median_ms']:.2f} ms" if summary["median_ms"] is not None else "-"
    typer.echo(
        f"\nHits: {summary['hits']}/{summary['targets']} ({rate_pct:.1f}%)  Median time: {median}"
    )
    typer.echo(f"Report written to {output}")


@app.command("up")
def up_command(
    headless: bool = typer.Option(
        False, "--headless", help="No overlay. Print every event as one JSON line."
    ),
    listen: str | None = typer.Option(
        None, "--listen", help="Microphone: always, push_to_talk or off."
    ),
    voice: bool | None = typer.Option(
        None, "--voice/--no-voice", help="Speak the replies aloud, or only show them."
    ),
) -> None:
    """Start the overlay, voice input, and hotkeys."""
    up(headless=headless, listen=listen, voice=voice)


@app.command("stop")
def stop_command() -> None:
    """Stop the running localdive instance."""
    if not _attr("notify_instance")("stop"):
        typer.echo("No running localdive instance was found.")
        raise typer.Exit(1)
    typer.echo("localdive is stopping.")


@autostart_app.command("enable")
def autostart_enable() -> None:
    """Start localdive after the current user logs in."""
    try:
        path = _autostart_manager().enable()
    except (OSError, RuntimeError) as error:
        typer.echo(_describe_error(error), err=True)
        raise typer.Exit(1) from None
    location = f" at {path}" if path is not None else ""
    typer.echo(f"Autostart enabled{location}.")


@autostart_app.command("disable")
def autostart_disable() -> None:
    """Do not start localdive automatically after login."""
    try:
        _autostart_manager().disable()
    except (OSError, RuntimeError) as error:
        typer.echo(_describe_error(error), err=True)
        raise typer.Exit(1) from None
    typer.echo("Autostart disabled.")


@autostart_app.command("status")
def autostart_status() -> None:
    """Report whether login startup is enabled."""
    try:
        enabled = _autostart_manager().status()
    except (OSError, RuntimeError) as error:
        typer.echo(_describe_error(error), err=True)
        raise typer.Exit(1) from None
    typer.echo("enabled" if enabled else "disabled")


# Scripts rely on these numbers. docs/cli.md lists them.
EXIT_CODES = {
    "not_found": 3,
    "unverified": 4,
    "needs_user": 5,
    "declined": 6,
    "model_error": 7,
    "limit": 8,
    "stopped": 130,
}


def _exit_with_error(result: dict[str, Any]) -> None:
    if result.get("ok"):
        return
    for line in _attr("failure")(result):
        typer.echo(line, err=True)
    raise typer.Exit(EXIT_CODES.get(str(result.get("code")), 1))


@contextmanager
def _stop_on_interrupt() -> Iterator[None]:
    try:
        yield
    except KeyboardInterrupt:
        typer.echo("Stopped with Ctrl+C.", err=True)
        raise typer.Exit(EXIT_CODES["stopped"]) from None


TEMPORARY_POINTER_SECONDS = 3.0
HEADLESS_POINTER_HINT = "Run `localdive up` to see the pointer on screen."


def _display_available() -> bool:
    if sys.platform != "linux":
        return True
    return any(os.environ.get(name) for name in ("DISPLAY", "WAYLAND_DISPLAY", "QT_QPA_PLATFORM"))


def _qt_application() -> Any:
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _qt_fix(detail: str) -> str:
    if "No module named" in detail and "PySide6" in detail:
        return f"Install localdive[ui] from source: {_INSTALL_URL}"
    if "libEGL.so" in detail:
        return "Install libegl1 (Debian/Ubuntu: apt install libegl1)."
    return (
        "Install the Qt system libraries for your OS and check the Qt platform plugin "
        "and display settings."
    )


def _warn_qt(error: Exception) -> None:
    detail = _describe_error(error)
    typer.echo(f"Warning: Qt is unavailable: {detail} Fix: {_qt_fix(detail)}")


class _TemporaryOverlay:
    def __init__(self, application: Any, pointer: Any) -> None:
        self._application = application
        self._pointer = pointer
        self._shown = False
        self.failed = False

    def _fail(self, error: Exception) -> None:
        if not self.failed:
            _warn_qt(error)
        self.failed = True
        with suppress(Exception):
            self._pointer.clear()

    def show_point(self, point: Point, label: str = "") -> None:
        if self.failed:
            return
        try:
            self._pointer.show_point(point.x, point.y, label or point.note)
            if point.box is not None:
                self._pointer.show_box(point.box, label or point.note)
            self._shown = True
            self._application.processEvents()
        except Exception as error:
            self._fail(error)

    def glide_to(self, point: Point) -> None:
        """Glide the ghost cursor to the point, then return once it arrived.

        The command runs on Qt's own thread, so the wait pumps the event loop. A bound keeps
        a stuck animation from holding the action back.
        """
        if self.failed:
            return
        try:
            from PySide6.QtCore import Qt

            from localdive.overlay import theme

            layer = self._pointer.glide_to(point.x, point.y)
            if layer is None or layer._glide is None:
                return
            self._shown = True
            arrived = False

            def mark_arrived() -> None:
                nonlocal arrived
                arrived = True

            # Each glide connects once and lets go of the mark when it fired.
            layer.glide_finished.connect(mark_arrived, Qt.ConnectionType.SingleShotConnection)
            deadline = time.monotonic() + theme.GHOST_GLIDE_MS / 1000 + 0.5
            while not arrived and time.monotonic() < deadline:
                self._application.processEvents()
                time.sleep(0.01)
        except Exception as error:
            self._fail(error)

    def show_box(self, box: tuple[int, int, int, int], label: str = "") -> None:
        if self.failed:
            return
        try:
            self._pointer.show_box(box, label)
            self._shown = True
            self._application.processEvents()
        except Exception as error:
            self._fail(error)

    def clear(self) -> None:
        if self.failed:
            return
        try:
            self._pointer.clear()
            self._application.processEvents()
        except Exception as error:
            self._fail(error)

    def set_status(self, status: str) -> None:
        pass

    def ask_confirm(self, prompt: str) -> bool:
        return _ask_terminal(prompt)

    def close(self, linger: bool = True) -> None:
        if self.failed:
            return
        try:
            if linger and self._shown:
                deadline = time.monotonic() + TEMPORARY_POINTER_SECONDS
                while time.monotonic() < deadline:
                    self._application.processEvents()
                    time.sleep(0.02)
            self._pointer.clear()
        except Exception as error:
            self._fail(error)


def _attach_temporary_overlay(runtime: api_module.Runtime) -> _TemporaryOverlay | None:
    if runtime.overlay is not None or not _display_available():
        return None
    try:
        application = _qt_application()
        from localdive.overlay.pointer import PointerOverlay

        pointer = PointerOverlay()
        pointer.sync_screens()
    except Exception as error:
        _warn_qt(error)
        return None
    overlay = _TemporaryOverlay(application, pointer)
    runtime.overlay = overlay
    return overlay


def _detach_temporary_overlay(
    runtime: api_module.Runtime,
    overlay: _TemporaryOverlay,
    *,
    linger: bool,
) -> None:
    if runtime.overlay is overlay:
        runtime.overlay = None
    overlay.close(linger=linger)


def _echo_target_box(box: Any) -> None:
    if box is not None:
        typer.echo(f"Target box: {tuple(box)}")


def _ask_terminal(prompt: str) -> bool:
    try:
        return input(f"{prompt} [y/N]: ").strip().lower() in {"y", "yes"}
    except (EOFError, RuntimeError, OSError):
        typer.echo()
        confirmation_unavailable: type[Exception] = _attr("ConfirmationUnavailable")
        raise confirmation_unavailable(
            f"No terminal is connected to answer this question: {prompt}"
        ) from None


def _terminal_confirm(prompt: str) -> bool:
    runtime = _attr("api")._get_runtime()
    if runtime.overlay is not None:
        return bool(runtime.overlay.ask_confirm(prompt))
    return _ask_terminal(prompt)


_MAX_STEPS = typer.Option(
    None, "--max-steps", min=1, max=200, help="Override the configured step limit for this task."
)
_MAX_SECONDS = typer.Option(
    None,
    "--max-seconds",
    min=0,
    help="Override the configured time limit for this task, in seconds. 0 removes the limit.",
)
_MAX_ACTIONS = typer.Option(
    None,
    "--max-actions",
    min=0,
    help="Override the configured action limit for this task. 0 removes the limit.",
)
_APP = typer.Option(
    None,
    "--app",
    help='Keep the task in the windows of this app, as localdive names it: "TextEdit".',
)
_VERBOSE = typer.Option(
    False,
    "--verbose",
    "-v",
    help="Show the plan, every decision, how a control was found, and the time per model call.",
)


def _run_task(
    request: str,
    mode: str,
    config: dict[str, Any],
    *,
    max_steps: int | None,
    verbose: bool,
    linger: bool,
    app: str | None = None,
    max_seconds: float | None = None,
    max_actions: int | None = None,
) -> bool:
    """Run one request with live output. Returns whether a pointer could be drawn."""
    api = _attr("api")
    api.configure(config)
    runtime = api._get_runtime()
    _attr("print_events")(runtime.bus, typer.echo, verbose=verbose)
    said: list[str] = []
    runtime.bus.on("say", lambda **data: said.append(str(data.get("text"))))
    had_overlay = runtime.overlay is not None
    temporary = None if had_overlay else _attach_temporary_overlay(runtime)
    finished = False
    try:
        with _stop_on_interrupt(), api._with_task_confirmer(_terminal_confirm):
            if max_steps is None:
                max_steps = int(config.get("max_steps", 25))
            # Only a scoped task names its app, so a plain task keeps the old call.
            scope = {"app": app} if app else {}
            # Left out when not given, so the configured limits apply.
            limits = {"max_seconds": max_seconds, "max_actions": max_actions}
            budget: dict[str, Any] = {k: v for k, v in limits.items() if v is not None}
            result = api.run_task(request, mode=mode, max_steps=max_steps, **scope, **budget)
        _exit_with_error(result)
        summary = str(result.get("summary") or "Done")
        if summary not in said:
            typer.echo(summary)
        finished = True
    finally:
        if temporary is not None:
            _detach_temporary_overlay(runtime, temporary, linger=linger and finished)
    return had_overlay or (temporary is not None and not temporary.failed)


def _app_name(app: str | None) -> str | None:
    if app is not None and not app.strip():
        raise typer.BadParameter("app cannot be empty", param_hint="--app")
    return app.strip() if app else None


def _task_config(
    profile: str | None, decider: str | None, dry_run: bool, yolo: bool
) -> dict[str, Any]:
    profile_fn: Callable[[str], dict[str, Any]] = _attr("profile_config")
    config = profile_fn(profile) if profile else _load_cli_config()
    _start_hosted(config)
    if decider is not None:
        if not decider.strip():
            raise typer.BadParameter("decider cannot be empty")
        config["decider"] = decider.strip()
    config["dry_run"] = dry_run
    config["yolo"] = yolo
    return config


@app.command()
def do(
    task: str,
    show: bool = typer.Option(False, "--show", help="Point at what to use and do not click."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Say what would happen. No input."),
    yolo: bool = typer.Option(False, "--yolo", help="Do risky actions without asking."),
    profile: str | None = typer.Option(None, "--profile", help="Use this model profile once."),
    planner: str | None = typer.Option(None, "--planner", help="Planner: decision or llm."),
    decider: str | None = typer.Option(None, "--decider", help="Catalog name or raw Ollama tag."),
    max_steps: int | None = _MAX_STEPS,
    max_seconds: float | None = _MAX_SECONDS,
    max_actions: int | None = _MAX_ACTIONS,
    app: str | None = _APP,
    verbose: bool = _VERBOSE,
) -> None:
    """Carry out a task or guide you with live step logs."""
    config = _task_config(profile, decider, dry_run, yolo)
    if planner is not None:
        if planner not in {"decision", "llm"}:
            raise typer.BadParameter("planner must be decision or llm")
        config["planner"] = planner
    drawn = _run_task(
        task,
        "show" if show else "do",
        config,
        max_steps=max_steps,
        verbose=verbose,
        linger=show,
        app=_app_name(app),
        max_seconds=max_seconds,
        max_actions=max_actions,
    )
    if show and not drawn:
        typer.echo(HEADLESS_POINTER_HINT)


@app.command()
def run(
    request: str,
    dry_run: bool = typer.Option(False, "--dry-run", help="Say what would happen. No input."),
    yolo: bool = typer.Option(False, "--yolo", help="Do risky actions without asking."),
    profile: str | None = typer.Option(None, "--profile", help="Use this model profile once."),
    decider: str | None = typer.Option(None, "--decider", help="Catalog name or raw Ollama tag."),
    max_steps: int | None = _MAX_STEPS,
    max_seconds: float | None = _MAX_SECONDS,
    max_actions: int | None = _MAX_ACTIONS,
    app: str | None = _APP,
    verbose: bool = _VERBOSE,
) -> None:
    """Route a request to act, show, answer, or ask."""
    config = _task_config(profile, decider, dry_run, yolo)
    _run_task(
        request,
        "auto",
        config,
        max_steps=max_steps,
        verbose=verbose,
        linger=True,
        app=_app_name(app),
        max_seconds=max_seconds,
        max_actions=max_actions,
    )


@app.command()
def point(
    what: str,
    dry_run: bool = typer.Option(False, "--dry-run", help="Say what would happen. No input."),
    yolo: bool = typer.Option(False, "--yolo", help="Do risky actions without asking."),
    profile: str | None = typer.Option(None, "--profile", help="Use this model profile once."),
    verbose: bool = _VERBOSE,
) -> None:
    """Point at a screen element without clicking it."""
    api = _attr("api")
    config = _task_config(profile, None, dry_run, yolo)
    api.configure(config)
    runtime = api._get_runtime()
    _attr("print_events")(runtime.bus, typer.echo, verbose=verbose)
    had_overlay = runtime.overlay is not None
    temporary = _attach_temporary_overlay(runtime) if not had_overlay else None
    finished = False
    try:
        typer.echo(f"Locating {what}")
        with _stop_on_interrupt(), _attr("logged_run")(runtime.bus, f"point at {what}", config):
            result = api.locate(what)
        _exit_with_error(result)
        box = result.get("box")
        point_cls: type[Point] = _attr("Point")
        located = point_cls(
            int(result["x"]),
            int(result["y"]),
            box=tuple(box) if box is not None else None,
            note=str(result.get("note") or ""),
        )
        if runtime.overlay is not None:
            runtime.overlay.show_point(located, located.note)
            runtime.overlay.glide_to(located)
        typer.echo(
            f"Pointed at {located.x},{located.y}" + (" (cached)" if result.get("cached") else "")
        )
        _echo_target_box(located.box)
        if not had_overlay and (temporary is None or temporary.failed):
            typer.echo(HEADLESS_POINTER_HINT)
        finished = True
    finally:
        if temporary is not None:
            _detach_temporary_overlay(runtime, temporary, linger=finished)


@history_app.callback()
def history_list(context: typer.Context) -> None:
    """Print the past tasks, oldest first."""
    if context.invoked_subcommand:
        return
    tasks = _attr("read_tasks")(50)
    if not tasks:
        typer.echo("No past tasks are kept.")
        if not _load_cli_config().get("task_history"):
            typer.echo("Set task_history = true in the configuration to keep them.")
        return
    for task in tasks:
        typer.echo(_attr("describe")(task))
    typer.echo(f"Kept in {_attr('history_path')()}")


@history_app.command("resume")
def history_resume(
    max_steps: int | None = _MAX_STEPS,
    max_seconds: float | None = _MAX_SECONDS,
    max_actions: int | None = _MAX_ACTIONS,
    verbose: bool = _VERBOSE,
) -> None:
    """Ask, then run the last unfinished task again from the beginning."""
    if not _load_cli_config().get("task_history"):
        typer.echo("Set task_history = true in the configuration to keep past tasks.", err=True)
        raise typer.Exit(1)
    task = _attr("last_unfinished")()
    if task is None:
        typer.echo("There is no unfinished task.")
        return
    for line in _attr("as_question")(task):
        typer.echo(line)
    if not _attr("can_repeat")(task):
        typer.echo(
            "Text that was left out of the history is missing, so it cannot run again. "
            "Type the request again.",
            err=True,
        )
        raise typer.Exit(1)
    try:
        with _stop_on_interrupt():
            agreed = _ask_terminal("Continue?")
    except _attr("ConfirmationUnavailable") as error:
        fix = "Run the command in a terminal to answer."
        _exit_with_error({"code": "needs_user", "error": str(error), "fix": fix})
    if not agreed:
        _exit_with_error({"code": "declined", "error": "You said no, so nothing was started."})
    app_name = task.get("app")
    _run_task(
        task["goal"],
        "do",
        _task_config(None, None, dry_run=False, yolo=False),
        max_steps=max_steps,
        verbose=verbose,
        linger=False,
        app=app_name if isinstance(app_name, str) else None,
        max_seconds=max_seconds,
        max_actions=max_actions,
    )


@history_app.command("clear")
def history_clear() -> None:
    """Delete the past tasks. The action log stays as it is."""
    cleared = _attr("clear")()
    typer.echo("Deleted the task history." if cleared else "There is no task history.")


@app.command()
def logs(
    redact: bool = typer.Option(
        False,
        "--redact",
        help="Replace usernames and home paths for sharing in a report.",
    ),
) -> None:
    """Print the last run for a bug report. Typed text and API keys are left out."""
    config: dict[str, Any] = {}
    with suppress(Exception):
        config = _attr("load_config")()
    content = _attr("last_run")(config)
    if content is None:
        typer.echo('Nothing has been run yet. Try: localdive do "Click the Back button"')
        raise typer.Exit(1)
    if redact:
        content = _attr("redact_paths")(content)
    typer.echo(content, nl=False)


@app.command("report")
def latency_report(
    log: Annotated[
        Path | None, typer.Option("--log", help="Action log to read. Default: the configured one.")
    ] = None,
    last: Annotated[
        int, typer.Option("--last", min=0, help="Tasks to list, newest last. 0 lists all.")
    ] = 3,
    as_json: Annotated[bool, typer.Option("--json", help="Print the numbers as JSON.")] = False,
) -> None:
    """Print how long each stage of the last tasks took: count, p50 and p95."""
    ledger_module = _attr("ledger")
    path = log or _attr("api").action_log(_load_cli_config())
    summary = ledger_module.summarize(ledger_module.load(path), last)
    if as_json:
        import json

        typer.echo(json.dumps(summary, indent=2))
        return
    if not path.exists():
        typer.echo('Nothing has been run yet. Try: localdive do "Click the Back button"')
        raise typer.Exit(1)
    typer.echo("\n".join(ledger_module.render(summary)))


@app.command()
def mcp(
    http: str | None = typer.Option(
        None, "--http", help="Serve HTTP on this loopback address, for example 127.0.0.1:8765."
    ),
    allow_risky: bool = typer.Option(
        False, "--allow-risky", help="Do risky actions without asking."
    ),
) -> None:
    """Run the MCP server on stdio or loopback HTTP."""
    from localdive.mcp_server import main

    try:
        config = _load_cli_config()
        _start_hosted(config, err=True)
        _attr("api").configure(config)
        main(http, allow_risky)
    except ValueError as error:
        raise typer.BadParameter(str(error), param_hint="--http") from None
    except KeyboardInterrupt:
        raise typer.Exit(EXIT_CODES["stopped"]) from None


def system_ram_gb() -> float:
    if sys.platform == "win32":
        import ctypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("length", ctypes.c_ulong),
                ("memory_load", ctypes.c_ulong),
                ("total_physical", ctypes.c_ulonglong),
                ("available_physical", ctypes.c_ulonglong),
                ("total_page_file", ctypes.c_ulonglong),
                ("available_page_file", ctypes.c_ulonglong),
                ("total_virtual", ctypes.c_ulonglong),
                ("available_virtual", ctypes.c_ulonglong),
                ("available_extended_virtual", ctypes.c_ulonglong),
            ]

        status = MemoryStatus()
        status.length = ctypes.sizeof(MemoryStatus)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status.total_physical / 1024**3
        return 0.0
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3
    except (AttributeError, OSError, ValueError):
        return 0.0


def gpu_memory_gb() -> float:
    executable = shutil.which("nvidia-smi")
    if executable is None:
        # AMD and Intel cards, and NVIDIA cards without the tool.
        adapter_fn: Callable[[], float] = _attr("adapter_memory_gb")
        return adapter_fn()
    try:
        result = subprocess.run(
            [executable, "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return 0.0
    if result.returncode != 0:
        return 0.0
    values: list[float] = []
    for line in result.stdout.splitlines():
        try:
            value = float(line.strip())
        except ValueError:
            continue
        if math.isfinite(value) and value > 0:
            values.append(value)
    return max(values, default=0.0) / 1024


def _computer() -> tuple[float, float, bool]:
    import platform

    apple = sys.platform == "darwin" and platform.machine() == "arm64"
    return system_ram_gb(), gpu_memory_gb(), apple


def _install(profile: str, *, whole: bool) -> None:
    """Download what is missing, save the profile, and prove that the models work."""
    no_runtime_error: type[NoRuntime] = _attr("NoRuntime")
    try:
        chosen = _attr("plan")(profile, _attr("detect_runtimes")())
    except ValueError as error:
        raise typer.BadParameter(str(error), param_hint="PROFILE") from None
    except no_runtime_error as error:
        typer.echo(f"{error}\n  Fix: {error.fix}", err=True)
        raise typer.Exit(1) from None
    if chosen.loading:
        typer.echo(chosen.loading, err=True)
        raise typer.Exit(1)
    if chosen.missing and not chosen.pulls:
        typer.echo(
            f"{chosen.server.runtime} does not have every model of {profile}.\n  Fix: {chosen.fix}",
            err=True,
        )
        raise typer.Exit(1)
    ollama_client = _attr("OllamaClient")
    provider_error: type[Exception] = _attr("ProviderError")
    with ollama_client(chosen.server.base_url.removesuffix("/v1")) as client:
        for model in chosen.missing:
            try:
                client.pull(model, _show_download(model))
            except provider_error as error:
                typer.echo(f"Failed: {_describe_error(error)}", err=True)
                typer.echo("  Fix: Run the command again. It goes on where it stopped.", err=True)
                raise typer.Exit(1) from None
    aside = _attr("keep_settings")(chosen.config)
    if aside is not None:
        typer.echo(f"The old configuration could not be read. It is now {aside}")
    saved = _attr("save_config")(chosen.config)
    typer.echo(f"Saved {profile} on {chosen.server.runtime} in {saved}")
    if whole:
        from localdive.voice.setup import VoiceSetup

        settings = _attr("load_config")()
        if VoiceSetup(settings).wake_word:
            _pull_voice(settings)
        _report(doctor_checks())
        return
    runtime = _attr("api").Runtime(_attr("load_config")())
    _attr("print_events")(runtime.bus, typer.echo)
    _report(_attr("prove_models")(runtime))


def _show_download(model: str) -> Callable[[dict[str, Any]], None]:
    shown: dict[str, int] = {}

    def show(update: dict[str, Any]) -> None:
        part, total = update.get("digest"), update.get("total") or 0
        if not part or total < 50_000_000:  # Small parts are there at once.
            return
        if part not in shown:
            number = f", part {len(shown) + 1}" if shown else ""
            typer.echo(f"Downloading {model}{number} ({total / 1e9:.1f} GB)")
            shown[part] = 0
        tenth = 10 * update.get("completed", 0) // total
        if tenth > shown[part]:
            shown[part] = tenth
            typer.echo(f"  {10 * tenth} %")

    return show


def _pull_lips() -> None:
    from localdive import lips

    if missing := (not lips.available() or not lips.installed()) and lips.problem():
        typer.echo(missing, err=True)
        raise typer.Exit(1)
    shown = -1

    def show(done: int, total: int) -> None:
        nonlocal shown
        if shown < 0:
            typer.echo(f"Downloading FLARE, the lip reading model ({total / 1e9:.1f} GB)")
        if (tenth := 10 * done // total) > max(shown, 0):
            typer.echo(f"  {10 * tenth} %")
        shown = 10 * done // total

    try:
        lips.download(show)
    except (RuntimeError, OSError) as error:
        typer.echo(f"Failed: {_describe_error(error)}", err=True)
        typer.echo("  Fix: Run the command again. It goes on where it stopped.", err=True)
        raise typer.Exit(1) from None
    typer.echo("The lip reading model is installed.")


def _set_lips(on: bool) -> None:
    from localdive import lips

    if on:
        _pull_lips()
    config = _attr("load_config")()
    key = config["hotkeys"].get("lips") or lips.DEFAULT_HOTKEY
    config["hotkeys"]["lips"] = key if on else ""
    _attr("save_config")(config)
    if not on:
        typer.echo("Lip reading is off.")
        return
    typer.echo(f"Lip reading is on. Hold {key}, mouth the task, let go, check it, press Return.")
    if lips.learnt_path().is_file():
        return
    typer.echo("It reads much better once it knows your face: 60 short sentences, ten minutes.")
    if sys.stdin.isatty() and typer.confirm(
        "Practice now? Enter skips it for now", default=False
    ):
        lips_practice()
    else:
        typer.echo("Skipped. Run 'localdive lips practice' to do it later.")


def _lip_check(config: dict[str, Any]) -> Iterator[Check]:
    from localdive import lips

    if not (config.get("hotkeys") or {}).get("lips"):
        return
    check_cls = _check_type()
    if missing := lips.problem():
        yield check_cls("Lip reading", "note", missing)
    elif not lips.learnt_path().is_file():
        detail = "Works, and reads better once it knows your face"
        yield check_cls("Lip reading", "ok", detail, "Run 'localdive lips practice'.")
    else:
        yield check_cls("Lip reading", "ok", "Ready, and it knows your face")


@lips_app.command("practice")
def lips_practice() -> None:
    """Mouth 60 short sentences, so that it learns your face. Stop and go on at any time."""
    from localdive import lips

    if missing := lips.problem():
        typer.echo(missing, err=True)
        raise typer.Exit(1)
    from localdive.lips.practice import Clips, sentences

    clips, shared, total = Clips(), lips.Lips(), len(sentences())
    typer.echo("Look at the camera. Press Enter, mouth the sentence without a sound, press Enter.")
    typer.echo("The camera is on only in between. s skips a sentence, q stops for today.")
    for name, text in clips.missing():
        while True:
            number = total - len(clips.missing()) + 1
            answer = typer.prompt(f"\n{number}/{total}  {text}", "", show_default=False)
            if answer.strip().lower() == "q":
                typer.echo("Saved. Run the command again to go on.")
                return
            if answer.strip().lower() == "s":
                break
            clip = shared.clip()
            try:
                clip.start()
                typer.prompt("  Now. Enter when you are done", "", show_default=False)
                clips.save(name, text, clip.stop())
            except (RuntimeError, OSError) as error:
                typer.echo(f"  Again, please: {_describe_error(error)}")
                continue
            finally:
                clip.close()
            break
    lips_learn()


@lips_app.command("learn")
def lips_learn() -> None:
    """Learn from the practice clips. Keeps the result only when it reads no worse."""
    from localdive import lips

    if missing := lips.problem():
        typer.echo(missing, err=True)
        raise typer.Exit(1)
    from localdive.lips.practice import Clips

    clips = Clips()
    if left := len(clips.missing()):
        typer.echo(f"{left} sentences are left. Run 'localdive lips practice' first.", err=True)
        raise typer.Exit(1)
    typer.echo("Learning. About two minutes with a good graphics chip, half an hour without.")
    shown = 0

    def show(done: int, total: int) -> None:
        nonlocal shown
        if (tenth := 10 * done // total) > shown:
            shown = tenth
            typer.echo(f"  {10 * tenth} %")

    lesson = lips.Lips().reader().learn(clips.takes("train"), clips.takes("test"), show)
    typer.echo(f"Words right in the test: {lesson.before:.0%} before, {lesson.after:.0%} now.")
    if not lesson.kept:
        typer.echo("That is worse, so nothing was changed.")


@lips_app.command("forget")
def lips_forget() -> None:
    """Delete the practice clips and what was learnt from them."""
    from localdive import lips
    from localdive.lips.practice import Clips

    count = Clips().delete()
    lips.learnt_path().unlink(missing_ok=True)
    typer.echo(f"Deleted {count} clips and what was learnt from them.")


@app.command()
def setup(
    yes: bool = typer.Option(
        False, "--yes", help="Download the models, save the profile and check everything."
    ),
    hosted: str | None = typer.Option(
        None, "--hosted", help="Test with hosted API models: hf or ollama."
    ),
    lips: bool | None = typer.Option(
        None, "--lips/--no-lips", help="Turn lip reading on or off (optional)."
    ),
) -> None:
    """Recommend a profile for this computer and install its models with --yes."""
    if lips is not None and not yes and hosted is None:
        _set_lips(lips)
        return
    if hosted is not None:
        try:
            config = _attr("hosted_config")(hosted)
        except ValueError as error:
            raise typer.BadParameter(str(error), param_hint="--hosted") from None
        host = _attr("hosted_host")(config)
        warning = (
            f"Hosted test mode sends screen captures and typed text to {host}. "
            "The aim of localdive is fully local. Continue?"
        )
        if not yes and not typer.confirm(warning, default=False):
            typer.echo("Nothing was changed.")
            raise typer.Exit(1)
        path = _attr("save_config")(config)
        typer.echo(f"Saved hosted test mode for {hosted} in {path}")
        return
    ram, gpu, apple = _computer()
    profile = _attr("recommend_profile")(ram, gpu, apple)
    servers = _attr("detect_runtimes")()
    for server in servers:
        typer.echo(f"Runtime {server.runtime}: {len(server.models)} models at {server.base_url}")
    typer.echo(f"Recommended profile: {profile} ({ram:.1f} GB RAM, {gpu:.1f} GB GPU)")
    if yes:
        _install(profile, whole=True)
        if lips is not None:
            _set_lips(lips)
        return
    no_runtime_error: type[NoRuntime] = _attr("NoRuntime")
    models_of_fn = _attr("models_of")
    try:
        chosen = _attr("plan")(profile, servers)
    except no_runtime_error as error:
        typer.echo(f"{error}\n  Fix: {error.fix}")
        missing, pulls = models_of_fn(_attr("profile_config")(profile)), True
    else:
        missing, pulls = chosen.missing, chosen.pulls
        if not missing:
            names = ", ".join(models_of_fn(chosen.config))
            typer.echo(f"It uses {names} on {chosen.server.runtime}. Nothing has to be downloaded.")
        elif chosen.loading:
            typer.echo(chosen.loading)
        elif not pulls:
            typer.echo(f"Missing on {chosen.server.runtime}. {chosen.fix}")
    if pulls:
        for model in missing:
            typer.echo(f"Command: ollama pull {model}")
    typer.echo("Nothing was changed. Run 'localdive setup --yes' to do all of it.")


def _overlay_check() -> Check:
    check_cls = _check_type()
    try:
        if importlib.util.find_spec("PySide6") is None:
            return check_cls(
                "Overlay",
                "note",
                "The optional extra ui is not installed",
                f"Install localdive[ui] from source: {_INSTALL_URL}",
            )
        if not _display_available():
            return check_cls("Overlay", "not checked", "Qt needs a display to start")
        _qt_application()
    except Exception as error:
        detail = _describe_error(error)
        return check_cls("Overlay", "fix", f"Qt could not start: {detail}", _qt_fix(detail))
    return check_cls("Overlay", "ok", "Qt starts")


def _reply_voice_check(config: dict[str, Any]) -> Check:
    check_cls = _check_type()
    resolved = _attr("resolve_voice")(config)
    language = resolved["language"] or "empty"
    tts = config.get("tts") or {}
    if tts.get("engine") == "voxcpm":
        model = str(tts.get("model") or "").strip()
        detail = f"language {language} uses VoxCPM" + (f" ({model})" if model else "")
        return check_cls("Reply voice", "ok", detail)
    model = resolved["tts"]
    if resolved["language"] not in {"", "en"} and model == "tts-kokoro-en":
        return check_cls(
            "Reply voice",
            "note",
            f"language {language} falls back to the English voice {model}",
            "Set reply.voice = false to keep replies as text.",
        )
    return check_cls("Reply voice", "ok", f"language {language} uses {model}")


def _wake_word_check(config: dict[str, Any]) -> Check | None:
    """Whether the wake word model can spot the phrase. None when there is nothing to check."""
    from localdive.voice.setup import VoiceSetup, VoiceUnavailable

    check_cls = _check_type()
    setup = VoiceSetup(config)
    phrase = setup.wake_word
    try:
        if not setup.check_wake_word():
            return None
    except VoiceUnavailable as error:
        return check_cls(
            "Wake word",
            "fix",
            f"{phrase!r} cannot be used: {error.values['reason']}",
            f"Set listen.wake_word in {_attr('config_path')()} to another phrase, or to an "
            "empty text to turn it off.",
        )
    except (OSError, ValueError) as error:
        # A lexicon that cannot be read stops the listener too, and no other phrase helps.
        from localdive.voice import models

        return check_cls(
            "Wake word",
            "fix",
            f"The lexicon of the wake word model cannot be read: {_describe_error(error)}",
            f"Delete the folder {models.cache_root() / models.DEFAULT_KWS} and run "
            "'localdive models pull voice'.",
        )
    return check_cls("Wake word", "ok", f"{phrase!r} can be spoken")


def settings_checks(runtime: api_module.Runtime) -> Iterator[Check]:
    """What Save and check in the settings reports: the wake word, then every model once."""
    if wake_word := _wake_word_check(runtime.config):
        yield wake_word
    yield from _attr("prove_models")(runtime)


def _voice_checks(config: dict[str, Any], *, latency: bool = False) -> Iterator[Check]:
    from localdive.voice.setup import VoiceSetup, VoiceUnavailable, microphone_unavailable

    check_cls = _check_type()
    setup = VoiceSetup(config)
    echo = check_cls("Echo cancellation", "ok", setup.echo_path)
    try:
        missing = setup.missing()
    except VoiceUnavailable as error:
        yield check_cls("Voice", "fix", _describe_error(error))
        yield echo
        return
    names = ", ".join(model.name for model in missing)
    yield check_cls(
        "Speech models",
        "fix" if missing else "ok",
        f"Missing: {names}" if missing else "Downloaded",
        "Run 'localdive models pull voice'." if missing else "",
    )
    if wake_word := _wake_word_check(config):
        yield wake_word
    yield _reply_voice_check(config)
    yield echo
    from localdive.voice import audio

    try:
        devices = audio.list_devices()
        inputs = [device for device in devices if device.inputs > 0]
        yield check_cls(
            "Microphone",
            "ok" if inputs else "fix",
            ", ".join(
                f"{device.name} ({device.host_api})"
                + (" [default]" if device.default_input else "")
                for device in inputs
            )
            or "No microphone found",
            ""
            if inputs
            else "Connect a microphone and give the app that runs localdive the microphone "
            "permission.",
        )
        outputs = [device for device in devices if device.outputs > 0]
        output_device = config.get("reply", {}).get("output_device")
        resolved_output = audio.resolve_device(output_device, kind="output")
        output_valid = bool(outputs) and (
            resolved_output is None or any(device.index == resolved_output for device in outputs)
        )
        yield check_cls(
            "Speaker",
            "ok" if output_valid else "fix",
            ", ".join(f"{device.name} ({device.host_api})" for device in outputs)
            or "No speaker found",
            ""
            if output_valid
            else "Check reply.output_device: choose a listed output device index or name, "
            "or remove the setting to use the system default. Connect an output device "
            "if none is listed.",
        )
        if inputs and latency:
            configured = config.get("listen", {}).get("input_device")
            if isinstance(configured, str) and not configured.strip():
                configured = None
            default = next((device for device in inputs if device.default_input), inputs[0])
            target = configured if configured is not None else default.index
            elapsed = audio.measure_latency(device=target)
            detail = (
                f"{elapsed:.1f} ms round trip ({configured})"
                if configured is not None
                else f"{elapsed:.1f} ms round trip"
            )
            yield check_cls("Audio latency", "ok", detail)
    except audio.SilentMicrophone as error:
        yield check_cls(
            "Audio latency",
            "fix",
            str(error),
            "Unmute the input and check microphone permissions. "
            + str(microphone_unavailable("the capture is silent")),
        )
    except audio.AudioError as error:
        yield check_cls(
            "Audio devices",
            "fix",
            str(error),
            "Start the audio service (PulseAudio or PipeWire on Linux, WASAPI on Windows), "
            "then check microphone permissions and drivers.",
        )


def _system_checks() -> Iterator[Check]:
    import platform

    check_cls = _check_type()
    supported = sys.platform in {"win32", "darwin", "linux"}
    yield check_cls(
        "System",
        "ok" if supported else "fix",
        f"{platform.platform()}, Python {platform.python_version()}, localdive {__version__}",
        "" if supported else "localdive runs on Windows, macOS and Linux.",
    )
    if sys.platform == "linux":
        if os.environ.get("WAYLAND_DISPLAY"):
            desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").casefold().split(":")
            if "gnome" in desktop:
                name = "GNOME"
            elif "kde" in desktop:
                name = "KDE"
            elif set(desktop) & {"sway", "wayfire", "river", "labwc", "wlroots"}:
                name = "wlroots"
            else:
                name = "unknown compositor"
            access = "XWayland only" if os.environ.get("DISPLAY") else "no X display"
            yield check_cls(
                "Display",
                "note",
                f"Wayland ({name}). Default capture: MSS ({access}). "
                f"Default input: pynput ({access}). Native control not verified.",
                "Choose an X11 session at the login screen.",
            )
        elif os.environ.get("DISPLAY"):
            yield check_cls("Display", "ok", "X11")
            compositor = _attr("x11_compositor_running")()
            if compositor is None:
                yield check_cls(
                    "X11 compositor",
                    "not checked",
                    "Could not determine whether a compositing manager is running",
                )
            elif compositor:
                yield check_cls("X11 compositor", "ok", "Compositing manager is running")
            else:
                yield check_cls(
                    "X11 compositor",
                    "note",
                    "No compositing manager is running; the pointer overlay falls "
                    "back to a shaped window",
                    "Install and start a compositing manager such as picom "
                    "(or xcompmgr) for translucent overlay windows.",
                )
        else:
            yield check_cls("Display", "fix", "No display detected", _attr("NO_DESKTOP"))
    if sys.platform == "win32":
        import ctypes

        if not ctypes.windll.shell32.IsUserAnAdmin():
            yield check_cls(
                "Windows input",
                "note",
                "Standard process permissions, so apps that run as administrator ignore localdive",
                "Run localdive elevated only when the target app is elevated.",
            )


def _runtime_checks(config: dict[str, Any], quick: bool) -> Iterator[Check]:
    check_cls = _check_type()
    runtimes = _attr("detect_runtimes")()
    for runtime in runtimes:
        yield check_cls(
            f"Runtime {runtime.runtime}", "ok", ", ".join(runtime.models) or "No models"
        )
    if not runtimes:
        yield check_cls(
            "Runtime",
            "note",
            "No model server answers at its usual address",
            "Start Ollama, LM Studio, llama.cpp, vLLM or MLX-VLM, or set base_url.",
        )
    if not quick:
        return
    roles = {"brain": config["brain"], "eyes": config.get("eyes"), "decider": None}
    roles["decider"] = _attr("resolve_decider")(config)
    for role, settings in roles.items():
        if not settings or settings.get("base_url"):
            continue
        name = str(settings.get("model"))
        server = next((item for item in runtimes if item.runtime == settings["runtime"]), None)
        if server is not None and not {name, f"{name}:latest"} & set(server.models):
            yield check_cls(
                f"Model of the {role}",
                "fix",
                f"{name} is not installed",
                f"Run 'localdive models pull {config.get('profile', 'balanced')}'.",
            )


def _key_state(settings: dict[str, Any]) -> tuple[str, str]:
    """(state, env name) of one role's API key, never the key itself."""
    if isinstance(settings.get("api_key"), str) and settings["api_key"].strip():
        return "set", ""
    env = str(settings.get("api_key_env") or "").strip()
    if not env:
        return "not needed", ""
    return ("set", env) if os.environ.get(env, "").strip() else ("not set", env)


def _key_checks(config: dict[str, Any]) -> Iterator[Check]:
    """Say for every configured model whether its API key is available. Never the key."""
    check_type = _check_type()
    roles = (
        ("brain", config.get("brain", {})),
        ("eyes", config.get("eyes") or config.get("brain", {})),
        ("decider", _attr("resolve_decider")(config)),
    )
    seen: set[str] = set()
    for _role, settings in roles:
        if not settings or not settings.get("model"):
            continue
        model = str(settings["model"])
        if model in seen:
            continue
        seen.add(model)
        state, env = _key_state(settings)
        name = f"Key of {model}"
        if state == "set":
            where = f" the environment variable {env}" if env else " the config file"
            yield check_type(name, "ok", f"API key is set in{where}")
        elif state == "not needed":
            yield check_type(name, "ok", "No API key needed at this address")
        else:
            yield check_type(
                name,
                "fix",
                f"The config expects an API key in {env}, which is not set",
                f"Set {env} in your environment, or remove api_key_env from the config.",
            )


def doctor_checks(
    voice: bool = False,
    quick: bool = False,
    models_only: bool = False,
    ping: bool = False,
    as_json: bool = False,
    latency: bool = False,
) -> Iterator[Check]:
    if not models_only and not ping:
        yield from _system_checks()
        yield _overlay_check()
    try:
        config = _attr("load_config")()
    except (OSError, ValueError) as error:
        yield _config_error(error)
        return
    if host := _attr("hosted_host")(config):
        yield _check_type()("Hosted test mode", "note", f"{config.get('hosted')} at {host}")
    if not models_only and not ping:
        yield from _runtime_checks(config, quick)
        yield from _lip_check(config)
    yield from _key_checks(config)
    runtime = _attr("api").Runtime(config)
    # JSON on stdout must stay valid JSON, so events go to stderr in that mode.
    events = (lambda text: typer.echo(text, err=True)) if as_json else typer.echo
    _attr("print_events")(runtime.bus, events)
    if ping:
        yield _check_type()(
            "Ping",
            "note",
            "A short text goes to each provider below, which can incur charges",
        )
        yield from _attr("ping_models")(runtime)
        return
    if models_only:
        yield from settings_checks(runtime)
        return
    yield from _attr("prove")(runtime, models=not quick)
    if voice or latency:
        yield from _voice_checks(config, latency=latency)
    else:
        yield _check_type()("Voice", "not checked", "Run 'localdive doctor --voice'")


@app.command()
def doctor(
    voice: bool = typer.Option(
        False, "--voice", help="Check speech models and audio devices without recording."
    ),
    latency: bool = typer.Option(
        False, "--audio-latency", help="Include voice checks and record 50 ms to measure latency."
    ),
    quick: bool = typer.Option(False, "--quick", help="Do not ask the models."),
    models_only: bool = typer.Option(
        False,
        "--models-only",
        help="Check configured models without interacting with the desktop.",
    ),
    ping: bool = typer.Option(
        False,
        "--ping",
        help="Send one tiny request to each configured provider. Can incur charges.",
    ),
    as_json: bool = typer.Option(
        False,
        "--json",
        help="Print the report as JSON for scripts and AI agents.",
    ),
) -> None:
    """Use every part of localdive once and say what works and how to fix the rest."""
    if ping and quick:
        raise typer.BadParameter("--ping asks the models, so it does not fit with --quick.")
    checks = doctor_checks(
        voice=voice,
        quick=quick,
        models_only=models_only,
        ping=ping,
        as_json=as_json,
        latency=latency,
    )
    _report(checks, as_json)


def _report(checks: Iterator[Check], as_json: bool = False) -> None:
    """Print each check as it ends, then what is left to do. Exit code 1 when something is."""
    if as_json:
        _report_json(checks)
        return
    found: list[Check] = []
    fixes: set[str] = set()
    for check in checks:
        found.append(check)
        typer.echo(f"{check.status.upper()} {check.name}: {check.detail}")
        if check.fix and check.fix not in fixes:
            typer.echo(f"  Fix: {check.fix}")
            fixes.add(check.fix)
    broken = [check.name for check in found if check.status == "fix"]
    unchecked = [check.name for check in found if check.status == "not checked"]
    if unchecked:
        typer.echo(f"Not checked: {', '.join(unchecked)}")
    if broken:
        typer.echo(f"To fix: {', '.join(broken)}")
        raise typer.Exit(1)
    typer.echo("Everything that was checked works.")


def _report_json(checks: Iterator[Check]) -> None:
    """The whole report as one JSON object, so scripts never parse prose. Never key values."""
    found = list(checks)
    broken = [check.name for check in found if check.status == "fix"]
    import json

    typer.echo(
        json.dumps(
            {
                "ready": not broken,
                "checks": [asdict(check) for check in found],
                "to_fix": broken,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if broken:
        raise typer.Exit(1)


def _profile_size(profile: dict[str, Any]) -> str:
    ram = profile.get("min_ram_gb")
    gpu = profile.get("min_gpu_gb")
    if ram and gpu:
        return f"{ram}GB+{gpu}GB-gpu"
    if ram:
        return f"{ram}GB"
    return "unknown"


@models_app.command("list")
def models_list() -> None:
    """List available profiles and models installed in local runtimes."""
    for name, profile in _attr("available_profiles")().items():
        verified = all(
            profile[section].get("verified", False) for section in ("brain", "eyes", "stt", "tts")
        )
        runtime = profile["brain"].get("runtime", "ollama")
        size = _profile_size(profile)
        typer.echo(
            f"{name}: runtime={runtime} size={size} brain={profile['brain']['model']} "
            f"eyes={profile['eyes']['model']} verified={str(verified).lower()}"
        )
    for runtime in _attr("detect_runtimes")():
        typer.echo(f"Installed at {runtime.runtime}: {', '.join(runtime.models) or 'no models'}")


def _pull_voice(config: dict[str, Any]) -> None:
    from localdive.voice.models import format_size
    from localdive.voice.setup import VoiceSetup, VoiceUnavailable

    shown: dict[str, int] = {}

    def show(event: dict[str, Any]) -> None:
        if event["phase"] != "download":
            return
        name, total = event["model"], event.get("total")
        if name not in shown:
            size = f" ({format_size(total)})" if total else ""
            typer.echo(f"Downloading {name}{size}")
            shown[name] = 0
        quarter = 4 * event["done"] // total if total else 0
        if quarter > shown[name]:
            shown[name] = quarter
            typer.echo(f"  {25 * quarter} %")

    try:
        VoiceSetup(config).download(on_model=show)
    except VoiceUnavailable as error:
        typer.echo(f"Failed: {_describe_error(error)}", err=True)
        raise typer.Exit(1) from None
    typer.echo("The speech models are installed.")


@models_app.command("pull")
def models_pull(
    profile: str = typer.Argument(help="A profile name, voice for the speech models, or lips."),
) -> None:
    """Install, select and check every model of a profile, or install the speech models."""
    if profile == "voice":
        _pull_voice(_load_cli_config())
        return
    if profile == "lips":
        _pull_lips()
        return
    if profile in _attr("available_profiles")() and (
        warning := _attr("too_large")(profile, *_computer())
    ):
        typer.echo(f"Warning: {warning}")
    _install(profile, whole=False)


@config_app.command("path")
def config_path_command() -> None:
    """Print the configuration file path."""
    typer.echo(str(_attr("config_path")()))


@config_app.command("show")
def config_show() -> None:
    """Print the effective configuration."""
    import tomli_w

    typer.echo(tomli_w.dumps(_attr("redact_secrets")(_load_cli_config())), nl=False)


def _editor_command() -> list[str]:
    import shlex

    default = "notepad" if sys.platform == "win32" else "vi"
    raw = (os.environ.get("EDITOR") or "").strip() or default
    if sys.platform == "win32":
        parts = shlex.split(raw, posix=False)
        return [
            part[1:-1] if len(part) >= 2 and part[0] == part[-1] and part[0] in {'"', "'"} else part
            for part in parts
        ]
    return shlex.split(raw)


@config_app.command("edit")
def config_edit() -> None:
    """Open the configuration file in your editor."""
    path = _attr("config_path")()
    if not path.exists():
        config = _attr("load_config")()
        _attr("save_config")(config, path)
        typer.echo(
            f"{path} holds only what differs from the {config['profile']} profile. "
            "'localdive config show' prints every setting."
        )
    try:
        editor = _editor_command()
        result = subprocess.run([*editor, str(path)], check=False)
    except (OSError, ValueError) as error:
        typer.echo(_describe_error(error), err=True)
        raise typer.Exit(1) from None
    if result.returncode:
        raise typer.Exit(result.returncode)


@app.command()
def version() -> None:
    """Print the localdive version."""
    typer.echo(f"localdive {__version__}")


def main() -> None:
    safe_output = globals().get("use_safe_output", _MISSING)
    if safe_output is not _MISSING:
        safe_output()
    else:
        for stream in (sys.stdout, sys.stderr):
            reconfigure = getattr(stream, "reconfigure", None)
            if reconfigure is not None:
                reconfigure(errors="replace")
    app(prog_name="localdive")


@bench_app.command("verify")
def bench_verify(
    record: Annotated[Path, typer.Argument(help="Benchmark record JSON file.")],
    expect: str | None = typer.Option(
        None, "--expect", help="sha256 the author published. Fails if the record differs."
    ),
    jobset: Annotated[
        Path | None,
        typer.Option("--jobset", help="Job set directory or file. Checks the job ids and splits."),
    ] = None,
) -> None:
    """Check a record's structure and checksum. The checksum is not a signature."""
    from localdive.benchmark.jobs import JobSetError, load_jobset
    from localdive.benchmark.records import RecordError, verify

    try:
        loaded_set = None if jobset is None else load_jobset(jobset)
        data = verify(record, expect=expect, jobset=loaded_set)
    except (RecordError, JobSetError) as exc:
        typer.echo(f"FAILED: {exc}", err=True)
        raise typer.Exit(1) from None
    typer.echo(f"OK: {record} sha256 {data['sha256']}")


@bench_app.command("summarize")
def bench_summarize(
    records: Annotated[list[Path], typer.Argument(help="Benchmark record JSON files.")],
    jobset: Annotated[
        Path | None,
        typer.Option("--jobset", help="Job set directory or file. Checks the job ids and splits."),
    ] = None,
    allow_mixed: bool = typer.Option(
        False, "--allow-mixed", help="Add up records from different benchmark versions or sets."
    ),
) -> None:
    """Print pass counts, false done claims and p50 and p90 timings of verified records."""
    from localdive.benchmark.jobs import JobSetError, load_jobset
    from localdive.benchmark.records import RecordError, summarize, verify

    try:
        loaded_set = None if jobset is None else load_jobset(jobset)
        loaded = [verify(path, jobset=loaded_set) for path in records]
        table = summarize(loaded, allow_mixed=allow_mixed)
    except (RecordError, JobSetError) as exc:
        typer.echo(f"FAILED: {exc}", err=True)
        raise typer.Exit(1) from None
    typer.echo(table)
    if loaded_set is None and any(record["jobs"] for record in loaded):
        typer.echo("\nSplits are as each record states them. Pass --jobset to check them.")


_HARDWARE_HINT = (
    "Pass the missing hardware fields with --gpu (use none without a graphics card), "
    "--vram-gb, --ram-gb and --refresh-hz."
)


def _given_hardware(
    gpu: str | None, vram_gb: float | None, ram_gb: float | None, refresh_hz: float | None
) -> dict[str, Any]:
    """The hardware fields from the options, which win over what was detected."""
    hardware: dict[str, Any] = {}
    if gpu is not None:
        hardware["gpu"] = None if gpu.lower() == "none" else gpu
        found = None if gpu.lower() == "none" else _attr("adapter_memory_gb")() or None
        hardware["vram_gb"] = vram_gb if vram_gb is not None else found
    for name, value in (("ram_gb", ram_gb), ("refresh_hz", refresh_hz)):
        if value is not None:
            hardware[name] = value
    return hardware


def _pairs(values: list[str], option: str) -> dict[str, str]:
    pairs = dict(value.partition("=")[::2] for value in values)
    if not all(name and value for name, value in pairs.items()):
        raise typer.BadParameter("write it as NAME=VALUE", param_hint=option)
    return pairs


@bench_app.command("run")
def bench_run(
    jobset: Annotated[Path, typer.Argument(help="Job set directory or file.")],
    split: str = typer.Option("practice", "--split", help="practice or heldout."),
    job: Annotated[
        list[str] | None, typer.Option("--job", help="Run only this job id. Repeat for more.")
    ] = None,
    state: Annotated[
        list[str] | None,
        typer.Option("--state", help="NAME=FILE, the JSON state file of an app in the jobs."),
    ] = None,
    profile: str | None = typer.Option(None, "--profile", help="Use this model profile."),
    planner: str | None = typer.Option(None, "--planner", help="Planner: decision or llm."),
    max_steps: int | None = _MAX_STEPS,
    max_seconds: float | None = _MAX_SECONDS,
    quantization: Annotated[
        list[str] | None,
        typer.Option("--quantization", help="ROLE=NAME for brain, eyes or decider."),
    ] = None,
    runtime_version: str | None = typer.Option(
        None, "--runtime-version", help="Version of the model server. Ollama reports its own."
    ),
    gpu: str | None = typer.Option(None, "--gpu", help="GPU name, or none without a card."),
    vram_gb: float | None = typer.Option(None, "--vram-gb", help="GPU memory in GiB."),
    ram_gb: float | None = typer.Option(None, "--ram-gb", help="System memory in GiB."),
    refresh_hz: float | None = typer.Option(None, "--refresh-hz", help="Display refresh rate."),
    output: Annotated[Path, typer.Option("--output", "-o", help="Destination record JSON.")] = (
        Path("jobset-benchmark.json")
    ),
) -> None:
    """Run the jobs of a job set on this desktop and write a checksummed record."""
    from localdive.benchmark import reaction, runner
    from localdive.benchmark.jobs import SPLITS, Job, JobSetError, load_jobset
    from localdive.benchmark.records import RecordError, detect_hardware, write_record

    if split not in SPLITS:
        raise typer.BadParameter(f"split must be one of {', '.join(SPLITS)}")
    if planner not in {None, "decision", "llm"}:
        raise typer.BadParameter("planner must be decision or llm")
    if not output.parent.is_dir():
        raise typer.BadParameter(f"the folder {output.parent} does not exist")
    states = {name: Path(file) for name, file in _pairs(state or [], "--state").items()}
    quantizations = _pairs(quantization or [], "--quantization")
    config = _task_config(profile, None, dry_run=False, yolo=False)
    # A job set must not get a risky action done, and no job may see the ones before it.
    config.update(allow_risky=False, task_history=False)
    given = {"planner": planner, "max_steps": max_steps, "max_seconds": max_seconds}
    config.update({name: value for name, value in given.items() if value is not None})
    api = _attr("api")
    api.configure(config)

    def ready(job: Job, already_done: bool) -> None:
        if already_done:
            typer.echo("This job is already done. Put the start state back.")
        typer.echo(f"\n{job.title}\nStart: {job.start}")
        try:
            input("Press Enter when it is ready, then do not touch the mouse or keyboard. ")
        except EOFError:
            raise runner.RunError("A person has to prepare each job in a terminal.") from None

    def report(job: Job, result: str, detail: str) -> None:
        typer.echo(f"{job.id}: {result}{f' ({detail})' if detail else ''}")

    try:
        runtime = api._get_runtime()
        with _stop_on_interrupt(), api._with_task_confirmer(lambda prompt: False):
            record = runner.run_jobset(
                load_jobset(jobset),
                split,
                config,
                runner.Desktop(runtime.windows, runtime.get_elements(), states),
                only=job or [],
                hardware={
                    **detect_hardware(),
                    **reaction.qt_screen_info(),
                    **_given_hardware(gpu, vram_gb, ram_gb, refresh_hz),
                },
                software=runner.software(
                    config, quantizations=quantizations, runtime_version=runtime_version
                ),
                ready=ready,
                do=lambda spoken: api.run_task(
                    spoken, max_steps=int(config.get("max_steps", 25))
                ),
                report=report,
            )
        write_record(output, record)
    except (runner.RunError, JobSetError, RecordError, ImportError, OSError) as exc:
        typer.echo(f"No record was written: {_describe_error(exc)}", err=True)
        if isinstance(exc, RecordError):
            typer.echo(_HARDWARE_HINT, err=True)
        raise typer.Exit(1) from None
    typer.echo(f"Record written to {output}")


@bench_app.command("reaction")
def bench_reaction(
    variant: str = typer.Option("visual", "--variant", help="visual or spoken."),
    trials: int = typer.Option(200, "--trials", min=1, help="Number of targets or commands."),
    target_size: int = typer.Option(64, "--target-size", min=1, help="Target side in pixels."),
    seed: int | None = typer.Option(None, "--seed", help="Seed for target positions."),
    width: int = typer.Option(1000, "--width", min=100, help="Window width in pixels."),
    height: int = typer.Option(700, "--height", min=100, help="Window height in pixels."),
    gpu: str | None = typer.Option(None, "--gpu", help="GPU name, or none without a card."),
    vram_gb: float | None = typer.Option(None, "--vram-gb", help="GPU memory in GiB."),
    ram_gb: float | None = typer.Option(None, "--ram-gb", help="System memory in GiB."),
    refresh_hz: float | None = typer.Option(None, "--refresh-hz", help="Display refresh rate."),
    output: Annotated[Path, typer.Option("--output", "-o", help="Destination record JSON.")] = (
        Path("reaction-benchmark.json")
    ),
) -> None:
    """Time clicks on randomly placed targets and write a checksummed record."""
    import random

    from localdive.benchmark.reaction import ReactionError, run_reaction
    from localdive.benchmark.records import RecordError, write_record

    hardware = _given_hardware(gpu, vram_gb, ram_gb, refresh_hz)
    chosen = seed if seed is not None else random.SystemRandom().randrange(2**31)
    try:
        record = run_reaction(
            variant=variant,
            trials=trials,
            target_size=target_size,
            seed=chosen,
            width=width,
            height=height,
            hardware=hardware,
        )
        write_record(output, record)
    except (RecordError, ReactionError, ValueError, ImportError, OSError) as exc:
        typer.echo(f"Could not run the reaction benchmark: {_describe_error(exc)}", err=True)
        if isinstance(exc, RecordError):
            typer.echo(_HARDWARE_HINT, err=True)
        raise typer.Exit(1) from None
    typer.echo(f"Seed {chosen}. Record written to {output}")
