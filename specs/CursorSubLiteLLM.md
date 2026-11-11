# Cursor Subscription → LiteLLM Provider

Build plan for a LiteLLM extension that spends a **Cursor subscription seat** on model inference (same direction as OpenCode’s Cursor plugins), not the reverse “route Cursor IDE through LiteLLM with your own API keys.”

**Last updated:** November 2026. Cursor’s agent wire protocol is unofficial and can change; treat this as private tooling unless Cursor publishes a supported inference API.

**Feature specs (workable chunks):** [README.md](./README.md) — F-01…F-09 map 1:1 onto the phases below.

---

## Repo name

**Recommended:** `litellm-cursor`

Short, matches LiteLLM’s `github_copilot` / subscription-provider naming, and reads as “Cursor as a LiteLLM provider.”

| Candidate | Pros | Cons |
|-----------|------|------|
| **`litellm-cursor`** | Clear, PyPI-friendly (`pip install litellm-cursor`), mirrors `github_copilot/` style | Could be confused with LiteLLM’s official “Cursor Integration” (IDE → proxy) docs |
| `litellm-cursor-provider` | Explicit that this is a provider addon | Longer |
| `cursor-litellm` | Emphasizes Cursor-first | Less discoverable next to other `litellm-*` packages |
| `litellm-cursor-sub` | Signals subscription path | Awkward abbreviation |

Package import / model prefix: `cursor` → `cursor/composer-2`, `cursor/claude-sonnet-…`, etc.

---

## Plan decisions (locked)

