import "server-only";
import { Document, Font, Page, StyleSheet, Text, View, renderToBuffer } from "@react-pdf/renderer";
import { CERT_CHIP, answerRows, certificateHeading, fmtDateTime, type CertAnswer, type CertificateStatus } from "@/lib/rules/certificates";
import { ROLE_LABEL } from "@/lib/rules/engagements";
import { CONFLICT_CHIP, type ConflictStatus } from "@/lib/rules/conflicts";

/** What public.certificate_view returns. */
export interface CertificateData {
  certificate_id: string;
  declaration: { id: string; submitted_at: string; sha256: string; has_conflict: boolean; ip_address: string | null };
  request: { kind: string; fy: string };
  version: { version_no: number; title: string } | null;
  person_detail: { name: string; designation: string | null; office: string | null; email: string };
  engagement_role: string | null;
  engagement_detail: { code: string; title: string; period: string; type: string; client: string; engagement_partner: string } | null;
  client: string | null;
  answers: CertAnswer[];
  holdings_count: number | null;
  status_then: "cleared" | "conflict";
  status_now: CertificateStatus;
  conflicts: {
    client: string; source: string; status: ConflictStatus; opened_on: string; closed_on: string | null; isin: string | null;
    decision: string | null; decided_by: string | null; decided_at: string | null; safeguards: unknown; notes: string | null;
  }[];
}

export interface Letterhead { firmName: string; firmDescription: string; firmCity: string; disclaimer: string }

// Never split words with a hyphen (it broke e-mail addresses as "exam-ple"); long words wrap whole.
Font.registerHyphenationCallback((word) => [word]);

/** Long e-mail addresses wrap after the "@" on a clean new line (react-pdf would otherwise hyphenate mid-word). */
export const emailForPdf = (v: string, max = 26) => (v.length > max && v.includes("@") ? v.replace("@", "@\n") : v);

const NAVY = "#1F3A5F";
export const s = StyleSheet.create({
  page: { paddingTop: 36, paddingHorizontal: 42, paddingBottom: 30, fontFamily: "Helvetica", fontSize: 9.5, lineHeight: 1.35, color: "#0F1B2D" },
  header: { flexDirection: "row", justifyContent: "space-between", alignItems: "flex-start", paddingBottom: 10, borderBottomWidth: 1, borderBottomColor: "#94A3B8" },
  brandRow: { flexDirection: "row", alignItems: "center" },
  logo: { width: 28, height: 28, borderRadius: 6, backgroundColor: NAVY, color: "#fff", alignItems: "center", justifyContent: "center", marginRight: 9 },
  firm: { fontFamily: "Helvetica-Bold", fontSize: 13, lineHeight: 1.25, color: NAVY },
  sub: { fontSize: 9, color: "#334155" },
  right: { textAlign: "right", fontSize: 9, color: "#334155" },
  h1: { fontFamily: "Helvetica-Bold", fontSize: 16, lineHeight: 1.25, color: NAVY, marginTop: 12 },
  lead: { color: "#334155", marginTop: 4 },
  h2: { fontFamily: "Helvetica-Bold", fontSize: 10, lineHeight: 1.3, color: NAVY, letterSpacing: 0.6, borderBottomWidth: 1.5, borderBottomColor: NAVY, paddingBottom: 3, marginTop: 14, marginBottom: 7 },
  grid: { flexDirection: "row", flexWrap: "wrap" },
  cell: { width: "33.33%", marginBottom: 6, paddingRight: 10 },
  k: { fontSize: 8.5, color: "#5B6B7F" },
  v: { fontFamily: "Helvetica-Bold" },
  thead: { flexDirection: "row", backgroundColor: "#EEF1F5", borderBottomWidth: 1, borderBottomColor: "#94A3B8" },
  tr: { flexDirection: "row", borderBottomWidth: 0.5, borderBottomColor: "#D5DAE1" },
  th: { fontFamily: "Helvetica-Bold", paddingVertical: 4, paddingHorizontal: 7, fontSize: 8.5 },
  td: { paddingVertical: 4, paddingHorizontal: 7, fontSize: 8.5 },
  detail: { fontSize: 8, color: "#475467", marginTop: 2 },
  footer: { marginTop: "auto", paddingTop: 8, borderTopWidth: 1, borderTopColor: "#94A3B8", fontSize: 8.5, color: "#334155" },
  mono: { fontFamily: "Courier", fontSize: 8.5 },
});

