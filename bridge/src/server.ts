#!/usr/bin/env bun
/**
 * Standalone OpenAI-compatible bridge for litellm-cursor.
 * Translates /v1/chat/completions ↔ Cursor AgentService/Run (Connect-RPC).
 */
import { startProxy, stopProxy } from "./proxy";
import { getCursorModels } from "./cursor-models";
import {
  credentialsReady,
  getConfigDir,
  resolveAccessToken,
} from "./credentials";

function parseArgs(argv: string[]): { port: number; help: boolean } {
  let port = Number(process.env.PORT || process.env.LITELLM_CURSOR_BRIDGE_PORT || 8765);
  let help = false;
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i]!;
    if (arg === "--help" || arg === "-h") help = true;
    if ((arg === "--port" || arg === "-p") && argv[i + 1]) {
      port = Number(argv[++i]);
    }
    if (arg.startsWith("--port=")) {
      port = Number(arg.slice("--port=".length));
    }
  }
  return { port, help };
}

async function main(): Promise<void> {
  const { port, help } = parseArgs(process.argv.slice(2));
  if (help) {
    console.log(`Usage: bun run src/server.ts [--port 8765]

Environment:
  LITELLM_CURSOR_CONFIG_DIR   Credential store (default ~/.config/litellm/cursor)
  LITELLM_CURSOR_API_KEY      Override API key / access token
  CURSOR_API_URL              Cursor API host (default https://api2.cursor.sh)
`);
    process.exit(0);
  }

  const configDir = getConfigDir();
  const ready = await credentialsReady(configDir);
  if (!ready && !process.env.LITELLM_CURSOR_API_KEY && !process.env.CURSOR_API_KEY) {
    console.error(
      `No credentials in ${configDir}. Run \`litellm-cursor login\` first (or set LITELLM_CURSOR_API_KEY).`,
    );
    process.exit(1);
  }

  let models: Array<{ id: string; name: string }> = [
    { id: "auto", name: "Auto" },
  ];
  try {
    const token = await resolveAccessToken(configDir);
    models = await getCursorModels(token);
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    console.warn(`Model discovery failed, using Auto fallback: ${message}`);
  }

  const bound = await startProxy({
    port,
    hostname: "127.0.0.1",
    getAccessToken: () => resolveAccessToken(configDir),
    credentialsReady: () => credentialsReady(configDir),
    models,
  });

  console.log(`litellm-cursor bridge listening on http://127.0.0.1:${bound}`);
  console.log(`  health:  GET  /health`);
  console.log(`  models:  GET  /v1/models`);
  console.log(`  chat:    POST /v1/chat/completions`);

  const shutdown = () => {
    stopProxy();
    process.exit(0);
  };
  process.on("SIGINT", shutdown);
  process.on("SIGTERM", shutdown);
}

main().catch((err) => {
  console.error(err instanceof Error ? err.message : err);
  process.exit(1);
});
