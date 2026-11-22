import { afterEach, describe, expect, test } from "bun:test";
import {
  credentialsPath,
  credentialsReady,
  envApiKey,
  getConfigDir,
} from "../src/credentials";
import {
  isAuthRelatedMessage,
  normalizeOpenAIModelId,
} from "../src/proxy";

describe("credentials helpers", () => {
  const prevConfig = process.env.LITELLM_CURSOR_CONFIG_DIR;
  const prevLiteKey = process.env.LITELLM_CURSOR_API_KEY;
  const prevCursorKey = process.env.CURSOR_API_KEY;

  afterEach(() => {
    if (prevConfig === undefined) delete process.env.LITELLM_CURSOR_CONFIG_DIR;
    else process.env.LITELLM_CURSOR_CONFIG_DIR = prevConfig;
    if (prevLiteKey === undefined) delete process.env.LITELLM_CURSOR_API_KEY;
    else process.env.LITELLM_CURSOR_API_KEY = prevLiteKey;
    if (prevCursorKey === undefined) delete process.env.CURSOR_API_KEY;
    else process.env.CURSOR_API_KEY = prevCursorKey;
  });

  test("config dir honors env override", () => {
    process.env.LITELLM_CURSOR_CONFIG_DIR = "/tmp/litellm-cursor-test-cfg";
    expect(getConfigDir()).toBe("/tmp/litellm-cursor-test-cfg");
    expect(credentialsPath()).toBe(
      "/tmp/litellm-cursor-test-cfg/credentials.json",
    );
  });

  test("credentialsReady is true when LITELLM_CURSOR_API_KEY is set without file", async () => {
    process.env.LITELLM_CURSOR_CONFIG_DIR =
      "/tmp/litellm-cursor-missing-creds-" + crypto.randomUUID();
    delete process.env.CURSOR_API_KEY;
    process.env.LITELLM_CURSOR_API_KEY = "test-env-api-key";
    expect(envApiKey()).toBe("test-env-api-key");
    expect(await credentialsReady()).toBe(true);
  });

  test("credentialsReady is true when CURSOR_API_KEY is set without file", async () => {
    process.env.LITELLM_CURSOR_CONFIG_DIR =
      "/tmp/litellm-cursor-missing-creds-" + crypto.randomUUID();
    delete process.env.LITELLM_CURSOR_API_KEY;
    process.env.CURSOR_API_KEY = "cursor-env-key";
    expect(await credentialsReady()).toBe(true);
  });

  test("credentialsReady is false with neither env key nor credentials file", async () => {
    process.env.LITELLM_CURSOR_CONFIG_DIR =
      "/tmp/litellm-cursor-missing-creds-" + crypto.randomUUID();
    delete process.env.LITELLM_CURSOR_API_KEY;
    delete process.env.CURSOR_API_KEY;
    expect(await credentialsReady()).toBe(false);
  });
});

describe("proxy helpers", () => {
  test("normalizeOpenAIModelId strips prefix and maps default → auto", () => {
    expect(normalizeOpenAIModelId("cursor/auto")).toBe("auto");
    expect(normalizeOpenAIModelId("auto")).toBe("auto");
    expect(normalizeOpenAIModelId("cursor/default")).toBe("auto");
    expect(normalizeOpenAIModelId("default")).toBe("auto");
    expect(normalizeOpenAIModelId("composer-1")).toBe("composer-1");
    expect(normalizeOpenAIModelId("cursor/composer-1")).toBe("composer-1");
  });

  test("isAuthRelatedMessage detects auth/session failures", () => {
    expect(isAuthRelatedMessage("Connect error unauthenticated: bad token")).toBe(
      true,
    );
    expect(isAuthRelatedMessage("HTTP 401 unauthorized")).toBe(true);
    expect(isAuthRelatedMessage("permission_denied")).toBe(true);
    expect(isAuthRelatedMessage("rate limit exceeded")).toBe(false);
  });
});
