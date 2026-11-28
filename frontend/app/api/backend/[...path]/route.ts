import { NextResponse, type NextRequest } from "next/server";

import { isSameOrigin } from "@/lib/proxy";
import { SESSION_COOKIE, backendUrl } from "@/lib/session";

type Ctx = { params: Promise<{ path: string[] }> };

/**
 * Backend-for-frontend proxy: the browser never sees the access token. It sends the
 * httpOnly cookie to this route, which forwards the call with an Authorization header.
 */
async function forward(req: NextRequest, { params }: Ctx) {
  if (!isSameOrigin(req)) {
    return NextResponse.json({ error: { message: "Forbidden" } }, { status: 403 });
  }
  const token = req.cookies.get(SESSION_COOKIE)?.value;
  if (!token) return NextResponse.json({ error: { message: "Not authenticated" } }, { status: 401 });

  const { path } = await params;
  const target = backendUrl(path.map(encodeURIComponent).join("/")) + req.nextUrl.search;
  const hasBody = !["GET", "HEAD"].includes(req.method);

  const res = await fetch(target, {
    method: req.method,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(hasBody ? { "Content-Type": "application/json" } : {}),
    },
    body: hasBody ? await req.text() : undefined,
    cache: "no-store",
  });

  if (res.status === 204) return new NextResponse(null, { status: 204 });
  return new NextResponse(await res.text(), {
    status: res.status,
    headers: { "Content-Type": res.headers.get("content-type") ?? "application/json" },
  });
}

export { forward as GET, forward as POST, forward as PATCH, forward as PUT, forward as DELETE };
