from __future__ import annotations

import json

import httpx
import pytest

from litellm_cursor.bridge_client import (
    BridgeAuthError,
    BridgeClient,
    BridgeError,
    iter_sse_json,
    openai_completion_to_model_response_dict,
)


class _FakeStreamResp:
    def __init__(self, lines: list[str], status_code: int = 200):
        self._lines = lines
        self.status_code = status_code
        self.text = ""

    def iter_lines(self):
        yield from self._lines

    def json(self):
        return {}


def test_openai_completion_parse():
    data = {
        "id": "chatcmpl-1",
        "choices": [
            {
                "message": {"role": "assistant", "content": "hi"},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
    }
    out = openai_completion_to_model_response_dict(data, model="cursor/auto")
    assert out["choices"][0]["message"]["content"] == "hi"
    assert out["_hidden_params"]["response_cost"] == 0.0


def test_sse_parser():
    lines = [
        'data: {"choices":[{"delta":{"content":"a"},"finish_reason":null}]}',
        "data: [DONE]",
    ]
    resp = _FakeStreamResp(lines)
    chunks = list(iter_sse_json(resp))  # type: ignore[arg-type]
    assert chunks[0]["choices"][0]["delta"]["content"] == "a"


def test_health_fail_raises_clear_error():
    client = BridgeClient(base_url="http://127.0.0.1:59999", auto_start=False)
    with pytest.raises(BridgeError) as ei:
        client.ensure_bridge()
    assert "litellm-cursor serve" in str(ei.value)


def test_chat_completion_mock(monkeypatch):
    client = BridgeClient(base_url="http://127.0.0.1:8765", auto_start=False)
    monkeypatch.setattr(client, "ensure_bridge", lambda: None)

    payload = {
        "id": "chatcmpl-x",
        "choices": [
            {
                "message": {"role": "assistant", "content": "pong"},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
    }

    class FakeResp:
        status_code = 200
        text = json.dumps(payload)

        def json(self):
            return payload

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, json=None):
            assert url.endswith("/v1/chat/completions")
            assert json["model"] == "auto"
            return FakeResp()

        def get(self, *a, **k):
            return FakeResp()

    monkeypatch.setattr(httpx, "Client", FakeClient)
    data = client.chat_completion(
        {"model": "auto", "messages": [{"role": "user", "content": "hi"}]}
    )
    assert data["choices"][0]["message"]["content"] == "pong"


def test_auth_error_mapping(monkeypatch):
    client = BridgeClient(base_url="http://127.0.0.1:8765", auto_start=False)
    monkeypatch.setattr(client, "ensure_bridge", lambda: None)
    # Refresh runs once after the first 401; still fail clearly on the retry.
    monkeypatch.setattr(client, "_refresh_auth_once", lambda: None)

    class FakeResp:
        status_code = 401
        text = "re-login required"

        def json(self):
            return {"error": {"message": "re-login required"}}

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def close(self):
            return None

        def post(self, *a, **k):
            return FakeResp()

        def get(self, *a, **k):
            return FakeResp()

    monkeypatch.setattr(httpx, "Client", FakeClient)
    with pytest.raises(BridgeAuthError) as ei:
        client.chat_completion({"model": "auto", "messages": []})
    assert "re-login" in str(ei.value).lower()
