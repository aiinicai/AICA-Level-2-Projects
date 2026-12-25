import { createServerFn } from "@tanstack/react-start";
import { z } from "zod";
import { requireSupabaseAuth } from "@/integrations/supabase/auth-middleware";
import { getRequestHeader } from "@tanstack/react-start/server";

const NewStaff = z.object({
  email: z.string().email().max(200), full_name: z.string().min(2).max(120), designation: z.string().max(80),
  level: z.string().max(40), team_id: z.string().uuid().nullable(), monthly_cost: z.number().min(0).max(10_000_000),
  role: z.enum(["staff", "team_head"]), password: z.string().min(8).max(72),
});

/** Partners add a staff login. Creates the account, profile and role. */
export const addStaff = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .inputValidator((d) => NewStaff.parse(d))
  .handler(async ({ data, context }) => {
    const { data: isPartner } = await context.supabase.rpc("is_partner");
    if (!isPartner) throw new Error("Only partners can add staff");
    const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
    const { data: created, error } = await supabaseAdmin.auth.admin.createUser({
      email: data.email, password: data.password, email_confirm: true, user_metadata: { full_name: data.full_name },
    });
    if (error || !created.user) throw new Error(error?.message ?? "Could not create the login");
    const id = created.user.id;
    await supabaseAdmin.from("profiles").upsert({
      id, email: data.email, full_name: data.full_name, designation: data.designation, level: data.level,
      team_id: data.team_id, monthly_cost: data.monthly_cost, is_team_head: data.role === "team_head", is_demo: false,
    });
    if (data.role === "team_head") {
      await supabaseAdmin.from("user_roles").delete().eq("user_id", id).eq("role", "staff");
      await supabaseAdmin.from("user_roles").upsert({ user_id: id, role: "team_head" }, { onConflict: "user_id,role" });
    }
    return { id };
  });

const NewEmp = z.object({
  email: z.string().email().max(200), full_name: z.string().min(2).max(120), designation: z.string().max(80), level: z.string().max(40),
  team_id: z.string().uuid().nullable(), monthly_cost: z.number().min(0).max(10_000_000), phone: z.string().max(20).nullable(),
  emp_code: z.string().max(20).nullable(), date_of_joining: z.string().nullable(), role: z.enum(["staff", "team_head", "partner"]),
});

/** Partners add an employee and send an email invitation to set their own password. */
export const addEmployee = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .inputValidator((d) => NewEmp.parse(d))
  .handler(async ({ data, context }) => {
    const { data: isPartner } = await context.supabase.rpc("is_partner");
    if (!isPartner) throw new Error("Only partners can add employees");
    const requestOrigin = getRequestHeader("origin") ?? "";
    const allowedOrigins = ["https://mis.mardiaglobal.com", "https://rma-mis.lovable.app"];
    const origin = allowedOrigins.includes(requestOrigin) ? requestOrigin : "https://mis.mardiaglobal.com";
    const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
    const { data: invited, error } = await supabaseAdmin.auth.admin.inviteUserByEmail(data.email, {
      redirectTo: `${origin}/reset-password`, data: { full_name: data.full_name },
    });
    if (error || !invited.user) throw new Error(error?.message ?? "Could not send the invitation");
    const id = invited.user.id;
    const { error: pe } = await supabaseAdmin.from("profiles").upsert({
      id, email: data.email, full_name: data.full_name, designation: data.designation, level: data.level, team_id: data.team_id,
      monthly_cost: data.monthly_cost, phone: data.phone, emp_code: data.emp_code, date_of_joining: data.date_of_joining,
      is_team_head: data.role === "team_head", is_demo: false, status: "active",
    });
    if (pe) throw new Error(pe.message);
    await supabaseAdmin.from("user_roles").delete().eq("user_id", id);
    await supabaseAdmin.from("user_roles").insert({ user_id: id, role: data.role });
    return { id };
  });
