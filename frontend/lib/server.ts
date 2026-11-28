import "server-only";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { SESSION_COOKIE, backendUrl } from "./session";
import type { Me } from "./types";

/** Server-side: resolve the logged-in user or send them to /login. */
export async function requireMe(): Promise<Me> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) redirect("/login");
  const res = await fetch(backendUrl("auth/me"), {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });
  if (res.status === 401) redirect("/api/session/logout");
  if (!res.ok) throw new Error(`Backend error ${res.status}`);
  return (await res.json()) as Me;
}