| Decision | Choice | Why |
|----------|--------|-----|
| **Architecture** | **A — Python `CustomLLM` + thin bridge** | Reuse the known OpenCode path (OAuth/API key → Connect-RPC `AgentService/Run` → OpenAI-shaped local surface) instead of reimplementing protobuf/HTTP2 from scratch in Python |
| **Scope** | **B — Agent-grade** | Not chat-text-only: auth, model discovery, streaming, and tool-call round-trips so coding agents can use `cursor/…` like a real provider |
| **Direction of traffic** | App / LiteLLM → Cursor backend | Opposite of LiteLLM’s built-in [Cursor Integration](https://docs.litellm.ai/docs/tutorials/cursor_integration) (Cursor IDE → your keys) |
| **Auth** | Cursor API key (`crsr_…`) **and** PKCE via **CLI** + **library API** (app implements in-app UI) | Same credential kinds as OpenCode plugins; library exposes start/poll/store so products are not CLI-only |
| **Auto model** | `cursor/auto` (optional alias `cursor/default`) | Parity with open-cursor `cursor-acp/auto`; Cursor picks the model |
| **Distribution** | Installable Python package registering a LiteLLM custom provider | Prefer `litellm` entry points / `register()` so SDK and proxy both work |
| **Local infra** | Process-local bridge only — no OpenRouter / hosted middleman you operate | Cursor’s own servers still serve the model; you do not host inference |

### What we are not building

- A first-party LiteLLM upstream PR (can propose later once stable).
- Pure-Python Connect-RPC/protobuf reimplementation as the MVP chassis (Architecture B) — deferred; bridge may still use Node/Bun for HTTP/2 reliability the way OpenCode’s `h2-bridge` does.
- Official endorsement from Cursor; this mirrors community OpenCode plugins and inherits the same ToS / breakage risk.

---

## Context: what already exists

| Piece | Status |
|-------|--------|
| LiteLLM `github_copilot/` | First-party: OAuth to Copilot seat for completions |
| LiteLLM `chatgpt/` | First-party: ChatGPT / Codex subscription |
| LiteLLM Claude subscription path | Documented under LiteLLM “subscriptions” |
| LiteLLM ↔ Cursor docs | **Reverse** only: IDE/agent traffic through LiteLLM; Cloud Agents pass-through with `CURSOR_API_KEY` |
| OpenCode Cursor plugins | `opencode-cursor-oauth` / `cursor-opencode-provider`: PKCE, model list, local OpenAI-shaped proxy, Connect-RPC to `api2.cursor.sh` `agent.v1.AgentService/Run`, tool bridging |

**Gap:** no mature LiteLLM provider that burns a Cursor Pro/seat the way `github_copilot/` burns Copilot.

---

## Target architecture

```mermaid
flowchart LR
  subgraph app [Your app or LiteLLM proxy]
    SDK["litellm.completion / acompletion"]
    Custom["CustomLLM cursor provider"]
  end
  subgraph bridge [Local bridge process]
    OA["OpenAI-compatible /v1/chat/completions"]
    H2["HTTP/2 Connect + protobuf"]
  end
  CursorAPI["Cursor agent backend"]
  SDK --> Custom
  Custom -->|"HTTP localhost"| OA
  OA --> H2
  H2 -->|"AgentService/Run"| CursorAPI
```

### Components

1. **`litellm_cursor` Python package**
   - Subclasses `litellm.llms.custom_llm.CustomLLM`
   - Implements `completion`, `acompletion`, `streaming`, `astreaming`
   - Maps LiteLLM tool schemas ↔ bridge tool-call / tool-result messages (agent-grade)
   - Registers as provider name `cursor` (models: `cursor/<model-id>`)
   - Auth library: PKCE start/poll/store + API key helpers for in-app login; CLI wraps the same module
   - CLI: `litellm-cursor login` (PKCE or API key), `litellm-cursor models`, optional `litellm-cursor serve` for the bridge

2. **Local bridge (vendored / spawned)**
   - Inspired by OpenCode’s proxy + `h2-bridge` pattern
   - Translates OpenAI Chat Completions (incl. tools + stream) into Cursor Connect-RPC runs
   - Holds OAuth refresh / API key; discovers models via Cursor’s available-models API
   - Lifecycle: started on first request or via explicit serve; health-checked by the CustomLLM

3. **Credential store**
   - e.g. `~/.config/litellm/cursor/` (tokens) and cache for model catalog
   - Align mentally with LiteLLM’s Copilot token dir layout for ops familiarity

---

## Build-out phases

### Phase 0 — Spike (validate wire path)

- Clone / study OpenCode Cursor provider source (`proxy.ts`, auth, proto, h2-bridge).
- Manually: OAuth or `crsr_` key → one non-stream Run → one stream Run → one tool round-trip.
- Decide what to vendor vs call as a subprocess vs rewrite thinly in TypeScript under `bridge/`.

### Phase 1 — Auth + model catalog

- API-key login; PKCE via CLI **and** importable library (app supplies UI / open-URL).
- Token refresh and clear error on expired / revoked auth.
- `AvailableModels` → cached JSON; always include Auto as `cursor/auto`; expose list for docs / proxy `model_list` helpers.

### Phase 2 — Chat Completions surface

- Bridge: `POST /v1/chat/completions` (sync + SSE stream).
- CustomLLM: non-stream + stream paths returning LiteLLM `ModelResponse` / `GenericStreamingChunk`.
- Smoke: `litellm.completion(model="cursor/<id>", messages=[...])`.

### Phase 3 — Agent-grade tools

- Forward OpenAI-style `tools` / `tool_calls` through the bridge into Cursor’s exec / tool message shapes (or a reduced mapping that still works for LiteLLM agent loops).
- Return tool-call deltas in streaming; accept tool-result messages on the next turn.
- Document limitations vs OpenCode’s full native-tool remap (filesystem/shell may stay host-side).

### Phase 4 — LiteLLM proxy packaging

- `register()` / entry point so `pip install litellm-cursor` enables `cursor/…`.
- Example `config.yaml` for LiteLLM proxy with `custom_provider_map` if entry points are insufficient on a given LiteLLM version.
- Logging: cost `$0` / subscription note (same idea as other seat-based providers).

### Phase 5 — Hardening

- Timeouts, retries on stale Cursor sessions, bridge crash recovery.
- Integration tests with mocked bridge; optional live tests behind an env flag.
- README: ToS warning, install, login, SDK usage, proxy usage, known gaps vs OpenCode.

---

## Suggested package layout

```text
litellm-cursor/
  pyproject.toml          # package litellm-cursor; optional entry-point litellm = cursor
  README.md
  src/litellm_cursor/
    __init__.py
    provider.py           # CustomLLM
    register.py           # register() / entry point helper
    auth.py               # PKCE + API key library API
    auth_cli.py           # login / logout CLI
    bridge_client.py      # HTTP client to local bridge
    models.py             # catalog cache helpers (incl. auto)
  bridge/                 # Node/Bun OpenAI↔Cursor translator (vendored OpenCode-inspired)
  examples/
    sdk_completion.py
    litellm_proxy_config.yaml
  tests/
```

---

## Success criteria

- After CLI login, library PKCE, or API key, `litellm.completion(model="cursor/<model>", …)` returns text from the Cursor seat; `cursor/auto` works.
- Streaming works for text deltas.
- At least one tool-call ↔ tool-result round-trip works through LiteLLM’s normal messages/tools shape.
- LiteLLM proxy can expose a public model name that routes to `cursor/…` with the bridge running locally (or as a sidecar on the same host).
- Docs clearly distinguish this from LiteLLM’s official Cursor-IDE-through-proxy integration.

---

## Risks

| Risk | Mitigation |
|------|------------|
| Cursor protocol / ToS changes | Isolate protocol in `bridge/`; pin versions; document unofficial status |
| HTTP/2 fragility in Python | Keep Connect/protobuf in Node/Bun bridge (Architecture A) |
| Tool semantics differ from OpenAI | Start with a documented subset; expand toward OpenCode’s mapping |
| Confusion with LiteLLM “Cursor Integration” | Naming + README callout: this package is **subscription upstream**, not IDE downstream |
| Auth only works interactively | Complete CLI or in-app PKCE (or set API key) before headless proxy workers start; library does not remove that ordering |

---

## References

- OpenCode-style Cursor providers: [ephraimduncan/opencode-cursor](https://github.com/ephraimduncan/opencode-cursor), [oakimov/cursor-opencode-provider](https://github.com/oakimov/cursor-opencode-provider)
- LiteLLM CustomLLM: [Custom API Server / CustomLLM](https://docs.litellm.ai/docs/providers/custom_llm_server)
- LiteLLM Copilot (pattern to emulate for seats): [GitHub Copilot provider](https://docs.litellm.ai/docs/providers/github_copilot)
- LiteLLM Cursor (opposite direction): [Cursor Integration](https://docs.litellm.ai/docs/tutorials/cursor_integration), [Cursor Cloud Agents pass-through](https://docs.litellm.ai/docs/pass_through/cursor)
- Companion usage doc: [LiteLLMUse.md](./LiteLLMUse.md)
