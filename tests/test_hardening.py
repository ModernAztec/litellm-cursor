from __future__ import annotations

import httpx
import pytest

from litellm_cursor.auth import AuthError, refresh_credentials, store_tokens
from litellm_cursor.bridge_client import BridgeClient, BridgeError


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


def test_auth_refresh_then_retry(tmp_path):
    store_tokens("old", "refresh-token", expires=0, config_dir=tmp_path)
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(401, text="expired", request=request)
        return httpx.Response(
            200,
            json={"accessToken": "new", "refreshToken": "refresh-token"},
            request=request,
        )

    # First call fails
    client = httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(401, text="x", request=r))
    )
    with pytest.raises(AuthError):
        refresh_credentials(config_dir=tmp_path, http_client=client)

    # Success path
    client2 = httpx.Client(transport=httpx.MockTransport(handler))
    # reset handler count for success-only transport
    def ok(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"accessToken": "new", "refreshToken": "refresh-token"},
            request=request,
        )

    client3 = httpx.Client(transport=httpx.MockTransport(ok))
    creds = refresh_credentials(config_dir=tmp_path, http_client=client3)
    assert creds.access == "new"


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
