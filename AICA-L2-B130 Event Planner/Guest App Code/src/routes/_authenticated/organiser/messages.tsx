import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useServerFn } from "@tanstack/react-start";
import { ArrowLeft, MessagesSquare, Send } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { toast } from "sonner";

import { EmptyState, PageTitle, SkeletonCards } from "@/components/app/ui";
import { Button } from "@/components/ui/button";
import { ConfirmButton } from "@/components/organiser/kit";
import { StaffAlertsCard } from "@/components/organiser/StaffAlertsCard";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { supabase } from "@/integrations/supabase/client";
import { MESSAGE_MAX, SIGN_AS_MAX, buildConversations, type Conversation } from "@/lib/messages";
import { sendStaffReply } from "@/lib/messages.functions";
import { must } from "@/lib/organiser";

export const Route = createFileRoute("/_authenticated/organiser/messages")({
  component: MessagesPage,
});

const SIGN_KEY = "sk_sign_as";

function when(iso: string): string {
  return new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
}

/** Removes messages and refreshes every list and the unread badge. */
async function removeMessages(queryClient: ReturnType<typeof useQueryClient>, filter: { id?: string; sessionId?: string }) {
  const base = supabase.from("messages").delete();
  const done = filter.id ? await base.eq("id", filter.id) : filter.sessionId ? await base.eq("session_id", filter.sessionId) : await base.not("id", "is", null);
  if (done.error) throw new Error("The messages could not be deleted. Please try again.");
  await queryClient.invalidateQueries({ queryKey: ["org"] });
}

function Thread({ conversation, onBack }: { conversation: Conversation; onBack: () => void }) {
  const queryClient = useQueryClient();
  const reply = useServerFn(sendStaffReply);
  const [text, setText] = useState("");
  const [signAs, setSignAs] = useState(() => (typeof localStorage === "undefined" ? "" : (localStorage.getItem(SIGN_KEY) ?? "")));
  const [busy, setBusy] = useState(false);
  const { sessionId, unread } = conversation;

  // Opening a conversation marks the guest's messages as read.
  useEffect(() => {
    if (unread === 0) return;
    void supabase
      .from("messages")
      .update({ read_by_staff: true })
      .eq("session_id", sessionId)
      .eq("from_staff", false)
      .then(() => queryClient.invalidateQueries({ queryKey: ["org"] }));
  }, [sessionId, unread, queryClient]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!text.trim() || busy) return;
    setBusy(true);
    try {
      const res = await reply({ data: { sessionId, body: text, signAs } });
      localStorage.setItem(SIGN_KEY, signAs.trim());
      setText("");
      toast.success(res.alerted > 0 ? "Reply sent and their phone was alerted." : "Reply sent. They will see it next time they open the app.");
      await queryClient.invalidateQueries({ queryKey: ["org"] });
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "The reply did not send.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <Button variant="ghost" onClick={onBack}>
        <ArrowLeft aria-hidden /> All messages
      </Button>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-2xl font-semibold">
          {conversation.name}
          {conversation.family ? <span className="text-muted-foreground"> · {conversation.family}</span> : null}
        </h2>
        <ConfirmButton
          label={`Delete the conversation with ${conversation.name}`}
          title="Delete this whole conversation?"
          description="Every message in it, from the guest and from you, is removed for everyone. This cannot be undone."
          confirmLabel="Delete conversation"
          onConfirm={() => {
            removeMessages(queryClient, { sessionId }).then(onBack, (e: unknown) => toast.error(e instanceof Error ? e.message : "Not deleted."));
          }}
          trigger={
            <Button variant="outline" size="sm" className="text-destructive">
              Delete conversation
            </Button>
          }
        />
      </div>
      <ul className="space-y-3">
        {conversation.messages.map((m) => (
          <li key={m.id} className={m.from_staff ? "flex justify-end" : "flex justify-start"}>
            <div className={`max-w-[85%] rounded-2xl p-3 ${m.from_staff ? "bg-primary text-primary-foreground" : "bg-soft ring-1 ring-border"}`}>
              {m.from_staff ? <p className="mb-1 text-sm font-semibold">{m.sender_name}</p> : null}
              <p className="whitespace-pre-line">{m.body}</p>
              <p className={`mt-1 text-xs ${m.from_staff ? "opacity-80" : "text-muted-foreground"}`}>{when(m.created_at)}</p>
              <div className="-mb-1 flex justify-end">
                <ConfirmButton
                  label="Delete this message"
                  title="Delete this message?"
                  description="It is removed for everyone, including the guest. This cannot be undone."
                  confirmLabel="Delete"
                  onConfirm={() => {
                    removeMessages(queryClient, { id: m.id }).catch((e: unknown) => toast.error(e instanceof Error ? e.message : "Not deleted."));
                  }}
                />
              </div>
            </div>
          </li>
        ))}
      </ul>
      <form onSubmit={submit} className="panel space-y-3 p-4">
        <Textarea value={text} onChange={(e) => setText(e.target.value)} maxLength={MESSAGE_MAX} rows={3} placeholder="Type your reply" aria-label="Your reply" />
        <div className="flex flex-wrap items-end gap-3">
          <label className="min-w-0 flex-1 space-y-1">
            <span className="block text-sm font-semibold">Reply as</span>
            <Input value={signAs} onChange={(e) => setSignAs(e.target.value)} maxLength={SIGN_AS_MAX} placeholder="Your name, or leave for your role" />
          </label>
          <Button type="submit" disabled={busy || !text.trim()}>
            <Send aria-hidden /> {busy ? "Sending" : "Reply"}
          </Button>
        </div>
      </form>
    </div>
  );
}

