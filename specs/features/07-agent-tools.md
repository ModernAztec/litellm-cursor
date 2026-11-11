# F-07 Agent-grade tools

| | |
| --- | --- |
| Depends on | [F-06](06-customllm-provider.md) |
| Required by | [F-09](09-hardening-and-docs.md) |
| Phase | Phase 3 |

## Purpose

Forward OpenAI-style `tools` / `tool_calls` through the bridge into Cursor’s tool/exec message shapes so coding agents can use `cursor/…` in a normal LiteLLM tool loop. Accept `role=tool` results on the next turn. Document the subset vs OpenCode’s full native-tool remap.

## Architecture

- Bridge maps:
  - Request: OpenAI `tools` (+ optional `tool_choice`) → Cursor Run tool definitions / allowed tools.
  - Response: Cursor tool-call events → OpenAI `assistant` message with `tool_calls` (non-stream and stream deltas).
  - Follow-up: messages with `role=tool` / `tool_call_id` → Cursor tool-result messages on the next Run.
- Host-side tools (filesystem/shell) remain the **caller’s** responsibility; this package does not execute tools locally unless Cursor requires a stub ack (document if so).
- Start with a **documented subset** that still works for LiteLLM agent loops; expand toward OpenCode mapping later.

## Work blocks

1. **Subset doc** — `docs/tools.md` (or README section): supported tool JSON schema fields, streaming delta shape, known gaps (native FS/shell remap).
2. **Bridge request mapping** — Pass tools into Run; reject or ignore unsupported fields with clear logs.
3. **Bridge response mapping** — Emit OpenAI `tool_calls` in non-stream completions.
4. **Stream tool deltas** — Emit tool-call chunks compatible with LiteLLM streaming consumers.
5. **Tool-result turn** — Accept prior `tool_calls` + `role=tool` messages; continue Run / new Run as F-02 dictates.
6. **CustomLLM pass-through** — Ensure provider does not strip `tools` / `tool_calls` / tool messages.
7. **Integration example** — Minimal agent loop script: model requests a dummy tool → script returns result → model finishes.

## Acceptance criteria

1. At least one tool-call ↔ tool-result round-trip works through LiteLLM’s normal messages/tools shape.
2. Streaming surfaces tool-call information (not only final text).
3. Limitations vs OpenCode native-tool remap are documented.
4. Text-only completions from F-06 still work unchanged.

## Out of scope

Full Cursor IDE tool parity, remote sandbox execution inside this package, MCP bridge.

## Test plan

### Unit

- Fixtures: tools request → Cursor payload.
- Cursor tool event → OpenAI `tool_calls`.
- Message history with `role=tool` round-trips through mapper.
- Stream delta fixtures for partial tool names/args if applicable.

### Live

- One dummy function tool round-trip with real seat.
- Stream path observed once (manual OK if flaky in CI).

## Done when

- Round-trip demo works; subset documented; unit mappers tested.
