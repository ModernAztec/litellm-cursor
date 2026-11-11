# F-04 Model catalog

| | |
| --- | --- |
| Depends on | [F-03](03-auth-and-credentials.md) |
| Required by | [F-06](06-customllm-provider.md), [F-08](08-proxy-packaging.md) |
| Phase | Phase 1 |

## Purpose

Discover models available to the authenticated Cursor seat, cache them locally, and expose them via CLI (and helpers for proxy `model_list` / docs). Always expose Cursor’s **Auto** model the way open-cursor does as `cursor-acp/auto`.

## Architecture

- Bridge or thin client calls Cursor’s available-models API (exact RPC/HTTP path from F-02).
- Cache: JSON under the credential/config dir (e.g. `models.json`) with fetch timestamp.
- Python `litellm_cursor.models` reads cache; can trigger refresh via bridge or shared HTTP helper.
- Public model ids for LiteLLM: `cursor/<id>` where `<id>` is the Cursor model identifier.

### Auto model (required)

| LiteLLM model | Wire id sent to Cursor | Notes |
| --- | --- | --- |
| `cursor/auto` | `auto` (or F-02-confirmed Auto id) | Primary; Cursor chooses the model — we do not rank locally |
| `cursor/default` | same Auto wire id | Optional alias if Cursor/AvailableModels still uses `default` (oakimov-style) |

- Catalog **always** includes `auto` even if discovery is empty or fails (packaged fallback entry).
- Pass the id through unchanged; do not rewrite Auto to a concrete Claude/GPT id.
- Document parity: open-cursor `cursor-acp/auto` ↔ this package `cursor/auto`.

## Work blocks

1. **Fetch AvailableModels** — Authenticated call; parse into a stable internal schema (`id`, display name, optional caps).
2. **Ensure Auto** — Merge/fallback so `auto` is always present; add `default` alias if spike shows both ids.
3. **Cache** — Write/read JSON; TTL or `--refresh` flag; stale-while-revalidate optional.
4. **CLI `models`** — `litellm-cursor models` prints ids including `cursor/auto`.
5. **Helper API** — Python function returning list suitable for example proxy configs / README tables.
6. **Unknown model errors** — Completion with unknown id fails early with “run litellm-cursor models” hint (hook used by F-06); `auto` is never “unknown.”

## Acceptance criteria

1. After login, `litellm-cursor models` lists models for a valid seat **and** always includes Auto (`cursor/auto`).
2. `litellm.completion(model="cursor/auto", …)` is a supported target once F-06 lands (catalog + pass-through ready here).
3. Cache file exists and is reused when fresh; `--refresh` forces network fetch.
4. Helper returns `cursor/<id>` strings including `cursor/auto`.
5. Offline read of non-empty cache works without network; offline empty cache still advertises Auto fallback.

## Out of scope

Proxy auto-registration of every discovered model (F-08 may use a curated example list that **must** include `cursor/auto`), pricing metadata beyond “subscription / $0”, local model-ranking logic.

## Test plan

### Unit

- Parse fixture AvailableModels JSON → catalog entries.
- Empty/failed discovery still yields Auto entry.
- `default` → Auto wire-id alias (if implemented).
- Cache hit/miss and refresh flag.
- Prefix helper `cursor/` + id.

### Live

- Authenticated fetch returns non-empty list; cache written; `auto` present.
- Optional: one completion with `cursor/auto` after F-06.

## Done when

- CLI models works; Auto always listed; cache helpers tested; F-06 can pass `cursor/auto` through to the bridge.
