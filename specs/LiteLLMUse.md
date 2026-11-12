# Using LiteLLM in a Project (API Keys, Local, Subscriptions, Cursor)

> **Canonical copy for users:** [../docs/using-litellm.md](../docs/using-litellm.md) (updated for the implemented `litellm-cursor` package). This specs file is kept as historical context for the build plan.

Practical guide for wiring apps through [LiteLLM](https://docs.litellm.ai/) so providers are swappable: direct API keys, local models, and subscription seats (Copilot, ChatGPT/Codex, Claude, and Cursor via `litellm-cursor`).

**Last updated:** November 2026. Verify model IDs and auth flows against current LiteLLM docs before shipping.

Companion build plan for Cursor-as-upstream: [CursorSubLiteLLM.md](./CursorSubLiteLLM.md).

---

## What LiteLLM is for

LiteLLM gives one OpenAI-shaped interface (`completion`, streaming, tools, embeddings where supported) across many backends. Use it when a project should not hard-code a single vendor SDK.

| Backend type | Example model string | Auth |
|--------------|----------------------|------|
| Direct cloud API | `openai/gpt-4o`, `anthropic/claude-sonnet-4-5` | API key env vars |
| Local | `ollama/llama3.2`, `ollama_chat/…` | Usually none; `api_base` |
| Subscription seat (built-in) | `github_copilot/…`, `chatgpt/…` | OAuth / device flow |
| Subscription seat (planned) | `cursor/…` via `litellm-cursor` | API key, CLI PKCE, or in-app PKCE via library |
| OpenAI-compatible gateway | `openai/…` + custom `api_base` | Whatever that gateway expects |

---

## Install

```bash
pip install litellm
# Optional extras as needed:
pip install 'litellm[proxy]'   # run the gateway
pip install 'litellm[mcp]'     # needed for some subscription providers (e.g. chatgpt/)
```

Planned Cursor addon (not upstream yet):

```bash
pip install litellm-cursor   # proposed package name
# or: pip install -e ./litellm-cursor
```

---

## Pattern 1 — SDK in your app

```python
from litellm import completion

response = completion(
    model="anthropic/claude-sonnet-4-5",  # or openai/..., ollama/..., github_copilot/..., cursor/...
    messages=[{"role": "user", "content": "Summarize this repo's README."}],
)
print(response.choices[0].message.content)
```

Switch providers by changing the `model` string (and ensuring credentials exist). Keep prompts and tool loops provider-agnostic.

### Streaming

```python
stream = completion(
    model="openai/gpt-4o-mini",
    messages=[{"role": "user", "content": "Hello"}],
    stream=True,
)
for chunk in stream:
    delta = chunk.choices[0].delta.content
    if delta:
        print(delta, end="", flush=True)
```

### Local (Ollama)

```bash
# terminal: ollama serve && ollama pull llama3.2
```

```python
completion(
    model="ollama/llama3.2",
    messages=[{"role": "user", "content": "Hi"}],
    api_base="http://localhost:11434",
)
```

---

## Pattern 2 — LiteLLM proxy (recommended for teams / multiple apps)

Run one OpenAI-compatible gateway; apps only know `base_url` + a LiteLLM key.

```bash
litellm --config config.yaml --port 4000
```

Minimal `config.yaml`:

```yaml
model_list:
  - model_name: fast
    litellm_params:
      model: openai/gpt-4o-mini
      api_key: os.environ/OPENAI_API_KEY

  - model_name: strong
    litellm_params:
      model: anthropic/claude-sonnet-4-5
      api_key: os.environ/ANTHROPIC_API_KEY

  - model_name: local
    litellm_params:
      model: ollama/llama3.2
      api_base: http://localhost:11434

general_settings:
  master_key: os.environ/LITELLM_MASTER_KEY
```

App side:

```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:4000/v1", api_key="sk-…")  # LiteLLM virtual/master key
client.chat.completions.create(model="strong", messages=[{"role": "user", "content": "Hi"}])
```

Benefits: central logging, budgets, fallbacks, one key rotation point.

---

## Subscription paths (built-in)

LiteLLM already supports several **seat → completions** providers. Details change; use the official pages:

- [Claude, Codex, and Copilot subscriptions](https://docs.litellm.ai/docs/subscriptions)
- [GitHub Copilot](https://docs.litellm.ai/docs/providers/github_copilot) — `github_copilot/…`, device/OAuth, per-user on the proxy
- [ChatGPT / Codex subscription](https://docs.litellm.ai/docs/providers/chatgpt) — `chatgpt/…`, device flow; often Responses-first

### Copilot (SDK sketch)

```python
from litellm import completion

# First call may print a GitHub device-flow URL/code; token cached under ~/.config/litellm/github_copilot/
response = completion(
    model="github_copilot/gpt-4o",
    messages=[{"role": "user", "content": "Write a hello world in Python"}],
)
```

On the **proxy**, prefer per-user OAuth credentials so each developer burns their own Copilot plan (see LiteLLM Copilot gateway docs).

### ChatGPT / Codex

```python
import litellm

# Prefer Responses for Codex-oriented models; chat may be bridged.
litellm.responses(model="chatgpt/gpt-5", input=[{"role": "user", "content": "Hello"}])
```

Sign in via device flow **before** starting multi-worker proxy processes when interactive login is required.

---

## Cursor paths (two different directions)

Do not mix these up:

| Path | Direction | Status | Use when |
|------|-----------|--------|----------|
| **A. Cursor IDE → LiteLLM** | Cursor settings override base URL to your proxy | Official LiteLLM tutorial (best-effort) | You want Cursor to call **your** keys/models with logging/budgets |
| **B. LiteLLM → Cursor seat** | App calls `cursor/…` via subscription addon | **Planned** (`litellm-cursor`, Architecture A + agent-grade) | You want code to spend a **Cursor subscription** like Copilot |

### Path A — Cursor IDE through LiteLLM (exists today)

From [Cursor Integration](https://docs.litellm.ai/docs/tutorials/cursor_integration):

1. Run LiteLLM proxy with your real providers (`openai/…`, `anthropic/…`, etc.).
2. In Cursor → Settings → Models: enable override OpenAI base URL → `https://<your-proxy>/cursor`.
3. Use a LiteLLM virtual key + a **public model name** from the proxy.
4. Proxy must be reachable from Cursor’s servers (not a private-only localhost without a tunnel).

There is also a **Cloud Agents** pass-through (`/cursor/...` → `api.cursor.com`) with `CURSOR_API_KEY` for agent management APIs — still not “chat completions billed to Pro for arbitrary LiteLLM callers.”

### Path B — LiteLLM using Cursor subscription (planned)

Goal (see [CursorSubLiteLLM.md](./CursorSubLiteLLM.md)):

```text
Your app → litellm (CustomLLM "cursor") → local OpenAI-compatible bridge → Cursor AgentService/Run
```

Intended usage once built:

```bash
litellm-cursor login          # CLI PKCE (browser) or paste crsr_ API key
litellm-cursor models         # includes cursor/auto
```

```python
from litellm import completion
# after pip install litellm-cursor + register + credentials
completion(
    model="cursor/auto",  # Cursor Auto (open-cursor: cursor-acp/auto); or cursor/composer-2, …
    messages=[{"role": "user", "content": "Refactor this function"}],
    tools=[...],  # agent-grade scope: tool round-trips supported
)
```

In-app PKCE (app owns UI; library owns handshake):

```python
from litellm_cursor import auth

session = auth.start_pkce_login()
# app: open session.login_url in browser / WebView / show to user
tokens = auth.poll_pkce_login(session)
auth.store_tokens(tokens)  # default store, or pass a per-user path
```

Proxy sketch (after package registers the provider):

```yaml
model_list:
  - model_name: cursor-auto
    litellm_params:
      model: cursor/auto   # or a concrete Cursor model id

# Ensure litellm-cursor is installed and registered before the proxy starts.
# Bridge process must be running on the same host (or sidecar).
```

**Constraints to plan for:**

- Unofficial Cursor protocol; expect breakage when Cursor changes the agent API.
- Auth is interactive or file-based (CLI, in-app library PKCE, or API key); complete login before headless proxy workers start.
- You are not avoiding hosted inference — Cursor’s backend still runs the model; you only avoid a third-party router like OpenRouter.

---

## Choosing a path for a new project

```mermaid
flowchart TD
  start[Need LLM in an app]
  start --> q1{Must use an IDE subscription seat?}
  q1 -->|No| keys[API keys + LiteLLM SDK or proxy]
  q1 -->|Copilot| copilot[github_copilot/]
  q1 -->|ChatGPT Codex| chatgpt[chatgpt/]
  q1 -->|Claude Max/Pro coding| claudeSub[LiteLLM Claude subscription docs]
  q1 -->|Cursor Pro seat| cursorUp[litellm-cursor Path B]
  keys --> local{Also want local?}
  local -->|Yes| ollama[ollama/ or OpenAI-compatible api_base]
  local -->|No| cloud[openai/ anthropic/ etc.]
  start --> ide{Using Cursor IDE but paying API elsewhere?}
  ide -->|Yes| cursorDown[Path A: Cursor base URL to LiteLLM proxy]
```

---

## Project checklist

1. Pick **SDK-only** vs **proxy** (proxy if multiple services or you need spend controls).
2. Put secrets in env / secret store; never commit keys or OAuth token files.
3. Use stable **public model names** in app config; map them in LiteLLM `model_list`.
4. For subscriptions, document the **login step** in onboarding (device flow / CLI PKCE / in-app PKCE / API key).
5. For Cursor: explicitly choose Path A (IDE → proxy) vs Path B (seat → LiteLLM); they solve different problems.
6. Add fallbacks in the proxy (`router_settings.fallbacks`) if one provider flaps.
7. Log `model` + provider in your app for debugging when aliases hide the real backend.

---

## Related research notes

- [CursorSubLiteLLM.md](./CursorSubLiteLLM.md) — build plan, repo name `litellm-cursor`, Architecture A + agent-grade scope
- LiteLLM local: Ollama provider docs
- Alternatives if you only need TS UI streaming: Vercel AI SDK; if you only need a hosted multi-model router: OpenRouter (different tradeoff: their infra in the middle)
