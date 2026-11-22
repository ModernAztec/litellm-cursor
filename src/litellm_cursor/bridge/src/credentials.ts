/**
 * Load Cursor credentials from the litellm-cursor config directory.
 * Shared layout with the Python auth module.
 */
import { homedir } from "node:os";
import { join } from "node:path";
import { readFile, writeFile, mkdir, chmod } from "node:fs/promises";

const REFRESH_URL =
  process.env.CURSOR_REFRESH_URL ??
  "https://api2.cursor.sh/auth/exchange_user_api_key";

export type StoredCredentials =
  | { type: "api_key"; api_key: string }
  | {
      type: "oauth";
      access: string;
      refresh: string;
      expires: number;
    };

export function getConfigDir(): string {
  return (
    process.env.LITELLM_CURSOR_CONFIG_DIR ??
    join(homedir(), ".config", "litellm", "cursor")
  );
}

export function credentialsPath(configDir = getConfigDir()): string {
  return join(configDir, "credentials.json");
}

export async function loadCredentials(
  configDir = getConfigDir(),
): Promise<StoredCredentials | null> {
  try {
    const raw = await readFile(credentialsPath(configDir), "utf8");
    const data = JSON.parse(raw) as StoredCredentials;
    if (data?.type === "api_key" && typeof data.api_key === "string") {
      return data;
    }
    if (
      data?.type === "oauth" &&
      typeof data.access === "string" &&
      typeof data.refresh === "string"
    ) {
      return data;
    }
  } catch {
    // missing or invalid
  }
  return null;
}

export function envApiKey(): string | undefined {
  return process.env.LITELLM_CURSOR_API_KEY || process.env.CURSOR_API_KEY || undefined;
}

export async function credentialsReady(
  configDir = getConfigDir(),
): Promise<boolean> {
  if (envApiKey()) {
    return true;
  }
  return (await loadCredentials(configDir)) !== null;
}

function tokenExpiry(token: string): number {
  try {
    const parts = token.split(".");
    if (parts.length !== 3 || !parts[1]) {
      return Date.now() + 3600 * 1000;
    }
    const decoded = JSON.parse(
      Buffer.from(parts[1].replace(/-/g, "+").replace(/_/g, "/"), "base64").toString(
        "utf8",
      ),
    ) as { exp?: number };
    if (typeof decoded.exp === "number") {
      return decoded.exp * 1000 - 5 * 60 * 1000;
    }
  } catch {
    // fall through
  }
  return Date.now() + 3600 * 1000;
}

async function persistOAuth(
  creds: { access: string; refresh: string; expires: number },
  configDir = getConfigDir(),
): Promise<void> {
  await mkdir(configDir, { recursive: true, mode: 0o700 });
  const path = credentialsPath(configDir);
  await writeFile(
    path,
    JSON.stringify({ type: "oauth", ...creds }, null, 2),
    { mode: 0o600 },
  );
  try {
    await chmod(path, 0o600);
  } catch {
    // best effort on platforms without chmod
  }
}

async function refreshOAuth(
  refreshToken: string,
): Promise<{ access: string; refresh: string; expires: number }> {
  const response = await fetch(REFRESH_URL, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${refreshToken}`,
      "Content-Type": "application/json",
    },
    body: "{}",
  });
  if (!response.ok) {
    const error = await response.text();
    throw new Error(
      `Cursor token refresh failed (${response.status}). Re-login with litellm-cursor login. ${error}`,
    );
  }
  const data = (await response.json()) as {
    accessToken: string;
    refreshToken?: string;
  };
  return {
    access: data.accessToken,
    refresh: data.refreshToken || refreshToken,
    expires: tokenExpiry(data.accessToken),
  };
}

export type ResolveAccessTokenOptions = {
  /** Force OAuth refresh even when the cached access token looks unexpired. */
  forceRefresh?: boolean;
};

/** Resolve a usable Bearer token for Cursor RPCs. */
export async function resolveAccessToken(
  configDir = getConfigDir(),
  options: ResolveAccessTokenOptions = {},
): Promise<string> {
  const envKey = envApiKey();
  if (envKey) {
    return envKey;
  }

  const stored = await loadCredentials(configDir);
  if (!stored) {
    throw new Error(
      "No Cursor credentials found. Run `litellm-cursor login` or set LITELLM_CURSOR_API_KEY.",
    );
  }
  if (stored.type === "api_key") {
    return stored.api_key;
  }
  if (
    !options.forceRefresh &&
    stored.access &&
    (stored.expires ?? 0) > Date.now()
  ) {
    return stored.access;
  }
  const refreshed = await refreshOAuth(stored.refresh);
  await persistOAuth(refreshed, configDir).catch(() => {});
  return refreshed.access;
}
