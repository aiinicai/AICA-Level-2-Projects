/**
 * Every AI-sourced piece of UI in the app must go through this component
 * (or clearly carry the same three signals) — spec section 30 requires
 * AI Generated / Confidence / CA Review Required to always be visible.
 * Built into the component so no screen can forget it.
 */
export function AIInsightCard({
  headline,
  body,
  confidence,
  action,
}: {
  headline: string;
  body: string;
  confidence?: number | null;
  action?: React.ReactNode;
}) {
  return (
    <div className="rounded-lg border border-(--color-border) bg-(--color-surface) p-4">
      <div className="mb-2 flex items-center justify-between">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-blue-50 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-blue-700">
          AI Generated
        </span>
        {typeof confidence === "number" && (
          <span className="text-[11px] font-medium text-(--color-text-soft)">
            Confidence: {Math.round(confidence * 100)}%
          </span>
        )}
      </div>
      <p className="text-sm font-semibold text-(--color-text)">{headline}</p>
      <p className="mt-1 text-sm text-(--color-text-muted)">{body}</p>
      <div className="mt-3 flex items-center justify-between border-t border-(--color-border) pt-2.5">
        <span className="text-[11px] font-medium text-(--color-warning)">CA Review Required</span>
        {action}
      </div>
    </div>
  );
}
