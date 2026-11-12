# Tool calling subset

`litellm-cursor` forwards OpenAI-style tools through the local bridge into Cursor’s MCP/exec protocol. Host-side tools (filesystem, shell, etc.) remain the **caller’s** responsibility.

## Supported request fields

| Field | Support |
| --- | --- |
| `tools[].type = "function"` | Yes |
| `tools[].function.name` | Yes |
| `tools[].function.description` | Yes |
| `tools[].function.parameters` (JSON Schema object) | Yes (passed through) |
| `tool_choice` | Passed through when present; Cursor may still call tools opportunistically |
| Non-function tool types | Ignored / unsupported |

## Response shape

**Non-stream:** `choices[0].message.tool_calls[]` with `id`, `type: "function"`, `function.name`, `function.arguments` (JSON string). `finish_reason: "tool_calls"`.

**Stream:** OpenAI-compatible chunks with `delta.tool_calls` (index/id/name/arguments), then `finish_reason: "tool_calls"`.

## Follow-up turn

Send the assistant message with `tool_calls` plus `role: "tool"` messages (`tool_call_id` + content). The bridge resumes the Connect stream when possible; otherwise rebuilds conversation history.

## Known gaps vs OpenCode

- Full native Cursor FS/shell/grep remap only when matching OpenAI tool names are advertised; no local execution inside this package.
- No MCP server hosting inside litellm-cursor.
- Subagent / Task / plan tools are out of scope for the MVP subset.
- Streaming partial argument deltas may arrive as a single arguments string per tool call (not fine-grained token streaming).

Parity target for LiteLLM agent loops: one dummy function tool round-trip (request → result → final text).
