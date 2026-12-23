"""Record model replies once and replay them in order, without a model server."""

import base64
import hashlib
import io
import json

import httpx
from PIL import Image


def _rgb_png_key(encoded):
    with Image.open(io.BytesIO(base64.b64decode(encoded, validate=True))) as image:
        if image.format != "PNG" or image.mode != "RGB":
            raise ValueError("expected a synthetic RGB PNG")
        return [*image.size, hashlib.sha256(image.tobytes()).hexdigest()]


def _ollama_png_pixels(body):
    for message in body.get("messages", []) if isinstance(body, dict) else ():
        if "images" not in message:
            continue
        message["images"] = [_rgb_png_key(encoded) for encoded in message["images"]]


def _openai_png_pixels(body):
    for message in body.get("messages", []) if isinstance(body, dict) else ():
        content = message.get("content")
        if not isinstance(content, list):
            continue
        for part in content:
            if part.get("type") != "image_url":
                continue
            image_url = part["image_url"]
            prefix = "data:image/png;base64,"
            url = image_url["url"]
            if isinstance(url, str) and url.startswith(prefix):
                image_url["url"] = _rgb_png_key(url[len(prefix) :])


def request_key(request, *, compare_png_pixels=False, compare_openai_png_pixels=False):
    # Test fixture identity only. Hashing is not a substitute for using synthetic input.
    raw = request.read()
    body = json.loads(raw) if raw else None
    if compare_png_pixels:
        _ollama_png_pixels(body)
    if compare_openai_png_pixels:
        _openai_png_pixels(body)
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return [request.method, request.url.path, hashlib.sha256(canonical.encode()).hexdigest()]


class RecordFixture(httpx.BaseTransport):
    def __init__(self, scripted_transport):
        # This proof of concept accepts only a mock, never a network transport.
        if not isinstance(scripted_transport, httpx.MockTransport):
            raise TypeError("synthetic fixture transport required")
        self.scripted = scripted_transport
        self.entries = []

    def handle_request(self, request):
        if request.url.host != "synthetic.invalid" or request.url.query:
            raise ValueError("only synthetic fixtures without query strings")
        key = request_key(request)
        response = self.scripted.handle_request(request)
        self.entries.append(
            {"request": key, "status": response.status_code, "reply": response.json()}
        )
        return response

    def dump(self):
        return json.dumps(self.entries, sort_keys=True, ensure_ascii=False)


class ReplayFixture(httpx.BaseTransport):
    def __init__(self, cassette, *, compare_png_pixels=False):
        self.entries = json.loads(cassette)
        self.offset = 0
        self.compare_png_pixels = compare_png_pixels

    def handle_request(self, request):
        if request.url.host != "synthetic.invalid" or request.url.query:
            raise ValueError("only synthetic fixtures without query strings")
        key = request_key(request, compare_png_pixels=self.compare_png_pixels)
        if self.offset == len(self.entries) or key != self.entries[self.offset]["request"]:
            raise AssertionError(f"unrecorded request at step {self.offset}: {key[0]} {key[1]}")
        entry = self.entries[self.offset]
        self.offset += 1
        return httpx.Response(entry["status"], json=entry["reply"])

    def verify_consumed(self):
        if self.offset != len(self.entries):
            raise AssertionError(f"{len(self.entries) - self.offset} unconsumed responses")


LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def _kept_reply(reply):
    """The part of a reply the code reads. Ids, timings and model paths stay out of the file."""
    if "error" in reply:
        return {"error": reply["error"]}
    if "choices" not in reply:
        raise ValueError("only chat completions and errors are recorded")
    choices = []
    for choice in reply["choices"]:
        message = choice["message"]
        kept = {"finish_reason": choice.get("finish_reason")}
        if choice.get("logprobs"):
            kept["logprobs"] = {"content": choice["logprobs"]["content"]}
        kept["message"] = {k: message[k] for k in ("content", "tool_calls") if message.get(k)}
        choices.append(kept)
    return {"choices": choices}


class RoleRecorder:
    """Pass the brain, eyes and decider through to a local model and keep what was said."""

    def __init__(self):
        self.entries = []

    def transport(self, role, inner):
        return _RecordingTransport(self.entries, role, inner)


class _RecordingTransport(httpx.BaseTransport):
    def __init__(self, entries, role, inner):
        self.entries = entries
        self.role = role
        self.inner = inner

    def handle_request(self, request):
        if request.url.host not in LOOPBACK or request.url.query:
            raise ValueError("record only from a model server on this computer")
        # The key is a method, a path and a hash of the body, so no header reaches the file.
        key = [self.role, *request_key(request, compare_openai_png_pixels=True)]
        response = self.inner.handle_request(request)
        response.read()
        reply = _kept_reply(response.json())
        self.entries.append({"request": key, "status": response.status_code, "reply": reply})
        # The task runs on the trimmed reply, so a field that is missing fails here, not in CI.
        return httpx.Response(response.status_code, json=reply)

    def close(self):
        self.inner.close()
