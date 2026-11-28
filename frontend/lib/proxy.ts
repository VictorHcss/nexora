import { NextResponse, type NextRequest } from "next/server";

import { SESSION_COOKIE, backendUrl, sessionCookieOptions } from "./session";

/** Rejects state-changing requests that do not come from our own origin (CSRF defence). */
export function isSameOrigin(req: NextRequest): boolean {
  if (["GET", "HEAD", "OPTIONS"].includes(req.method)) return true;
  return originMatchesHost(req.headers.get("origin"), req.headers.get("x-forwarded-host") ?? req.headers.get("host"));
}

/**
 * Compares against the Host header rather than `req.nextUrl.origin`: behind Docker or a
 * reverse proxy the server sees its bind address (e.g. 0.0.0.0:3000), not the public host.
 */
export function originMatchesHost(origin: string | null, host: string | null): boolean {
  if (!origin || !host) return false;
  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
}

/** Exchanges credentials with the backend and stores the token in an httpOnly cookie. */
export async function issueSession(req: NextRequest, backendPath: string): Promise<NextResponse> {
  if (!isSameOrigin(req)) return NextResponse.json({ error: { message: "Forbidden" } }, { status: 403 });

  const res = await fetch(backendUrl(backendPath), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: await req.text(),
    cache: "no-store",
  });
  const body = await res.json().catch(() => null);
  if (!res.ok) return NextResponse.json(body, { status: res.status });

  const response = NextResponse.json({ ok: true });
  response.cookies.set(SESSION_COOKIE, body.access_token, sessionCookieOptions(body.expires_in));
  return response;
}
