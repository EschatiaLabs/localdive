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


def test_synthetic_png_replay_accepts_reencoding_but_rejects_changed_pixels():
    import base64
    import io

    from PIL import Image

    from model_http_fixture import request_key

    def key(color, compression, prompt="synthetic"):
        output = io.BytesIO()
        Image.new("RGB", (8, 8), color).save(output, format="PNG", compress_level=compression)
        body = {
            "messages": [
                {"content": prompt, "images": [base64.b64encode(output.getvalue()).decode()]}
            ]
        }
        request = httpx.Request("POST", "http://synthetic.invalid/api/chat", json=body)
        return request_key(request, compare_png_pixels=True)

    expected = key("red", 0)
    assert expected == key("red", 9)
    assert expected != key("blue", 9)
    assert expected != key("red", 9, prompt="different")


def test_synthetic_openai_png_replay_preserves_non_image_request_fields():
    import base64
    import io

    from PIL import Image

    from model_http_fixture import request_key

    def key(
        compression=0, *, color="red", role="user", model="test", text="describe", detail="low"
    ):
        output = io.BytesIO()
        Image.new("RGB", (8, 8), color).save(output, format="PNG", compress_level=compression)
        data_url = "data:image/png;base64," + base64.b64encode(output.getvalue()).decode()
        request = httpx.Request(
            "POST",
            "http://synthetic.invalid/v1/chat/completions",
            json={
                "model": model,
                "messages": [
                    {
                        "role": role,
                        "content": [
                            {"type": "text", "text": text},
                            {"type": "image_url", "image_url": {"url": data_url, "detail": detail}},
                        ],
                    }
                ],
            },
        )
        return request_key(request, compare_openai_png_pixels=True)

    assert key() == key(9)
    assert all(
        key() != key(**changes)
        for changes in (
            {"color": "blue"},
            {"role": "system"},
            {"model": "other"},
            {"text": "other"},
            {"detail": "high"},
        )
    )
