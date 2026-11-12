from __future__ import annotations

import json

import httpx
import pytest

from litellm_cursor.auth import AuthError, refresh_credentials, store_tokens
from litellm_cursor.bridge_client import BridgeAuthError, BridgeClient, BridgeError


def test_timeout_fires(monkeypatch):
    client = BridgeClient(base_url="http://127.0.0.1:8765", auto_start=False)
    monkeypatch.setattr(client, "ensure_bridge", lambda: None)

    class CM:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, *a, **k):
            raise httpx.ReadTimeout("hung", request=httpx.Request("POST", "http://x"))

        def get(self, *a, **k):
            raise httpx.ReadTimeout("hung", request=httpx.Request("GET", "http://x"))

    monkeypatch.setattr(httpx, "Client", CM)
    with pytest.raises(BridgeError) as ei:
        client.chat_completion({"model": "auto", "messages": []})
    assert "timed out" in str(ei.value).lower()


def test_auth_refresh_then_retry(monkeypatch):
    """Mid-request 401 → refresh credentials once → retry Run once → success."""
    client = BridgeClient(base_url="http://127.0.0.1:8765", auto_start=False)
    monkeypatch.setattr(client, "ensure_bridge", lambda: None)

    posts = {"n": 0}
    refreshes = {"n": 0}
    ok_payload = {
        "id": "chatcmpl-retry",
        "choices": [
            {
                "message": {"role": "assistant", "content": "recovered"},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
    }

    class FakeResp:
        def __init__(self, status_code: int, payload):
            self.status_code = status_code
            self._payload = payload
            self.text = json.dumps(payload) if isinstance(payload, dict) else str(payload)

        def json(self):
            return self._payload

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, *a, **k):
            posts["n"] += 1
            if posts["n"] == 1:
                return FakeResp(
                    401,
                    {"error": {"message": "session expired / auth failed"}},
                )
            return FakeResp(200, ok_payload)

        def get(self, *a, **k):
            return FakeResp(200, {"status": "ok"})

    def fake_refresh():
        refreshes["n"] += 1

    monkeypatch.setattr(httpx, "Client", FakeClient)
    monkeypatch.setattr(client, "_refresh_auth_once", fake_refresh)

    data = client.chat_completion(
        {"model": "auto", "messages": [{"role": "user", "content": "hi"}]}
    )
    assert posts["n"] == 2
    assert refreshes["n"] == 1
    assert data["choices"][0]["message"]["content"] == "recovered"


def test_auth_refresh_then_retry_still_fails(monkeypatch):
    """Second auth failure after one refresh surfaces BridgeAuthError clearly."""
    client = BridgeClient(base_url="http://127.0.0.1:8765", auto_start=False)
    monkeypatch.setattr(client, "ensure_bridge", lambda: None)
    refreshes = {"n": 0}

    class FakeResp:
        status_code = 401
        text = "still unauthorized"

        def json(self):
            return {"error": {"message": "still unauthorized"}}

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, *a, **k):
            return FakeResp()

        def get(self, *a, **k):
            return FakeResp()

    monkeypatch.setattr(httpx, "Client", FakeClient)
    monkeypatch.setattr(
        client, "_refresh_auth_once", lambda: refreshes.__setitem__("n", refreshes["n"] + 1)
    )

    with pytest.raises(BridgeAuthError) as ei:
        client.chat_completion({"model": "auto", "messages": []})
    assert refreshes["n"] == 1
    assert "unauthorized" in str(ei.value).lower() or "auth" in str(ei.value).lower()


def test_refresh_credentials_revoked(tmp_path):
    store_tokens("old", "refresh-token", expires=0, config_dir=tmp_path)
    client = httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(401, text="x", request=r))
    )
    with pytest.raises(AuthError):
        refresh_credentials(config_dir=tmp_path, http_client=client)


def test_bridge_restart_once(monkeypatch):
    client = BridgeClient(base_url="http://127.0.0.1:8765", auto_start=True)
    starts = {"n": 0}

    monkeypatch.setattr(client, "health_check", lambda: False)
    monkeypatch.setattr(
        client,
        "_start_bridge_process",
        lambda: starts.__setitem__("n", starts["n"] + 1),
    )

    with pytest.raises(BridgeError):
        client.ensure_bridge()
    assert starts["n"] == 1

    with pytest.raises(BridgeError) as ei:
        client.recover_once()
    assert starts["n"] == 2
    assert "serve" in str(ei.value).lower() or "restart" in str(ei.value).lower()

    with pytest.raises(BridgeError):
        client.recover_once()  # second recover should refuse another restart budget
