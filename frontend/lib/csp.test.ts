import { describe, expect, it } from "vitest";

import { frameAncestors } from "./csp";

describe("frameAncestors", () => {
  it("always allows Nexora itself and lists the widget's origins", () => {
    expect(frameAncestors(["https://www.loja.com.br", "http://localhost:8080"])).toBe(
      "frame-ancestors 'self' https://www.loja.com.br http://localhost:8080",
    );
    expect(frameAncestors([])).toBe("frame-ancestors 'self'");
  });

  it("drops anything that is not a plain origin (no header injection)", () => {
    expect(frameAncestors(["https://ok.com", "https://x.com; script-src *", "*", "https://a.com/path"])).toBe(
      "frame-ancestors 'self' https://ok.com",
    );
  });
});
