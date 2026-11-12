from __future__ import annotations

import litellm

from litellm_cursor.register import PROVIDER_NAME, is_registered, register
from litellm_cursor.provider import CursorLLM


def test_register_idempotent():
    litellm.custom_provider_map = []
    a = register()
    b = register()
    assert is_registered()
    cursor_entries = [e for e in litellm.custom_provider_map if e["provider"] == PROVIDER_NAME]
    assert len(cursor_entries) == 1
    assert a[-1]["provider"] == PROVIDER_NAME
    assert b[-1]["custom_handler"] is cursor_entries[0]["custom_handler"]


def test_example_yaml_import_path():
    # matches examples/litellm_proxy_config.yaml
    from litellm_cursor.provider import cursor_llm

    assert isinstance(cursor_llm, CursorLLM)
