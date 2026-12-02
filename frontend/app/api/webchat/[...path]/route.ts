import { NextResponse, type NextRequest } from "next/server";

import { isSameOrigin } from "@/lib/proxy";
import { backendUrl } from "@/lib/session";

type Ctx = { params: Promise<{ path: string[] }> };

// Only the public widget API is reachable through this route; staff APIs go through
// /api/backend with the session cookie.
const ALLOWED_PREFIXES = ["public", "visitor"];

async function forward(req: NextRequest, { params }: Ctx) {
  const { path } = await params;
  if (!ALLOWED_PREFIXES.includes(path[0] ?? "")) {
    return NextResponse.json({ error: { message: "Not found" } }, { status: 404 });
  }
  if (!isSameOrigin(req)) {
    return NextResponse.json({ error: { message: "Forbidden" } }, { status: 403 });
  }

  const headers: Record<string, string> = {};
  const token = req.headers.get("x-visitor-token");
  if (token) headers["x-visitor-token"] = token;
  // The visitor's IP, for the backend's per-IP session limit.
  const ip = req.headers.get("x-forwarded-for")?.split(",")[0]?.trim() || req.headers.get("x-real-ip");
  if (ip) headers["x-forwarded-for"] = ip;
  const hasBody = !["GET", "HEAD"].includes(req.method);
  if (hasBody) headers["content-type"] = "application/json";

  const res = await fetch(
    backendUrl(`webchat/${path.map(encodeURIComponent).join("/")}`) + req.nextUrl.search,
    { method: req.method, headers, body: hasBody ? await req.text() : undefined, cache: "no-store" },
  );
  return new NextResponse(await res.text(), {
    status: res.status,
    headers: { "Content-Type": res.headers.get("content-type") ?? "application/json" },
  });
}

export { forward as GET, forward as POST };
