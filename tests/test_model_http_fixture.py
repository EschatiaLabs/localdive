import json

import httpx
import pytest

from model_http_fixture import RecordFixture, ReplayFixture


def test_ordered_replies_fail_closed_and_omit_credentials() -> None:
    responses = iter([{"text": "one"}, {"text": "two"}])
    record = RecordFixture(httpx.MockTransport(lambda _: httpx.Response(200, json=next(responses))))
    url = "http://synthetic.invalid/api/chat"
    with httpx.Client(transport=record) as client:
        for _ in range(2):
            client.post(
                url,
                json={"prompt": "private-placeholder"},
                headers={"Authorization": "Bearer token-placeholder"},
            )
    cassette = record.dump()
    for marker in ("private-placeholder", "token-placeholder", "Authorization"):
        assert marker not in cassette

    replay = ReplayFixture(cassette)
    with httpx.Client(transport=replay) as client:
        with pytest.raises(AssertionError, match="unrecorded request at step 0"):
            client.post(url, json={"prompt": "unexpected"})
        assert client.post(url, json={"prompt": "private-placeholder"}).json() == {"text": "one"}
        with pytest.raises(AssertionError, match="1 unconsumed"):
            replay.verify_consumed()
        assert client.post(url, json={"prompt": "private-placeholder"}).json() == {"text": "two"}
        replay.verify_consumed()
        with pytest.raises(AssertionError, match="unrecorded request at step 2"):
            client.post(url, json={"prompt": "private-placeholder"})


@pytest.mark.parametrize(
    "url", ["http://example.test/api/chat", "http://synthetic.invalid/?key=data"]
)
def test_out_of_scope_fixture_request_is_rejected(url: str) -> None:
    replay = ReplayFixture(json.dumps([]))
    with httpx.Client(transport=replay) as client, pytest.raises(ValueError, match="synthetic"):
        client.get(url)
