import { createServerFn } from "@tanstack/react-start";
import { z } from "zod";
import { requireSupabaseAuth } from "@/integrations/supabase/auth-middleware";
import { courses, subjects, chapters } from "./course-data";
import { mcqPaymentSchema, accessExpiry, purchaseStatus } from "./mcq-access";

const selectionSchema = z.object({ course: z.enum(courses), subject: z.enum(subjects), chapter: z.string().trim().min(1).max(250) }).refine((data) => chapters[data.subject].includes(data.chapter), "Choose a valid chapter");
const identitySchema = z.object({ name: z.string().trim().min(1).max(120), email: z.string().trim().email().max(254).transform((value) => value.toLowerCase()) });
const answersSchema = z.record(z.string().uuid(), z.enum(["A", "B", "C", "D"]));
const submissionSchema = z.object({ attemptId: z.string().uuid(), answers: answersSchema });
const guestSubmissionSchema = submissionSchema.extend({ guestToken: z.string().uuid() });
const resultNoticeSchema = z.object({ attemptId: z.string().uuid(), isPaid: z.boolean() });

export const startFreeQuiz = createServerFn({ method: "POST" })
  .inputValidator((data) => z.object({ selection: selectionSchema, identity: identitySchema }).parse(data))
  .handler(async ({ data }) => {
    const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
    const { startAttempt } = await import("./server/quiz.server");
    return startAttempt(supabaseAdmin, data.selection, null, false, data.identity);
  });

export const startMemberQuiz = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .inputValidator((data) => z.object({ selection: selectionSchema, paid: z.boolean() }).parse(data))
  .handler(async ({ context, data }) => {
    if (data.paid) {
      const { data: purchase, error } = await context.supabase.from("mcq_purchases").select("id").eq("user_id", context.userId).eq("course", data.selection.course).eq("status", "active").gt("access_until", new Date().toISOString()).limit(1).maybeSingle();
      if (error) throw new Error("Could not check course access. Please try again.");
      if (!purchase) throw new Error("Your course access is not active. Confirm payment or renew your 15-day access.");
    }
    const { data: profile, error } = await context.supabase.from("profiles").select("email,full_name").eq("id", context.userId).single();
    if (error) throw new Error("Could not read your account details.");
    const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
    const { startAttempt } = await import("./server/quiz.server");
    return startAttempt(supabaseAdmin, data.selection, context.userId, data.paid, { name: profile.full_name || "Student", email: profile.email });
  });

export const submitFreeQuiz = createServerFn({ method: "POST" })
  .inputValidator((data) => guestSubmissionSchema.parse(data))
  .handler(async ({ data }) => {
    const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
    const { scoreAttempt } = await import("./server/quiz.server");
    return scoreAttempt(supabaseAdmin, data.attemptId, data.answers, null, false, data.guestToken);
  });
export const submitMemberQuiz = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .inputValidator((data) => submissionSchema.extend({ isPaid: z.boolean() }).parse(data))
  .handler(async ({ context, data }) => {
    const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
    const { scoreAttempt } = await import("./server/quiz.server");
    return scoreAttempt(supabaseAdmin, data.attemptId, data.answers, context.userId, data.isPaid);
  });

// The client starts this only after saving the result, without waiting to display it.
export const notifyMemberQuizResult = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .inputValidator((data) => resultNoticeSchema.parse(data))
  .handler(async ({ context, data }) => {
    const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
    const { notifyAttemptResult } = await import("./server/quiz.server");
    return notifyAttemptResult(supabaseAdmin, data.attemptId, context.userId, data.isPaid, process.env["N8N_WEBHOOK_KEY"]);
  });
export const notifyFreeQuizResult = createServerFn({ method: "POST" })
  .inputValidator((data) => z.object({ attemptId: z.string().uuid(), guestToken: z.string().uuid() }).parse(data))
  .handler(async ({ data }) => {
    const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
    const { notifyAttemptResult } = await import("./server/quiz.server");
    return notifyAttemptResult(supabaseAdmin, data.attemptId, null, false, process.env["N8N_WEBHOOK_KEY"], data.guestToken);
  });

export const getMyPurchases = createServerFn({ method: "GET" })
  .middleware([requireSupabaseAuth])
  .handler(async ({ context }) => {
    const { data, error } = await context.supabase.from("mcq_purchases").select("id,course,status,access_until,created_at,upi_reference").eq("user_id", context.userId).order("created_at", { ascending: false }).limit(500);
    if (error) throw new Error("Could not check your MCQ purchases.");
    return data.map((purchase) => ({ ...purchase, status: purchaseStatus(purchase) }));
  });

export const unlockMcqCourse = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .inputValidator((data) => mcqPaymentSchema.parse(data))
  .handler(async ({ context, data }) => {
    const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
    const { data: profile, error: profileError } = await context.supabase.from("profiles").select("email,full_name").eq("id", context.userId).single();
    if (profileError) throw new Error("Could not read your account details.");
    const { processMcqPurchase } = await import("./server/mcq-purchase.server");
    return processMcqPurchase(data, { id: context.userId, name: profile.full_name || "Student", email: profile.email }, {
      webhookKey: process.env["N8N_WEBHOOK_KEY"],
      referenceExists: async (reference) => {
        const { data: existing, error } = await supabaseAdmin.from("mcq_purchases").select("id").eq("upi_reference", reference).maybeSingle();
        if (error) throw new Error("Could not check the UPI reference. Please try again.");
        return Boolean(existing);
      },
      save: async (pending) => {
        const { data: purchase, error } = await supabaseAdmin.from("mcq_purchases").insert(pending).select("id").single();
        if (error) throw error;
        return purchase.id;
      },
    });
  });

export const activateMcqPurchase = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .inputValidator((data) => z.object({ purchaseId: z.string().uuid() }).parse(data))
  .handler(async ({ context, data }) => {
    const { requireAdmin } = await import("./server/require-admin.server");
    await requireAdmin(context.supabase, context.userId);
    const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
    const { data: updated, error } = await supabaseAdmin.from("mcq_purchases").update({ status: "active", access_until: accessExpiry() }).eq("id", data.purchaseId).select("id").maybeSingle();
    if (error || !updated) throw new Error("This purchase could not be activated.");
    return { success: true };
  });
