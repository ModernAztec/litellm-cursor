from __future__ import annotations

import json
import stat
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest

from litellm_cursor import auth


def test_config_dir_env(tmp_path, monkeypatch):
    monkeypatch.setenv("LITELLM_CURSOR_CONFIG_DIR", str(tmp_path / "c"))
    assert auth.get_config_dir() == tmp_path / "c"


def test_store_api_key_mode_0600(tmp_path):
    path = auth.store_api_key("crsr_testkey", config_dir=tmp_path)
    assert path.exists()
    mode = stat.S_IMODE(path.stat().st_mode)
    assert mode == 0o600
    data = json.loads(path.read_text())
    assert data["type"] == "api_key"
    assert data["api_key"] == "crsr_testkey"


def test_reject_empty_and_malformed_keys(tmp_path):
    with pytest.raises(auth.AuthError):
        auth.store_api_key("", config_dir=tmp_path)
    with pytest.raises(auth.AuthError):
        auth.store_api_key("sk-not-cursor", config_dir=tmp_path)


def test_pkce_start_no_network():
    start = auth.start_pkce_login()
    assert start.login_url.startswith("https://cursor.com/loginDeepControl?")
    assert "challenge=" in start.login_url
    assert start.uuid
    assert start.verifier
    assert start.challenge


def test_poll_success(monkeypatch):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 2:
            return httpx.Response(404, request=request)
        return httpx.Response(
            200,
            json={"accessToken": "access", "refreshToken": "refresh"},
            request=request,
        )

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    tokens = auth.poll_pkce_login(
        "uuid",
        "verifier",
        timeout_s=5,
        interval_s=0,
        http_client=client,
        sleep=lambda _s: None,
    )
    assert tokens["accessToken"] == "access"


def test_poll_timeout():
    transport = httpx.MockTransport(lambda r: httpx.Response(404, request=r))
    client = httpx.Client(transport=transport)
    with pytest.raises(auth.AuthTimeoutError):
        auth.poll_pkce_login(
            "u",
            "v",
            timeout_s=0.01,
            interval_s=0,
            http_client=client,
            sleep=lambda _s: None,
        )


def test_refresh_failure_clear_error(tmp_path):
    auth.store_tokens("a", "r", expires=0, config_dir=tmp_path)
    transport = httpx.MockTransport(
        lambda r: httpx.Response(401, text="revoked", request=r)
    )
    client = httpx.Client(transport=transport)
    with pytest.raises(auth.AuthError) as ei:
        auth.refresh_credentials(config_dir=tmp_path, http_client=client)
    assert "re-login" in str(ei.value).lower() or "revoked" in str(ei.value).lower()


def test_clear_credentials(tmp_path):
    auth.store_api_key("crsr_abc", config_dir=tmp_path)
    assert auth.clear_credentials(config_dir=tmp_path) is True
    assert auth.load_credentials(config_dir=tmp_path) is None


def test_cli_login_wrapper_uses_core(tmp_path, monkeypatch):
    from litellm_cursor import auth_cli

    called = {}

    def fake_start():
        return auth.PkceLoginStart(
            login_url="https://example/login",
            uuid="u",
            verifier="v",
            challenge="c",
        )

    def fake_poll(u, v, **kwargs):
        called["poll"] = (u, v)
        return {"accessToken": "A", "refreshToken": "R"}

    monkeypatch.setattr(auth, "start_pkce_login", fake_start)
    monkeypatch.setattr(auth, "poll_pkce_login", fake_poll)
    monkeypatch.setattr(auth_cli.webbrowser, "open", lambda url: True)

    ns = MagicMock(api_key=None, print_url=True, config_dir=tmp_path)
    assert auth_cli.cmd_login(ns) == 0
    assert called["poll"] == ("u", "v")
    creds = auth.load_credentials(config_dir=tmp_path)
    assert creds is not None
    assert creds.access == "A"