/** Guests' messages to the organisers and host, with replies. Organisers and the host share one inbox. */
function MessagesPage() {
  const [openId, setOpenId] = useState<string | null>(null);
  const queryClient = useQueryClient();
  const rows = useQuery({
    queryKey: ["org", "messages"],
    queryFn: async () =>
      must(await supabase.from("messages").select("*").order("created_at", { ascending: false }).limit(1000)) ?? [],
    refetchInterval: 30_000,
  });
  if (!rows.data) return <SkeletonCards />;
  const conversations = buildConversations(rows.data);
  const open = conversations.find((c) => c.sessionId === openId);

  return (
    <div className="space-y-5">
      <PageTitle title="Messages" lead="Concerns and questions from guests. Organisers and the host all see them, and replies show who answered." />
      {open ? null : <StaffAlertsCard />}
      {open || conversations.length === 0 ? null : (
        <ConfirmButton
          label="Delete all messages"
          title={`Delete all ${conversations.length} conversations?`}
          description="Every message from guests and every reply is removed for everyone. Use this to clear out test messages. This cannot be undone."
          confirmLabel="Delete all"
          onConfirm={() => {
            removeMessages(queryClient, {}).catch((e: unknown) => toast.error(e instanceof Error ? e.message : "Not deleted."));
          }}
          trigger={
            <Button variant="outline" size="sm" className="text-destructive">
              Delete all messages
            </Button>
          }
        />
      )}
      {open ? (
        <Thread conversation={open} onBack={() => setOpenId(null)} />
      ) : conversations.length === 0 ? (
        <EmptyState icon={MessagesSquare} text="No messages yet." />
      ) : (
        <ul className="space-y-2">
          {conversations.map((c) => (
            <li key={c.sessionId}>
              <button type="button" onClick={() => setOpenId(c.sessionId)} className="panel flex min-h-16 w-full items-center gap-3 p-4 text-left">
                <span className={`h-3 w-3 shrink-0 rounded-full ${c.unread > 0 ? "bg-red-500" : "bg-transparent"}`} aria-label={c.unread > 0 ? `${c.unread} unread` : undefined} />
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-semibold">
                    {c.name}
                    {c.family ? ` · ${c.family}` : ""}
                  </span>
                  <span className="block truncate text-sm text-muted-foreground">{c.lastBody}</span>
                </span>
                <span className="shrink-0 text-xs text-muted-foreground">{when(c.lastAt)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}