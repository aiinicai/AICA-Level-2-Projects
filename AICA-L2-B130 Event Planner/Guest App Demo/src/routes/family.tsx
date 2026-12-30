import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useServerFn } from "@tanstack/react-start";
import { FileText, KeyRound, Lock } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import { EmptyState, Field, PageTitle, SkeletonCards } from "@/components/app/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  getFamilyAccount,
  lockFamilyAccount,
  recordPicked,
  unlockFamilyAccount,
} from "@/lib/family.functions";
import {
  INVOICE_LABELS,
  STATUS_DOT,
  STATUS_LABELS,
  formatRupees,
  type FamilyView,
  type InvoiceStatus,
} from "@/lib/family";
import { useGuest } from "@/lib/guest-store";
import { pageHead } from "@/lib/route-utils";

export const Route = createFileRoute("/family")({
  head: () => pageHead("My family", "Invoices and payments for the head of a family."),
  component: FamilyPage,
});

function StatusPill({ status }: { status: InvoiceStatus }) {
  return (
    <span className="inline-flex items-center gap-2 rounded-full bg-soft px-3 py-1 text-sm font-semibold ring-1 ring-border">
      <span className={`h-2.5 w-2.5 rounded-full ${STATUS_DOT[status]}`} aria-hidden />
      {STATUS_LABELS[status]}
    </span>
  );
}

function Invoices({ view, onLock, locking }: { view: FamilyView; onLock: () => void; locking: boolean }) {
  const issued = view.invoices.filter((i) => i.status !== "not-issued");
  const due = issued.reduce((a, i) => a + i.totalDue, 0);
  const received = issued.reduce((a, i) => a + i.amountReceived, 0);
  return (
    <div className="space-y-5">
      <PageTitle title={`${view.familyName} family`} lead="Invoices and payments. Only the head of the family can see this page." />

      {view.paymentNote.trim() ? (
        <section className="panel p-5">
          <h2 className="text-xl font-semibold">How to pay</h2>
          <p className="mt-1 whitespace-pre-line">{view.paymentNote}</p>
        </section>
      ) : null}

      <ul className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
        {view.invoices.map((inv) => (
          <li key={inv.kind} className="panel flex flex-col gap-3 p-5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <h2 className="text-xl font-semibold">{INVOICE_LABELS[inv.kind]}</h2>
              <StatusPill status={inv.status} />
            </div>
            {inv.status === "not-issued" ? (
              <p className="text-muted-foreground">Not issued yet. It will appear here when it is ready.</p>
            ) : (
              <dl className="divide-y divide-border">
                <div className="flex justify-between gap-4 py-2">
                  <dt className="text-muted-foreground">{inv.adjustments.length > 0 ? "Invoice amount" : "Amount due"}</dt>
                  <dd className="font-semibold">{formatRupees(inv.amountDue)}</dd>
                </div>
                {inv.adjustments.map((a) => (
                  <div key={`${a.amount}-${a.note}`} className="flex justify-between gap-4 py-2 text-sm">
                    <dt className="text-muted-foreground">{a.note}</dt>
                    <dd className="font-semibold">{a.amount > 0 ? "+" : "−"}{formatRupees(Math.abs(a.amount))}</dd>
                  </div>
                ))}
                {inv.adjustments.length > 0 ? (
                  <div className="flex justify-between gap-4 py-2">
                    <dt className="text-muted-foreground">Amount due now</dt>
                    <dd className="font-semibold">{formatRupees(inv.totalDue)}</dd>
                  </div>
                ) : null}
                <div className="flex justify-between gap-4 py-2">
                  <dt className="text-muted-foreground">Received</dt>
                  <dd className="font-semibold">{formatRupees(inv.amountReceived)}</dd>
                </div>
                <div className="flex justify-between gap-4 py-2">
                  <dt className="text-muted-foreground">Balance</dt>
                  <dd className="font-semibold">{formatRupees(Math.max(inv.totalDue - inv.amountReceived, 0))}</dd>
                </div>
              </dl>
            )}
            {inv.note.trim() ? <p className="whitespace-pre-line text-sm text-muted-foreground">{inv.note}</p> : null}
            {inv.fileUrl ? (
              <Button asChild variant="outline" className="mt-auto">
                <a href={inv.fileUrl} target="_blank" rel="noreferrer">
                  <FileText aria-hidden /> Open {inv.fileName ?? "the invoice"}
                </a>
              </Button>
            ) : null}
          </li>
        ))}
      </ul>

      {issued.length > 0 ? (
        <section className="panel flex flex-wrap items-center justify-between gap-3 p-5">
          <span className="text-lg font-semibold">All invoices together</span>
          <span className="text-right">
            <span className="block text-sm text-muted-foreground">
              Due {formatRupees(due)} · Received {formatRupees(received)}
            </span>
            <span className="block text-xl font-semibold">Balance {formatRupees(Math.max(due - received, 0))}</span>
          </span>
        </section>
      ) : null}

      <div>
        <Button variant="ghost" onClick={onLock} disabled={locking}>
          <Lock aria-hidden /> Lock this phone
        </Button>
        <p className="text-sm text-muted-foreground">
          Use this if you want to free up this phone. The family account can be open on two phones at a time.
        </p>
      </div>
    </div>
  );
}

