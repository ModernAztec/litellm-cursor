from __future__ import annotations

import os
import time

import httpx
import pytest
from litellm import completion

from litellm_cursor import register
from litellm_cursor.auth import load_credentials, resolve_access_token
from litellm_cursor.bridge_client import BridgeClient, default_bridge_url
from litellm_cursor.models import get_catalog, list_litellm_model_ids

pytestmark = pytest.mark.live


def _require_creds() -> None:
    if load_credentials() is None and not (
        os.environ.get("LITELLM_CURSOR_API_KEY") or os.environ.get("CURSOR_API_KEY")
    ):
        pytest.skip("no credentials for live test")


def _wait_for_bridge(timeout_s: float = 30.0) -> BridgeClient:
    client = BridgeClient(auto_start=True)
    deadline = time.monotonic() + timeout_s
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        try:
            client.ensure_bridge()
            if client.health_check():
                return client
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            time.sleep(0.5)
    raise AssertionError(f"bridge not healthy at {default_bridge_url()}: {last_err}")


def test_live_resolve_access_token():
    _require_creds()
    token = resolve_access_token()
    assert isinstance(token, str) and len(token) > 10


def test_live_bridge_health_and_models():
    _require_creds()
    client = _wait_for_bridge()
    assert client.health_check() is True

    with httpx.Client(timeout=30.0) as http:
        resp = http.get(f"{client.base_url}/v1/models")
        assert resp.status_code == 200
        data = resp.json()
        ids = {m["id"] for m in data.get("data", [])}
        assert "auto" in ids

    catalog = get_catalog(refresh=True, bridge_url=client.base_url)
    litellm_ids = list_litellm_model_ids(catalog)
    assert "cursor/auto" in litellm_ids


def test_live_sync_completion():
    _require_creds()
    _wait_for_bridge()
    register()

    resp = completion(
        model="cursor/auto",
        messages=[
            {
                "role": "user",
                "content": "Reply with exactly the single word: pong",
            }
        ],
        timeout=180,
    )
    text = (resp.choices[0].message.content or "").strip().lower()
    assert "pong" in text


def test_live_stream_completion():
    _require_creds()
    _wait_for_bridge()
    register()

    stream = completion(
        model="cursor/auto",
        messages=[
            {
                "role": "user",
                "content": "Reply with exactly the single word: pong",
            }
        ],
        stream=True,
        timeout=180,
    )
    parts: list[str] = []
    for chunk in stream:
        delta = chunk.choices[0].delta
        content = getattr(delta, "content", None)
        if content:
            parts.append(content)
    text = "".join(parts).strip().lower()
    assert "pong" in text


def test_live_tool_round_trip():
    _require_creds()
    _wait_for_bridge()
    register()

    tools = [
        {
            "type": "function",
            "function": {
                "name": "get_weather",
                "description": "Get the weather for a city",
                "parameters": {
                    "type": "object",
                    "properties": {"city": {"type": "string"}},
                    "required": ["city"],
                },
            },
        }
    ]
    messages: list[dict] = [
        {
            "role": "user",
            "content": (
                "Call get_weather for city Paris. Do not answer without the tool."
            ),
        }
    ]

    first = completion(
        model="cursor/auto",
        messages=messages,
        tools=tools,
        timeout=180,
    )
    msg = first.choices[0].message
    tool_calls = getattr(msg, "tool_calls", None) or []
    assert tool_calls, f"expected tool_calls, got content={msg.content!r}"

    # Append assistant + tool result
    if hasattr(msg, "model_dump"):
        messages.append(msg.model_dump())
    else:
        messages.append(
            {
                "role": "assistant",
                "content": msg.content,
                "tool_calls": [
                    tc.model_dump() if hasattr(tc, "model_dump") else tc
                    for tc in tool_calls
                ],
            }
        )

    for tc in tool_calls:
        tc_id = tc["id"] if isinstance(tc, dict) else tc.id
        messages.append(
            {
                "role": "tool",
                "tool_call_id": tc_id,
                "content": '{"city":"Paris","forecast":"sunny","temp_c":22}',
            }
        )

    final = completion(
        model="cursor/auto",
        messages=messages,
        tools=tools,
        timeout=180,
    )
    text = (final.choices[0].message.content or "").lower()
    assert text, "expected final assistant text after tool result"
    assert "paris" in text or "sun" in text or "22" in text
