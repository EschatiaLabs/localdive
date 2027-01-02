"""localdive omni: a realtime session with MiniCPM-o 5.5 that hears, sees, speaks and acts.

Only typer and the standard library load with the command line; the engine loads when a session
starts.
"""

from __future__ import annotations

import contextlib
import locale
import os
import socket
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import typer

omni_app = typer.Typer(
    help="Talk with MiniCPM-o 5.5 while it sees the screen and acts. See docs/omni.md.",
    invoke_without_command=True,
)

HOSTED_URL = "wss://api.modelbest.ai/v1/realtime"
_URL = typer.Option(None, "--url", help="The realtime server. Default: omni.url of the config.")
_AUDIO_FILE = typer.Option(
    None,
    "--audio-file",
    exists=True,
    dir_okay=False,
    help="Send this WAV file instead of the microphone, one second per second.",
)
_SAVE_AUDIO = typer.Option(
    None, "--save-audio", dir_okay=False, help="Write the model's voice to this WAV file."
)
_EVENTS = typer.Option(
    None, "--events-jsonl", dir_okay=False, help="Log every unit and event with its time."
)
HOSTED_KEY_ENV = "MODELBEST_API_KEY"
CONSENT_ENV = "LOCALDIVE_HOSTED_CONSENT"


def _fail(error: Exception) -> typer.Exit:
    typer.echo(f"Error: {error}", err=True)
    fix = getattr(error, "fix", "")
    if fix:
        typer.echo(f"  Fix: {fix}", err=True)
    return typer.Exit(1)


def _config() -> dict[str, Any]:
    from localdive.config import load_config

    try:
        return load_config()
    except (OSError, ValueError) as error:
        raise _fail(error) from None


def _host(url: str) -> str:
    return urlsplit(url).hostname or url


def require_consent(url: str, settings: dict[str, Any]) -> None:
    """A server off this computer gets the user's voice and screen, so it needs their yes."""
    from localdive.omni.protocol import OmniError, is_local_url

    if is_local_url(url) or os.environ.get(CONSENT_ENV) == "1":
        return
    host = _host(url)
    if str(settings.get("consent") or "") == host:
        return
    raise OmniError(
        f"The omni server {host} is not on this computer. Your voice, screen frames and the "
        "results of actions would go there.",
        "consent",
        "Run 'localdive setup --omni hosted' for the hosted API, or set [omni] consent = "
        f'"{host}" for a server of your own, or {CONSENT_ENV}=1 for one run.',
    )


def api_key(settings: dict[str, Any]) -> str | None:
    name = str(settings.get("api_key_env") or "").strip()
    if not name:
        return None
    value = os.environ.get(name, "").strip()
    if not value:
        typer.echo(f"Note: {name} is not set, so no API key is sent.", err=True)
    return value or None


def _language(config: dict[str, Any]) -> str:
    from localdive.config import normalize_language

    chosen = str(config.get("language") or "")
    if not chosen:
        chosen = locale.getlocale()[0] or os.environ.get("LANG", "")
    return normalize_language(chosen)


def voice(config: dict[str, Any]) -> str:
    """The reference voice as base64 WAV. The voices of the model repository download once."""
    from localdive.omni.protocol import OmniError
    from localdive.omni.units import default_voice_path, fetch_voices, voice_base64

    chosen = str(config["omni"].get("voice") or "").strip()
    path = Path(chosen).expanduser() if chosen else default_voice_path(_language(config))
    if not path.exists():
        if chosen:
            raise OmniError(
                f"The voice file {path} does not exist.",
                "missing",
                "Set [omni] voice to a WAV file, or leave it empty for the model's own voice.",
            )
        typer.echo("Downloading the reference voices of MiniCPM-o 5.5 once.", err=True)
        try:
            fetch_voices()
        except Exception as error:
            raise OmniError(
                f"The reference voice could not be downloaded: {error}",
                "missing",
                "Run 'localdive setup --omni local' when online, or set [omni] voice.",
            ) from None
    try:
        return voice_base64(path)
    except ValueError as error:
        raise OmniError(str(error), "invalid", "Set [omni] voice to a mono WAV file.") from None


