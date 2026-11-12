from __future__ import annotations

import json
from typing import Any, Iterator
from unittest.mock import MagicMock

import httpx
import pytest
from litellm.types.utils import ModelResponse

from litellm_cursor.bridge_client import BridgeClient
from litellm_cursor.models import UnknownModelError, parse_available_models, strip_provider_prefix
from litellm_cursor.provider import (
    CursorLLM,
    _build_request_body,
    _chunk_from_sse,
    _fill_model_response,
)


def test_prefix_normalization():
    assert strip_provider_prefix("cursor/auto") == "auto"
    assert strip_provider_prefix("auto") == "auto"


def test_fill_model_response_cost_zero():
    mr = ModelResponse()
    data = {
        "id": "chatcmpl-1",
        "created": 1,
        "choices": [
            {
                "message": {"role": "assistant", "content": "hi", "tool_calls": None},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
    }
    out = _fill_model_response(mr, data, model="cursor/auto")
    assert out.choices[0].message.content == "hi"
    assert out._hidden_params["response_cost"] == 0.0


def test_stream_chunk_text_and_tools():
    text_chunk = _chunk_from_sse(
        {"choices": [{"delta": {"content": "he"}, "finish_reason": None}]}
    )
    assert text_chunk["text"] == "he"
    assert text_chunk["is_finished"] is False

    tool_chunk = _chunk_from_sse(
        {
            "choices": [
                {
                    "delta": {
                        "tool_calls": [
                            {
                                "index": 0,
                                "id": "call_1",
                                "type": "function",
                                "function": {"name": "fn", "arguments": "{}"},
                            }
                        ]
                    },
                    "finish_reason": "tool_calls",
                }
            ]
        }
    )
    assert tool_chunk["tool_use"]["id"] == "call_1"
    assert tool_chunk["is_finished"] is True


def test_completion_uses_bridge(monkeypatch):
    bridge = BridgeClient(auto_start=False)
    monkeypatch.setattr(
        bridge,
        "chat_completion",
        lambda body: {
            "id": "chatcmpl-x",
            "created": 1,
            "choices": [
                {
                    "message": {"role": "assistant", "content": "ok"},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        },
    )
    llm = CursorLLM(bridge_client=bridge)
    mr = ModelResponse()
    out = llm.completion(
        model="cursor/auto",
        messages=[{"role": "user", "content": "hi"}],
        api_base="",
        custom_prompt_dict={},
        model_response=mr,
        print_verbose=lambda *a, **k: None,
        encoding=None,
        api_key=None,
        logging_obj=MagicMock(),
        optional_params={},
    )
    assert out.choices[0].message.content == "ok"


def test_streaming_uses_bridge(monkeypatch):
    bridge = BridgeClient(auto_start=False)

    def fake_stream(body: dict[str, Any]) -> Iterator[dict[str, Any]]:
        yield {"choices": [{"delta": {"content": "a"}, "finish_reason": None}]}
        yield {"choices": [{"delta": {}, "finish_reason": "stop"}]}

    monkeypatch.setattr(bridge, "stream_chat_completion", fake_stream)
    llm = CursorLLM(bridge_client=bridge)
    chunks = list(
        llm.streaming(
            model="cursor/auto",
            messages=[{"role": "user", "content": "hi"}],
            api_base="",
            custom_prompt_dict={},
            model_response=ModelResponse(),
            print_verbose=lambda *a, **k: None,
            encoding=None,
            api_key=None,
            logging_obj=MagicMock(),
            optional_params={},
        )
    )
    assert chunks[0]["text"] == "a"
    assert chunks[-1]["is_finished"] is True


def test_unknown_model_fails_early(monkeypatch):
    monkeypatch.setattr(
        "litellm_cursor.models.get_catalog",
        lambda **k: parse_available_models([{"id": "composer-1", "name": "C"}]),
    )
    with pytest.raises(UnknownModelError) as ei:
        _build_request_body(
            "cursor/totally-unknown-model",
            [{"role": "user", "content": "hi"}],
            {},
            stream=False,
        )
    assert "litellm-cursor models" in str(ei.value)


@pytest.mark.asyncio
async def test_acompletion_uses_bridge(monkeypatch):
    bridge = BridgeClient(auto_start=False)

    async def fake_achat(body):
        return {
            "id": "chatcmpl-async",
            "created": 1,
            "choices": [
                {
                    "message": {"role": "assistant", "content": "async-ok"},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        }

    monkeypatch.setattr(bridge, "achat_completion", fake_achat)
    llm = CursorLLM(bridge_client=bridge)
    out = await llm.acompletion(
        model="cursor/auto",
        messages=[{"role": "user", "content": "hi"}],
        api_base="",
        custom_prompt_dict={},
        model_response=ModelResponse(),
        print_verbose=lambda *a, **k: None,
        encoding=None,
        api_key=None,
        logging_obj=MagicMock(),
        optional_params={},
    )
    assert out.choices[0].message.content == "async-ok"


@pytest.mark.asyncio
async def test_achat_completion_auth_refresh_then_retry(monkeypatch):
    client = BridgeClient(base_url="http://127.0.0.1:8765", auto_start=False)

    async def always_healthy():
        return True

    monkeypatch.setattr(client, "ahealth_check", always_healthy)

    posts = {"n": 0}
    refreshes = {"n": 0}
    ok_payload = {
        "id": "chatcmpl-async-retry",
        "choices": [
            {
                "message": {"role": "assistant", "content": "async-recovered"},
                "finish_reason": "stop",
            }
        ],
        "usage": {},
    }

    class FakeResp:
        def __init__(self, status_code: int, payload):
            self.status_code = status_code
            self._payload = payload
            self.text = json.dumps(payload)

        def json(self):
            return self._payload

    class FakeAsyncClient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, *a, **k):
            posts["n"] += 1
            if posts["n"] == 1:
                return FakeResp(
                    401, {"error": {"message": "auth token expired"}}
                )
            return FakeResp(200, ok_payload)

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)
    monkeypatch.setattr(
        client, "_refresh_auth_once", lambda: refreshes.__setitem__("n", refreshes["n"] + 1)
    )

    data = await client.achat_completion(
        {"model": "auto", "messages": [{"role": "user", "content": "hi"}]}
    )
    assert posts["n"] == 2
    assert refreshes["n"] == 1
    assert data["choices"][0]["message"]["content"] == "async-recovered"


def test_tools_passthrough(monkeypatch):
    bridge = BridgeClient(auto_start=False)
    seen: dict[str, Any] = {}

    def capture(body):
        seen.update(body)
        return {
            "id": "1",
            "created": 1,
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call_1",
                                "type": "function",
                                "function": {"name": "get_weather", "arguments": "{}"},
                            }
                        ],
                    },
                    "finish_reason": "tool_calls",
                }
            ],
            "usage": {},
        }

    monkeypatch.setattr(bridge, "chat_completion", capture)
    llm = CursorLLM(bridge_client=bridge)
    tools = [{"type": "function", "function": {"name": "get_weather", "parameters": {}}}]
    out = llm.completion(
        model="cursor/auto",
        messages=[{"role": "user", "content": "weather?"}],
        api_base="",
        custom_prompt_dict={},
        model_response=ModelResponse(),
        print_verbose=lambda *a, **k: None,
        encoding=None,
        api_key=None,
        logging_obj=MagicMock(),
        optional_params={"tools": tools},
    )
    assert seen["tools"] == tools
    assert out.choices[0].message.tool_calls[0]["function"]["name"] == "get_weather"
