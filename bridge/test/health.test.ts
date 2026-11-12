import { describe, expect, test } from "bun:test";
import { credentialsPath, getConfigDir } from "../src/credentials";

describe("credentials helpers", () => {
  test("config dir honors env override", () => {
    const prev = process.env.LITELLM_CURSOR_CONFIG_DIR;
    process.env.LITELLM_CURSOR_CONFIG_DIR = "/tmp/litellm-cursor-test-cfg";
    try {
      expect(getConfigDir()).toBe("/tmp/litellm-cursor-test-cfg");
      expect(credentialsPath()).toBe(
        "/tmp/litellm-cursor-test-cfg/credentials.json",
      );
    } finally {
      if (prev === undefined) delete process.env.LITELLM_CURSOR_CONFIG_DIR;
      else process.env.LITELLM_CURSOR_CONFIG_DIR = prev;
    }
  });
});
