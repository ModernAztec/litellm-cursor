# Bridge chassis decision (F-02)

**Decision:** Thin TypeScript rewrite under `bridge/`, adapted from the MIT-licensed [ephraimduncan/opencode-cursor](https://github.com/ephraimduncan/opencode-cursor) OpenAI proxy + `h2-bridge` (not a wholesale fork of oakimov/cursor-opencode-provider).

## Rationale

| Option | Pros | Cons | Verdict |
| --- | --- | --- | --- |
| Vendor OpenCode plugin as subprocess | Fast | Coupled to OpenCode auth/plugin APIs; wrong credential paths | Reject |
| Thin TS rewrite (this choice) | Keeps Architecture A; isolates protocol; MIT reuse of proven proxy/proto/h2 | Must track Cursor protocol breakage | **Accept** |
| Pure-Python Connect/protobuf MVP | Single language | HTTP/2 fragility; delayed agent-grade tools | Reject for MVP |

## What lives where

| Layer | Ownership |
| --- | --- |
| Python `litellm_cursor` | CustomLLM, auth library/CLI, model cache, bridge HTTP client, register/proxy packaging |
| `bridge/` (Bun + Node `h2-bridge.mjs`) | OpenAI `/v1/chat/completions` ↔ Connect-RPC `AgentService/Run`, tool mapping, unary model RPC |

## Wire facts (from source study)

| Item | Value |
| --- | --- |
| API host | `https://api2.cursor.sh` (override `CURSOR_API_URL`) |
| Run RPC | `POST /agent.v1.AgentService/Run` (`application/connect+proto`) |
| Models RPC | `POST /agent.v1.AgentService/GetUsableModels` (unary proto via h2-bridge) |
| PKCE login | `https://cursor.com/loginDeepControl?challenge&uuid&mode=login&redirectTarget=cli` |
| PKCE poll | `GET https://api2.cursor.sh/auth/poll?uuid=&verifier=` |
| Refresh | `POST https://api2.cursor.sh/auth/exchange_user_api_key` Bearer refresh |
| Auto wire id | Public `auto` → Run `modelId` **`default`** |
| HTTP/2 | Node child `h2-bridge.mjs` (Bun’s `node:http2` is unreliable) |
| Client headers | `x-cursor-client-type: cli`, `x-cursor-client-version`, `authorization: Bearer …` |

## License / attribution

Vendored/adapted files under `bridge/src/` carry MIT terms from opencode-cursor; see `bridge/VENDOR_LICENSE_opencode-cursor.txt` and file headers. Do not strip copyright notices.

## Breakage detection

- Pin Bun runtime in README; keep `@bufbuild/protobuf` major aligned with generated `agent_pb.ts`.
- Health + sync completion smoke (`LITELLM_CURSOR_LIVE=1`) after Cursor client updates.
- On Connect/proto errors, fail with HTTP 4xx/5xx JSON — never hang SSE.
