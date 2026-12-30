import { useMutation } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useServerFn } from "@tanstack/react-start";
import { Bus, CircleCheck, MessageSquareOff } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { TransportForm, type TransportInput } from "@/components/app/TransportForm";
import { EmptyState, PageTitle, SkeletonCards } from "@/components/app/ui";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { cancelTransport, saveTransport } from "@/lib/guest.functions";
import { useGuest } from "@/lib/guest-store";
import { pageHead } from "@/lib/route-utils";
import { formatWhen } from "@/lib/wedding";

export const Route = createFileRoute("/transport")({
  head: () => pageHead("Transport", "Ask for transport on the morning of the wedding, 21 December."),
  component: Transport,
});

function Transport() {
  const { data, token, me, refresh, forgetDevice, unreadTransport, markTransportSeen } = useGuest();
  const save = useServerFn(saveTransport);
  const cancel = useServerFn(cancelTransport);
  const [wanted, setWanted] = useState(false);
  const [editing, setEditing] = useState(false);
  const [fresh, setFresh] = useState(0);
  const counted = useRef<string | null>(null);

  const messages = data?.transport.messages ?? [];
  const newest = messages[0]?.created_at ?? null;

  // Messages that arrived since the last visit keep their "new" badge while this page is open.
  useEffect(() => {
    if (unreadTransport > 0 && newest && counted.current !== newest) {
      counted.current = newest;
      setFresh((n) => n + unreadTransport);
      markTransportSeen();
    }
  }, [unreadTransport, newest, markTransportSeen]);

  const saving = useMutation({
    mutationFn: (input: TransportInput) =>
      save({ data: { token: token ?? "", ...input, numberConfirmed: true } }),
    onSuccess: (result) => {
      if (!result.ok) return forgetDevice();
      setEditing(false);
      setWanted(false);
      refresh();
      toast.success("You are on the transport list.");
    },
    onError: () => toast.error("We could not save that. Check your signal and try again."),
  });

  const removing = useMutation({
    mutationFn: () => cancel({ data: { token: token ?? "" } }),
    onSuccess: (result) => {
      if (!result.ok) return forgetDevice();
      refresh();
      toast.success("Transport switched off. You are no longer on the list.");
    },
    onError: () => toast.error("We could not change that. Check your signal and try again."),
  });

  if (!data) return <SkeletonCards count={2} />;
  const signup = data.transport.signup;
  const showForm = signup ? editing : wanted;

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <PageTitle title="Transport" lead="Only for the wedding morning, Monday 21 December." />

      {!signup ? (
        <section className="panel flex items-center gap-4 p-5">
          <span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-soft text-primary">
            <Bus className="h-6 w-6" aria-hidden />
          </span>
          <label htmlFor="need-transport" className="min-w-0 flex-1 cursor-pointer">
            <span className="block text-lg font-semibold">I need transport on the morning of 21 Dec</span>
            <span className="block text-muted-foreground">
              Switch on if you would like a seat arranged by the organisers.
            </span>
          </label>
          <Switch id="need-transport" checked={wanted} onCheckedChange={setWanted} />
        </section>
      ) : null}

      {signup && !editing ? (
        <section className="panel space-y-4 border-primary/40 p-5">
          <div className="flex items-center gap-3">
            <CircleCheck className="h-9 w-9 shrink-0 text-veg" aria-hidden />
            <h2 className="text-2xl font-semibold">You are on the list</h2>
          </div>
          <dl className="divide-y divide-border">
            <div className="flex flex-wrap justify-between gap-x-4 py-2.5">
              <dt className="text-muted-foreground">Travelling</dt>
              <dd className="font-semibold">{signup.traveller_name || "Name not given"}</dd>
            </div>
            <div className="flex flex-wrap justify-between gap-x-4 py-2.5">
              <dt className="text-muted-foreground">Number of people</dt>
              <dd className="font-semibold">{signup.party_size}</dd>
            </div>
            <div className="flex flex-wrap justify-between gap-x-4 py-2.5">
              <dt className="text-muted-foreground">WhatsApp number</dt>
              <dd className="font-semibold">{signup.whatsapp}</dd>
            </div>
          </dl>
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" onClick={() => setEditing(true)}>
              Change number or details
            </Button>
            <AlertDialog>
              <AlertDialogTrigger asChild>
                <Button variant="ghost" disabled={removing.isPending}>
                  Switch transport off
                </Button>
              </AlertDialogTrigger>
              <AlertDialogContent>
                <AlertDialogHeader>
                  <AlertDialogTitle className="font-display text-2xl">Switch transport off?</AlertDialogTitle>
                  <AlertDialogDescription className="text-base">
                    You will be taken off the transport list for the morning of 21 Dec and will stop seeing transport messages.
                  </AlertDialogDescription>
                </AlertDialogHeader>
                <AlertDialogFooter className="gap-2">
                  <AlertDialogCancel className="h-12 rounded-xl text-base">Keep my seat</AlertDialogCancel>
                  <AlertDialogAction className="h-12 rounded-xl text-base" onClick={() => removing.mutate()}>
                    Switch off
                  </AlertDialogAction>
                </AlertDialogFooter>
              </AlertDialogContent>
            </AlertDialog>
          </div>
        </section>
      ) : null}

      {showForm ? (
        <TransportForm
          guests={data.guests}
          initial={signup}
          defaultGuestId={me?.id ?? null}
          saving={saving.isPending}
          onSubmit={(input) => saving.mutate(input)}
          onCancel={() => {
            setEditing(false);
            setWanted(false);
          }}
        />
      ) : null}

      {signup ? (
        <section className="space-y-3">
          <h2 className="text-2xl font-semibold">Transport messages</h2>
          {messages.length === 0 ? (
            <EmptyState icon={MessageSquareOff} text="No transport messages yet. Pick-up times will show here." />
          ) : (
            messages.map((m, i) => (
              <article key={m.id} className="panel p-5">
                <p className="flex items-center gap-2 text-sm text-muted-foreground">
                  {formatWhen(m.created_at)}
                  {i < fresh ? (
                    <span className="rounded-full bg-gold px-2 py-0.5 text-xs font-bold text-gold-foreground">new</span>
                  ) : null}
                </p>
                {m.title ? <h3 className="mt-1 text-xl font-semibold">{m.title}</h3> : null}
                <p className="mt-2 whitespace-pre-line">{m.body}</p>
              </article>
            ))
          )}
        </section>
      ) : null}
    </div>
  );
}
