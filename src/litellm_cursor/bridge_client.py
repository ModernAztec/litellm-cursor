"""HTTP client for the local litellm-cursor bridge."""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, AsyncIterator, Iterator, Mapping, Optional, Union

import httpx

logger = logging.getLogger(__name__)

DEFAULT_BRIDGE_URL = "http://127.0.0.1:8765"
DEFAULT_CONNECT_TIMEOUT_S = 5.0
DEFAULT_READ_TIMEOUT_S = 120.0
DEFAULT_HEALTH_POLL_S = 0.25
DEFAULT_START_TIMEOUT_S = 15.0


class BridgeError(RuntimeError):
    """Bridge communication / lifecycle failure."""


class BridgeAuthError(BridgeError):
    """Bridge reported authentication failure."""


def default_bridge_url() -> str:
    return os.environ.get("LITELLM_CURSOR_BRIDGE_URL", DEFAULT_BRIDGE_URL).rstrip("/")


def _timeout(
    timeout: Optional[Union[float, httpx.Timeout]],
) -> httpx.Timeout:
    if isinstance(timeout, httpx.Timeout):
        return timeout
    connect = float(
        os.environ.get("LITELLM_CURSOR_CONNECT_TIMEOUT", DEFAULT_CONNECT_TIMEOUT_S)
    )
    read = float(
        timeout
        if timeout is not None
        else os.environ.get("LITELLM_CURSOR_READ_TIMEOUT", DEFAULT_READ_TIMEOUT_S)
    )
    return httpx.Timeout(connect=connect, read=read, write=read, pool=connect)


def bridge_package_dir() -> Path:
    """Locate vendored bridge/ inside the package, repo checkout, or override."""
    env = os.environ.get("LITELLM_CURSOR_BRIDGE_DIR")
    if env:
        return Path(env).expanduser().resolve()
    here = Path(__file__).resolve()
    candidates = [
        # Wheel / editable: src/litellm_cursor/bridge
        here.parent / "bridge",
        # Legacy repo layout / symlink: <repo>/bridge
        here.parents[2] / "bridge",
        Path.cwd() / "bridge",
    ]
    for c in candidates:
        if (c / "src" / "server.ts").exists() or (c / "package.json").exists():
            return c.resolve()
    return candidates[0]