export function Field({ k, v }: { k: string; v: string }) {
  return <View style={s.cell}><Text style={s.k}>{k}</Text><Text style={s.v}>{v || "—"}</Text></View>;
}

export function safeguardList(v: unknown): string[] {
  if (Array.isArray(v)) return v.map(String);
  if (v && typeof v === "object") return Object.values(v as Record<string, unknown>).map(String);
  return [];
}

export const DECISION: Record<string, string> = { safeguard_approved: "Approved with safeguards", disqualified: "Disqualified", divested: "Resolved – divested" };

export function CertificatePage({ c, l }: { c: CertificateData; l: Letterhead }) {
  const e = c.engagement_detail;
  const kind = c.request.kind;
  const rows = answerRows(c.answers);
  const decided = c.conflicts.filter((k) => k.decided_by).sort((a, b) => (b.decided_at ?? "").localeCompare(a.decided_at ?? ""));
  const reviewer = decided[0]?.decided_by
    ?? (e ? `${e.engagement_partner}, Engagement Partner` : c.conflicts.length ? "Under review" : "No review needed");
  const clearedOn = decided[0]?.decided_at ?? c.declaration.submitted_at;
  const outcome = CERT_CHIP[c.status_now]?.label ?? c.status_now;
  const lead = e
    ? `${e.code} ${e.client} – ${e.type} ${e.period} · prepared under SQC 1, SA 220 and the ICAI Code of Ethics`
    : kind === "prospect" ? `${c.client ?? "Prospect"} · prospect independence declaration under the ICAI Code of Ethics`
      : `${c.request.fy} · annual independence declaration under SQC 1 and the ICAI Code of Ethics`;
  return (
    <Page size="A4" style={s.page}>
      <View style={s.header}>
        <View style={s.brandRow}>
          <View style={s.logo}><Text style={{ fontFamily: "Helvetica-Bold", fontSize: 12, color: "#fff" }}>N</Text></View>
          <View><Text style={s.firm}>{l.firmName}</Text><Text style={s.sub}>{l.firmDescription} · {l.firmCity}</Text></View>
        </View>
        <View>
          <Text style={s.right}>Issued through Nishpaksh</Text>
          <Text style={s.right}>Certificate ID <Text style={[s.mono, { fontFamily: "Courier-Bold" }]}>{c.certificate_id}</Text></Text>
          <Text style={s.right}>Filed {fmtDateTime(c.declaration.submitted_at).split(",")[0]}</Text>
        </View>
      </View>

      <Text style={s.h1}>{certificateHeading(kind)}</Text>
      <Text style={s.lead}>{lead}</Text>

      <Text style={s.h2}>SECTION A · PERSON</Text>
      <View style={s.grid}>
        <Field k="Name" v={c.person_detail.name} />
        <Field k="Designation" v={c.person_detail.designation ?? ""} />
        <Field k={e ? "Engagement role" : "Email"} v={e ? ROLE_LABEL[c.engagement_role ?? ""] ?? "" : emailForPdf(c.person_detail.email)} />
        <Field k="Office" v={c.person_detail.office ?? ""} />
        <Field k="Declaration" v={`${{ annual: "Annual", new_joiner: "New joiner", change: "Update", engagement: "Engagement", prospect: "Prospect" }[kind] ?? kind} · questionnaire v${c.version?.version_no ?? 1}`} />
        <Field k="Submitted" v={fmtDateTime(c.declaration.submitted_at)} />
      </View>

      <Text style={s.h2}>SECTION B · ANSWERS</Text>
      <View style={s.thead} fixed>
        <Text style={[s.th, { width: "6%" }]}>#</Text><Text style={[s.th, { width: "70%" }]}>Question</Text><Text style={[s.th, { width: "24%" }]}>Answer</Text>
      </View>
      {rows.map((r) => (
        <View style={s.tr} key={r.no} wrap={false}>
          <Text style={[s.td, { width: "6%" }]}>{r.no}</Text>
          <View style={[s.td, { width: "70%" }]}>
            <Text>{r.question}</Text>
            {r.details.map((d, i) => <Text key={i} style={s.detail}>{d}</Text>)}
          </View>
          <Text style={[s.td, { width: "24%", fontFamily: "Helvetica-Bold" }]}>{r.answer}</Text>
        </View>
      ))}
      {c.holdings_count !== null && (
        <View style={s.tr} wrap={false}>
          <Text style={[s.td, { width: "6%" }]}>{rows.length + 1}</Text>
          <Text style={[s.td, { width: "70%" }]}>Listed equity holdings (self, spouse, dependants) checked against every client and client group ISIN</Text>
          <Text style={[s.td, { width: "24%", fontFamily: "Helvetica-Bold" }]}>{c.holdings_count} declared · {c.declaration.has_conflict ? "match found" : "no match"}</Text>
        </View>
      )}

      <Text style={s.h2}>SECTION C · PARTNER REVIEW AND SAFEGUARDS</Text>
      <View style={s.grid}>
        <Field k="Reviewed by" v={reviewer} />
        <Field k="Outcome" v={outcome} />
        <Field k={c.status_now === "cleared" || c.status_now === "safeguards" ? "Cleared on" : "Recorded on"} v={fmtDateTime(clearedOn).split(",")[0]} />
      </View>
      {c.conflicts.length === 0
        ? <Text style={{ marginTop: 4 }}><Text style={s.v}>Conflicts:</Text> none detected. <Text style={s.v}>Safeguards:</Text> none required.</Text>
        : c.conflicts.map((k, i) => {
          const sg = safeguardList(k.safeguards);
          return (
            <View key={i} style={{ marginTop: 4 }} wrap={false}>
              <Text>
                <Text style={s.v}>Conflict {i + 1}:</Text> {k.client} · {k.source === "holding" ? `holding${k.isin ? ` (${k.isin})` : ""}` : "declaration answer"} · detected {fmtDateTime(k.opened_on).split(",")[0]} · {k.decision ? DECISION[k.decision] ?? k.decision : CONFLICT_CHIP[k.status]?.label ?? k.status}
                {k.decided_by ? ` by ${k.decided_by}${k.decided_at ? ` on ${fmtDateTime(k.decided_at).split(",")[0]}` : ""}` : ""}.
              </Text>
              {sg.length > 0 && <Text style={s.detail}>Safeguards: {sg.join("; ")}</Text>}
              {k.notes && <Text style={s.detail}>Note: {k.notes}</Text>}
            </View>
          );
        })}

      <View style={s.footer} fixed>
        <Text><Text style={s.v}>SHA-256 fingerprint </Text><Text style={s.mono}>{c.declaration.sha256}</Text></Text>
        <Text style={{ marginTop: 3, color: "#4A5565" }}>{l.disclaimer}</Text>
        <View style={{ flexDirection: "row", justifyContent: "space-between", marginTop: 3, color: "#4A5565" }}>
          <Text>Generated by Nishpaksh on {fmtDateTime(new Date().toISOString())} · fingerprint computed when the declaration was filed</Text>
          <Text render={({ pageNumber, totalPages }) => `Page ${pageNumber} of ${totalPages}`} />
        </View>
      </View>
    </Page>
  );
}

export async function certificatePdf(c: CertificateData, l: Letterhead): Promise<Buffer> {
  return renderToBuffer(
    <Document title={`${c.certificate_id} – ${c.person_detail.name}`} author={l.firmName} subject={certificateHeading(c.request.kind)} creator="Nishpaksh">
      <CertificatePage c={c} l={l} />
    </Document>,
  );
}
