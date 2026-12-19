import { NextResponse } from "next/server";
import { canOpen } from "@/lib/rules/navigation";
import { getCurrentPerson } from "@/lib/session";
import { createClient } from "@/lib/supabase/server";

/** CSV of everyone's annual declaration status for the current FY (S22 "Export status"). */
export async function GET() {
  const person = await getCurrentPerson();
  if (!person || !canOpen(person, "/compliance/annual-campaign")) return new NextResponse("Not found", { status: 404 });
  const supabase = await createClient();
  const { data } = await supabase.rpc("people_overview");
  const rows = ((data ?? []) as { full_name: string; email: string; designation: string | null; firm_role: string; status: string;
    is_new_joiner: boolean; annual_state: string; annual_due: string | null; last_reminded_on: string | null }[]).filter((p) => p.status === "active");
  const cell = (v: unknown) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const state: Record<string, string> = { cleared: "Submitted", pending: "Pending", overdue: "Overdue", not_requested: "Not requested" };
  const lines = [
    ["Name", "Email", "Designation", "Firm role", "Request", "Status", "Due on", "Last reminder"].map(cell).join(","),
    ...rows.map((p) => [p.full_name, p.email, p.designation, p.firm_role, p.is_new_joiner ? "New joiner" : "Annual",
      state[p.annual_state] ?? p.annual_state, p.annual_due, p.last_reminded_on].map(cell).join(",")),
  ];
  return new NextResponse("﻿" + lines.join("\r\n") + "\r\n", {
    headers: { "content-type": "text/csv; charset=utf-8", "content-disposition": 'attachment; filename="nishpaksh-annual-campaign.csv"' },
  });
}
