# F-02 Wire-path spike

| | |
| --- | --- |
| Depends on | [F-01](01-package-foundation.md) |
| Required by | [F-03](03-auth-and-credentials.md), [F-05](05-bridge-chat-completions.md) |
| Phase | Phase 0 |

## Purpose

Validate that the unofficial Cursor agent wire path works from this machine before investing in packaging. Capture enough notes to decide what to vendor, spawn as a subprocess, or rewrite thinly under `bridge/`.

## Architecture

Spike artifacts live under `bridge/spike/` or `docs/spike/` (throwaway scripts + notes). Production code may reuse them; the **decision record** is the lasting deliverable.

Reference implementations to study (not fork wholesale without attribution/license check):

- [ephraimduncan/opencode-cursor](https://github.com/ephraimduncan/opencode-cursor)
- [oakimov/cursor-opencode-provider](https://github.com/oakimov/cursor-opencode-provider)

Focus files: auth/PKCE, available-models, OpenAI-shaped proxy, `h2-bridge`, proto for `agent.v1.AgentService/Run`.

## Work blocks

1. **Study sources** — Map auth → models → Run (sync) → Run (stream) → tool message shapes; note Node vs Bun requirements and HTTP/2 approach.
2. **Manual non-stream Run** — With OAuth or `crsr_` key, complete one non-streaming agent Run and capture request/response shape notes (redact secrets). Record PKCE start/poll endpoints and Auto model wire id (`auto` vs `default`) for F-03/F-04.
3. **Manual stream Run** — One streaming Run; document SSE/event framing the OpenAI proxy expects.
4. **Manual tool round-trip** — One tool-call + tool-result cycle; document which Cursor message types map to OpenAI `tool_calls` / `role=tool`.
5. **Chassis decision** — Write `specs/architecture/bridge-decision.md` choosing: vendor OpenCode subset / thin TypeScript rewrite / subprocess call to an existing package. Include license constraints and what stays in Python vs bridge.
6. **Pin approach** — Record Cursor API host (`api2.cursor.sh` or current), proto version/commit, and how we will detect breakage.

## Acceptance criteria

1. Documented successful non-stream and stream Runs from this environment (or explicit blocker with reproduction notes).
2. Tool round-trip either proven or deferred with a concrete gap list for F-07.
3. `bridge-decision.md` picks Architecture A chassis details (vendor vs rewrite) with rationale.
4. No production CustomLLM yet required; spike scripts may be manual.

## Out of scope

Polished CLI login UX, LiteLLM registration, proxy packaging, full OpenAI surface parity.

## Test plan

### Unit

- N/A (spike). Optional: a checked-in fixture of redacted protobuf/JSON shapes for later mock tests.

### Live (manual)

- Non-stream Run returns assistant text.
- Stream Run yields incremental text.
- Tool round-trip (if attempted) completes without hanging the session.

## Done when

- Decision doc merged; three manual paths attempted; secrets not committed; F-05 can implement against the chosen chassis.
