"""LiteLLM CustomLLM provider for Cursor subscription seats."""

from __future__ import annotations

import time
import uuid
from typing import Any, AsyncIterator, Iterator, Optional, Union

import httpx
from litellm import CustomLLM
from litellm.types.utils import GenericStreamingChunk, ModelResponse

from litellm_cursor.bridge_client import BridgeClient, BridgeError
from litellm_cursor.models import strip_provider_prefix, validate_model


def _messages_to_openai(messages: list[Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for msg in messages:
        if isinstance(msg, dict):
            item = dict(msg)
        else:
            item = {
                "role": getattr(msg, "role", "user"),
                "content": getattr(msg, "content", None),
            }
            for attr in ("tool_calls", "tool_call_id", "name"):
                val = getattr(msg, attr, None)
                if val is not None:
                    item[attr] = val
        out.append(item)
    return out


def _build_request_body(
    model: str,
    messages: list[Any],
    optional_params: Optional[dict[str, Any]],
    *,
    stream: bool,
) -> dict[str, Any]:
    mid = strip_provider_prefix(model)
    # auto is never unknown; other ids validated softly (cache may be empty offline)
    try:
        validate_model(mid)
    except Exception:
        # Still allow pass-through; bridge/Cursor will reject truly bad ids.
        if mid not in ("auto", "default"):
            pass
    body: dict[str, Any] = {
        "model": mid,
        "messages": _messages_to_openai(messages),
        "stream": stream,
    }
    params = optional_params or {}
    for key in (
        "tools",
        "tool_choice",
        "temperature",
        "max_tokens",
        "top_p",
        "stop",
        "user",
    ):
        if key in params and params[key] is not None:
            body[key] = params[key]
    return body


def _apply_subscription_cost(model_response: ModelResponse) -> None:
    hidden = getattr(model_response, "_hidden_params", None) or {}
    if not isinstance(hidden, dict):
        hidden = {}
    hidden["response_cost"] = 0.0
    hidden["additional_headers"] = {
        **(hidden.get("additional_headers") or {}),
        "x-litellm-response-cost": "0",
        "x-litellm-cursor": "subscription",
    }
    model_response._hidden_params = hidden  # type: ignore[attr-defined]


def _fill_model_response(
    model_response: ModelResponse,
    data: dict[str, Any],
    *,
    model: str,
) -> ModelResponse:
    choice = (data.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    usage = data.get("usage") or {}

    model_response.id = data.get("id") or f"chatcmpl-{uuid.uuid4().hex[:24]}"
    model_response.created = int(data.get("created") or time.time())
    model_response.model = model if model.startswith("cursor/") else f"cursor/{model}"

    mr_choice = model_response.choices[0]  # type: ignore[index]
    mr_choice.finish_reason = choice.get("finish_reason") or "stop"
    mr_choice.message.content = message.get("content")  # type: ignore[union-attr]
    tool_calls = message.get("tool_calls")
    if tool_calls:
        mr_choice.message.tool_calls = tool_calls  # type: ignore[union-attr]

    if hasattr(model_response, "usage") and model_response.usage is not None:
        model_response.usage.prompt_tokens = usage.get("prompt_tokens") or 0  # type: ignore[union-attr]
        model_response.usage.completion_tokens = usage.get("completion_tokens") or 0  # type: ignore[union-attr]
        model_response.usage.total_tokens = usage.get("total_tokens") or 0  # type: ignore[union-attr]

    _apply_subscription_cost(model_response)
    return model_response


def _chunk_from_sse(
    event: dict[str, Any],
    *,
    index: int = 0,
) -> GenericStreamingChunk:
    choices = event.get("choices") or []
    delta: dict[str, Any] = {}
    finish_reason: Optional[str] = None
    if choices:
        choice = choices[0] or {}
        delta = choice.get("delta") or {}
        finish_reason = choice.get("finish_reason")

    text = delta.get("content") or ""
    tool_use = None
    tool_calls = delta.get("tool_calls")
    if tool_calls:
        # LiteLLM GenericStreamingChunk uses tool_use for tool deltas
        tc = tool_calls[0]
        tool_use = {
            "id": tc.get("id"),
            "type": "function",
            "function": tc.get("function") or {},
            "index": tc.get("index", 0),
        }

    usage = event.get("usage")
    usage_dict = None
    if usage:
        usage_dict = {
            "completion_tokens": usage.get("completion_tokens") or 0,
            "prompt_tokens": usage.get("prompt_tokens") or 0,
            "total_tokens": usage.get("total_tokens") or 0,
        }

    is_finished = finish_reason is not None
    chunk: GenericStreamingChunk = {
        "finish_reason": finish_reason or "",
        "index": index,
        "is_finished": is_finished,
        "text": text or "",
        "tool_use": tool_use,
        "usage": usage_dict,  # type: ignore[typeddict-item]
    }
    return chunk


class CursorLLM(CustomLLM):
    """CustomLLM that talks to the local Cursor bridge."""

    def __init__(self, bridge_client: Optional[BridgeClient] = None) -> None:
        super().__init__()
        self.bridge = bridge_client or BridgeClient()

    def completion(
        self,
        model: str,
        messages: list,
        api_base: str,
        custom_prompt_dict: dict,
        model_response: ModelResponse,
        print_verbose,
        encoding,
        api_key,
        logging_obj,
        optional_params: dict,
        acompletion=None,
        litellm_params=None,
        logger_fn=None,
        headers={},
        timeout: float | httpx.Timeout | None = None,
        client=None,
    ) -> ModelResponse:
        if timeout is not None:
            self.bridge.timeout = (
                timeout
                if isinstance(timeout, httpx.Timeout)
                else httpx.Timeout(timeout)
            )
        body = _build_request_body(model, messages, optional_params, stream=False)
        try:
            data = self.bridge.chat_completion(body)
        except BridgeError as exc:
            raise BridgeError(str(exc)) from exc
        return _fill_model_response(model_response, data, model=model)

    async def acompletion(
        self,
        model: str,
        messages: list,
        api_base: str,
        custom_prompt_dict: dict,
        model_response: ModelResponse,
        print_verbose,
        encoding,
        api_key,
        logging_obj,
        optional_params: dict,
        acompletion=None,
        litellm_params=None,
        logger_fn=None,
        headers={},
        timeout: float | httpx.Timeout | None = None,
        client=None,
    ) -> ModelResponse:
        if timeout is not None:
            self.bridge.timeout = (
                timeout
                if isinstance(timeout, httpx.Timeout)
                else httpx.Timeout(timeout)
            )
        body = _build_request_body(model, messages, optional_params, stream=False)
        data = await self.bridge.achat_completion(body)
        return _fill_model_response(model_response, data, model=model)

    def streaming(
        self,
        model: str,
        messages: list,
        api_base: str,
        custom_prompt_dict: dict,
        model_response: ModelResponse,
        print_verbose,
        encoding,
        api_key,
        logging_obj,
        optional_params: dict,
        acompletion=None,
        litellm_params=None,
        logger_fn=None,
        headers={},
        timeout: float | httpx.Timeout | None = None,
        client=None,
    ) -> Iterator[GenericStreamingChunk]:
        if timeout is not None:
            self.bridge.timeout = (
                timeout
                if isinstance(timeout, httpx.Timeout)
                else httpx.Timeout(timeout)
            )
        body = _build_request_body(model, messages, optional_params, stream=True)
        for event in self.bridge.stream_chat_completion(body):
            yield _chunk_from_sse(event)

    async def astreaming(
        self,
        model: str,
        messages: list,
        api_base: str,
        custom_prompt_dict: dict,
        model_response: ModelResponse,
        print_verbose,
        encoding,
        api_key,
        logging_obj,
        optional_params: dict,
        acompletion=None,
        litellm_params=None,
        logger_fn=None,
        headers={},
        timeout: float | httpx.Timeout | None = None,
        client=None,
    ) -> AsyncIterator[GenericStreamingChunk]:
        if timeout is not None:
            self.bridge.timeout = (
                timeout
                if isinstance(timeout, httpx.Timeout)
                else httpx.Timeout(timeout)
            )
        body = _build_request_body(model, messages, optional_params, stream=True)
        async for event in self.bridge.astream_chat_completion(body):
            yield _chunk_from_sse(event)


# Singleton used by register() / proxy custom_handler import path
cursor_llm = CursorLLM()
