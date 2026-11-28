import { NextResponse, type NextRequest } from "next/server";

import { SESSION_COOKIE } from "@/lib/session";

/**
 * Builds the redirect target from the Host header. `req.url` is unreliable behind Docker or
 * a proxy (it carries the bind address, e.g. 0.0.0.0:3000), and middleware rejects relative URLs.
 */
function redirect(req: NextRequest, path: string) {
  const host = req.headers.get("x-forwarded-host") ?? req.headers.get("host") ?? req.nextUrl.host;
  const proto = req.headers.get("x-forwarded-proto") ?? req.nextUrl.protocol.replace(":", "");
  return NextResponse.redirect(new URL(path, `${proto}://${host}`));
}

export function middleware(req: NextRequest) {
  const hasSession = req.cookies.has(SESSION_COOKIE);
  const { pathname } = req.nextUrl;

  if (pathname.startsWith("/dashboard") && !hasSession) return redirect(req, "/login");
  if ((pathname === "/login" || pathname === "/register") && hasSession) {
    return redirect(req, "/dashboard");
  }
  return NextResponse.next();
}

export const config = { matcher: ["/dashboard/:path*", "/login", "/register"] };
