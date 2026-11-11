# F-09 Hardening and docs

| | |
| --- | --- |
| Depends on | [F-07](07-agent-tools.md), [F-08](08-proxy-packaging.md) |
| Required by | — |
| Phase | Phase 5 |

## Purpose

Productionize the MVP: timeouts, retries on stale Cursor sessions, bridge crash recovery, solid test split (mock vs live), and a README that covers ToS/unofficial status, install, login, SDK, proxy, and known gaps vs OpenCode.

## Architecture

- Isolation remains: protocol breakage contained in `bridge/` with pinned versions (F-02 decision).
- Python client: connect/read timeouts; one controlled restart of bridge on unexpected disconnect; backoff on auth refresh race.
- Tests: default CI uses mocked bridge; live tests gated by `LITELLM_CURSOR_LIVE=1`.
- README is the primary user surface; link to specs for contributors.

## Work blocks

1. **Timeouts** — Configurable connect/read timeouts on bridge client and bridge→Cursor; no infinite hangs.
2. **Stale session retry** — On auth/session errors, refresh once and retry Run; then fail clearly.
3. **Bridge crash recovery** — Detect dead bridge (failed health); restart once per request budget; surface if restart fails.
4. **Mocked integration tests** — Fake OpenAI bridge responses for completion, stream, and tool round-trip.
5. **Live test gate** — Skip cleanly without credentials/env; document how to run locally.
6. **README** — ToS / unofficial warning; install; login (CLI PKCE, library/in-app PKCE, API key); `cursor/auto`; `serve`; SDK usage; proxy usage; distinction from LiteLLM Cursor Integration; known gaps vs OpenCode; troubleshooting.
7. **Pin & changelog** — Record bridge runtime version and Cursor endpoint assumptions; brief CHANGELOG for the MVP.

## Acceptance criteria

1. Hung network paths fail by timeout with clear errors.
2. Simulated bridge death → client recovers or errors once with “restart serve” guidance.
3. CI-friendly tests pass without Cursor credentials.
4. README alone is enough for a new user with a Cursor seat to complete the success criteria in [specs README](../README.md).
5. Product success criteria from the build plan are met or explicitly listed as known gaps.

## Out of scope

Guaranteed compatibility after Cursor protocol changes; multi-tenant credential isolation for SaaS; first-party LiteLLM merge.

## Test plan

### Unit / integration

- Timeout fires in tests with a hung socket fixture.
- Auth-error → single refresh → retry (mocked).
- Bridge restart attempted once (mocked subprocess/health).
- Mocked completion, stream, tool round-trip.

### Live

- Optional nightly/manual: sync, stream, tool round-trip with real seat.

## Done when

- Hardening behaviors tested; README complete; MVP success criteria satisfied for private tooling use.
