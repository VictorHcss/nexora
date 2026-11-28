"use client";

import { parseApiError } from "./errors";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

/** Browser-side calls go through the Next.js proxy, which attaches the httpOnly session. */
export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`/api/backend/${path.replace(/^\/+/, "")}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init.headers },
  });
  if (res.status === 401) {
    window.location.href = "/login";
  }
  const body = res.status === 204 ? null : await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, parseApiError(res.status, body));
  return body as T;
}
