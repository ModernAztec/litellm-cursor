from __future__ import annotations

"""Python-side fixtures mirroring bridge OpenAI tool shapes (F-07)."""

from litellm_cursor.provider import _chunk_from_sse, _messages_to_openai


def test_tool_result_history_passthrough():
    messages = [
        {"role": "user", "content": "hi"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "get_weather", "arguments": '{"city":"Paris"}'},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "call_1", "content": '{"temp":20}'},
    ]
    out = _messages_to_openai(messages)
    assert out[2]["role"] == "tool"
    assert out[2]["tool_call_id"] == "call_1"
    assert out[1]["tool_calls"][0]["function"]["name"] == "get_weather"


def test_stream_tool_delta_fixture():
    event = {
        "choices": [
            {
                "index": 0,
                "delta": {
                    "tool_calls": [
                        {
                            "index": 0,
                            "id": "call_1",
                            "type": "function",
                            "function": {
                                "name": "get_weather",
                                "arguments": '{"city":"Paris"}',
                            },
                        }
                    ]
                },
                "finish_reason": "tool_calls",
            }
        ]
    }
    chunk = _chunk_from_sse(event)
    assert chunk["tool_use"]["function"]["name"] == "get_weather"
    assert chunk["finish_reason"] == "tool_calls"


def test_nonstream_tool_calls_shape():
    # Documented bridge JSON shape consumed by provider
    data = {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "type": "function",
                            "function": {
                                "name": "get_weather",
                                "arguments": '{"city":"X"}',
                            },
                        }
                    ],
                },
                "finish_reason": "tool_calls",
            }
        ]
    }
    assert data["choices"][0]["finish_reason"] == "tool_calls"
    assert data["choices"][0]["message"]["tool_calls"][0]["id"] == "call_1"
