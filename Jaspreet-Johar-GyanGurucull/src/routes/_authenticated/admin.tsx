import { useMemo, useState } from "react";
import { useServerFn } from "@tanstack/react-start";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { Check, Download, LoaderCircle, Mail, RefreshCw, Search, Send, ShieldAlert, X } from "lucide-react";
import { toast } from "sonner";
import * as XLSX from "xlsx";
import { supabase } from "@/integrations/supabase/client";
import { approveBooking, createUpdateUpload, getAdminDashboard, rejectBooking, revokePurchase, sendSubscriberUpdate } from "@/lib/admin.functions";
import { activateMcqPurchase } from "@/lib/mcqs.functions";
import { formatMcqExpiry, purchaseStatus } from "@/lib/mcq-access";
import { useCurrentUser } from "@/lib/use-current-user";
import { formatSlot } from "@/lib/booking";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import type { Database } from "@/integrations/supabase/types";

type Booking = Database["public"]["Tables"]["bookings"]["Row"];
const tabs = ["Pending Requests", "All Bookings", "Free Subscribers", "MCQ Purchases", "Send Update"] as const;

export const Route = createFileRoute("/_authenticated/admin")({
  validateSearch: (search): { google?: string } => typeof search["google"] === "string" ? { google: search["google"] } : {},
  head: () => ({ meta: [
    { title: "Admin Dashboard | Gyan Gurucull" }, { name: "description", content: "Manage doubt sessions, subscribers, MCQ purchases and student updates." },
    { property: "og:title", content: "Gyan Gurucull Admin" }, { property: "og:description", content: "Private administration dashboard." },
    { property: "og:type", content: "website" }, { name: "twitter:card", content: "summary_large_image" }, { name: "robots", content: "noindex" },
  ] }), component: AdminPage,
});

