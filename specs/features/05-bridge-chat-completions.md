# F-05 Bridge chat completions

| | |
| --- | --- |
| Depends on | [F-02](02-wire-path-spike.md), [F-03](03-auth-and-credentials.md) |
| Required by | [F-06](06-customllm-provider.md), [F-07](07-agent-tools.md) |
| Phase | Phase 2 |

## Purpose

Ship the local bridge process that exposes an OpenAI-compatible `POST /v1/chat/completions` (sync + SSE stream) and translates to Cursor `AgentService/Run` over Connect-RPC/HTTP2, per the F-02 chassis decision.

## Architecture

- `bridge/` Node/Bun app (vendored or thin rewrite).
- Listens on localhost only (default port configurable, e.g. `8765`).
- Endpoints (minimum):
  - `GET /health` → 200 when ready and credentials loadable.
  - `POST /v1/chat/completions` → OpenAI chat completion JSON or `text/event-stream`.
  - Optional: `GET /v1/models` from catalog.
- Lifecycle: `litellm-cursor serve` starts bridge in foreground; later F-06 may auto-spawn on first request.
- Protocol details stay inside `bridge/`; Python never speaks Connect-RPC in MVP.

## Work blocks

1. **Scaffold bridge** — Package.json / bunfig, scripts, pin Node/Bun version in README.
2. **Health + auth load** — Start fails clearly without credentials; `/health` reflects ready state.
3. **Non-stream completions** — Map OpenAI messages → Run; return OpenAI-shaped assistant message.
4. **SSE stream** — Stream text deltas as OpenAI chat completion chunks; terminate cleanly.
5. **Model id pass-through** — Accept `model` field; map to Cursor model id (strip `cursor/` if present).
6. **Serve CLI** — `litellm-cursor serve [--port]` spawns/runs bridge; documents stop behavior.
7. **Smoke script** — `curl` or small TS/Python script against localhost for sync + stream.

## Acceptance criteria

1. With credentials, non-stream `POST /v1/chat/completions` returns assistant text.
2. `stream: true` yields SSE chunks that concatenate to the full reply.
3. `/health` is 200 only when the process can attempt Runs.
4. Bridge binds localhost; port configurable.
5. Errors from Cursor (auth, rate, protocol) map to HTTP 4xx/5xx with JSON body, not hung connections.

## Out of scope

Full tool bridging (F-07), LiteLLM CustomLLM mapping, proxy yaml, production process supervisor beyond simple serve.

## Test plan

### Unit / bridge

- Message mapping fixtures (OpenAI → Cursor Run request).
- SSE formatter produces valid OpenAI chunk shapes.
- Health without credentials → non-ready.

### Live

- Sync + stream completion against real Cursor with env flag.
- Kill Cursor-side failure path returns error (timeouts deferred to F-09 if needed).

## Done when

- Serve works; sync + stream proven against mocked Run at minimum and live when flagged; F-06 can HTTP-call the bridge.
