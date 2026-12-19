/** The certificate (S09) and the engagement independence pack (S25) render as PDFs. */
import { describe, expect, it } from "vitest";
import { certificatePdf, type CertificateData } from "@/lib/pdf/certificate";
import { engagementPackPdf, type EngagementPack } from "@/lib/reports/files";

const L = { firmName: "Sahyadri Ledger & Co.", firmDescription: "Chartered Accountants", firmCity: "Pune", disclaimer: "Fictional firm." };

describe("PDFs", () => {
  it("renders a certificate with its fingerprint", async () => {
    const c: CertificateData = {
      certificate_id: "CERT-2627-E-0142-05",
      declaration: { id: "d", submitted_at: "2026-12-14T05:00:00Z", sha256: "ab".repeat(32), has_conflict: false, ip_address: null },
      request: { kind: "engagement", fy: "FY 2026-27" }, version: { version_no: 1, title: "Engagement" },
      person_detail: { name: "Omkar Dhole", designation: "Senior", office: "Pune", email: "omkar@example.test" },
      engagement_role: "senior",
      engagement_detail: { code: "ENG-0142", title: "Statutory Audit", period: "FY 2026-27", type: "Statutory Audit", client: "Ather Energy Ltd", engagement_partner: "CA Anjali Gokhale" },
      client: null, answers: [{ code: "1.1", type: "yes_no_na", text: "Any loans?", answer: "no", comment: null }],
      holdings_count: null, status_then: "cleared", status_now: "cleared", conflicts: [],
    };
    const pdf = await certificatePdf(c, L);
    expect(pdf.subarray(0, 5).toString()).toBe("%PDF-");
    expect(pdf.length).toBeGreaterThan(2000);
  }, 30_000);

  it("renders an engagement pack", async () => {
    const p: EngagementPack = {
      engagement: { code: "ENG-0142", title: "Statutory Audit", period: "FY 2026-27", status: "active", type: "Statutory Audit", engagement_partner: "CA Anjali Gokhale", partner_start_year: 2024, created_at: "2026-04-01" },
      client: { name: "Ather Energy Ltd", cin: null, pan: null, is_listed: true, is_pie: true, group: null, relation: null, group_entities: [] },
      team: [{ name: "Omkar Dhole", designation: "Senior", role: "senior", added_on: "2026-04-01", annual: "cleared", status: "cleared", submitted_at: "2026-12-14T05:00:00Z", certificate_id: "CERT-2627-E-0142-05", sha256: "ab".repeat(32), version_no: 1 }],
      conflicts: [{ person: "Omkar Dhole", client: "Ather Energy Ltd", source: "answer", status: "approved_with_safeguards", opened_on: "2026-12-01", closed_on: "2026-12-02",
        events: [{ action: "safeguard_approved", by: "CA Anjali Gokhale", at: "2026-12-02T05:00:00Z", notes: "Recused", safeguards: ["Recusal"] }] }],
      overrides: [],
    };
    const pdf = await engagementPackPdf(p, L, "Neha Joshi");
    expect(pdf.subarray(0, 5).toString()).toBe("%PDF-");
  }, 30_000);
});
