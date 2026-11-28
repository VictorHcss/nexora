/** Name of the httpOnly cookie that carries the API access token. Never readable by JS. */
export const SESSION_COOKIE = "nexora_session";

export function sessionCookieOptions(maxAgeSeconds: number) {
  return {
    httpOnly: true,
    sameSite: "lax" as const,
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: maxAgeSeconds,
  };
}

export function backendUrl(path: string): string {
  const base = (process.env.BACKEND_URL ?? "http://localhost:8000").replace(/\/+$/, "");
  const clean = path.replace(/^\/+/, "");
  return `${base}/api/v1/${clean}`;
}

/**
 * Redirect with a relative Location header. Building absolute URLs from `req.url` breaks
 * behind Docker/proxies, where the server sees its bind address (0.0.0.0) as the host.
 */
export function relativeRedirect(path: string, status = 307): Response {
  return new Response(null, { status, headers: { Location: path } });
}
