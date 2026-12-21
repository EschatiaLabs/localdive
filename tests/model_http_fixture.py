"""Ordered HTTP fixtures for synthetic, transport-only test runs."""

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
