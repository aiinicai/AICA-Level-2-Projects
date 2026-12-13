import Link from "next/link";
import clsx from "clsx";

export function KPICard({
  label,
  value,
  href,
  tone = "default",
}: {
  label: string;
  value: string | number;
  href?: string;
  tone?: "default" | "danger" | "warning";
}) {
  const content = (
    <div className="rounded-lg border border-(--color-border) bg-(--color-surface) p-4 transition hover:border-navy-600 hover:shadow-sm">
      <p className="text-xs font-medium uppercase tracking-wide text-(--color-text-soft)">{label}</p>
      <p
        className={clsx(
          "mt-1.5 text-2xl font-semibold tabular-nums",
          tone === "danger" && "text-(--color-danger)",
          tone === "warning" && "text-(--color-warning)",
          tone === "default" && "text-(--color-text)"
        )}
      >
        {value}
      </p>
    </div>
  );

  if (href) {
    return <Link href={href}>{content}</Link>;
  }
  return content;
}
