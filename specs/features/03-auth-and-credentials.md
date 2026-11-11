# F-03 Auth and credentials

| | |
| --- | --- |
| Depends on | [F-01](01-package-foundation.md), [F-02](02-wire-path-spike.md) |
| Required by | [F-04](04-model-catalog.md), [F-05](05-bridge-chat-completions.md), [F-06](06-customllm-provider.md) |
| Phase | Phase 1 |

## Purpose

Support the same two auth paths OpenCode Cursor plugins use: PKCE browser OAuth and Cursor API key (`crsr_…`). Persist credentials for the bridge and CLI; refresh when possible; fail clearly when revoked.

## Architecture

- Credential directory: `~/.config/litellm/cursor/` (override via env, e.g. `LITELLM_CURSOR_CONFIG_DIR`).
- Align mentally with LiteLLM Copilot token layout for ops familiarity; do not share Copilot files.
- Bridge (or shared auth module) is the primary consumer of tokens for Cursor upstream calls; Python CLI writes/reads the same store.
- Interactive login is expected before long-running proxy (same constraint as LiteLLM ChatGPT device flow).

## Work blocks

1. **Config paths** — Resolve config dir, token file(s), permissions (user-only); document env overrides.
2. **API-key login** — `litellm-cursor login --api-key` (or prompt); validate `crsr_` prefix shape; store securely enough for a local seat tool (file mode 0600).
3. **PKCE login** — Browser OAuth flow per F-02 notes; store access/refresh tokens; open browser or print URL.
4. **Refresh** — On expired access token, refresh; on failure, raise/print actionable “re-run login” error.
5. **Logout** — `litellm-cursor logout` deletes local tokens; does not need to revoke remotely unless easy.
6. **Bridge wiring** — Bridge reads the same credential store (or receives key via env for tests); refuse to start Run without credentials.

## Acceptance criteria

1. API-key login stores a credential the bridge can load.
2. PKCE login completes on a developer machine and stores refreshable tokens (or documents if Cursor only returns opaque session).
3. Expired/revoked auth produces a clear error (no silent hang).
4. Logout removes local credentials; subsequent Run fails with login hint.
5. Secrets never logged at info level; tests use fixtures / env, not real keys in repo.

## Out of scope

Model listing UI beyond CLI, chat completions, multi-user credential vaults, cloud-hosted shared seats.

## Test plan

### Unit

- Config path resolution and 0600 write.
- Reject empty / malformed API keys.
- Refresh failure surfaces a typed/clear error message.
- Logout deletes files.

### Live (`LITELLM_CURSOR_LIVE=1`)

- API-key login + one authenticated models or health call succeeds.
- Optional: PKCE once manually; not required in CI.

## Done when

- CLI login/logout work; bridge can authenticate; unit tests pass; live key path documented.
