from __future__ import annotations

import json
from typing import Any, Iterator
from unittest.mock import MagicMock

import pytest
from litellm.types.utils import ModelResponse

from litellm_cursor.bridge_client import BridgeClient
from litellm_cursor.models import strip_provider_prefix
from litellm_cursor.provider import CursorLLM, _chunk_from_sse, _fill_model_response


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
