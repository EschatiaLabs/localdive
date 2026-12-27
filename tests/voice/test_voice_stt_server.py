from __future__ import annotations

import importlib
import io
import sys
import wave
from email.parser import BytesParser

import httpx
import numpy as np
import pytest

from localdive.voice import stt
from localdive.voice.stt_server import ServerSTT, STTError


def samples(count: int, value: float = 0.0) -> np.ndarray:
    return np.full(count, value, dtype=np.float32)


class FakeServer:
    """Answers every request with ``answer`` and records the requests."""

    def __init__(
        self, answer: object = None, *, status: int | None = None, redirect_to: str | None = None
    ) -> None:
        self.answer = answer
        self.requests: list[httpx.Request] = []
        self.status = status
        self.redirect_to = redirect_to

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.redirect_to is not None:
            return httpx.Response(302, headers={"Location": self.redirect_to})
        if self.status is not None:
            return httpx.Response(self.status, text="broken " * 100)
        return httpx.Response(200, json=self.answer)


def client(handler: object) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)


def parse_multipart(body: bytes, content_type: str) -> dict[str, tuple[str | None, bytes]]:
    message = BytesParser().parsebytes(
        b"Content-Type: " + content_type.encode("ascii") + b"\r\n\r\n" + body
    )
    fields: dict[str, tuple[str | None, bytes]] = {}
    for part in message.get_payload():
        name = part.get_param("name", header="content-disposition")
        filename = part.get_param("filename", header="content-disposition")
        payload = part.get_payload(decode=True)
        fields[str(name)] = (filename, payload if payload is not None else b"")
    return fields


def wav_of_field(fields: dict[str, tuple[str | None, bytes]], name: str = "file") -> wave.Wave_read:
    filename, payload = fields[name]
    assert filename == "audio.wav"
    return wave.open(io.BytesIO(payload))


def test_openai_request_is_a_multipart_with_the_wav() -> None:
    fake = FakeServer(answer={"text": "hello"})
    stt = ServerSTT("http://127.0.0.1:8080", client=client(fake))

    assert stt.transcribe(samples(1600), 16_000) == "hello"
    assert len(fake.requests) == 1
    request = fake.requests[0]
    assert request.url == "http://127.0.0.1:8080/v1/audio/transcriptions"
    assert request.method == "POST"
    fields = parse_multipart(request.read(), request.headers["content-type"])
    assert set(fields) == {"file", "model", "response_format"}
    assert fields["model"][1] == b"whisper-1"
    assert fields["response_format"][1] == b"json"
    with wav_of_field(fields) as wav:
        assert wav.getnchannels() == 1
        assert wav.getsampwidth() == 2
        assert wav.getframerate() == 16_000
        assert wav.getnframes() == 1600


def test_server_model_and_language_settings() -> None:
    fake = FakeServer(answer={"text": "hi"})
    stt = ServerSTT(
        "http://127.0.0.1:8080",
        server_model="my-model",
        language="de",
        client=client(fake),
    )

    assert stt.transcribe(samples(1600), 16_000) == "hi"
    fields = parse_multipart(fake.requests[0].read(), fake.requests[0].headers["content-type"])
    assert fields["model"][1] == b"my-model"
    assert fields["language"][1] == b"de"


@pytest.mark.parametrize("language", ["", "auto"])
def test_language_is_only_sent_when_set_and_not_auto(language: str) -> None:
    fake = FakeServer(answer={"text": "hi"})
    stt = ServerSTT("http://127.0.0.1:8080", language=language, client=client(fake))

    stt.transcribe(samples(1600), 16_000)
    fields = parse_multipart(fake.requests[0].read(), fake.requests[0].headers["content-type"])
    assert "language" not in fields


def test_audio_is_clipped_to_minus_one_and_one() -> None:
    fake = FakeServer(answer={"text": "hi"})
    stt = ServerSTT("http://127.0.0.1:8080", client=client(fake))

    stt.transcribe(np.array([2.0, -2.0, 0.5, -0.5], dtype=np.float32), 16_000)
    fields = parse_multipart(fake.requests[0].read(), fake.requests[0].headers["content-type"])
    with wav_of_field(fields) as wav:
        frames = np.frombuffer(wav.readframes(4), dtype="<i2")
    assert frames.tolist() == [32_767, -32_767, 16_384, -16_384]


def test_empty_audio_returns_no_text_without_a_request() -> None:
    fake = FakeServer(answer={"text": "hi"})
    stt = ServerSTT("http://127.0.0.1:8080", client=client(fake))

    assert stt.transcribe(np.zeros(0, dtype=np.float32), 16_000) == ""
    assert fake.requests == []


def test_an_http_error_becomes_an_stt_error() -> None:
    fake = FakeServer(answer=None, status=500)
    stt = ServerSTT("http://127.0.0.1:8080", client=client(fake))

    with pytest.raises(STTError, match="HTTP 500: broken") as info:
        stt.transcribe(samples(1600), 16_000)
    assert len(str(info.value)) < 260


