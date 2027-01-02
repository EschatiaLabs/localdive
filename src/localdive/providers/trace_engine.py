"""Ask Trace Engine on this computer for a key, once the user approves it there.

This is the OAuth device flow against a loopback server. Trace Engine's own notes on it:
https://github.com/YourTraceApps/trace-engine/tree/main/kit
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from localdive.config import trace_engine_key_path

DOWNLOAD_URL = "https://www.yourtraceapp.com/engine/"
_OPEN_URL = "traceengine://connect"
_DEVICE_GRANT = "urn:ietf:params:oauth:grant-type:device_code"
_START_TIMEOUT = 20.0


class TraceEngineError(RuntimeError):
    """The connection was not made. reason is missing, denied or failed."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class TraceEngineConnection:
    base_url: str
    api_key: str
    models: list[str]


def connect(
    on_code: Callable[[str], None],
    cancel: threading.Event,
    transport: httpx.BaseTransport | None = None,
) -> TraceEngineConnection | None:
    """Wait for the user to approve localdive in Trace Engine. None when cancelled."""
    port = _find_port(cancel)
    if port is None:
        return None
    # Trace Engine holds a token request for up to 10 seconds. No proxy and no redirect: the
    # codes and the key stay on this computer.
    with httpx.Client(
        base_url=f"http://127.0.0.1:{port}",
        timeout=30.0,
        trust_env=False,
        follow_redirects=False,
        transport=transport,
    ) as client:
        try:
            return _ask(client, on_code, cancel)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as error:
            raise TraceEngineError("failed") from error


def _ask(
    client: httpx.Client, on_code: Callable[[str], None], cancel: threading.Event
) -> TraceEngineConnection | None:
    response = client.post("/oauth/device_authorization", json={"client_name": "localdive"})
    if response.status_code != 200:
        raise TraceEngineError("failed")
    pending = response.json()
    if cancel.is_set():
        return None
    on_code(str(pending["user_code"]))
    deadline = time.monotonic() + float(pending.get("expires_in", 300))
    interval = float(pending.get("interval", 1))
    while not cancel.is_set() and time.monotonic() < deadline:
        response = client.post(
            "/oauth/token",
            json={"grant_type": _DEVICE_GRANT, "device_code": pending["device_code"]},
        )
        if cancel.is_set():
            return None
        answer = response.json()
        if response.status_code == 200:
            return _connection(client, answer)
        error = answer.get("error")
        if error == "access_denied":
            raise TraceEngineError("denied")
        if error == "slow_down":
            interval += 1.0
        elif error != "authorization_pending":
            break
        cancel.wait(interval)
    if cancel.is_set():
        return None
    raise TraceEngineError("failed")


def _connection(client: httpx.Client, answer: dict[str, Any]) -> TraceEngineConnection:
    base_url, key = str(answer["base_url"]), str(answer["access_token"])
    address = urlsplit(base_url)
    if address.scheme != "http" or address.hostname != "127.0.0.1" or not key:
        raise TraceEngineError("failed")
    listed = client.get("/v1/models", headers={"Authorization": f"Bearer {key}"}).json()
    models = [str(entry["id"]) for entry in listed.get("data", [])]
    # "default" is the model chosen in Trace Engine. It works whether or not it is listed.
    return TraceEngineConnection(base_url, key, list(dict.fromkeys(["default", *models])))


def save_key(key: str) -> None:
    """Keep the key in its own file that only this user can read, never in config.toml."""
    path = trace_engine_key_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.unlink(missing_ok=True)
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(key)
    temporary.replace(path)


def _find_port(cancel: threading.Event) -> int | None:
    port = _read_port()
    if port is not None:
        return port
    if _open_app():
        deadline = time.monotonic() + _START_TIMEOUT
        while time.monotonic() < deadline:
            if cancel.wait(0.5):
                return None
            port = _read_port()
            if port is not None:
                return port
    if cancel.is_set():
        return None
    raise TraceEngineError("missing")


def _state_dir() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "TraceEngine"
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home()) / "TraceEngine"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "TraceEngine"


def _read_port() -> int | None:
    """Trace Engine writes its port here while it runs."""
    try:
        return int(json.loads((_state_dir() / "gateway.json").read_text("utf-8"))["port"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _open_app() -> bool:
    """Start Trace Engine through its link. False when nothing handles the link."""
    try:
        if sys.platform == "win32":
            os.startfile(_OPEN_URL)
            return True
        command = "open" if sys.platform == "darwin" else "xdg-open"
        opened = subprocess.run([command, _OPEN_URL], capture_output=True, timeout=10, check=False)
        return opened.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False
