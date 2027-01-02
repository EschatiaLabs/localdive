"""Speech recognition through a speech server on this computer."""

from __future__ import annotations

import io
import wave
from urllib.parse import urlsplit

import httpx
import numpy as np

from localdive.providers.openai_compat import on_loopback
from localdive.voice.stt_base import (
    PARTIAL_INTERVAL,
    SAMPLE_RATE,
    STTError,
    Utterance,
    _WholeUtterance,
)

SERVER_APIS = ("openai", "fluidvoice")
DEFAULT_SERVER_MODEL = "whisper-1"
ERROR_LIMIT = 200
_CONNECT_TIMEOUT = 2.0
_READ_TIMEOUT = 30.0


def _validated(server: object, server_api: object) -> tuple[str, str]:
    """Check the address and the API, and return them cleaned."""
    if not isinstance(server, str) or not server.strip():
        raise STTError("listen.server: the speech server address is empty")
    address = server.strip()
    try:
        parts = urlsplit(address)
    except ValueError:
        raise STTError(f"listen.server: {address!r} is not a valid URL") from None
    if parts.username is not None or parts.password is not None:
        raise STTError("listen.server: the address must not carry a user name or password")
    if parts.scheme not in {"http", "https"}:
        raise STTError(f"listen.server: {address!r} must use http or https")
    if not on_loopback(address, ""):
        raise STTError(f"listen.server: {address!r} is not a loopback address")
    if server_api not in SERVER_APIS:
        raise STTError(
            f"listen.server_api: unknown {server_api!r}; choose 'openai' or 'fluidvoice'"
        )
    return address, str(server_api)


def _endpoint(address: str, server_api: str) -> str:
    base = address.rstrip("/")
    root = base if base.endswith("/v1") else f"{base}/v1"
    path = "audio/transcriptions" if server_api == "openai" else "transcribe"
    return f"{root}/{path}"


def _wav(samples: np.ndarray, sample_rate: int) -> bytes:
    """Encode mono 16-bit PCM audio, clipped to -1..1."""
    clipped = np.clip(samples, -1.0, 1.0)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(sample_rate)
        writer.writeframes(np.rint(clipped * 32767.0).astype("<i2").tobytes())
    return buffer.getvalue()


class ServerSTT:
    """Implements the STT protocol on top of a speech server.

    The audio of a request never leaves the computer: the address has to be loopback.
    """

    def __init__(
        self,
        server: str,
        *,
        server_api: str = "openai",
        server_model: str = "",
        language: str = "",
        client: httpx.Client | None = None,
        sample_rate: int = SAMPLE_RATE,
        partial_interval: float = PARTIAL_INTERVAL,
    ) -> None:
        address, server_api = _validated(server, server_api)
        self.server = address
        self.server_api = server_api
        self.server_model = server_model
        self.language = language
        self.sample_rate = sample_rate
        self.partial_interval = partial_interval
        self._client = (
            client
            if client is not None
            else httpx.Client(
                trust_env=False,
                follow_redirects=False,
                timeout=httpx.Timeout(_READ_TIMEOUT, connect=_CONNECT_TIMEOUT),
            )
        )
        self._url = _endpoint(address, server_api)
        self._base_url = address.rstrip("/")

    def transcribe(self, audio: np.ndarray, sample_rate: int) -> str:
        samples = np.asarray(audio, dtype=np.float32).reshape(-1)
        if samples.size == 0:
            return ""
        wav = _wav(samples, sample_rate)
        try:
            if self.server_api == "openai":
                response = self._client.post(
                    self._url,
                    files=[("file", ("audio.wav", wav, "audio/wav"))],
                    data=self._form_data(),
                )
            else:
                response = self._client.post(
                    self._url,
                    content=wav,
                    headers={"Content-Type": "audio/wav", "X-Filename": "audio.wav"},
                )
        except httpx.HTTPError as exc:
            raise STTError(f"cannot reach the speech server at {self._url}: {exc}") from exc
        # A redirect is refused too: it could lead off this computer.
        if not response.is_success:
            detail = response.text.strip()[:ERROR_LIMIT]
            message = f"the speech server answered with HTTP {response.status_code}"
            raise STTError(f"{message}: {detail}" if detail else message)
        try:
            answer = response.json()
        except ValueError as exc:
            raise STTError("the speech server answer is not JSON") from exc
        if not isinstance(answer, dict) or not isinstance(answer.get("text"), str):
            raise STTError("the speech server answer has no text string")
        return answer["text"].strip()

    def begin(self) -> Utterance:
        return _WholeUtterance(self)

    def check_reachable(self) -> None:
        """Check once at load: a GET to the base URL. Any HTTP answer counts as reachable."""
        try:
            self._client.get(self._base_url)
        except httpx.HTTPError as exc:
            raise STTError(f"cannot reach {self._base_url}") from exc

    def _form_data(self) -> dict[str, str]:
        data = {"model": self.server_model or DEFAULT_SERVER_MODEL, "response_format": "json"}
        if self.language and self.language != "auto":
            data["language"] = self.language
        return data
