import { describe, expect, it } from "vitest";

import { parseApiError } from "./errors";
import { backendUrl } from "./session";
import { can } from "./types";

describe("parseApiError", () => {
  it("uses the domain error message", () => {
    expect(parseApiError(409, { error: { code: "conflict", message: "Email already registered" } }))
      .toBe("Email already registered");
  });

  it("formats FastAPI validation errors with field labels", () => {
    const body = {
      detail: [
        { loc: ["body", "email"], msg: "value is not a valid email address" },
        { loc: ["body", "password"], msg: "String should have at least 8 characters" },
      ],
    };
    expect(parseApiError(422, body)).toBe(
      "E-mail: value is not a valid email address · Senha: String should have at least 8 characters",
    );
  });

  it("falls back on status-based messages", () => {
    expect(parseApiError(403, null)).toBe("Você não tem permissão para esta ação.");
    expect(parseApiError(502, "<html>")).toMatch(/servidor/);
    expect(parseApiError(418, {})).toBe("Erro inesperado (418).");
  });
});

describe("can", () => {
  it("checks the permission list resolved by the backend", () => {
    const me = { permissions: ["departments:read" as const] };
    expect(can(me, "departments:read")).toBe(true);
    expect(can(me, "departments:manage")).toBe(false);
    expect(can(null, "departments:read")).toBe(false);
  });
});

describe("backendUrl", () => {
  it("joins base and path without duplicate slashes", () => {
    process.env.BACKEND_URL = "http://api:8000/";
    expect(backendUrl("/auth/me")).toBe("http://api:8000/api/v1/auth/me");
  });
});
