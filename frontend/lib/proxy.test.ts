import { describe, expect, it } from "vitest";

import { originMatchesHost } from "./proxy";

describe("originMatchesHost", () => {
  it("accepts requests from the same host", () => {
    expect(originMatchesHost("http://localhost:3000", "localhost:3000")).toBe(true);
  });

  it("rejects other origins, missing headers and garbage", () => {
    expect(originMatchesHost("https://evil.example", "localhost:3000")).toBe(false);
    expect(originMatchesHost("http://localhost:3001", "localhost:3000")).toBe(false);
    expect(originMatchesHost(null, "localhost:3000")).toBe(false);
    expect(originMatchesHost("http://localhost:3000", null)).toBe(false);
    expect(originMatchesHost("not a url", "localhost:3000")).toBe(false);
  });
});
