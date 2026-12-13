/**
 * Single source of truth for how each ComplianceType displays in the UI.
 * Used instead of ad-hoc `type.replace("_", " ")` calls, since that pattern
 * can't tell "GST" (→ GSTR-3B) and "GSTR1" (→ GSTR-1) apart correctly.
 */
export const COMPLIANCE_TYPE_LABEL: Record<string, string> = {
  GST: "GSTR-3B",
  GSTR1: "GSTR-1",
  INCOME_TAX: "Income Tax",
  TDS: "TDS",
  ROC: "ROC / MCA",
  TAX_AUDIT: "Tax Audit",
  STATUTORY_AUDIT: "Statutory Audit",
  OTHER: "Other",
};

export function formatComplianceType(type: string): string {
  return COMPLIANCE_TYPE_LABEL[type] ?? type.replace(/_/g, " ");
}
