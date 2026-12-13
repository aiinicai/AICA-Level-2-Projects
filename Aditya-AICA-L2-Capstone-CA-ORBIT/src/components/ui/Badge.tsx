import clsx from "clsx";

type BadgeTone = "success" | "warning" | "danger" | "neutral" | "info";

const TONE_CLASSES: Record<BadgeTone, string> = {
  success: "bg-(--color-success-soft) text-(--color-success)",
  warning: "bg-(--color-warning-soft) text-(--color-warning)",
  danger: "bg-(--color-danger-soft) text-(--color-danger)",
  neutral: "bg-gray-100 text-gray-600",
  info: "bg-blue-50 text-blue-700",
};

export function Badge({ tone = "neutral", children }: { tone?: BadgeTone; children: React.ReactNode }) {
  return (
    <span
      className={clsx(
        "inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium",
        TONE_CLASSES[tone]
      )}
    >
      {children}
    </span>
  );
}

const COMPLIANCE_STATUS_TONE: Record<string, BadgeTone> = {
  DATA_REQUIRED: "neutral",
  DATA_RECEIVED: "info",
  AI_PROCESSING: "info",
  STAFF_REVIEW: "warning",
  PARTNER_REVIEW: "warning",
  COMPLETED: "success",
};

const COMPLIANCE_STATUS_LABEL: Record<string, string> = {
  DATA_REQUIRED: "Data Required",
  DATA_RECEIVED: "Data Received",
  AI_PROCESSING: "AI Processing",
  STAFF_REVIEW: "Staff Review",
  PARTNER_REVIEW: "Partner Review",
  COMPLETED: "Completed",
};

export function ComplianceStatusBadge({ status }: { status: string }) {
  return <Badge tone={COMPLIANCE_STATUS_TONE[status] ?? "neutral"}>{COMPLIANCE_STATUS_LABEL[status] ?? status}</Badge>;
}

export function RiskDot({ level }: { level: "low" | "medium" | "high" }) {
  const colors = { low: "bg-(--color-success)", medium: "bg-(--color-warning)", high: "bg-(--color-danger)" };
  return <span className={clsx("inline-block h-2.5 w-2.5 rounded-full", colors[level])} title={level} />;
}
