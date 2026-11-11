# F-04 Model catalog

| | |
| --- | --- |
| Depends on | [F-03](03-auth-and-credentials.md) |
| Required by | [F-06](06-customllm-provider.md), [F-08](08-proxy-packaging.md) |
| Phase | Phase 1 |

## Purpose

Discover models available to the authenticated Cursor seat, cache them locally, and expose them via CLI (and helpers for proxy `model_list` / docs).

## Architecture

- Bridge or thin client calls Cursor’s available-models API (exact RPC/HTTP path from F-02).
- Cache: JSON under the credential/config dir (e.g. `models.json`) with fetch timestamp.
- Python `litellm_cursor.models` reads cache; can trigger refresh via bridge or shared HTTP helper.
- Public model ids for LiteLLM: `cursor/<id>` where `<id>` is the Cursor model identifier (normalize once; document mapping).

## Work blocks

1. **Fetch AvailableModels** — Authenticated call; parse into a stable internal schema (`id`, display name, optional caps).
2. **Cache** — Write/read JSON; TTL or `--refresh` flag; stale-while-revalidate optional.
3. **CLI `models`** — `litellm-cursor models` prints ids (and optionally `cursor/<id>` lines for copy-paste).
4. **Helper API** — Python function returning list suitable for example proxy configs / README tables.
5. **Unknown model errors** — Completion with unknown id fails early with “run litellm-cursor models” hint (hook used by F-06).

## Acceptance criteria

1. After login, `litellm-cursor models` lists at least one model for a valid seat.
2. Cache file exists and is reused when fresh; `--refresh` forces network fetch.
3. Helper returns `cursor/<id>` strings.
4. Offline read of non-empty cache works without network.

## Out of scope

Proxy auto-registration of every model (F-08 may use a curated example list), pricing metadata beyond “subscription / $0”.

## Test plan

### Unit

- Parse fixture AvailableModels JSON → catalog entries.
- Cache hit/miss and refresh flag.
- Prefix helper `cursor/` + id.

### Live

- Authenticated fetch returns non-empty list; cache written.

## Done when

- CLI models works; cache helpers tested; F-06 can resolve model ids against catalog or pass-through with clear errors.
