# System architecture

LiteLLM extension that spends a **Cursor subscription seat** on model inference. Direction of traffic: app / LiteLLM → Cursor backend (opposite of LiteLLM’s official Cursor IDE → your keys integration).

**Locked decisions:** Architecture A (Python `CustomLLM` + thin local bridge); Scope B (agent-grade: auth, models, streaming, tools); process-local bridge only; auth = API key + PKCE via CLI **and** library (in-app); Auto model = `cursor/auto`.

Source plan: [CursorSubLiteLLM.md](../CursorSubLiteLLM.md). Usage companion: [LiteLLMUse.md](../LiteLLMUse.md).

## Data flow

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

## Components

| Piece | Role |
| --- | --- |
| `litellm_cursor` | Python package: `CustomLLM`, register, CLI, **auth library (PKCE start/poll/store)**, bridge HTTP client, model cache |
| `bridge/` | Node/Bun OpenAI ↔ Cursor Connect-RPC translator (OpenCode-inspired); holds auth for upstream calls |
| Credential store | Default `~/.config/litellm/cursor/` (overridable path for in-app / per-user stores) + model catalog cache |

## Package layout (target)

```text
litellm-cursor/
  pyproject.toml
  README.md
  src/litellm_cursor/
    __init__.py
    provider.py           # CustomLLM
    register.py           # register() / entry point helper
    auth.py               # API key + PKCE start/poll/store/refresh (library)
    auth_cli.py           # CLI wrapper around auth.py
    bridge_client.py      # HTTP client to local bridge
    models.py             # catalog cache helpers (includes cursor/auto)
  bridge/                 # Node/Bun OpenAI↔Cursor translator
  examples/
    sdk_completion.py
    in_app_pkce.py
    litellm_proxy_config.yaml
  tests/
```

## Model prefix

Provider name `cursor`. Models: `cursor/<model-id>` (e.g. `cursor/composer-2`, **`cursor/auto`** for Cursor Auto — same idea as open-cursor `cursor-acp/auto`).

## Explicit non-goals

- First-party LiteLLM upstream PR (later, once stable).
- Pure-Python Connect-RPC/protobuf as MVP chassis.
- Hosted middleman / OpenRouter-style relay you operate.
- Official Cursor endorsement.
