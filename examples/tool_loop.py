#!/usr/bin/env python3
"""Minimal tool-call ↔ tool-result loop via LiteLLM + cursor provider."""

from __future__ import annotations

import json

from litellm import completion

from litellm_cursor import register

register()

tools = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Get weather for a city",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        },
    }
]

messages: list[dict] = [
    {"role": "user", "content": "What is the weather in Paris? Use the tool."}
]

resp = completion(model="cursor/auto", messages=messages, tools=tools)
msg = resp.choices[0].message
messages.append(msg.model_dump() if hasattr(msg, "model_dump") else dict(msg))  # type: ignore[arg-type]

tool_calls = getattr(msg, "tool_calls", None) or []
for tc in tool_calls:
    fn = tc["function"] if isinstance(tc, dict) else tc.function
    name = fn["name"] if isinstance(fn, dict) else fn.name
    args_raw = fn["arguments"] if isinstance(fn, dict) else fn.arguments
    args = json.loads(args_raw or "{}")
    result = {"city": args.get("city"), "forecast": "sunny", "temp_c": 22}
    messages.append(
        {
            "role": "tool",
            "tool_call_id": tc["id"] if isinstance(tc, dict) else tc.id,
            "content": json.dumps(result),
        }
    )

final = completion(model="cursor/auto", messages=messages, tools=tools)
print(final.choices[0].message.content)