function AdminPage() {
  const { data: user, isLoading: userLoading } = useCurrentUser();
  const queryClient = useQueryClient();
  const activateMcqPurchaseFn = useServerFn(activateMcqPurchase);
  const approveBookingFn = useServerFn(approveBooking);
  const rejectBookingFn = useServerFn(rejectBooking);
  const createUpdateUploadFn = useServerFn(createUpdateUpload);
  const sendSubscriberUpdateFn = useServerFn(sendSubscriberUpdate);
  const [tab, setTab] = useState<(typeof tabs)[number]>("Pending Requests");
  const [query, setQuery] = useState("");
  const [working, setWorking] = useState("");
  const [rejecting, setRejecting] = useState<Booking | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const [rejectionWarning, setRejectionWarning] = useState("");
  const [update, setUpdate] = useState({ subject: "", message: "" });
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [updateNotice, setUpdateNotice] = useState<{ success: boolean; message: string } | null>(null);
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["admin-dashboard"],
    queryFn: () => getAdminDashboard(),
    enabled: Boolean(user?.isAdmin),
    refetchInterval: 5_000,
    refetchOnWindowFocus: "always",
  });

  const filteredBookings = useMemo(() => (data?.bookings || []).filter((booking) => [booking.name, booking.email, booking.phone, booking.state, booking.status, booking.date].join(" ").toLowerCase().includes(query.toLowerCase())), [data?.bookings, query]);

  async function refresh() { await queryClient.invalidateQueries({ queryKey: ["admin-dashboard"] }); await refetch(); }
  async function approve(booking: Booking) {
    setWorking(booking.id);
    try {
      const result = await approveBookingFn({ data: { bookingId: booking.id } });
      toast.success("Booking approved");
      if (result.warning) toast.warning(result.warning);
      await refresh();
    } catch (approveError) { toast.error(approveError instanceof Error ? approveError.message : "Could not approve"); }
    finally { setWorking(""); }
  }
  async function reject() {
    if (!rejecting || working) return;
    setRejectionWarning("");
    setWorking(rejecting.id);
    try {
      const result = await rejectBookingFn({ data: { bookingId: rejecting.id, ...(rejectReason.trim() ? { reason: rejectReason.trim() } : {}) } });
      toast.success("Booking rejected; its slot is available again");
      if (!result.webhookSent) {
        setRejectionWarning(result.warning);
        toast.error(result.warning);
      }
      setRejecting(null); setRejectReason(""); await refresh();
    } catch (rejectError) { toast.error(rejectError instanceof Error ? rejectError.message : "Could not reject"); }
    finally { setWorking(""); }
  }
  async function activate(purchaseId: string) {
    setWorking(purchaseId);
    try { await activateMcqPurchaseFn({ data: { purchaseId } }); toast.success("MCQ access activated for 15 days"); await refresh(); }
    catch (error) { toast.error(error instanceof Error ? error.message : "Could not activate access"); }
    finally { setWorking(""); }
  }
  async function revoke(purchaseId: string) {
    if (!window.confirm("Revoke this student’s paid MCQ access?")) return;
    setWorking(purchaseId);
    try { await revokePurchase({ data: { purchaseId } }); toast.success("Access revoked"); await refresh(); }
    catch (revokeError) { toast.error(revokeError instanceof Error ? revokeError.message : "Could not revoke"); }
    finally { setWorking(""); }
  }
  function downloadSubscribers() {
    const rows = (data?.subscribers || []).map((subscriber) => ({ Name: subscriber.name, Email: subscriber.email, Phone: subscriber.phone, Date: format(new Date(subscriber.created_at), "dd MMM yyyy, h:mm a") }));
    const sheet = XLSX.utils.json_to_sheet(rows);
    const workbook = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(workbook, sheet, "Subscribers");
    XLSX.writeFile(workbook, `gyan-gurucull-subscribers-${format(new Date(), "yyyy-MM-dd")}.xlsx`);
  }
  async function sendUpdate(event: React.FormEvent) {
    event.preventDefault();
    if (uploading) return;
    setUpdateNotice(null);
    if (update.subject.trim().length < 2 || update.message.trim().length < 2) { setUpdateNotice({ success: false, message: "Enter a subject and message" }); return; }
    if (file && file.size > 10 * 1024 * 1024) { setUpdateNotice({ success: false, message: "Attachment must be 10 MB or smaller" }); return; }
    setUploading(true);
    try {
      let attachment: { attachmentPath: string; attachmentName: string } | undefined;
      if (file) {
        const upload = await createUpdateUploadFn({ data: { filename: file.name } });
        const { error: uploadError } = await supabase.storage.from("subscriber-updates").uploadToSignedUrl(upload.path, upload.token, file);
        if (uploadError) throw uploadError;
        attachment = { attachmentPath: upload.path, attachmentName: file.name };
      }
      const result = await sendSubscriberUpdateFn({ data: { subject: update.subject, message: update.message, ...attachment } });
      if (!result.success) {
        setUpdateNotice({ success: false, message: result.error });
        return;
      }
      setUpdateNotice({ success: true, message: `Update is being sent to ${result.total} subscribers` });
      setUpdate({ subject: "", message: "" }); setFile(null);
    } catch (sendError) { setUpdateNotice({ success: false, message: sendError instanceof Error ? sendError.message : "Could not send update. Please try again." }); }
    finally { setUploading(false); }
  }

  if (userLoading) return <div className="section-shell flex min-h-[50vh] items-center justify-center"><LoaderCircle className="animate-spin text-primary" /></div>;
  if (!user?.isAdmin) return <div className="section-shell py-16 text-center"><ShieldAlert className="mx-auto size-14 text-destructive" /><h1 className="mt-4 font-display text-3xl font-bold text-navy">Admin access required</h1><p className="mt-2 text-muted-foreground">This account does not have permission to view the dashboard.</p></div>;
  const pending = (data?.bookings || []).filter((booking) => booking.status === "pending");

  return <><PageHeader eyebrow="Private workspace" title="Admin Dashboard" description="Manage sessions, student access, subscribers and communication from one place."><Button variant="outline" onClick={() => refetch()}><RefreshCw /> Refresh</Button></PageHeader><section className="section-shell py-8"><div className="surface-card mb-6 p-5"><p className="font-display font-bold text-navy">n8n notifications</p><p className="mt-1 text-sm text-muted-foreground">{data?.integrations.approvalWebhookConfigured ? "Booking notifications and subscriber updates configured" : "Booking notifications and subscriber updates need the n8n key"}</p></div>{rejectionWarning && <p role="alert" className="mb-6 rounded-md border border-destructive bg-destructive/10 p-4 font-semibold text-destructive">{rejectionWarning}</p>}<div className="flex gap-2 overflow-x-auto pb-2" role="tablist" aria-label="Admin sections">{tabs.map((item) => <button key={item} role="tab" aria-selected={tab === item} onClick={() => setTab(item)} className={`min-h-11 shrink-0 rounded-xl px-4 text-sm font-bold ${tab === item ? "bg-primary text-primary-foreground" : "bg-secondary text-secondary-foreground"}`}>{item}{item === "Pending Requests" && pending.length ? ` (${pending.length})` : ""}</button>)}</div>
      {isLoading ? <div className="flex min-h-56 items-center justify-center"><LoaderCircle className="animate-spin text-primary" /></div> : error ? <div className="surface-card mt-6 p-8 text-center text-destructive">{error.message}</div> : <div className="mt-6">
        {tab === "Pending Requests" && (pending.length ? <div className="grid gap-5 lg:grid-cols-2">{pending.map((booking) => <article key={booking.id} className="surface-card p-5"><div className="flex items-start justify-between gap-3"><div><h2 className="font-display text-xl font-bold text-navy">{booking.name}</h2><p className="text-sm text-muted-foreground">{booking.email} · {booking.phone}</p><p className="text-sm text-muted-foreground">{booking.state || "State not provided"}</p></div><span className="status-badge bg-warning text-warning-foreground">Pending</span></div><div className="mt-4 rounded-xl bg-sky/40 p-4 text-sm"><p className="font-bold text-primary">{format(new Date(`${booking.date}T12:00:00`), "EEEE, d MMMM yyyy")}</p><p className="mt-1">{formatSlot(booking.start_time, booking.duration_minutes)} · {booking.duration_minutes} minutes</p><p className="mt-1">₹{booking.amount} · UTR: {booking.payment_ref || "Not provided"}</p></div><div className="mt-4 flex gap-3"><Button className="flex-1" disabled={working === booking.id} onClick={() => approve(booking)}>{working === booking.id ? <LoaderCircle className="animate-spin" /> : <Check />} Approve</Button><Button variant="destructive" className="flex-1" disabled={working === booking.id} onClick={() => { setRejectReason(""); setRejecting(booking); }}><X /> Reject</Button></div></article>)}</div> : <Empty title="No pending requests" text="New doubt-session requests will appear here." />)}
        {tab === "All Bookings" && <><label className="relative block max-w-md"><Search className="absolute left-3 top-3.5 size-4 text-muted-foreground" /><input className="form-field pl-10" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search name, email, phone, state, status or date" /></label><div className="surface-card mt-5 overflow-x-auto"><table className="w-full min-w-[850px] text-left text-sm"><thead className="bg-secondary"><tr>{["Student", "Date & time", "Fee / UTR", "Status", "Meet"].map((heading) => <th key={heading} className="p-4 font-bold">{heading}</th>)}</tr></thead><tbody>{filteredBookings.map((booking) => <tr key={booking.id} className="border-t"><td className="p-4"><strong>{booking.name}</strong><br /><span className="text-muted-foreground">{booking.email}<br />{booking.phone}<br />{booking.state || "State not provided"}</span></td><td className="p-4">{format(new Date(`${booking.date}T12:00:00`), "dd MMM yyyy")}<br />{formatSlot(booking.start_time, booking.duration_minutes)}</td><td className="p-4">₹{booking.amount}<br />{booking.payment_ref || "—"}</td><td className="p-4"><StatusBadge status={booking.status} />{booking.reject_reason && <p className="mt-2 max-w-48 text-xs text-muted-foreground">{booking.reject_reason}</p>}</td><td className="p-4">{booking.meet_link ? <a className="font-semibold text-primary hover:underline" href={booking.meet_link} target="_blank" rel="noreferrer">Open Meet</a> : "—"}{booking.status === "approved" && !booking.approval_webhook_sent_at && <Button size="sm" variant="outline" className="mt-2" disabled={working === booking.id} onClick={() => approve(booking)}><RefreshCw /> Retry n8n</Button>}</td></tr>)}</tbody></table>{!filteredBookings.length && <Empty title="No bookings found" text="Try another search." />}</div></>}
        {tab === "Free Subscribers" && <><div className="flex justify-end"><Button onClick={downloadSubscribers} disabled={!data?.subscribers.length}><Download /> Download Excel</Button></div><div className="surface-card mt-5 overflow-x-auto"><table className="w-full min-w-[650px] text-left text-sm"><thead className="bg-secondary"><tr>{["Name", "Email", "Phone", "Date"].map((heading) => <th key={heading} className="p-4">{heading}</th>)}</tr></thead><tbody>{data?.subscribers.map((subscriber) => <tr key={subscriber.id} className="border-t"><td className="p-4 font-semibold">{subscriber.name}</td><td className="p-4">{subscriber.email}</td><td className="p-4">{subscriber.phone}</td><td className="p-4">{format(new Date(subscriber.created_at), "dd MMM yyyy")}</td></tr>)}</tbody></table>{!data?.subscribers.length && <Empty title="No subscribers yet" text="Public sign-ups will appear here." />}</div></>}
        {tab === "MCQ Purchases" && <div className="surface-card overflow-x-auto"><table className="w-full min-w-[850px] text-left text-sm"><thead className="bg-secondary"><tr>{["Student", "Course", "Amount", "UPI reference", "Access until (IST)", "Status", "Action"].map((heading) => <th key={heading} className="p-4">{heading}</th>)}</tr></thead><tbody>{data?.purchases.map((purchase) => { const profile = data.profiles.find(({ id }) => id === purchase.user_id); return <tr key={purchase.id} className="border-t"><td className="p-4"><strong>{purchase.user_name || profile?.full_name || "Student"}</strong><br />{purchase.user_email || profile?.email || purchase.user_id}</td><td className="p-4">{purchase.course}</td><td className="p-4">₹{purchase.amount}</td><td className="p-4">{purchase.upi_reference || purchase.payment_ref}</td><td className="p-4">{purchase.access_until ? formatMcqExpiry(purchase.access_until) : "Not yet confirmed"}</td><td className="p-4"><StatusBadge status={purchaseStatus(purchase)} /></td><td className="p-4">{purchaseStatus(purchase) !== "active" && <Button size="sm" disabled={working === purchase.id} onClick={() => activate(purchase.id)}><Check /> Activate for 15 days</Button>}{purchaseStatus(purchase) === "active" && <Button size="sm" variant="destructive" disabled={working === purchase.id} onClick={() => revoke(purchase.id)}>Revoke</Button>}</td></tr>; })}</tbody></table>{!data?.purchases.length && <Empty title="No purchases yet" text="Course unlocks will appear here." />}</div>}
        {tab === "Send Update" && <form onSubmit={sendUpdate} noValidate className="surface-card max-w-3xl p-6 md:p-8"><Mail className="size-10 text-primary" /><h2 className="mt-4 font-display text-2xl font-bold text-navy">Email every subscriber</h2><p className="mt-2 text-sm text-muted-foreground">Attach one PDF, Excel file or image up to 10 MB.</p><label className="mt-6 block"><span className="field-label">Subject</span><input className="form-field" value={update.subject} onChange={(event) => setUpdate({ ...update, subject: event.target.value })} required /></label><label className="mt-5 block"><span className="field-label">Message</span><textarea className="form-field min-h-40 resize-y" value={update.message} onChange={(event) => setUpdate({ ...update, message: event.target.value })} required /></label><label className="mt-5 block"><span className="field-label">Optional attachment</span><input className="form-field py-2" type="file" accept=".pdf,.xls,.xlsx,image/*" onChange={(event) => setFile(event.target.files?.[0] || null)} /></label><Button type="submit" size="lg" className="mt-6" disabled={uploading}>{uploading ? <LoaderCircle className="animate-spin" /> : <Send />} {uploading ? "Sending…" : "Send"}</Button>{updateNotice && <p role={updateNotice.success ? "status" : "alert"} className={`mt-4 rounded-md border p-4 font-semibold ${updateNotice.success ? "border-success bg-success/10 text-success" : "border-destructive bg-destructive/10 text-destructive"}`}>{updateNotice.message}</p>}</form>}
      </div>}
    </section><Dialog open={Boolean(rejecting)} onOpenChange={(open) => { if (!open && !working) { setRejecting(null); setRejectReason(""); } }}><DialogContent><DialogHeader><DialogTitle>Reject this booking?</DialogTitle><DialogDescription>The slot becomes available on confirmation. A reason can be left empty.</DialogDescription></DialogHeader><label><span className="field-label">Reason (optional)</span><textarea className="form-field min-h-28" maxLength={500} disabled={Boolean(working)} value={rejectReason} onChange={(event) => setRejectReason(event.target.value)} placeholder="A short reason for the student" /></label><div className="mt-5 flex justify-end gap-3"><Button variant="outline" disabled={Boolean(working)} onClick={() => { setRejecting(null); setRejectReason(""); }}>Cancel</Button><Button variant="destructive" disabled={Boolean(working)} onClick={reject}>{working === rejecting?.id && <LoaderCircle className="animate-spin" />} Confirm</Button></div></DialogContent></Dialog></>;
}

function StatusBadge({ status }: { status: string }) { const style = status === "approved" || status === "active" ? "bg-success text-success-foreground" : status === "rejected" || status === "revoked" ? "bg-destructive/10 text-destructive" : "bg-warning text-warning-foreground"; return <span className={`status-badge ${style}`}>{status}</span>; }
function Empty({ title, text }: { title: string; text: string }) { return <div className="p-10 text-center"><h2 className="font-display text-xl font-bold text-navy">{title}</h2><p className="mt-2 text-sm text-muted-foreground">{text}</p></div>; }
