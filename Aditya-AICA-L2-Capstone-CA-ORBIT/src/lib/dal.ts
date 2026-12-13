import "server-only";
import { cache } from "react";
import { redirect } from "next/navigation";
import { decrypt, getSessionCookieValue } from "@/lib/session";
import { prisma } from "@/lib/prisma";

/**
 * Verifies the session cookie. Every server-rendered screen, Server Action,
 * and Route Handler that touches tenant data must call this (directly or
 * via getCurrentUser) rather than trusting anything from the client.
 */
export const verifySession = cache(async () => {
  const cookieValue = await getSessionCookieValue();
  const session = await decrypt(cookieValue);

  if (!session?.userId) {
    redirect("/login");
  }

  return session;
});

/**
 * Loads the current user fresh from the database (role/active status can
 * change after a session was issued) and returns the minimal fields needed
 * for tenant-scoping and RBAC decisions everywhere else in the app.
 */
export const getCurrentUser = cache(async () => {
  const session = await verifySession();

  const user = await prisma.user.findUnique({
    where: { id: session.userId },
    select: {
      id: true,
      firmId: true,
      role: true,
      name: true,
      email: true,
      active: true,
    },
  });

  if (!user || !user.active) {
    redirect("/login");
  }

  return user;
});
