# F-03 Auth and credentials

| | |
| --- | --- |
| Depends on | [F-01](01-package-foundation.md), [F-02](02-wire-path-spike.md) |
| Required by | [F-04](04-model-catalog.md), [F-05](05-bridge-chat-completions.md), [F-06](06-customllm-provider.md) |
| Phase | Phase 1 |

## Purpose

Support Cursor API key (`crsr_…`) plus PKCE browser OAuth in **two equally supported surfaces**:

1. **CLI** — `litellm-cursor login` for host/operator setup (proxy, local SDK, headless after login).
2. **Library API** — importable PKCE helpers so an app can drive **in-app** sign-in (open/show URL, poll, store tokens) without shelling out to the CLI.

Persist credentials for the bridge; refresh when possible; fail clearly when revoked.

## Architecture

### Credential store (default)

- Directory: `~/.config/litellm/cursor/` (override via `LITELLM_CURSOR_CONFIG_DIR`).
- Align mentally with LiteLLM Copilot token layout; do not share Copilot files.
- File mode 0600. Bridge and Python both read this store by default.

### Auth paths

| Path | Who interacts | Typical use |
| --- | --- | --- |
| API key | Paste `crsr_…` once (CLI or `store_api_key`) | Headless / CI / servers |
| CLI PKCE | Operator browser via `litellm-cursor login` | Local bridge + LiteLLM proxy |
| Library PKCE | App UI/backend using `litellm_cursor.auth` | Product embeds Cursor seat login |

### Library PKCE contract

Expose a small, UI-agnostic API in `litellm_cursor.auth` (names may vary; behavior locked):

| Step | Behavior |
| --- | --- |
| `start_pkce_login()` | Create PKCE verifier/challenge + uuid; return `{ login_url, uuid, verifier, … }` — **does not** require a browser in-process |
| `poll_pkce_login(...)` | Poll Cursor `/auth/poll` (or current F-02 endpoint) until tokens or timeout/abort |
| `complete_pkce_login(...)` / `store_tokens(...)` | Persist tokens to the default store **or** return them for the app to keep |
| `store_api_key(...)` / `load_credentials()` / `clear_credentials()` | Shared with CLI |
| `refresh_credentials(...)` | Refresh when possible; clear error when revoked |

Rules:

- The library **never** owns the product UI. The app opens the browser, embeds a WebView, or shows the URL/QR.
- CLI is a thin wrapper: start → open browser (or print URL) → poll → store in the default config dir.
- Apps that need **per-user** seats pass a custom store path / credential provider (callback or directory override). Building a multi-tenant vault is out of scope; the hooks must exist.
- Headless proxy workers still expect credentials already present (CLI, API key, or prior in-app login to that host’s store).

```text
App UI ──start_pkce_login──► litellm_cursor.auth ──challenge──► Cursor login page
App UI ◄──login_url──────────┘
App / backend ──poll_pkce_login(verifier)──► Cursor /auth/poll ──► tokens ──► store or app vault
Bridge / CustomLLM ──load_credentials──► Run
```

## Work blocks

1. **Config paths** — Resolve config dir, token file(s), permissions; env override; optional explicit path for app-supplied stores.
2. **Core auth module** — `auth.py` (or package) with API-key store/load, PKCE start/poll/store, refresh, clear; no CLI I/O inside the core.
3. **API-key login** — CLI + library; validate `crsr_` prefix shape.
4. **CLI PKCE** — `litellm-cursor login`: wrap library start/poll; open browser or `--print-url`; store on success.
5. **Library PKCE docs + example** — `examples/in_app_pkce.py` (or README snippet) showing start → show URL → poll → store without using the CLI.
6. **Refresh** — Shared path; on failure raise typed/actionable “re-login” error for CLI and library callers.
7. **Logout** — CLI + `clear_credentials()`; local delete only unless remote revoke is easy.
8. **Bridge wiring** — Bridge reads the same default store (or env-injected key for tests); refuse Run without credentials.

## Acceptance criteria

1. API-key login (CLI or library) stores a credential the bridge can load.
2. CLI PKCE completes on a developer machine and stores tokens.
3. Library PKCE: a caller can complete login using only `litellm_cursor.auth` (no CLI subprocess), supplying their own “open URL” step.
4. Tokens from library PKCE are usable by the bridge/CustomLLM when written to the configured store (or when the app injects the same store path the bridge uses).
5. Expired/revoked auth produces a clear error (no silent hang).
6. Logout / clear removes local credentials; subsequent Run fails with login hint.
7. Secrets never logged at info level; tests use fixtures / env, not real keys in repo.

## Out of scope

- Shipping a full web login UI or OAuth redirect server inside this package.
- Multi-tenant encrypted vault / SaaS account linking (apps build that on top of the library hooks).
- Model listing UI beyond CLI, chat completions.

## Test plan

### Unit

- Config path resolution and 0600 write.
- Reject empty / malformed API keys.
- PKCE start returns URL + verifier without network (or with mocked endpoints).
- Poll success/failure/timeout with mocked `/auth/poll`.
- Refresh failure surfaces a typed/clear error message.
- Clear/logout deletes files.
- CLI login is a wrapper (mocked core) — does not reimplement PKCE.

### Live (`LITELLM_CURSOR_LIVE=1`)

- API-key login + one authenticated models or health call succeeds.
- Optional: CLI PKCE and/or library PKCE once manually; not required in CI.

## Done when

- CLI and library auth paths work; bridge can authenticate; unit tests pass; in-app PKCE example documented.