def _mode(value: str) -> str:
    from localdive.omni.protocol import MODES

    if value not in MODES:
        raise typer.BadParameter("use omni or audio", param_hint="--mode")
    return value


def _blank_frame(long_side: int) -> str:
    """A black JPEG in the shape of a 16:10 screen, so check needs no screen access."""
    import base64
    import io

    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (long_side, long_side * 10 // 16)).save(buffer, format="JPEG", quality=78)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


@omni_app.command("check")
def check(
    url: str | None = _URL,
    mode: str | None = typer.Option(
        None, "--mode", help="omni or audio. Default: omni.mode of the config."
    ),
) -> None:
    """Open a session, send one silent unit, close it, and print how long each step took.

    It sends the same prompt and tools as a real session, so running it once after starting the
    server also warms the server up.
    """
    import asyncio

    from localdive.omni.protocol import OmniError

    config = _config()
    settings = config["omni"]
    url = url or str(settings["url"])
    mode = _mode(mode or str(settings["mode"]))
    try:
        require_consent(url, settings)
        report = asyncio.run(_check(url, mode, config))
    except OmniError as error:
        raise _fail(error) from None
    for line in report:
        typer.echo(line)


async def _check(url: str, mode: str, config: dict[str, Any]) -> list[str]:
    import asyncio

    import numpy as np

    from localdive.omni.client import OmniClient
    from localdive.omni.engine import OmniSettings, init_payload
    from localdive.omni.protocol import OmniError, redact_url

    settings = config["omni"]
    omni = OmniSettings(
        url=url,
        model=str(settings["model"]),
        mode=mode,
        generate_audio=True,
        voice_base64=voice(config),
        max_spoken_tokens=int(settings.get("max_spoken_tokens") or 0) or None,
        click_boxes=bool(settings.get("click_boxes")),
    )
    client = OmniClient(url, model=omni.model, mode=mode, api_key=api_key(settings))
    created = await client.open(init_payload(omni))
    lines = [f"Connected to {redact_url(client.url)} ({mode} mode, session {created.session_id})."]
    timings = client.timings
    steps = [("socket", "connect"), ("session.queue_done", "queue_done")]
    steps.append(("session.created", "created"))
    done = [f"{label} {timings[key]:.3f} s" for label, key in steps if key in timings]
    lines.append("Handshake: " + ", ".join(done))
    long_side = int(settings.get("frame_long_side") or 1024)
    frames = [_blank_frame(long_side)] if mode == "omni" else None
    sent = time.monotonic()
    await client.append("check-0", np.zeros(16_000, np.float32), frames)
    events = client.events()
    try:
        event = await asyncio.wait_for(anext(events), 60)
    except (TimeoutError, StopAsyncIteration):
        await client.disconnect()
        raise OmniError(
            "The server opened the session but did not answer the unit within 60 s.",
            "no_answer",
            "Look at the log of the server.",
        ) from None
    except OmniError:
        await client.disconnect()
        raise
    finally:
        await events.aclose()
    lines.append(f"First event after the unit: {event.type} in {time.monotonic() - sent:.3f} s")
    reason = await client.close()
    lines.append(f"Closed: {reason or 'without session.closed'}")
    return lines


#: The longest wait for the pointer to arrive: the glide (320 ms) and a margin.
_GLIDE_SECONDS = 0.82


class MainThreadOverlay:
    """The overlay for tool calls, which run on a worker thread.

    Qt draws only on the main thread, where the event loop of the session runs, so every drawing
    call is handed to that loop and waited for. A question goes to the terminal on the worker.
    """

    def __init__(self, overlay: Any, loop: Any) -> None:
        self._overlay = overlay
        self._loop = loop

    def _call(self, name: str, *args: Any) -> Any:
        from concurrent.futures import Future

        done: Future[Any] = Future()

        def work() -> None:
            try:
                done.set_result(getattr(self._overlay, name)(*args))
            except Exception as error:
                done.set_exception(error)

        self._loop.call_soon_threadsafe(work)
        return done.result(timeout=10)

    def show_point(self, point: Any, label: str = "") -> None:
        self._call("show_point", point, label)

    def glide_to(self, point: Any) -> None:
        """Start the glide on the main thread and wait for its end here, on the worker.

        The overlay's own glide_to waits on the main thread, which would hold back the units
        and events of the session for the length of the glide.
        """
        pointer = getattr(self._overlay, "_pointer", None)
        if pointer is None:
            self._call("glide_to", point)
            return
        from concurrent.futures import Future

        arrived: Future[None] = Future()

        def done() -> None:
            if not arrived.done():
                arrived.set_result(None)

        def start() -> None:
            try:
                layer = pointer.glide_to(point.x, point.y)
                if layer is None or getattr(layer, "_glide", None) is None:
                    done()
                    return
                self._overlay._shown = True
                try:
                    from PySide6.QtCore import Qt

                    layer.glide_finished.connect(done, Qt.ConnectionType.SingleShotConnection)
                except ImportError:
                    layer.glide_finished.connect(done)
            except Exception:
                done()

        self._loop.call_soon_threadsafe(start)
        with contextlib.suppress(TimeoutError):
            arrived.result(timeout=_GLIDE_SECONDS)

    def show_box(self, box: tuple[int, int, int, int], label: str = "") -> None:
        self._call("show_box", box, label)

    def clear(self) -> None:
        self._call("clear")

    def set_status(self, status: str) -> None:
        self._call("set_status", status)

    def ask_confirm(self, prompt: str) -> bool:
        from localdive.cli import _ask_terminal

        return _ask_terminal(prompt)


def _qt_can_draw() -> bool:
    """Qt 6.5 and later end the process on X11 without libxcb-cursor, so look for it first."""
    platform = os.environ.get("QT_QPA_PLATFORM", "")
    if sys.platform != "linux" or platform not in {"", "xcb"} or not os.environ.get("DISPLAY"):
        return True
    import ctypes.util

    if ctypes.util.find_library("xcb-cursor") is not None:
        return True
    typer.echo("Note: the pointer ring needs libxcb-cursor0 on X11, so it is off.", err=True)
    return False


async def _pump(application: Any) -> None:
    """Let Qt draw the pointer while the session runs."""
    import asyncio

    while True:
        application.processEvents()
        await asyncio.sleep(0.03)


def _on_screen(runtime: Any) -> Any:
    """on_screen(x, y) of the tools: whether a place is on a monitor, when the screen can tell."""
    monitor_at = getattr(runtime.screen, "monitor_at", None)
    if not callable(monitor_at):
        return None
    return lambda x, y: monitor_at((x, y)) is not None


class _WatchedTools:
    """Runs each tool call while the takeover watcher looks at the mouse."""

    def __init__(self, tools: Any, runtime: Any) -> None:
        self._tools = tools
        self._runtime = runtime

    def run(self, name: str, arguments: dict[str, Any], shot: Any) -> dict[str, Any]:
        from localdive import api

        with api._watch_takeover(self._runtime, "do"):
            return self._tools.run(name, arguments, shot)


@omni_app.callback()
def omni(
    ctx: typer.Context,
    url: str | None = _URL,
    mode: str | None = typer.Option(
        None, "--mode", help="omni: audio and the screen. audio: audio only. Default: omni.mode."
    ),
    audio_file: Path | None = _AUDIO_FILE,
    save_audio: Path | None = _SAVE_AUDIO,
    events_jsonl: Path | None = _EVENTS,
    max_seconds: float = typer.Option(
        0.0, "--max-seconds", min=0, help="End the session after this many seconds. 0: no limit."
    ),
    observe: bool = typer.Option(
        False, "--observe", help="Talk and look only: the model gets no tools."
    ),
    no_voice_out: bool = typer.Option(
        False, "--no-voice-out", help="Do not play the model's voice. Its words still print."
    ),
) -> None:
    """Talk with MiniCPM-o 5.5. It hears you, sees the screen once a second and acts."""
    if ctx.invoked_subcommand is not None:
        return
    from localdive.omni.protocol import OmniError

    config = _config()
    settings = config["omni"]
    url = url or str(settings["url"])
    mode = _mode(mode or str(settings["mode"]))
    try:
        require_consent(url, settings)
        report = _run(
            config,
            url=url,
            mode=mode,
            audio_file=audio_file,
            save_audio=save_audio,
            events_jsonl=events_jsonl,
            max_seconds=max_seconds,
            observe=observe,
            voice_out=not no_voice_out,
        )
    except KeyboardInterrupt:
        typer.echo("\nStopped with Ctrl+C.", err=True)
        raise typer.Exit(130) from None
    except OmniError as error:
        raise _fail(error) from None
    for line in report:
        typer.echo(line, err=True)


def eyes_problem(
    config: dict[str, Any], connect: Callable[..., Any] = socket.create_connection
) -> str | None:
    """One line for the start of a session in which no eyes model can answer, with the fix.

    Targets are then found through the accessibility tree alone. Only a server on this computer
    is tried: a connection to it is refused when it does not run, which Windows says after about
    two seconds.
    """
    from localdive.config import resolve_model
    from localdive.providers import _LOOPBACK, RUNTIME_URLS

    alone = "so targets are found through the accessibility tree alone"
    eyes = resolve_model(config, "eyes")
    if not eyes.get("model"):
        return f"Note: no eyes model is configured, {alone}. Run 'localdive setup' to choose one."
    usual = RUNTIME_URLS.get(str(eyes.get("runtime", "ollama")), "")
    url = str(eyes.get("base_url") or usual)
    address = urlsplit(url)
    if address.hostname not in _LOOPBACK:
        return None
    try:
        port = address.port or (443 if address.scheme == "https" else 80)
    except ValueError as error:
        return (
            f"Note: the eyes model address {url} is not valid ({error}), {alone}. Set base_url "
            f"to a valid address, such as {usual or RUNTIME_URLS['ollama']}."
        )
    try:
        connect((address.hostname, port), timeout=3).close()
    except ConnectionRefusedError:
        return (
            f"Note: the eyes model at {url} refuses the connection, {alone}. Start it, or set "
            "base_url if it runs on another address."
        )
    except OSError:
        pass  # a slow answer is no proof: the first lookup that fails says why
    return None


def _speakers(config: dict[str, Any], echo: Any) -> Any | None:
    try:
        from localdive.voice.audio import AudioPlayer

        device = str(config.get("reply", {}).get("output_device") or "") or None
        return AudioPlayer(device, on_play=echo.played)
    except Exception as error:
        typer.echo(f"Note: no speakers ({error}), so the voice is not played.", err=True)
        return None


def _run(
    config: dict[str, Any],
    *,
    url: str,
    mode: str,
    audio_file: Path | None,
    save_audio: Path | None,
    events_jsonl: Path | None,
    max_seconds: float,
    observe: bool,
    voice_out: bool,
) -> list[str]:
    import asyncio

    from localdive.omni.client import EventLog, OmniClient
    from localdive.omni.engine import OmniEngine, OmniSettings
    from localdive.omni.units import (
        FileSource,
        FrameSource,
        MicrophoneSource,
        SpeechSink,
        file_units,
    )
    from localdive.voice.echo import EchoFilter

    settings = config["omni"]
    generate_audio = voice_out or save_audio is not None
    omni = OmniSettings(
        url=url,
        model=str(settings["model"]),
        mode=mode,
        tools="observe" if observe else "do",
        generate_audio=generate_audio,
        voice_base64=voice(config) if generate_audio else None,
        max_spoken_tokens=int(settings.get("max_spoken_tokens") or 0) or None,
        max_seconds=max_seconds,
        click_boxes=bool(settings.get("click_boxes")),
    )
    key = api_key(settings)
    log = EventLog(events_jsonl)
    echo = EchoFilter()
    sink = SpeechSink(_speakers(config, echo) if voice_out else None, save_audio)
    frames = None
    if mode == "omni":
        from localdive.perception.screen import MSSScreen

        frames = FrameSource(
            MSSScreen(),
            int(settings.get("frame_long_side") or 1024),
            float(settings.get("frame_quality") or 0.78),
        )
    tools = None
    runtime = None
    pointer = None
    if not observe:
        from localdive import api
        from localdive.omni.tools import DesktopTools

        api.configure(config)
        runtime = api._get_runtime()
        problem = eyes_problem(config)
        if problem:
            typer.echo(problem, err=True)

        def wait(seconds: float) -> bool:
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                if runtime.stop.stopped:
                    return False
                time.sleep(0.05)
            return True

        desktop = DesktopTools(
            api,
            overlay=lambda: runtime.overlay,
            sleep=wait,
            click_boxes=bool(settings.get("click_boxes")),
            on_screen=_on_screen(runtime),
        )
        tools = _WatchedTools(desktop, runtime)
        if runtime.overlay is None and _qt_can_draw():
            from localdive.cli import _attach_temporary_overlay

            # The pointer ring of annotate_screen and of every click. None without a display.
            pointer = _attach_temporary_overlay(runtime)

    def client(chosen: OmniSettings) -> OmniClient:
        return OmniClient(chosen.url, model=chosen.model, mode=chosen.mode, api_key=key, log=log)

    holder: dict[str, OmniEngine] = {}
    if audio_file is not None:
        source: Any = FileSource(file_units(audio_file))
    else:
        device = str(config.get("listen", {}).get("input_device") or "") or None
        source = MicrophoneSource(
            device, echo=echo, on_speech=lambda: holder["engine"].user_spoke()
        )
    engine = OmniEngine(
        omni,
        source,
        client=client,
        frames=frames,
        sink=sink,
        tools=tools,  # type: ignore[arg-type]
        stop=runtime.stop if runtime is not None else None,
        log=log,
        on_text=lambda text: (sys.stdout.write(text), sys.stdout.flush()),
        on_reply=lambda text: (sys.stdout.write("\n"), sys.stdout.flush()),
        on_notice=lambda text: typer.echo(text, err=True),
    )
    holder["engine"] = engine
    unsubscribe = None
    if runtime is not None:
        unsubscribe = runtime.bus.on("takeover", engine.took_over)
    try:
        report = asyncio.run(_confirmed(engine, runtime, pointer))
    finally:
        if unsubscribe is not None:
            unsubscribe()
        log.close()
    lines = [
        f"Session ended ({report.reason}): {report.units_sent} units, {report.sessions} "
        f"session(s), {len(report.replies)} replies, {report.tool_calls} tool calls.",
    ]
    if report.first_response is not None:
        lines.append(f"First answer {report.first_response:.2f} s after the first unit.")
    if sink.speaker_error:
        lines.append(f"The speakers stopped: {sink.speaker_error}")
    if save_audio is not None:
        lines.append(f"Saved {sink.saved_seconds:.1f} s of the model's voice to {save_audio}.")
    if events_jsonl is not None:
        lines.append(f"Events: {events_jsonl}")
    return lines


def _ask_until_ended(prompt: str, engine: Any) -> bool:
    """Ask in the terminal. When the session ends first, the answer is no, even a late yes.

    The question waits on a daemon thread, so Ctrl+C during it does not keep the process alive.
    """
    from concurrent.futures import Future

    from localdive.cli import _ask_terminal

    answer: Future[bool] = Future()

    def ask() -> None:
        try:
            answer.set_result(bool(_ask_terminal(prompt)))
        except BaseException as error:
            answer.set_exception(error)

    threading.Thread(target=ask, name="omni-question", daemon=True).start()
    while not engine.ended:
        try:
            return answer.result(timeout=0.1) and not engine.ended
        except TimeoutError:
            continue
    return False


async def _confirmed(engine: Any, runtime: Any, overlay: Any = None) -> Any:
    """Run the engine. Risky actions ask in the terminal and tell the model they wait.

    overlay is a temporary pointer overlay of this process, drawn on the main thread.
    """
    if runtime is None:
        return await engine.run()
    import asyncio
    import contextlib

    from localdive import api

    def confirm(prompt: str) -> bool:
        engine.waiting_for_confirmation(prompt)
        return _ask_until_ended(prompt, engine)

    pump = None
    if overlay is not None:
        runtime.overlay = MainThreadOverlay(overlay, asyncio.get_running_loop())
        pump = asyncio.create_task(_pump(overlay._application))
    try:
        with api._with_task_confirmer(confirm):
            return await engine.run()
    finally:
        if pump is not None:
            pump.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await pump
        if overlay is not None:
            runtime.overlay = None
            overlay.close(linger=False)


def setup_omni(kind: str, yes: bool) -> None:
    """localdive setup --omni local|hosted: save [omni] and download the reference voices."""
    from localdive.config import available_omni_variants, load_config, save_config
    from localdive.omni.protocol import DEFAULT_URL
    from localdive.omni.units import fetch_voices

    if kind not in {"local", "hosted"}:
        raise typer.BadParameter("use local or hosted", param_hint="--omni")
    config = load_config()
    settings = config["omni"]
    variants = available_omni_variants()
    if kind == "hosted":
        hosted = variants.get("hosted", {})
        url = str(hosted.get("url") or HOSTED_URL)
        host = _host(url)
        warning = (
            f"The hosted omni engine sends your microphone audio, one screen frame per second "
            f"and the results of localdive's actions to {host}. The aim of localdive is fully "
            "local. Continue?"
        )
        if not yes and not typer.confirm(warning, default=False):
            typer.echo("Nothing was changed.")
            raise typer.Exit(1)
        key_env = str(hosted.get("api_key_env") or HOSTED_KEY_ENV)
        settings.update(url=url, model=str(hosted.get("model") or "MiniCPM-o-5.5"))
        settings.update(api_key_env=key_env, consent=host)
    else:
        settings.update(url=DEFAULT_URL, model="MiniCPM-o-5.5", api_key_env="", consent="")
    try:
        voices = fetch_voices()
    except Exception as error:
        typer.echo(f"The reference voices could not be downloaded: {error}", err=True)
        raise typer.Exit(1) from None
    path = save_config(config)
    typer.echo(f"Saved [omni] for the {kind} server in {path}")
    typer.echo(f"Reference voices: {', '.join(str(voice) for voice in voices)}")
    if kind == "hosted":
        present = "is set" if os.environ.get(key_env) else "is not set yet"
        typer.echo(f"The API key goes in the variable {key_env}, which {present}.")
    else:
        typer.echo("Start MiniCPM-o 5.5 with minicpmo-serve on a computer with a GPU:")
        for name, variant in variants.items():
            if variant.get("server") != "minicpmo-serve":
                continue
            size = f"{variant['weights_gib']} GiB, {variant['status']}"
            typer.echo(f"  {name} ({size}): {variant['memory']}")
        typer.echo(f"  {variants.get('bf16', {}).get('command', '')}")
    typer.echo("Then run 'localdive omni check' once: it tests the server and warms it up.")


def omni_check_row(config: dict[str, Any]) -> Any:
    """One line of localdive doctor. It connects to nothing."""
    import importlib.util

    from localdive.doctor import Check
    from localdive.omni.protocol import is_local_url, redact_url

    settings = config.get("omni", {})
    url = str(settings.get("url") or "")
    if importlib.util.find_spec("websockets") is None:
        return Check(
            "Omni engine",
            "note",
            "The optional extra omni is not installed",
            "Install localdive[omni] to talk with MiniCPM-o 5.5.",
        )
    if not is_local_url(url) and str(settings.get("consent") or "") != _host(url):
        return Check(
            "Omni engine",
            "fix",
            f"{redact_url(url)} is off this computer and has no consent",
            "Run 'localdive setup --omni hosted', or set [omni] consent to the host.",
        )
    key_env = str(settings.get("api_key_env") or "")
    if key_env and not os.environ.get(key_env):
        return Check("Omni engine", "fix", f"{key_env} is not set", f"Set {key_env} to the key.")
    # A note, since most setups never use the omni engine and doctor contacts no server here.
    return Check(
        "Omni engine",
        "note",
        f"{settings.get('mode', 'omni')} mode at {redact_url(url)}, not contacted",
        "Run 'localdive omni check' to test the server.",
    )
