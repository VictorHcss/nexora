import type { NextRequest } from "next/server";

import { issueSession } from "@/lib/proxy";

export async function POST(req: NextRequest) {
  return issueSession(req, "auth/register");
}
