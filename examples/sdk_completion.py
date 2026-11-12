#!/usr/bin/env python3
"""Smoke: litellm.completion against cursor/auto (bridge must be up)."""

from __future__ import annotations

from litellm import completion

from litellm_cursor import register

register()

resp = completion(
    model="cursor/auto",
    messages=[{"role": "user", "content": "Reply with exactly: pong"}],
)
print(resp.choices[0].message.content)