class BridgeClient:
    def __init__(
        self,
        base_url: Optional[str] = None,
        *,
        timeout: Optional[Union[float, httpx.Timeout]] = None,
        auto_start: bool = True,
    ) -> None:
        self.base_url = (base_url or default_bridge_url()).rstrip("/")
        self.timeout = _timeout(timeout)
        self.auto_start = auto_start
        self._proc: Optional[subprocess.Popen[Any]] = None
        self._restart_attempted = False

    def health_check(self) -> bool:
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(f"{self.base_url}/health")
                return resp.status_code == 200
        except httpx.HTTPError:
            return False

    async def ahealth_check(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(f"{self.base_url}/health")
                return resp.status_code == 200
        except httpx.HTTPError:
            return False

    def ensure_bridge(self) -> None:
        if self.health_check():
            return
        if not self.auto_start:
            raise BridgeError(
                f"Bridge not healthy at {self.base_url}. Run `litellm-cursor serve`."
            )
        self._start_bridge_process()
        deadline = time.monotonic() + DEFAULT_START_TIMEOUT_S
        while time.monotonic() < deadline:
            if self.health_check():
                return
            time.sleep(DEFAULT_HEALTH_POLL_S)
        raise BridgeError(
            f"Bridge failed to become healthy at {self.base_url} within "
            f"{DEFAULT_START_TIMEOUT_S}s. Run `litellm-cursor serve` and check credentials."
        )

    def recover_once(self) -> None:
        """On unexpected disconnect: restart bridge at most once per client."""
        if self._restart_attempted:
            raise BridgeError(
                f"Bridge still unhealthy at {self.base_url} after one restart. "
                "Run `litellm-cursor serve` manually."
            )
        self._restart_attempted = True
        self._stop_owned_process()
        self._start_bridge_process()
        deadline = time.monotonic() + DEFAULT_START_TIMEOUT_S
        while time.monotonic() < deadline:
            if self.health_check():
                return
            time.sleep(DEFAULT_HEALTH_POLL_S)
        raise BridgeError(
            f"Bridge restart failed for {self.base_url}. Run `litellm-cursor serve`."
        )

    def _stop_owned_process(self) -> None:
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None

    def _start_bridge_process(self) -> None:
        bridge_dir = bridge_package_dir()
        port = 8765
        try:
            from urllib.parse import urlparse

            parsed = urlparse(self.base_url)
            if parsed.port:
                port = parsed.port
        except Exception:
            pass

        bun = shutil.which("bun") or str(Path.home() / ".bun" / "bin" / "bun")
        server = bridge_dir / "src" / "server.ts"
        if Path(bun).exists() and server.exists():
            cmd = [bun, "run", str(server), "--port", str(port)]
            cwd = str(bridge_dir)
        else:
            litellm_cursor = shutil.which("litellm-cursor")
            if not litellm_cursor:
                raise BridgeError(
                    "Cannot auto-start bridge: bun/server.ts not found and "
                    "`litellm-cursor` not on PATH. Run `litellm-cursor serve`."
                )
            cmd = [litellm_cursor, "serve", "--port", str(port)]
            cwd = None

        logger.info("Starting Cursor bridge: %s", " ".join(cmd))
        self._proc = subprocess.Popen(
            cmd,
            cwd=cwd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )

    def _raise_for_bridge_response(self, resp: httpx.Response) -> None:
        if resp.status_code < 400:
            return
        try:
            payload = resp.json()
            message = (
                payload.get("error", {}).get("message")
                if isinstance(payload, dict)
                else None
            ) or resp.text
        except Exception:
            message = resp.text
        if resp.status_code in (401, 403) or "auth" in (message or "").lower():
            raise BridgeAuthError(message or f"HTTP {resp.status_code}")
        raise BridgeError(message or f"HTTP {resp.status_code}")

    def _refresh_auth_once(self) -> None:
        """Refresh Cursor credentials once after a mid-request auth failure."""
        from litellm_cursor.auth import AuthError, refresh_credentials

        try:
            refresh_credentials()
        except AuthError as exc:
            raise BridgeAuthError(
                f"{exc}. Re-login with `litellm-cursor login`."
            ) from exc

    def _post_chat_once(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.base_url}/v1/chat/completions",
                json=payload,
            )
            if resp.status_code >= 500 and not self.health_check():
                self.recover_once()
                resp = client.post(
                    f"{self.base_url}/v1/chat/completions",
                    json=payload,
                )
            self._raise_for_bridge_response(resp)
            return resp.json()

    async def _apost_chat_once(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(
                f"{self.base_url}/v1/chat/completions",
                json=payload,
            )
            if resp.status_code >= 500 and not await self.ahealth_check():
                self.recover_once()
                resp = await client.post(
                    f"{self.base_url}/v1/chat/completions",
                    json=payload,
                )
            self._raise_for_bridge_response(resp)
            return resp.json()

    def chat_completion(
        self,
        body: Mapping[str, Any],
        *,
        stream: bool = False,
    ) -> dict[str, Any]:
        self.ensure_bridge()
        payload = dict(body)
        payload["stream"] = False
        auth_retried = False
        while True:
            try:
                return self._post_chat_once(payload)
            except BridgeAuthError:
                if auth_retried:
                    raise
                auth_retried = True
                self._refresh_auth_once()
            except httpx.TimeoutException as exc:
                raise BridgeError(
                    f"Bridge request timed out talking to {self.base_url}: {exc}"
                ) from exc
            except httpx.HTTPError as exc:
                if not self.health_check():
                    try:
                        self.recover_once()
                        return self._post_chat_once(payload)
                    except BridgeError:
                        raise
                raise BridgeError(f"Bridge request failed: {exc}") from exc

    async def achat_completion(self, body: Mapping[str, Any]) -> dict[str, Any]:
        if not await self.ahealth_check():
            # sync ensure is fine for subprocess start
            self.ensure_bridge()
        payload = dict(body)
        payload["stream"] = False
        auth_retried = False
        while True:
            try:
                return await self._apost_chat_once(payload)
            except BridgeAuthError:
                if auth_retried:
                    raise
                auth_retried = True
                self._refresh_auth_once()
            except httpx.TimeoutException as exc:
                raise BridgeError(
                    f"Bridge request timed out talking to {self.base_url}: {exc}"
                ) from exc
            except httpx.HTTPError as exc:
                if not await self.ahealth_check():
                    try:
                        self.recover_once()
                        return await self._apost_chat_once(payload)
                    except BridgeError:
                        raise
                raise BridgeError(f"Bridge request failed: {exc}") from exc

    def stream_chat_completion(
        self, body: Mapping[str, Any]
    ) -> Iterator[dict[str, Any]]:
        self.ensure_bridge()
        payload = dict(body)
        payload["stream"] = True
        auth_retried = False
        while True:
            try:
                with httpx.Client(timeout=self.timeout) as client:
                    with client.stream(
                        "POST",
                        f"{self.base_url}/v1/chat/completions",
                        json=payload,
                    ) as resp:
                        self._raise_for_bridge_response(resp)
                        yield from iter_sse_json(resp)
                return
            except BridgeAuthError:
                if auth_retried:
                    raise
                auth_retried = True
                self._refresh_auth_once()
            except httpx.TimeoutException as exc:
                raise BridgeError(
                    f"Bridge stream timed out talking to {self.base_url}: {exc}"
                ) from exc
            except httpx.HTTPError as exc:
                raise BridgeError(f"Bridge stream failed: {exc}") from exc

    async def astream_chat_completion(
        self, body: Mapping[str, Any]
    ) -> AsyncIterator[dict[str, Any]]:
        if not await self.ahealth_check():
            self.ensure_bridge()
        payload = dict(body)
        payload["stream"] = True
        auth_retried = False
        while True:
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    async with client.stream(
                        "POST",
                        f"{self.base_url}/v1/chat/completions",
                        json=payload,
                    ) as resp:
                        self._raise_for_bridge_response(resp)
                        async for item in aiter_sse_json(resp):
                            yield item
                return
            except BridgeAuthError:
                if auth_retried:
                    raise
                auth_retried = True
                self._refresh_auth_once()
            except httpx.TimeoutException as exc:
                raise BridgeError(
                    f"Bridge stream timed out talking to {self.base_url}: {exc}"
                ) from exc
            except httpx.HTTPError as exc:
                raise BridgeError(f"Bridge stream failed: {exc}") from exc


def iter_sse_json(resp: httpx.Response) -> Iterator[dict[str, Any]]:
    for line in resp.iter_lines():
        if not line:
            continue
        if line.startswith(":"):
            continue
        if not line.startswith("data:"):
            continue
        data = line[len("data:") :].strip()
        if data == "[DONE]":
            break
        try:
            yield json.loads(data)
        except json.JSONDecodeError:
            continue


async def aiter_sse_json(resp: httpx.Response) -> AsyncIterator[dict[str, Any]]:
    async for line in resp.aiter_lines():
        if not line:
            continue
        if line.startswith(":"):
            continue
        if not line.startswith("data:"):
            continue
        data = line[len("data:") :].strip()
        if data == "[DONE]":
            break
        try:
            yield json.loads(data)
        except json.JSONDecodeError:
            continue


def openai_completion_to_model_response_dict(
    data: Mapping[str, Any],
    *,
    model: str,
) -> dict[str, Any]:
    """Normalize bridge OpenAI JSON into fields useful for ModelResponse."""
    choice = (data.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    usage = data.get("usage") or {}
    return {
        "id": data.get("id") or "chatcmpl-cursor",
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": message.get("role") or "assistant",
                    "content": message.get("content"),
                    "tool_calls": message.get("tool_calls"),
                },
                "finish_reason": choice.get("finish_reason") or "stop",
            }
        ],
        "usage": {
            "prompt_tokens": usage.get("prompt_tokens") or 0,
            "completion_tokens": usage.get("completion_tokens") or 0,
            "total_tokens": usage.get("total_tokens") or 0,
        },
        "_hidden_params": {
            "response_cost": 0.0,
            "additional_headers": {"x-litellm-cursor": "subscription"},
        },
    }