function CodeForm({ onDone }: { onDone: () => void }) {
  const { token, me } = useGuest();
  const unlock = useServerFn(unlockFamilyAccount);
  const [code, setCode] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!token || !code.trim()) return;
    setBusy(true);
    setMessage("");
    try {
      const res = await unlock({ data: { token, code } });
      if (res.signedOut) {
        setMessage("This phone needs the wedding code again. Go back to the start.");
      } else if (res.result.ok) {
        setCode("");
        onDone();
      } else if (res.result.reason === "wrong") {
        setMessage(`That code is not right. ${res.result.triesLeft} ${res.result.triesLeft === 1 ? "try" : "tries"} left.`);
      } else if (res.result.reason === "paused") {
        setMessage(`Too many wrong tries. Please try again in ${res.result.minutes} minutes.`);
      } else if (res.result.reason === "too-many") {
        setMessage(
          "This family account is already open on two phones. Open the app on one of those phones and choose Lock this phone, or ask the organiser for help.",
        );
      } else if (res.result.reason === "no-account") {
        setMessage("Your family account has not been set up yet. Please ask the organiser.");
      } else {
        setMessage("Please pick your name on the Home page first, then try again.");
      }
    } catch {
      setMessage("We could not check the code. Check your signal and try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="panel max-w-md space-y-4 p-6">
      <p className="text-muted-foreground">
        This page is for the head of the family. Type the family code the organiser sent you
        {me ? ` for the ${me.family || "family"}` : ""}.
      </p>
      <Field label="Family code">
        <Input
          value={code}
          onChange={(e) => setCode(e.target.value)}
          autoCapitalize="characters"
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
          placeholder="Family code"
          className="h-14 text-center text-xl tracking-widest"
        />
      </Field>
      {message ? (
        <p role="alert" className="font-semibold text-destructive">
          {message}
        </p>
      ) : null}
      <Button type="submit" size="lg" className="w-full" disabled={busy || !code.trim()}>
        <KeyRound aria-hidden /> {busy ? "Checking" : "Open my family page"}
      </Button>
    </form>
  );
}

function FamilyPage() {
  const { token, me } = useGuest();
  const queryClient = useQueryClient();
  const fetchAccount = useServerFn(getFamilyAccount);
  const lock = useServerFn(lockFamilyAccount);
  const sendPick = useServerFn(recordPicked);
  const [ready, setReady] = useState(false);
  const [locking, setLocking] = useState(false);
  const meId = me?.id;
  const meName = me?.known_name;
  const meFamily = me?.family;

  // Makes sure the server knows which name this phone picked, including picks made before this feature existed.
  useEffect(() => {
    if (!token || !meId) return;
    let live = true;
    sendPick({ data: { token, name: meName ?? "", family: meFamily ?? "" } })
      .catch(() => undefined)
      .finally(() => {
        if (live) setReady(true);
      });
    return () => {
      live = false;
    };
  }, [token, meId, meName, meFamily, sendPick]);

  const account = useQuery({
    queryKey: ["family-account", token, meId],
    enabled: Boolean(token) && ready,
    queryFn: async () => fetchAccount({ data: { token: token ?? "" } }),
    // Invoice details are never kept: each visit asks the server again.
    gcTime: 0,
    staleTime: 0,
    retry: 1,
  });

  if (!me) {
    return (
      <div>
        <PageTitle title="My family" />
        <EmptyState icon={Lock} text="Pick your family and name on the Home page first.">
          <Button asChild>
            <Link to="/">Go to Home</Link>
          </Button>
        </EmptyState>
      </div>
    );
  }

  const view = account.data && account.data.ok ? account.data.view : null;
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["family-account"] });

  return (
    <div>
      {!ready || account.isPending ? (
        <>
          <PageTitle title="My family" />
          <SkeletonCards />
        </>
      ) : account.isError ? (
        <>
          <PageTitle title="My family" />
          <EmptyState icon={Lock} text="We could not load this page. Check your signal and try again.">
            <Button onClick={refresh}>Try again</Button>
          </EmptyState>
        </>
      ) : view ? (
        <Invoices
          view={view}
          locking={locking}
          onLock={() => {
            if (!token) return;
            setLocking(true);
            lock({ data: { token } })
              .catch(() => undefined)
              .finally(() => {
                setLocking(false);
                refresh();
              });
          }}
        />
      ) : (
        <>
          <PageTitle title="My family" lead="Invoices and payments for the head of the family." />
          <CodeForm onDone={refresh} />
        </>
      )}
    </div>
  );
}