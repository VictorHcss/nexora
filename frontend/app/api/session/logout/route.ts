import { SESSION_COOKIE, relativeRedirect } from "@/lib/session";

export async function GET() {
  const response = relativeRedirect("/login", 303);
  response.headers.append("Set-Cookie", `${SESSION_COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax`);
  return response;
}
