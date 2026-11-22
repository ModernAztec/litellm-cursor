/**
 * Cursor exec #36 (mcp_state_exec_args / mcp_state_exec_result) is missing from
 * the vendored agent_pb.ts. Encode/decode it with hand-rolled protobuf so tool
 * calls do not hang waiting for a reply.
 */
import { create, toBinary } from "@bufbuild/protobuf";
import {
  ExecClientMessageSchema,
  McpToolDefinitionSchema,
  type ExecServerMessage,
  type McpToolDefinition,
} from "./proto/agent_pb";

function encodeVarint(n: number): Uint8Array {
  const bytes: number[] = [];
  let x = n >>> 0;
  while (x > 0x7f) {
    bytes.push((x & 0x7f) | 0x80);
    x >>>= 7;
  }
  bytes.push(x);
  return Uint8Array.from(bytes);
}

function encodeTag(field: number, wireType: number): Uint8Array {
  return encodeVarint((field << 3) | wireType);
}

function encodeBytesField(field: number, data: Uint8Array): Uint8Array {
  const tag = encodeTag(field, 2);
  const len = encodeVarint(data.byteLength);
  const out = new Uint8Array(tag.length + len.length + data.byteLength);
  out.set(tag, 0);
  out.set(len, tag.length);
  out.set(data, tag.length + len.length);
  return out;
}

function encodeStringField(field: number, value: string): Uint8Array {
  return encodeBytesField(field, new TextEncoder().encode(value));
}

function concatBytes(parts: Uint8Array[]): Uint8Array {
  const total = parts.reduce((n, p) => n + p.byteLength, 0);
  const out = new Uint8Array(total);
  let offset = 0;
  for (const p of parts) {
    out.set(p, offset);
    offset += p.byteLength;
  }
  return out;
}

/** True when ExecServerMessage carries unknown field 36 (mcp_state_exec_args). */
export function hasMcpStateExecArgs(execMsg: ExecServerMessage): boolean {
  const unknown = (execMsg as unknown as { $unknown?: Array<{ no: number }> })
    .$unknown;
  return Boolean(unknown?.some((u) => u.no === 36));
}

/** Parse server_identifiers from unknown field 36 payload (best-effort). */
export function parseMcpStateServerIdentifiers(
  execMsg: ExecServerMessage,
): string[] {
  const unknown = (
    execMsg as unknown as { $unknown?: Array<{ no: number; data: Uint8Array }> }
  ).$unknown;
  const field = unknown?.find((u) => u.no === 36);
  if (!field?.data) return [];
  const ids: string[] = [];
  const data = field.data;
  let i = 0;
  while (i < data.length) {
    const tag = data[i++]!;
    const fieldNo = tag >>> 3;
    const wt = tag & 7;
    if (wt === 2) {
      let len = 0;
      let shift = 0;
      while (i < data.length) {
        const b = data[i++]!;
        len |= (b & 0x7f) << shift;
        if ((b & 0x80) === 0) break;
        shift += 7;
      }
      const slice = data.subarray(i, i + len);
      i += len;
      if (fieldNo === 1) {
        ids.push(new TextDecoder().decode(slice));
      }
    } else if (wt === 0) {
      while (i < data.length && data[i++]! & 0x80) {
        /* skip varint */
      }
    } else {
      break;
    }
  }
  return ids.filter(Boolean);
}

/**
 * Build Connect-framed AgentClientMessage bytes answering mcp_state_exec_args.
 */
export function buildMcpStateExecClientFrame(
  execMsg: ExecServerMessage,
  mcpTools: McpToolDefinition[],
  serverIdentifiers: readonly string[],
): Uint8Array {
  const wanted =
    serverIdentifiers.length > 0 ? new Set(serverIdentifiers) : undefined;

  const byProvider = new Map<string, McpToolDefinition[]>();
  for (const tool of mcpTools) {
    const identifier = tool.providerIdentifier || "opencode";
    if (wanted && !wanted.has(identifier)) continue;
    const list = byProvider.get(identifier) ?? [];
    list.push(tool);
    byProvider.set(identifier, list);
  }

  // McpStateSuccess.servers = repeated McpStateServer
  const serverMessages: Uint8Array[] = [];
  for (const [identifier, tools] of byProvider) {
    const toolBins = tools.map((t) =>
      encodeBytesField(5, toBinary(McpToolDefinitionSchema, t)),
    );
    const serverMsg = concatBytes([
      encodeStringField(1, identifier), // server_name
      encodeStringField(2, identifier), // server_identifier
      ...toolBins,
      encodeStringField(7, "connected"), // status
    ]);
    serverMessages.push(encodeBytesField(1, serverMsg)); // servers = field 1
  }

  const success = concatBytes(serverMessages); // McpStateSuccess
  const result = encodeBytesField(1, success); // McpStateExecResult.success = 1

  // Encode ExecClientMessage with known fields via protobuf, then append raw field 36.
  const base = create(ExecClientMessageSchema, {
    id: execMsg.id,
    execId: execMsg.execId,
  });
  const baseBytes = toBinary(ExecClientMessageSchema, base);
  const withResult = concatBytes([baseBytes, encodeBytesField(36, result)]);

  // AgentClientMessage.exec_client_message = field 2
  return encodeBytesField(2, withResult);
}

/** Convenience: detect + build response bytes (unframed protobuf body). */
export function maybeBuildMcpStateResponse(
  execMsg: ExecServerMessage,
  mcpTools: McpToolDefinition[],
): Uint8Array | null {
  if (execMsg.message.case || !hasMcpStateExecArgs(execMsg)) return null;
  const ids = parseMcpStateServerIdentifiers(execMsg);
  return buildMcpStateExecClientFrame(execMsg, mcpTools, ids);
}
