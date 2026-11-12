"""Cursor API-key and PKCE credential helpers (library API; no CLI I/O)."""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import secrets
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Optional
from urllib.parse import urlencode

import httpx

logger = logging.getLogger(__name__)

CURSOR_LOGIN_URL = "https://cursor.com/loginDeepControl"
CURSOR_POLL_URL = "https://api2.cursor.sh/auth/poll"
CURSOR_REFRESH_URL = os.environ.get(
    "CURSOR_REFRESH_URL",
    "https://api2.cursor.sh/auth/exchange_user_api_key",
)

DEFAULT_POLL_TIMEOUT_S = 300.0
DEFAULT_POLL_INTERVAL_S = 1.0
TOKEN_EXPIRY_MARGIN_S = 300


class AuthError(Exception):
    """Raised when credentials are missing, malformed, or revoked."""


class AuthTimeoutError(AuthError):
    """PKCE poll timed out before the user completed login."""


@dataclass(frozen=True)
class PkceLoginStart:
    login_url: str
    uuid: str
    verifier: str
    challenge: str

    def as_dict(self) -> dict[str, str]:
        return {
            "login_url": self.login_url,
            "uuid": self.uuid,
            "verifier": self.verifier,
            "challenge": self.challenge,
        }


@dataclass
class Credentials:
    """In-memory credential view."""

    kind: str  # "api_key" | "oauth"
    api_key: Optional[str] = None
    access: Optional[str] = None
    refresh: Optional[str] = None
    expires: Optional[float] = None

    def access_token(self) -> str:
        if self.kind == "api_key" and self.api_key:
            return self.api_key
        if self.access:
            return self.access
        raise AuthError("Credentials do not contain a usable access token")

    def to_store(self) -> dict[str, Any]:
        if self.kind == "api_key":
            return {"type": "api_key", "api_key": self.api_key}
        return {
            "type": "oauth",
            "access": self.access,
            "refresh": self.refresh,
            "expires": self.expires,
        }


def get_config_dir(explicit: Optional[str | Path] = None) -> Path:
    if explicit is not None:
        return Path(explicit).expanduser()
    env = os.environ.get("LITELLM_CURSOR_CONFIG_DIR")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".config" / "litellm" / "cursor"


def credentials_path(config_dir: Optional[str | Path] = None) -> Path:
    return get_config_dir(config_dir) / "credentials.json"


def _ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass


def _write_private_json(path: Path, payload: Mapping[str, Any]) -> None:
    _ensure_dir(path.parent)
    data = json.dumps(dict(payload), indent=2) + "\n"
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(data)
    except Exception:
        try:
            os.close(fd)
        except OSError:
            pass
        raise
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def generate_pkce() -> tuple[str, str]:
    verifier = _b64url(secrets.token_bytes(96))
    challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    return verifier, challenge


def start_pkce_login() -> PkceLoginStart:
    """Create PKCE verifier/challenge + uuid. Does not open a browser."""
    verifier, challenge = generate_pkce()
    login_uuid = str(uuid.uuid4())
    params = urlencode(
        {
            "challenge": challenge,
            "uuid": login_uuid,
            "mode": "login",
            "redirectTarget": "cli",
        }
    )
    return PkceLoginStart(
        login_url=f"{CURSOR_LOGIN_URL}?{params}",
        uuid=login_uuid,
        verifier=verifier,
        challenge=challenge,
    )


def poll_pkce_login(
    login_uuid: str,
    verifier: str,
    *,
    timeout_s: float = DEFAULT_POLL_TIMEOUT_S,
    interval_s: float = DEFAULT_POLL_INTERVAL_S,
    http_client: Optional[httpx.Client] = None,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, str]:
    """Poll Cursor /auth/poll until tokens arrive or timeout."""
    owns_client = http_client is None
    client = http_client or httpx.Client(timeout=30.0)
    deadline = time.monotonic() + timeout_s
    delay = interval_s
    consecutive_errors = 0
    try:
        while time.monotonic() < deadline:
            sleep(delay)
            try:
                resp = client.get(
                    CURSOR_POLL_URL,
                    params={"uuid": login_uuid, "verifier": verifier},
                )
            except httpx.HTTPError as exc:
                consecutive_errors += 1
                if consecutive_errors >= 3:
                    raise AuthError(
                        f"Too many consecutive errors during Cursor auth polling: {exc}"
                    ) from exc
                continue

            if resp.status_code == 404:
                consecutive_errors = 0
                delay = min(delay * 1.2, 10.0)
                continue
            if resp.is_success:
                data = resp.json()
                access = data.get("accessToken")
                refresh = data.get("refreshToken")
                if not access or not refresh:
                    raise AuthError("Poll response missing accessToken/refreshToken")
                return {"accessToken": access, "refreshToken": refresh}
            raise AuthError(f"Poll failed: HTTP {resp.status_code}")
        raise AuthTimeoutError("Cursor authentication polling timeout")
    finally:
        if owns_client:
            client.close()


