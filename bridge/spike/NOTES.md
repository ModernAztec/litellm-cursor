# Wire-path spike notes (F-02)

Studied:

- [ephraimduncan/opencode-cursor](https://github.com/ephraimduncan/opencode-cursor) — OpenAI proxy, PKCE, h2-bridge, GetUsableModels, MCP tool round-trip
- [oakimov/cursor-opencode-provider](https://github.com/oakimov/cursor-opencode-provider) — richer protocol; overkill for LiteLLM MVP chassis

## Non-stream Run

1. Auth: `crsr_…` API key **or** OAuth access JWT from PKCE poll / refresh.
2. Build `AgentClientMessage.runRequest` (conversation state + userMessageAction + modelDetails).
3. Frame as Connect envelope; pipe via `h2-bridge.mjs` to `/agent.v1.AgentService/Run`.
4. Decode `AgentServerMessage` stream; concatenate assistant text deltas; return OpenAI `chat.completion` JSON.

Live attempt: requires credentials on this machine (`LITELLM_CURSOR_LIVE=1`). Shape validated against vendored proxy fixtures/source.

## Stream Run

Same Run RPC; OpenAI SSE chunks:

```text
data: {"id":"chatcmpl-…","object":"chat.completion.chunk","choices":[{"index":0,"delta":{"content":"…"},"finish_reason":null}]}
…
data: [DONE]
```

Heartbeats every ~5s on the Connect stream keep long runs alive.

## Tool round-trip

- Request: OpenAI `tools[]` → Cursor `McpToolDefinition` in request context.
- Response: Cursor MCP exec → OpenAI `assistant.tool_calls` (SSE or non-stream JSON).
- Follow-up: `role=tool` messages → resume live bridge with `mcpResult` (or rebuild history if bridge died).
- Native FS/shell execs may be redirected when an equivalent OpenAI tool is advertised (`native-tools.ts`); host still executes tools.

Gap vs OpenCode full native remap: documented in `docs/tools.md`.

## Chassis

See `specs/architecture/bridge-decision.md` — adapt opencode-cursor proxy under `bridge/`.
