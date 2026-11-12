"""Model catalog cache helpers (always includes cursor/auto)."""

from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Optional, Sequence

import httpx

from litellm_cursor.auth import get_config_dir

logger = logging.getLogger(__name__)

AUTO_MODEL_ID = "auto"
DEFAULT_ALIAS_ID = "default"
AUTO_WIRE_ID = "default"  # Cursor Run expects "default" for Auto
PROVIDER_PREFIX = "cursor/"
MODEL_CACHE_SCHEMA_VERSION = 1
DEFAULT_TTL_S = 24 * 60 * 60

FALLBACK_MODELS: list[dict[str, Any]] = [
    {"id": "auto", "name": "Auto"},
    {"id": "composer-1.5", "name": "Composer 1.5"},
    {"id": "composer-1", "name": "Composer 1"},
]


@dataclass
class ModelInfo:
    id: str
    name: str
    wire_id: Optional[str] = None

    @property
    def litellm_id(self) -> str:
        return prefix_model_id(self.id)

    @property
    def cursor_wire_id(self) -> str:
        if self.wire_id:
            return self.wire_id
        if self.id in (AUTO_MODEL_ID, DEFAULT_ALIAS_ID):
            return AUTO_WIRE_ID
        return self.id


class UnknownModelError(ValueError):
    """Raised when a model id is not in the catalog (auto is never unknown)."""


def prefix_model_id(model_id: str) -> str:
    mid = strip_provider_prefix(model_id)
    return f"{PROVIDER_PREFIX}{mid}"


def strip_provider_prefix(model_id: str) -> str:
    mid = (model_id or "").strip()
    if mid.startswith(PROVIDER_PREFIX):
        return mid[len(PROVIDER_PREFIX) :]
    # LiteLLM sometimes passes "cursor/foo" already split; tolerate bare ids.
    if "/" in mid and mid.split("/", 1)[0] == "cursor":
        return mid.split("/", 1)[1]
    return mid


def wire_model_id(model_id: str) -> str:
    """Map public / LiteLLM id to Cursor Run modelId."""
    mid = strip_provider_prefix(model_id)
    if mid in (AUTO_MODEL_ID, DEFAULT_ALIAS_ID):
        return AUTO_WIRE_ID
    return mid


def models_cache_path(config_dir: Optional[str | Path] = None) -> Path:
    return get_config_dir(config_dir) / "models.json"


def _ensure_auto(entries: list[ModelInfo]) -> list[ModelInfo]:
    ids = {m.id for m in entries}
    out = list(entries)
    if AUTO_MODEL_ID not in ids:
        out.insert(0, ModelInfo(id=AUTO_MODEL_ID, name="Auto", wire_id=AUTO_WIRE_ID))
    # Optional alias documented in F-04
    if DEFAULT_ALIAS_ID not in ids:
        out.append(
            ModelInfo(id=DEFAULT_ALIAS_ID, name="Auto (alias)", wire_id=AUTO_WIRE_ID)
        )
    return out


def parse_available_models(payload: Any) -> list[ModelInfo]:
    """Parse AvailableModels / OpenAI /v1/models / list fixtures into ModelInfo."""
    if payload is None:
        items: Sequence[Any] = []
    elif isinstance(payload, dict):
        if isinstance(payload.get("data"), list):
            items = payload["data"]
        elif isinstance(payload.get("models"), list):
            items = payload["models"]
        else:
            items = []
    elif isinstance(payload, list):
        items = payload
    else:
        items = []

    entries: list[ModelInfo] = []
    for item in items:
        if isinstance(item, str):
            mid = strip_provider_prefix(item)
            entries.append(ModelInfo(id=mid, name=mid))
            continue
        if not isinstance(item, dict):
            continue
        mid = item.get("id") or item.get("modelId") or item.get("model_id")
        if not mid:
            continue
        mid = strip_provider_prefix(str(mid))
        name = str(item.get("name") or item.get("displayName") or mid)
        wire = item.get("wire_id") or item.get("wireId")
        if mid in (AUTO_MODEL_ID, DEFAULT_ALIAS_ID):
            wire = AUTO_WIRE_ID
        entries.append(ModelInfo(id=mid, name=name, wire_id=wire))
    return _ensure_auto(entries)


def write_models_cache(
    models: Sequence[ModelInfo],
    *,
    config_dir: Optional[str | Path] = None,
) -> Path:
    path = models_cache_path(config_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": MODEL_CACHE_SCHEMA_VERSION,
        "fetched_at": time.time(),
        "models": [asdict(m) for m in models],
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def read_models_cache(
    *,
    config_dir: Optional[str | Path] = None,
    ttl_s: float = DEFAULT_TTL_S,
    allow_stale: bool = True,
) -> Optional[list[ModelInfo]]:
    path = models_cache_path(config_dir)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    fetched_at = float(data.get("fetched_at") or 0)
    fresh = (time.time() - fetched_at) <= ttl_s
    if not fresh and not allow_stale:
        return None
    models = parse_available_models(data.get("models") or [])
    return models


def fallback_catalog() -> list[ModelInfo]:
    return parse_available_models(FALLBACK_MODELS)


def list_litellm_model_ids(
    models: Optional[Sequence[ModelInfo]] = None,
) -> list[str]:
    catalog = list(models) if models is not None else get_catalog()
    # Prefer unique public ids; keep auto first
    seen: set[str] = set()
    out: list[str] = []
    for m in catalog:
        lid = m.litellm_id
        if lid in seen:
            continue
        seen.add(lid)
        out.append(lid)
    return out


def get_catalog(
    *,
    config_dir: Optional[str | Path] = None,
    refresh: bool = False,
    bridge_url: Optional[str] = None,
    ttl_s: float = DEFAULT_TTL_S,
) -> list[ModelInfo]:
    if not refresh:
        cached = read_models_cache(config_dir=config_dir, ttl_s=ttl_s, allow_stale=True)
        if cached:
            return cached

    url = bridge_url or os.environ.get(
        "LITELLM_CURSOR_BRIDGE_URL", "http://127.0.0.1:8765"
    )
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(f"{url.rstrip('/')}/v1/models")
            if resp.is_success:
                models = parse_available_models(resp.json())
                write_models_cache(models, config_dir=config_dir)
                return models
    except httpx.HTTPError as exc:
        logger.debug("Bridge model fetch failed: %s", exc)

    cached = read_models_cache(config_dir=config_dir, ttl_s=ttl_s, allow_stale=True)
    if cached:
        return cached
    models = fallback_catalog()
    write_models_cache(models, config_dir=config_dir)
    return models


def validate_model(
    model_id: str,
    *,
    catalog: Optional[Sequence[ModelInfo]] = None,
) -> str:
    """Return stripped id; raise UnknownModelError if not in catalog (auto always ok)."""
    mid = strip_provider_prefix(model_id)
    if mid in (AUTO_MODEL_ID, DEFAULT_ALIAS_ID):
        return mid
    entries = catalog if catalog is not None else get_catalog()
    known = {m.id for m in entries}
    if mid not in known:
        raise UnknownModelError(
            f"Unknown model '{prefix_model_id(mid)}'. "
            "Run `litellm-cursor models --refresh` to refresh the catalog."
        )
    return mid
