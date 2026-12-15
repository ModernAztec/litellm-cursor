"""litellm-cursor: Cursor subscription seat as a LiteLLM CustomLLM provider."""

from __future__ import annotations

__version__ = "0.2.0"

from litellm_cursor.register import register

__all__ = ["__version__", "register"]
