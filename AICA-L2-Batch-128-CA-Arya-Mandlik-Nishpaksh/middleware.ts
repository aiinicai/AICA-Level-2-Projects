import type { NextRequest } from "next/server";
import { updateSession } from "@/lib/supabase/middleware";

export async function middleware(request: NextRequest) {
  return updateSession(request);
}

export const config = {
  // Everything except Next.js internals, static files the clearance API and the job runner (they use keys, not a session).
  matcher: ["/((?!_next/static|_next/image|favicon.ico|api/clearance|api/jobs|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico)$).*)"],
};
