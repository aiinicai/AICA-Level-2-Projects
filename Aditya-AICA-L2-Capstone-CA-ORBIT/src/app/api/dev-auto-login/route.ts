import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/prisma";
import { createSession } from "@/lib/session";

/**
 * Local-dev convenience only: signs the visitor in as the firm's Partner
 * automatically instead of showing the login form. Hard-disabled outside
 * development — if this ever runs with NODE_ENV=production (e.g. `npm
 * start` after `npm run build`), it refuses and sends the visitor to the
 * real login page instead. src/proxy.ts is what redirects here.
 */
export async function GET(req: NextRequest) {
  if (process.env.NODE_ENV === "production") {
    return NextResponse.redirect(new URL("/login", req.nextUrl));
  }

  const redirectTo = req.nextUrl.searchParams.get("redirect") || "/dashboard";

  const user = await prisma.user.findFirst({
    where: { role: "PARTNER", active: true },
    orderBy: { createdAt: "asc" },
  });

  if (!user) {
    // No seeded user yet — fall back to the real login page.
    return NextResponse.redirect(new URL("/login", req.nextUrl));
  }

  await createSession({
    userId: user.id,
    firmId: user.firmId,
    role: user.role,
    name: user.name,
  });

  return NextResponse.redirect(new URL(redirectTo, req.nextUrl));
}
