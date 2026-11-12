# Specifications

`litellm-cursor` is a LiteLLM custom provider that burns a **Cursor Pro/seat** for inference (app → Cursor), not LiteLLM’s official Cursor-IDE-through-proxy path.

Each feature spec is one **completable chunk**: purpose, architecture delta, work blocks, acceptance criteria, and test plan. A feature is **not done** until its listed tests pass.

## Context documents

| Document | Contents |
| --- | --- |
| [System architecture](architecture/system.md) | Components, data flow, layout, non-goals |
| [Build plan](CursorSubLiteLLM.md) | Locked decisions, phases, risks, references |
| [LiteLLM usage](LiteLLMUse.md) | How apps consume LiteLLM + `cursor/…` (canonical: [../docs/using-litellm.md](../docs/using-litellm.md)) |
| [Cloud / self-host notes](Cloud-Self-Host.md) | Hosting context (orthogonal to this provider) |

## Locked stack

| Piece | Choice |
| --- | --- |
| Python surface | LiteLLM `CustomLLM` (`completion` / `acompletion` / stream) |
| Protocol chassis | Local Node/Bun bridge (Connect-RPC + protobuf), not pure-Python MVP |
| Auth | API key (`crsr_…`) **and** PKCE via **CLI** and **library API** (in-app login; app owns UI) |
| Provider id | `cursor` → models `cursor/<model-id>`; **Auto** = `cursor/auto` (alias `cursor/default` if needed) |
| Distribution | Installable package + `register()` / entry points; proxy example config |

## Features

| Spec | Chunk | Depends on | Required by |
| --- | --- | --- | --- |
| [F-01 Package foundation](features/01-package-foundation.md) | Repo layout, pyproject, CLI stub, test harness | — | All |
| [F-02 Wire-path spike](features/02-wire-path-spike.md) | Study OpenCode path; prove non-stream / stream / tool Run | F-01 | F-03–F-05 |
| [F-03 Auth & credentials](features/03-auth-and-credentials.md) | API key; CLI PKCE; library PKCE for in-app; store/refresh/logout | F-01, F-02 | F-04–F-06 |
| [F-04 Model catalog](features/04-model-catalog.md) | AvailableModels → cache; always include `cursor/auto` | F-03 | F-06, F-08 |
| [F-05 Bridge chat completions](features/05-bridge-chat-completions.md) | Bridge `POST /v1/chat/completions` sync + SSE | F-02, F-03 | F-06, F-07 |
| [F-06 CustomLLM provider](features/06-customllm-provider.md) | Python CustomLLM + bridge client; text smoke | F-04, F-05 | F-07, F-08 |
| [F-07 Agent-grade tools](features/07-agent-tools.md) | tools / tool_calls / tool results through LiteLLM shape | F-06 | F-09 |
| [F-08 Proxy packaging](features/08-proxy-packaging.md) | register / entry points, proxy yaml, $0 cost note | F-06 | F-09 |
| [F-09 Hardening & docs](features/09-hardening-and-docs.md) | Timeouts, recovery, tests, README ToS callout | F-07, F-08 | — |

## Implementation order

```mermaid
flowchart TD
  f01[F-01 Package foundation]
  f02[F-02 Wire-path spike]
  f03[F-03 Auth and credentials]
  f04[F-04 Model catalog]
  f05[F-05 Bridge chat completions]
  f06[F-06 CustomLLM provider]
  f07[F-07 Agent-grade tools]
  f08[F-08 Proxy packaging]
  f09[F-09 Hardening and docs]

  f01 --> f02
  f01 --> f03
  f02 --> f03
  f02 --> f05
  f03 --> f04
  f03 --> f05
  f04 --> f06
  f05 --> f06
  f06 --> f07
  f06 --> f08
  f07 --> f09
  f08 --> f09
```

## Success criteria (product)

- After CLI login, library PKCE, or API key, `litellm.completion(model="cursor/<model>", …)` returns text from the Cursor seat; `cursor/auto` is supported.
- Streaming works for text deltas.
- At least one tool-call ↔ tool-result round-trip works through LiteLLM’s normal messages/tools shape.
- LiteLLM proxy can expose a public model name that routes to `cursor/…` with the bridge on the same host.
- Docs clearly distinguish this from LiteLLM’s official Cursor-IDE-through-proxy integration.

## Definition of done (per feature)

- All work blocks for that feature are checked off or explicitly deferred with a follow-up note.
- Acceptance criteria met.
- Unit tests in the feature’s test plan pass; live tests pass when `LITELLM_CURSOR_LIVE=1` (and credentials exist) or are skipped cleanly when unset.
