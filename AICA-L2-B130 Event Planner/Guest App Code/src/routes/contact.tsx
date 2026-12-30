import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useServerFn } from "@tanstack/react-start";
import { MessagesSquare, Send } from "lucide-react";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";

import { EmptyState, PageTitle, SkeletonCards } from "@/components/app/ui";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { useGuest } from "@/lib/guest-store";
import { MESSAGE_MAX } from "@/lib/messages";
import { getMyThread, sendMyMessage } from "@/lib/messages.functions";
import { pageHead } from "@/lib/route-utils";

export const Route = createFileRoute("/contact")({
  head: () => pageHead("Contact the organisers", "Send a message to the organisers and the host."),
  component: ContactPage,
});

function ContactPage() {
  const { token, me, forgetDevice } = useGuest();
  const queryClient = useQueryClient();
  const load = useServerFn(getMyThread);
  const send = useServerFn(sendMyMessage);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  const thread = useQuery({
    queryKey: ["my-thread", token],
    enabled: Boolean(token),
    queryFn: () => load({ data: { token: token ?? "" } }),
    refetchInterval: 30_000,
    gcTime: 0,
  });

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!token || !text.trim() || busy) return;
    setBusy(true);
    try {
      const res = await send({ data: { token, body: text } });
      if (res.ok) {
        setText("");
        await queryClient.invalidateQueries({ queryKey: ["my-thread"] });
      } else if (res.reason === "too-many") {
        toast.error("You have sent a lot of messages in the last hour. Please try again a little later.");
      } else {
        forgetDevice();
      }
    } catch {
      toast.error("We could not send your message. Check your signal and try again.");
    } finally {
      setBusy(false);
    }
  };

  const messages = thread.data && thread.data.ok ? thread.data.messages : [];

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <PageTitle
        title="Contact the organisers"
        lead="A concern or a question? Message the organisers and the host here. Their replies appear below."
      />
      {!me ? (
        <p className="rounded-2xl bg-soft p-4 font-semibold">
          Pick your name on the Home page first, so we know who is writing.
        </p>
      ) : null}

      {thread.isPending ? (
        <SkeletonCards />
      ) : messages.length === 0 ? (
        <EmptyState icon={MessagesSquare} text="No messages yet. Write to us below." />
      ) : (
        <ul className="space-y-3" aria-live="polite">
          {messages.map((m) => (
            <li key={m.id} className={m.fromStaff ? "flex justify-start" : "flex justify-end"}>
              <div
                className={`max-w-[85%] rounded-2xl p-4 ${m.fromStaff ? "bg-soft ring-1 ring-border" : "bg-primary text-primary-foreground"}`}
              >
                {m.fromStaff ? <p className="mb-1 text-sm font-semibold">{m.sender || "Organiser"}</p> : null}
                <p className="whitespace-pre-line text-lg">{m.body}</p>
                <p className={`mt-1 text-xs ${m.fromStaff ? "text-muted-foreground" : "opacity-80"}`}>
                  {new Date(m.at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" })}
                </p>
              </div>
            </li>
          ))}
        </ul>
      )}

      <form onSubmit={submit} className="panel space-y-3 p-4">
        <Textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          maxLength={MESSAGE_MAX}
          rows={4}
          placeholder="Type your message"
          aria-label="Your message"
        />
        <div className="flex items-center justify-between gap-3">
          <span className="text-sm text-muted-foreground">
            {text.length} of {MESSAGE_MAX}
          </span>
          <Button type="submit" size="lg" disabled={busy || !text.trim()}>
            <Send aria-hidden /> {busy ? "Sending" : "Send"}
          </Button>
        </div>
        <p className="text-sm text-muted-foreground">
          Turn on phone alerts in More to be told when someone replies. Please do not share passwords or card details here.
        </p>
      </form>
    </div>
  );
}