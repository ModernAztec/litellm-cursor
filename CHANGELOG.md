# Changelog

## 0.1.0 — 2026-11-11

- Wheel ships the Bun bridge under `litellm_cursor/bridge/` (root `bridge/` is a symlink for contributors).
- Publish helpers: `scripts/publish_local.sh` (twine → local simple index) and `scripts/publish_pypi.sh` (real/Test PyPI).
- Initial MVP: Python `CustomLLM` provider `cursor/…` + Bun local bridge.
- Auth: API key (`crsr_…`), CLI PKCE, library PKCE (`start_pkce_login` / `poll_pkce_login`).
- Model catalog with always-on `cursor/auto` (wire id `default`).
- Sync + SSE chat completions; OpenAI tool_calls round-trip subset.
- `litellm-cursor` CLI: `login`, `logout`, `models`, `serve`.
- Proxy example config + `$0` subscription cost metadata.
- Timeouts, one-shot bridge restart, mocked unit tests; live tests gated by `LITELLM_CURSOR_LIVE=1`.

Bridge protocol adapted from ephraimduncan/opencode-cursor (MIT). Cursor’s agent API is unofficial and may change.
