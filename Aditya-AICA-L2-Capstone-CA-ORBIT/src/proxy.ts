import { NextRequest, NextResponse } from "next/server";
import { decrypt } from "@/lib/session";

const PROTECTED_PREFIXES = ["/dashboard", "/clients", "/compliance", "/tasks", "/documents", "/calendar", "/settings", "/fees", "/invoices", "/gst-review", "/itr-review"];
const PUBLIC_ROUTES = ["/login"];

// Optimistic check only (reads the cookie, never the database) — see
// src/lib/dal.ts for the real, secure check every page/action performs.
export default async function proxy(req: NextRequest) {
  const path = req.nextUrl.pathname;
  const isProtectedRoute = PROTECTED_PREFIXES.some((p) => path.startsWith(p));
  const isPublicRoute = PUBLIC_ROUTES.includes(path);

  const cookie = req.cookies.get("ca_orbit_session")?.value;
  const session = await decrypt(cookie);

  if (isProtectedRoute && !session?.userId) {
    // Local dev: skip the login form entirely, auto-sign-in as the demo
    // Partner instead (see /api/dev-auto-login — it self-disables outside
    // development, so this never bypasses auth in production).
    if (process.env.NODE_ENV !== "production") {
      const url = new URL("/api/dev-auto-login", req.nextUrl);
      url.searchParams.set("redirect", path);
      return NextResponse.redirect(url);
    }
    return NextResponse.redirect(new URL("/login", req.nextUrl));
  }

  if (isPublicRoute && session?.userId) {
    return NextResponse.redirect(new URL("/dashboard", req.nextUrl));
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!api|_next/static|_next/image|.*\\.png$).*)"],
};
