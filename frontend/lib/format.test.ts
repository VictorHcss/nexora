import { describe, expect, it } from "vitest";

import { formatPhone } from "./format";

describe("formatPhone", () => {
  it("formats Brazilian mobile and landline numbers", () => {
    expect(formatPhone("5511999999999")).toBe("+55 (11) 99999-9999");
    expect(formatPhone("551133334444")).toBe("+55 (11) 3333-4444");
  });

  it("falls back to + and digits for other countries", () => {
    expect(formatPhone("14155552671")).toBe("+14155552671");
  });
});
