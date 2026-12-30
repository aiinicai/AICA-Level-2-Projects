import { useMutation } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useServerFn } from "@tanstack/react-start";
import { Heart, Send } from "lucide-react";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";

import { EmptyState, Field, PageTitle } from "@/components/app/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { sendFeedback } from "@/lib/guest.functions";
import { useGuest } from "@/lib/guest-store";
import { pageHead } from "@/lib/route-utils";

export const Route = createFileRoute("/feedback")({
  head: () => pageHead("Feedback", "Send a note to the organisers."),
  component: FeedbackPage,
});

function FeedbackPage() {
  const { token, me, forgetDevice } = useGuest();
  const send = useServerFn(sendFeedback);
  const [name, setName] = useState(me?.known_name ?? "");
  const [message, setMessage] = useState("");
  const [sent, setSent] = useState(false);

  const submit = useMutation({
    mutationFn: () => send({ data: { token: token ?? "", name, message } }),
    onSuccess: (result) => {
      if (!result.ok) {
        forgetDevice();
        return;
      }
      setSent(true);
      setMessage("");
      toast.success("Thank you. Your note has reached the organisers.");
    },
    onError: () => toast.error("We could not send your note. Check your signal and try again."),
  });

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (message.trim()) submit.mutate();
  };

  return (
    <div className="mx-auto max-w-2xl">
      <PageTitle title="Feedback" lead="Something we should know or fix? Tell the organisers." />
      {sent ? (
        <EmptyState icon={Heart} text="Thank you. Your note has reached the organisers.">
          <Button variant="outline" onClick={() => setSent(false)}>
            Send another note
          </Button>
        </EmptyState>
      ) : (
        <form onSubmit={onSubmit} className="panel space-y-4 p-5">
          <Field label="Your name (optional)">
            <Input value={name} onChange={(e) => setName(e.target.value)} maxLength={80} autoComplete="name" />
          </Field>
          <Field label="Your message">
            <Textarea value={message} onChange={(e) => setMessage(e.target.value)} maxLength={2000} required rows={5} />
          </Field>
          <Button type="submit" size="lg" disabled={submit.isPending || !message.trim()}>
            <Send aria-hidden />
            {submit.isPending ? "Sending" : "Send"}
          </Button>
        </form>
      )}
    </div>
  );
}
