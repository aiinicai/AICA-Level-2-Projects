import { NextResponse, type NextRequest } from "next/server";
import { canOpen } from "@/lib/rules/navigation";
import { getCurrentPerson } from "@/lib/session";
import { applyClientFilters, groupLabel, loadDirectory, type ClientFilter } from "@/lib/data/directory";

/** CSV of the clients list, with the same filters as the screen. */
export async function GET(req: NextRequest) {
  const person = await getCurrentPerson();
  if (!person || !canOpen(person, "/clients")) return new NextResponse("Not found", { status: 404 });
  const q = Object.fromEntries(req.nextUrl.searchParams) as ClientFilter;
  const dir = await loadDirectory();
  const rows = applyClientFilters(dir.clients, q);
  const cell = (v: unknown) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const lines = [
    ["Name", "CIN / LLPIN", "PAN", "Listed", "PIE", "Group", "ISINs", "Partner", "Status"].map(cell).join(","),
    ...rows.map((c) => [c.name, c.cin, c.pan, c.is_listed ? "Yes" : "No", c.is_pie ? "Yes" : "No", groupLabel(c, dir.clients),
      (dir.isinsOf.get(c.id) ?? []).join(" "), c.client_partner_id ? dir.personName.get(c.client_partner_id) : "", c.status].map(cell).join(",")),
  ];
  return new NextResponse("﻿" + lines.join("\r\n") + "\r\n", {
    headers: { "content-type": "text/csv; charset=utf-8", "content-disposition": 'attachment; filename="nishpaksh-clients.csv"' },
  });
}
