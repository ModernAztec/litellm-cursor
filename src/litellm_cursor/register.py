"""Register the Cursor CustomLLM with LiteLLM."""

from __future__ import annotations

from typing import Any, Optional

import litellm

from litellm_cursor.provider import CursorLLM, cursor_llm

_REGISTERED = False
PROVIDER_NAME = "cursor"


def register(handler: Optional[CursorLLM] = None) -> list[dict[str, Any]]:
    """Register provider ``cursor`` on ``litellm.custom_provider_map``.

    Idempotent: safe to call multiple times.
    """
    global _REGISTERED
    custom_handler = handler or cursor_llm
    existing = list(getattr(litellm, "custom_provider_map", None) or [])
    # Remove prior cursor entries then append once
    filtered = [e for e in existing if e.get("provider") != PROVIDER_NAME]
    filtered.append({"provider": PROVIDER_NAME, "custom_handler": custom_handler})
    litellm.custom_provider_map = filtered
    _REGISTERED = True
    return filtered


def is_registered() -> bool:
    existing = getattr(litellm, "custom_provider_map", None) or []
    return any(e.get("provider") == PROVIDER_NAME for e in existing)
