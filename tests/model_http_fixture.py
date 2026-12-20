"""Ordered HTTP fixtures for synthetic, transport-only test runs."""

import hashlib
import json

import httpx


def request_key(request):
    # Test fixture identity only. Hashing is not a substitute for using synthetic input.
    raw = request.read()
    body = json.loads(raw) if raw else None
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
    def __init__(self, cassette):
        self.entries = json.loads(cassette)
        self.offset = 0

    def handle_request(self, request):
        if request.url.host != "synthetic.invalid" or request.url.query:
            raise ValueError("only synthetic fixtures without query strings")
        key = request_key(request)
        if self.offset == len(self.entries) or key != self.entries[self.offset]["request"]:
            raise AssertionError(f"unrecorded request at step {self.offset}: {key[0]} {key[1]}")
        entry = self.entries[self.offset]
        self.offset += 1
        return httpx.Response(entry["status"], json=entry["reply"])

    def verify_consumed(self):
        if self.offset != len(self.entries):
            raise AssertionError(f"{len(self.entries) - self.offset} unconsumed responses")
