# F-08 Proxy packaging

| | |
| --- | --- |
| Depends on | [F-06](06-customllm-provider.md) |
| Required by | [F-09](09-hardening-and-docs.md) |
| Phase | Phase 4 |

## Purpose

Make `pip install litellm-cursor` enable `cursor/…` for both SDK and LiteLLM proxy: registration entry points and/or documented `custom_provider_map`, plus example proxy config and subscription cost logging notes.

## Architecture

- Prefer LiteLLM entry points / `register()` so SDK and proxy both work (exact mechanism depends on LiteLLM version — support both).
- Example `examples/litellm_proxy_config.yaml` with `custom_provider_map` (or current LiteLLM equivalent) pointing at the CustomLLM class; example model list includes `cursor/auto`.
- Bridge must run on the **same host** as the proxy (sidecar / `litellm-cursor serve`); document that the proxy does not replace the local bridge.
- Logging: cost `$0` / subscription note (same idea as other seat-based providers).

## Work blocks

1. **Entry point / register** — Wire `pyproject.toml` entry points if LiteLLM supports them; always expose `litellm_cursor.register()`.
2. **Version matrix note** — Document which LiteLLM versions need manual `custom_provider_map` vs auto entry points.
3. **Example proxy config** — Working yaml with a public model alias → `cursor/<id>`; comments for bridge URL/env.
4. **Cost / usage metadata** — Set response cost fields to 0 / subscription where LiteLLM hooks exist; avoid inventing fake token prices.
5. **Install path check** — Fresh venv: install package, register, import path resolves for proxy worker.
6. **Naming callout** — Example README blurb: this is subscription **upstream**, not the official Cursor Integration tutorial.

## Acceptance criteria

1. Documented path exists for proxy to route a model name to `cursor/…`.
2. `register()` alone is enough for SDK scripts without editing LiteLLM source.
3. Example config is copy-pasteable with comments for port/auth prerequisites.
4. Cost logging does not claim metered API spend for Cursor seat traffic.

## Out of scope

Publishing to PyPI (may be manual later), multi-host bridge remote URL as a supported mode, upstream LiteLLM PR.

## Test plan

### Unit

- `register()` is idempotent / safe to call twice.
- Provider class import path string in example yaml matches the package.

### Live / manual

- Start bridge + LiteLLM proxy with example config; one chat completion via proxy OpenAI-compatible endpoint.

## Done when

- Example config + register path verified once; docs distinguish from official Cursor Integration.
