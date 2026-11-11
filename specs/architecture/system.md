# System architecture

LiteLLM extension that spends a **Cursor subscription seat** on model inference. Direction of traffic: app / LiteLLM → Cursor backend (opposite of LiteLLM’s official Cursor IDE → your keys integration).

**Locked decisions:** Architecture A (Python `CustomLLM` + thin local bridge); Scope B (agent-grade: auth, models, streaming, tools); process-local bridge only.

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
| `litellm_cursor` | Python package: `CustomLLM`, register, CLI, bridge HTTP client, model cache |
| `bridge/` | Node/Bun OpenAI ↔ Cursor Connect-RPC translator (OpenCode-inspired); holds auth for upstream calls |
| Credential store | `~/.config/litellm/cursor/` tokens + model catalog cache |

## Package layout (target)

```text
litellm-cursor/
  pyproject.toml
  README.md
  src/litellm_cursor/
    __init__.py
    provider.py           # CustomLLM
    register.py           # register() / entry point helper
    auth_cli.py           # login / logout
    bridge_client.py      # HTTP client to local bridge
    models.py             # catalog cache helpers
  bridge/                 # Node/Bun OpenAI↔Cursor translator
  examples/
    sdk_completion.py
    litellm_proxy_config.yaml
  tests/
```

## Model prefix

Provider name `cursor`. Models: `cursor/<model-id>` (e.g. `cursor/composer-2`).

## Explicit non-goals

- First-party LiteLLM upstream PR (later, once stable).
- Pure-Python Connect-RPC/protobuf as MVP chassis.
- Hosted middleman / OpenRouter-style relay you operate.
- Official Cursor endorsement.
