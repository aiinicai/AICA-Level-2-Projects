import { NextRequest, NextResponse } from "next/server";
import { getCurrentUser } from "@/lib/dal";
import { prisma } from "@/lib/prisma";

export async function GET(req: NextRequest) {
  const user = await getCurrentUser();
  const q = (req.nextUrl.searchParams.get("q") ?? "").trim();

  if (q.length < 2) {
    return NextResponse.json({ clients: [], tasks: [] });
  }

  const [clients, tasks] = await Promise.all([
    prisma.client.findMany({
      where: {
        firmId: user.firmId,
        OR: [
          { name: { contains: q, mode: "insensitive" } },
          { pan: { contains: q, mode: "insensitive" } },
          { gstin: { contains: q, mode: "insensitive" } },
          { tan: { contains: q, mode: "insensitive" } },
        ],
      },
      select: { id: true, name: true, pan: true, gstin: true },
      take: 6,
    }),
    prisma.task.findMany({
      where: { firmId: user.firmId, title: { contains: q, mode: "insensitive" } },
      select: { id: true, title: true, client: { select: { name: true } } },
      take: 4,
    }),
  ]);

  return NextResponse.json({ clients, tasks });
}
