from __future__ import annotations

import json
from pathlib import Path

import pytest

from litellm_cursor import models


def test_parse_fixture_and_auto():
    catalog = models.parse_available_models(
        {"models": [{"id": "composer-1", "displayName": "Composer 1"}]}
    )
    ids = {m.id for m in catalog}
    assert "auto" in ids
    assert "default" in ids
    assert "composer-1" in ids
    auto = next(m for m in catalog if m.id == "auto")
    assert auto.cursor_wire_id == "default"


def test_empty_discovery_still_auto():
    catalog = models.parse_available_models([])
    assert any(m.id == "auto" for m in catalog)


def test_default_alias_wire():
    assert models.wire_model_id("cursor/auto") == "default"
    assert models.wire_model_id("cursor/default") == "default"
    assert models.wire_model_id("composer-1") == "composer-1"


def test_cache_hit_miss_refresh(tmp_path, monkeypatch):
    catalog = models.parse_available_models([{"id": "composer-1", "name": "C"}])
    models.write_models_cache(catalog, config_dir=tmp_path)
    loaded = models.read_models_cache(config_dir=tmp_path, ttl_s=9999)
    assert loaded is not None
    assert any(m.id == "composer-1" for m in loaded)

    # Offline empty → fallback still has auto
    empty = tmp_path / "empty"
    empty.mkdir()
    got = models.get_catalog(config_dir=empty, refresh=True, bridge_url="http://127.0.0.1:9")
    assert any(m.id == "auto" for m in got)


def test_prefix_helper():
    assert models.prefix_model_id("auto") == "cursor/auto"
    assert models.list_litellm_model_ids(
        models.parse_available_models([{"id": "x", "name": "X"}])
    )[0] == "cursor/auto"


def test_unknown_model_hint():
    catalog = models.parse_available_models([{"id": "composer-1", "name": "C"}])
    with pytest.raises(models.UnknownModelError) as ei:
        models.validate_model("nope", catalog=catalog)
    assert "litellm-cursor models" in str(ei.value)
    assert models.validate_model("auto", catalog=catalog) == "auto"