def get_token_expiry(token: str) -> float:
    """JWT exp in epoch ms with safety margin; fallback +1h."""
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return time.time() * 1000 + 3600 * 1000
        padded = parts[1] + "=" * (-len(parts[1]) % 4)
        decoded = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
        exp = decoded.get("exp")
        if isinstance(exp, (int, float)):
            return float(exp) * 1000 - TOKEN_EXPIRY_MARGIN_S * 1000
    except Exception:
        logger.debug("Unable to parse token expiry", exc_info=False)
    return time.time() * 1000 + 3600 * 1000


def store_api_key(
    api_key: str,
    *,
    config_dir: Optional[str | Path] = None,
) -> Path:
    key = (api_key or "").strip()
    if not key:
        raise AuthError("API key must not be empty")
    if not key.startswith("crsr_"):
        raise AuthError("API key must start with 'crsr_'")
    path = credentials_path(config_dir)
    _write_private_json(path, {"type": "api_key", "api_key": key})
    return path


def store_tokens(
    access: str,
    refresh: str,
    *,
    expires: Optional[float] = None,
    config_dir: Optional[str | Path] = None,
) -> Path:
    if not access or not refresh:
        raise AuthError("access and refresh tokens are required")
    path = credentials_path(config_dir)
    _write_private_json(
        path,
        {
            "type": "oauth",
            "access": access,
            "refresh": refresh,
            "expires": expires if expires is not None else get_token_expiry(access),
        },
    )
    return path


def complete_pkce_login(
    tokens: Mapping[str, str],
    *,
    config_dir: Optional[str | Path] = None,
    persist: bool = True,
) -> Credentials:
    access = tokens.get("accessToken") or tokens.get("access") or ""
    refresh = tokens.get("refreshToken") or tokens.get("refresh") or ""
    creds = Credentials(
        kind="oauth",
        access=access,
        refresh=refresh,
        expires=get_token_expiry(access),
    )
    if persist:
        store_tokens(
            access,
            refresh,
            expires=creds.expires,
            config_dir=config_dir,
        )
    return creds


def load_credentials(
    config_dir: Optional[str | Path] = None,
) -> Optional[Credentials]:
    env_key = os.environ.get("LITELLM_CURSOR_API_KEY") or os.environ.get(
        "CURSOR_API_KEY"
    )
    if env_key:
        return Credentials(kind="api_key", api_key=env_key)

    path = credentials_path(config_dir)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AuthError(f"Failed to read credentials: {exc}") from exc

    if data.get("type") == "api_key" and data.get("api_key"):
        return Credentials(kind="api_key", api_key=str(data["api_key"]))
    if data.get("type") == "oauth" and data.get("access") and data.get("refresh"):
        return Credentials(
            kind="oauth",
            access=str(data["access"]),
            refresh=str(data["refresh"]),
            expires=float(data["expires"]) if data.get("expires") is not None else None,
        )
    raise AuthError("Unrecognized credentials file format")


def clear_credentials(config_dir: Optional[str | Path] = None) -> bool:
    path = credentials_path(config_dir)
    if path.exists():
        path.unlink()
        return True
    return False


def refresh_credentials(
    *,
    config_dir: Optional[str | Path] = None,
    http_client: Optional[httpx.Client] = None,
    credentials: Optional[Credentials] = None,
) -> Credentials:
    creds = credentials or load_credentials(config_dir)
    if creds is None:
        raise AuthError(
            "No Cursor credentials found. Run `litellm-cursor login` or call store_api_key()."
        )
    if creds.kind == "api_key":
        return creds
    if not creds.refresh:
        raise AuthError("OAuth credentials missing refresh token; re-login required")

    owns_client = http_client is None
    client = http_client or httpx.Client(timeout=30.0)
    try:
        resp = client.post(
            CURSOR_REFRESH_URL,
            headers={
                "Authorization": f"Bearer {creds.refresh}",
                "Content-Type": "application/json",
            },
            content=b"{}",
        )
        if resp.status_code in (401, 403):
            raise AuthError(
                "Cursor credentials revoked or expired. Re-login with `litellm-cursor login`."
            )
        if not resp.is_success:
            raise AuthError(
                f"Cursor token refresh failed (HTTP {resp.status_code}). Re-login required."
            )
        data = resp.json()
        access = data.get("accessToken")
        refresh = data.get("refreshToken") or creds.refresh
        if not access:
            raise AuthError("Refresh response missing accessToken; re-login required")
        updated = Credentials(
            kind="oauth",
            access=access,
            refresh=refresh,
            expires=get_token_expiry(access),
        )
        store_tokens(
            access,
            refresh,
            expires=updated.expires,
            config_dir=config_dir,
        )
        return updated
    finally:
        if owns_client:
            client.close()


def resolve_access_token(
    *,
    config_dir: Optional[str | Path] = None,
    http_client: Optional[httpx.Client] = None,
) -> str:
    creds = load_credentials(config_dir)
    if creds is None:
        raise AuthError(
            "No Cursor credentials found. Run `litellm-cursor login` or set LITELLM_CURSOR_API_KEY."
        )
    if creds.kind == "api_key":
        return creds.access_token()
    expires_ms = creds.expires or 0
    if creds.access and expires_ms > time.time() * 1000:
        return creds.access
    refreshed = refresh_credentials(
        config_dir=config_dir, http_client=http_client, credentials=creds
    )
    return refreshed.access_token()
