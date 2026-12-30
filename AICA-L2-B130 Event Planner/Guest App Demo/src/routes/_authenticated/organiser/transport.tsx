import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { BusFront, Download, Send } from "lucide-react";
import { useState } from "react";

import { EmptyState, Field, PageTitle, SkeletonCards } from "@/components/app/ui";
import { ConfirmButton, FormDialog } from "@/components/organiser/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { supabase } from "@/integrations/supabase/client";
import { downloadText, toCsv } from "@/lib/calendar";
import { must, useSave } from "@/lib/organiser";
import { formatWhen } from "@/lib/wedding";

export const Route = createFileRoute("/_authenticated/organiser/transport")({
  component: TransportAdmin,
});

function TransportAdmin() {
  const list = useQuery({
    queryKey: ["org", "transport"],
    queryFn: async () => must(await supabase.from("transport_signups").select("*").order("created_at")),
  });
  const sent = useQuery({
    queryKey: ["org", "transport-messages"],
    queryFn: async () =>
      must(
        await supabase
          .from("announcements")
          .select("*")
          .eq("audience", "transport")
          .order("created_at", { ascending: false }),
      ),
  });
  const [message, setMessage] = useState<{ title: string; body: string } | null>(null);

  const remove = useSave(
    async (id: string) => must(await supabase.from("transport_signups").delete().eq("id", id)),
    "Removed from the transport list.",
  );
  const send = useSave(async (m: { title: string; body: string }) => {
    must(await supabase.from("announcements").insert({ title: m.title.trim(), body: m.body.trim(), audience: "transport" }));
    setMessage(null);
  }, "Message posted to transport guests.");
  const removeMessage = useSave(
    async (id: string) => must(await supabase.from("announcements").delete().eq("id", id)),
    "Message deleted.",
  );

  const rows = list.data ?? [];
  const seats = rows.reduce((sum, r) => sum + r.party_size, 0);
  const exportCsv = () =>
    downloadText(
      toCsv([
        ["Name", "People", "WhatsApp number"],
        ...rows.map((r) => [r.traveller_name || "Name not given", String(r.party_size), r.whatsapp]),
      ]),
      "transport-21-dec.csv",
      "text/csv;charset=utf-8",
    );

  return (
    <div className="space-y-6">
      <PageTitle
        title="Transport, 21 Dec morning"
        lead={list.data ? `${seats} people in ${rows.length} sign-ups` : "Loading"}
        action={
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => setMessage({ title: "", body: "" })}>
              <Send aria-hidden />
              Message transport guests
            </Button>
            <Button variant="outline" onClick={exportCsv} disabled={rows.length === 0}>
              <Download aria-hidden />
              Export numbers (CSV)
            </Button>
          </div>
        }
      />

      {!list.data ? (
        <SkeletonCards />
      ) : rows.length === 0 ? (
        <EmptyState icon={BusFront} text="No one has asked for transport yet." />
      ) : (
        <ul className="grid gap-3 lg:grid-cols-2">
          {rows.map((r) => (
            <li key={r.id} className="panel grid min-w-0 grid-cols-[minmax(0,1fr)_auto] items-center gap-3 p-4">
              <div className="min-w-0">
                <p className="truncate text-lg font-semibold">{r.traveller_name || "Name not given"}</p>
                <p className="text-muted-foreground">
                  {r.party_size} {r.party_size === 1 ? "person" : "people"}
                </p>
                <a href={`https://wa.me/${r.whatsapp.replace(/\D/g, "")}`} target="_blank" rel="noreferrer" className="inline-flex min-h-11 items-center font-semibold text-primary underline">
                  {r.whatsapp}
                </a>
              </div>
              <ConfirmButton
                label={`Remove ${r.traveller_name || "this person"} from transport`}
                title="Remove from the transport list?"
                description="Their phone will show transport as switched off and they will stop seeing transport messages."
                confirmLabel="Remove"
                onConfirm={() => remove.mutate(r.id)}
              />
            </li>
          ))}
        </ul>
      )}

      <section>
        <h2 className="mb-1 text-2xl font-semibold">Messages sent</h2>
        <p className="mb-3 text-muted-foreground">
          These show inside the app for transport guests. To reach people on WhatsApp too, export the numbers.
        </p>
        {(sent.data ?? []).length === 0 ? (
          <p className="text-muted-foreground">No transport messages yet.</p>
        ) : (
          <div className="grid gap-3 lg:grid-cols-2">
            {(sent.data ?? []).map((m) => (
              <article key={m.id} className="panel grid min-w-0 grid-cols-[minmax(0,1fr)_auto] gap-3 p-4">
                <div className="min-w-0">
                  <p className="text-sm text-muted-foreground">{formatWhen(m.created_at)}</p>
                  {m.title ? <h3 className="text-lg font-semibold">{m.title}</h3> : null}
                  <p className="whitespace-pre-line">{m.body}</p>
                </div>
                <ConfirmButton
                  label={`Delete message ${m.title || m.body.slice(0, 30)}`}
                  title="Delete this message?"
                  description="Transport guests will stop seeing it."
                  confirmLabel="Delete"
                  onConfirm={() => removeMessage.mutate(m.id)}
                />
              </article>
            ))}
          </div>
        )}
      </section>

      {message ? (
        <FormDialog
          open
          onOpenChange={(open) => !open && setMessage(null)}
          title="Message transport guests"
          description="Only guests who switched transport on will see this."
          saving={send.isPending}
          submitLabel="Post message"
          onSubmit={() => message.body.trim() && send.mutate(message)}
        >
          <Field label="Title (optional)">
            <Input value={message.title} onChange={(e) => setMessage({ ...message, title: e.target.value })} maxLength={120} />
          </Field>
          <Field label="Message">
            <Textarea value={message.body} onChange={(e) => setMessage({ ...message, body: e.target.value })} required rows={5} maxLength={2000} />
          </Field>
        </FormDialog>
      ) : null}
    </div>
  );
}
