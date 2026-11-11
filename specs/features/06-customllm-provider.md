# F-06 CustomLLM provider

| | |
| --- | --- |
| Depends on | [F-04](04-model-catalog.md), [F-05](05-bridge-chat-completions.md) |
| Required by | [F-07](07-agent-tools.md), [F-08](08-proxy-packaging.md) |
| Phase | Phase 2 |

## Purpose

Implement `litellm.llms.custom_llm.CustomLLM` so `litellm.completion` / `acompletion` (and streaming) with `model="cursor/<id>"` talk to the local bridge and return LiteLLM `ModelResponse` / `GenericStreamingChunk`.

## Architecture

- `provider.py`: subclass CustomLLM — `completion`, `acompletion`, `streaming`, `astreaming` (or the LiteLLM version’s required methods).
- `bridge_client.py`: HTTP client to localhost bridge; ensure/health-check bridge; optional auto-start via subprocess using the same binary path as `litellm-cursor serve`.
- Strip provider prefix: LiteLLM passes model with or without `cursor/`; normalize before calling bridge.
- Cost/usage: report subscription / `$0` style fields consistent with other seat providers where LiteLLM allows.

## Work blocks

1. **Bridge client** — sync + async HTTP; health check; configurable base URL (`LITELLM_CURSOR_BRIDGE_URL`).
2. **Lifecycle** — If bridge down: try start once (or clear error “run litellm-cursor serve”); poll health with timeout.
3. **CustomLLM sync** — Map LiteLLM messages → OpenAI chat body → bridge; parse response → `ModelResponse`.
4. **CustomLLM stream** — Consume SSE; yield `GenericStreamingChunk` (or LiteLLM’s current stream type) with text deltas.
5. **Async paths** — `acompletion` / `astreaming` parity with sync.
6. **Smoke example** — `examples/sdk_completion.py` runnable after login + serve.
7. **Manual register hook** — `register.py` callable for SDK users before F-08 entry points (e.g. `from litellm_cursor import register; register()`).

## Acceptance criteria

1. After login + bridge up: `litellm.completion(model="cursor/<id>", messages=[...])` returns text; smoke includes `cursor/auto`.
2. `stream=True` prints incremental text.
3. Async variants work for the same smoke prompt.
4. Bridge-down case fails with actionable message (or auto-starts successfully).
5. Model prefix `cursor/` is accepted.

## Out of scope

Tool calls (F-07), proxy entry-point packaging polish (F-08), retries/crash recovery (F-09).

## Test plan

### Unit

- Bridge client parses fixture OpenAI completion JSON → ModelResponse fields.
- Stream parser turns fixture SSE into chunks.
- Health-fail path raises clear error.
- Prefix normalization.

### Live

- One sync + one stream completion with real seat (`LITELLM_CURSOR_LIVE=1`).

## Done when

- SDK smoke passes; unit tests green; register() usable in examples.
