import { NextResponse, type NextRequest } from "next/server";

import { frameAncestors } from "@/lib/csp";
import { SESSION_COOKIE, backendUrl } from "@/lib/session";

/**
 * Builds the redirect target from the Host header. `req.url` is unreliable behind Docker or
 * a proxy (it carries the bind address, e.g. 0.0.0.0:3000), and middleware rejects relative URLs.
 */
function redirect(req: NextRequest, path: string) {
  const host = req.headers.get("x-forwarded-host") ?? req.headers.get("host") ?? req.nextUrl.host;
  const proto = req.headers.get("x-forwarded-proto") ?? req.nextUrl.protocol.replace(":", "");
  return NextResponse.redirect(new URL(path, `${proto}://${host}`));
}

async function widgetResponse(key: string) {
  let origins: string[] = [];
  try {
    const res = await fetch(backendUrl(`webchat/public/${encodeURIComponent(key)}/config`), {
      cache: "no-store",
    });
    if (res.ok) origins = ((await res.json()) as { allowed_origins: string[] }).allowed_origins;
  } catch {
    /* backend down: fall back to the strictest policy */
  }
  const response = NextResponse.next();
  response.headers.set("Content-Security-Policy", frameAncestors(origins));
  return response;
}

export async function middleware(req: NextRequest) {
  const { pathname } = req.nextUrl;

  if (pathname.startsWith("/widget/")) return widgetResponse(pathname.split("/")[2] ?? "");

  const hasSession = req.cookies.has(SESSION_COOKIE);
  if (pathname.startsWith("/dashboard") && !hasSession) return redirect(req, "/login");
  if ((pathname === "/login" || pathname === "/register") && hasSession) {
    return redirect(req, "/dashboard");
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/dashboard/:path*", "/login", "/register", "/widget/:path*"],
  runtime: "nodejs",
};