@pytest.mark.parametrize(
    "answer",
    [{"foo": "bar"}, ["hello"], "hello", {"text": None}],
)
def test_an_answer_without_a_text_string_becomes_an_stt_error(answer: object) -> None:
    fake = FakeServer(answer=answer)
    stt = ServerSTT("http://127.0.0.1:8080", client=client(fake))

    with pytest.raises(STTError, match="no text string"):
        stt.transcribe(samples(1600), 16_000)


def test_a_non_json_answer_becomes_an_stt_error() -> None:
    stt = ServerSTT(
        "http://127.0.0.1:8080", client=client(lambda request: httpx.Response(200, text="nope"))
    )

    with pytest.raises(STTError, match="not JSON"):
        stt.transcribe(samples(1600), 16_000)


def test_a_refused_address_is_reported() -> None:
    stt = ServerSTT("http://127.0.0.1:1")

    with pytest.raises(STTError, match="127.0.0.1:1"):
        stt.check_reachable()
    with pytest.raises(STTError, match="127.0.0.1:1"):
        stt.transcribe(samples(1600), 16_000)


@pytest.mark.parametrize(
    ("server", "server_api", "setting"),
    [
        ("http://example.com", "openai", "listen.server"),
        ("http://user:pass@127.0.0.1:8080", "openai", "listen.server"),
        ("ftp://127.0.0.1:8080", "openai", "listen.server"),
        ("http://127.0.0.1:8080", "other", "listen.server_api"),
        ("", "openai", "listen.server"),
    ],
)
def test_a_bad_address_or_api_is_rejected_with_the_setting(
    server: str, server_api: str, setting: str
) -> None:
    with pytest.raises(STTError, match=setting):
        ServerSTT(server, server_api=server_api)


def test_no_redirect_is_followed() -> None:
    fake = FakeServer(answer={"text": "hi"}, redirect_to="http://127.0.0.1:8080/other")
    stt = ServerSTT("http://127.0.0.1:8080", client=client(fake))

    with pytest.raises(STTError):
        stt.transcribe(samples(1600), 16_000)
    assert len(fake.requests) == 1
    assert fake.requests[0].url == "http://127.0.0.1:8080/v1/audio/transcriptions"


def test_fluidvoice_posts_a_raw_wav_body() -> None:
    fake = FakeServer(answer={"text": "fluid text"})
    stt = ServerSTT("http://127.0.0.1:47733", server_api="fluidvoice", client=client(fake))

    assert stt.transcribe(samples(1600), 16_000) == "fluid text"
    request = fake.requests[0]
    assert request.url == "http://127.0.0.1:47733/v1/transcribe"
    assert request.headers["content-type"] == "audio/wav"
    assert request.headers["x-filename"] == "audio.wav"
    with wave.open(io.BytesIO(request.content)) as wav:
        assert wav.getnframes() == 1600


def test_a_url_that_already_ends_in_v1_is_not_doubled() -> None:
    fake = FakeServer(answer={"text": "hi"})
    stt = ServerSTT("http://127.0.0.1:8080/v1", client=client(fake))

    assert stt.transcribe(samples(1600), 16_000) == "hi"
    assert fake.requests[0].url == "http://127.0.0.1:8080/v1/audio/transcriptions"


def test_a_long_sentence_is_kept_whole() -> None:
    fake = FakeServer(answer={"text": " " + "word " * 200})
    stt = ServerSTT("http://127.0.0.1:8080", client=client(fake))

    assert stt.transcribe(samples(1600), 16_000).split() == ["word"] * 200


def test_a_password_in_the_address_is_not_repeated() -> None:
    with pytest.raises(STTError) as info:
        ServerSTT("http://user:hunter2@127.0.0.1:8080")
    assert "hunter2" not in str(info.value)


def test_begin_feed_and_text() -> None:
    fake = FakeServer(answer={"text": "the text"})
    stt = ServerSTT("http://127.0.0.1:8080", client=client(fake))
    utterance = stt.begin()

    texts = [utterance.feed(samples(1600)) for _ in range(6)]
    assert texts == ["", "", "", "", "", "the text"]
    assert utterance.text() == "the text"
    assert len(fake.requests) == 1


def test_the_old_names_are_importable_from_stt() -> None:
    assert stt.STTError is STTError
    assert stt.SAMPLE_RATE == 16_000
    assert stt.PARTIAL_INTERVAL == 0.6
    from localdive.voice.stt import Utterance, _WholeUtterance

    assert Utterance is not None and _WholeUtterance is not None


def test_stt_server_is_importable_without_sherpa_onnx(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "sherpa_onnx", None)
    monkeypatch.delitem(sys.modules, "localdive.voice.stt_server")

    assert importlib.import_module("localdive.voice.stt_server").ServerSTT
