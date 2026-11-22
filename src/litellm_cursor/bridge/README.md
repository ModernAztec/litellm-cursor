# litellm-cursor bridge

Local OpenAI-compatible translator: `POST /v1/chat/completions` → Cursor `agent.v1.AgentService/Run` over Connect-RPC/HTTP2.

## Runtime

- **Bun** ≥ 1.1 (preferred) or Node ≥ 18 for `h2-bridge.mjs` (Node `http2`; Bun’s is unreliable).
- Protocol chassis adapted from [ephraimduncan/opencode-cursor](https://github.com/ephraimduncan/opencode-cursor) (MIT). See `VENDOR_LICENSE_opencode-cursor.txt` and `../specs/architecture/bridge-decision.md`.

## Run

```bash
cd bridge
bun install
bun run start -- --port 8765
```

Or via the Python CLI (preferred): `litellm-cursor serve --port 8765`.

Credentials are read from `~/.config/litellm/cursor/credentials.json` (override with `LITELLM_CURSOR_CONFIG_DIR`) or `LITELLM_CURSOR_API_KEY`.

## Endpoints

| Method | Path | Notes |
| --- | --- | --- |
| `GET` | `/health` | 200 when credentials are loadable; else 503 |
| `GET` | `/v1/models` | OpenAI-shaped model list (always includes `auto`) |
| `POST` | `/v1/chat/completions` | Sync JSON or SSE (`stream: true`); tools supported |

Binds **127.0.0.1** only.
