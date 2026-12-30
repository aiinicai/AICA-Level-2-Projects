import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useServerFn } from "@tanstack/react-start";
import { ReceiptText } from "lucide-react";

import { EmptyState, PageTitle, SkeletonCards } from "@/components/app/ui";
import { getAccountsSummary } from "@/lib/accounts.functions";
import { INVOICE_LABELS, STATUS_DOT, STATUS_LABELS, formatRupees } from "@/lib/family";

export const Route = createFileRoute("/_authenticated/organiser/accounts")({
  component: AccountsPage,
});

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className="text-2xl font-semibold">{value}</p>
    </div>
  );
}

/** Read-only accounts: what each family owes, what has been paid, and what is left. */
function AccountsPage() {
  const fetchSummary = useServerFn(getAccountsSummary);
  const summary = useQuery({
    queryKey: ["org", "accounts-summary"],
    queryFn: () => fetchSummary(),
    refetchInterval: 120_000,
  });

  if (summary.isError) return <EmptyState icon={ReceiptText} text="The accounts could not be loaded. Reload the page to try again." />;
  if (!summary.data) return <SkeletonCards />;
  const { totals, families } = summary.data;

  return (
    <div className="space-y-6">
      <PageTitle title="Accounts" lead="Amounts due, received and outstanding for every family. This page is read-only." />
      <section className="panel grid grid-cols-3 gap-4 p-5">
        <Stat label="Total due" value={formatRupees(totals.due)} />
        <Stat label="Received" value={formatRupees(totals.received)} />
        <Stat label="Outstanding" value={formatRupees(totals.outstanding)} />
      </section>

      {families.length === 0 ? (
        <EmptyState icon={ReceiptText} text="No families yet." />
      ) : (
        <ul className="grid gap-3 lg:grid-cols-2">
          {families.map((family) => (
            <li key={family.name} className="panel space-y-3 p-5">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h2 className="text-xl font-semibold">{family.name}</h2>
                <p className="text-sm">
                  Due {formatRupees(family.due)} · Received {formatRupees(family.received)} ·{" "}
                  <strong>Outstanding {formatRupees(family.outstanding)}</strong>
                </p>
              </div>
              <ul className="divide-y divide-border">
                {family.lines.map((line) => (
                  <li key={line.kind} className="space-y-1 py-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold">{INVOICE_LABELS[line.kind]}</span>
                      <span className="inline-flex items-center gap-2 text-sm font-semibold">
                        <span className={`h-2.5 w-2.5 rounded-full ${STATUS_DOT[line.status]}`} aria-hidden />
                        {STATUS_LABELS[line.status]}
                      </span>
                    </div>
                    {line.status === "not-issued" ? null : (
                      <>
                        <p className="text-sm text-muted-foreground">
                          Invoice {formatRupees(line.invoiceAmount)}
                          {line.adjustments.length > 0 ? ` · Due after adjustments ${formatRupees(line.totalDue)}` : ""} · Received{" "}
                          {formatRupees(line.received)} · Balance {formatRupees(Math.max(line.totalDue - line.received, 0))}
                        </p>
                        {line.adjustments.map((a) => (
                          <p key={`${a.amount}-${a.note}`} className="pl-3 text-sm text-muted-foreground">
                            {a.amount > 0 ? "+" : "−"}
                            {formatRupees(Math.abs(a.amount))} {a.note}
                          </p>
                        ))}
                      </>
                    )}
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}