import "server-only";
import ExcelJS from "exceljs";
import { Document, Page, Text, View, renderToBuffer } from "@react-pdf/renderer";
import { DECISION, Field, s, safeguardList, type Letterhead } from "@/lib/pdf/certificate";
import { CONFLICT_CHIP, ageDays, type ConflictRow, type ConflictStatus } from "@/lib/rules/conflicts";
import { ROLE_LABEL, STATUS_CHIP, type MemberStatus } from "@/lib/rules/engagements";
import { fmtDateTime } from "@/lib/rules/certificates";
import { ANNUAL_STATE_LABEL } from "@/lib/rules/reports";

export const XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

const day = (d: string | null | undefined) => (d ? new Date(d) : null);
const memberLabel = (s: string) => STATUS_CHIP[s as MemberStatus]?.label ?? s;
const header = (ws: ExcelJS.Worksheet) => { ws.getRow(1).font = { bold: true }; ws.autoFilter = { from: { row: 1, column: 1 }, to: { row: 1, column: ws.columnCount } }; };

/** What public.report_compliance returns. */
export interface ComplianceData {
  fy: string;
  annual: { name: string; email: string; designation: string | null; office: string | null; firm_role: string; status: string; kind: string | null;
    due_on: string | null; state: string; submitted_at: string | null; certificate_id: string | null; has_conflict: boolean | null; open_conflicts: number }[];
  engagements: { code: string; client: string; type: string; period: string; title: string; engagement_status: string; engagement_partner: string;
    name: string; designation: string | null; role: string; member_status: string; submitted_at: string | null; certificate_id: string | null }[];
}

export function addComplianceSheets(wb: ExcelJS.Workbook, d: ComplianceData) {
  const a = wb.addWorksheet("Annual declarations", { views: [{ state: "frozen", ySplit: 1 }] });
  a.columns = [
    { header: "Person", key: "name", width: 28 }, { header: "Designation", key: "designation", width: 22 },
    { header: "Office", key: "office", width: 12 }, { header: "Email", key: "email", width: 36 },
    { header: "Declaration", key: "kind", width: 14 }, { header: "Due", key: "due", width: 12, style: { numFmt: "dd/mm/yyyy" } },
    { header: "Status", key: "state", width: 14 }, { header: "Submitted", key: "submitted", width: 18, style: { numFmt: "dd/mm/yyyy hh:mm" } },
    { header: "Certificate ID", key: "cert", width: 22 }, { header: "Open conflicts", key: "open", width: 14 },
    { header: "Account", key: "account", width: 12 },
  ];
  for (const r of d.annual) {
    a.addRow({
      name: r.name, designation: r.designation ?? "", office: r.office ?? "", email: r.email,
      kind: r.kind === "new_joiner" ? "New joiner" : r.kind ? "Annual" : "", due: day(r.due_on), state: ANNUAL_STATE_LABEL[r.state] ?? r.state,
      submitted: day(r.submitted_at), cert: r.certificate_id ?? "", open: r.open_conflicts, account: r.status === "active" ? "Active" : "Left",
    });
  }
  header(a);
  const e = wb.addWorksheet("Engagement declarations", { views: [{ state: "frozen", ySplit: 1 }] });
  e.columns = [
    { header: "Engagement", key: "code", width: 12 }, { header: "Client", key: "client", width: 32 }, { header: "Type", key: "type", width: 22 },
    { header: "Period", key: "period", width: 12 }, { header: "Engagement status", key: "est", width: 14 },
    { header: "Engagement Partner", key: "ep", width: 26 }, { header: "Person", key: "name", width: 26 },
    { header: "Role", key: "role", width: 18 }, { header: "Independence status", key: "status", width: 24 },
    { header: "Submitted", key: "submitted", width: 18, style: { numFmt: "dd/mm/yyyy hh:mm" } }, { header: "Certificate ID", key: "cert", width: 22 },
  ];
  for (const r of d.engagements) {
    e.addRow({
      code: r.code, client: r.client, type: r.type, period: r.period, est: r.engagement_status[0].toUpperCase() + r.engagement_status.slice(1),
      ep: r.engagement_partner, name: r.name, role: ROLE_LABEL[r.role] ?? r.role, status: memberLabel(r.member_status),
      submitted: day(r.submitted_at), cert: r.certificate_id ?? "",
    });
  }
  header(e);
}

export function addConflictSheet(wb: ExcelJS.Workbook, rows: ConflictRow[]) {
  const ws = wb.addWorksheet("Conflict Register", { views: [{ state: "frozen", ySplit: 1 }] });
  ws.columns = [
    { header: "Person", key: "person", width: 26 }, { header: "Role", key: "role", width: 14 },
    { header: "Client", key: "client", width: 34 }, { header: "Engagements", key: "eng", width: 18 },
    { header: "Source", key: "source", width: 10 }, { header: "Detected", key: "opened", width: 14, style: { numFmt: "dd/mm/yyyy" } },
    { header: "Age (days)", key: "age", width: 10 }, { header: "Status", key: "status", width: 26 },
    { header: "Decided by / pending with", key: "by", width: 28 }, { header: "Safeguards", key: "sg", width: 60 },
    { header: "Closed", key: "closed", width: 14, style: { numFmt: "dd/mm/yyyy" } },
  ];
  for (const r of rows) {
    ws.addRow({
      person: r.person, role: r.firm_role === "staff" ? r.designation ?? "Staff" : r.firm_role,
      client: r.client_name + (r.client_status === "prospect" ? " (prospect)" : ""), eng: r.engagements ?? "",
      source: r.source === "holding" ? "Holding" : "Answer", opened: new Date(r.opened_on), age: ageDays(r.opened_on, r.closed_on),
      status: CONFLICT_CHIP[r.status].label, by: r.decided_by ?? r.pending_with ?? "", sg: (r.safeguards ?? []).join("; "),
      closed: r.closed_on ? new Date(r.closed_on) : null,
    });
  }
  header(ws);
}

export async function workbook(build: (wb: ExcelJS.Workbook) => void): Promise<Buffer> {
  const wb = new ExcelJS.Workbook();
  wb.creator = "Nishpaksh";
  wb.created = new Date();
  build(wb);
  return Buffer.from(await wb.xlsx.writeBuffer());
}

/** What public.engagement_pack returns. */
export interface EngagementPack {
  engagement: { code: string; title: string; period: string; status: string; type: string; engagement_partner: string; partner_start_year: number | null; created_at: string };
  client: { name: string; cin: string | null; pan: string | null; is_listed: boolean; is_pie: boolean; group: string | null; relation: string | null; group_entities: string[] };
  team: { name: string; designation: string | null; role: string; added_on: string; annual: string; status: string;
    submitted_at: string | null; certificate_id: string | null; sha256: string | null; version_no: number | null }[];
  conflicts: { person: string; client: string; source: string; status: ConflictStatus; opened_on: string; closed_on: string | null;
    events: { action: string; by: string; at: string; notes: string | null; safeguards: unknown }[] | null }[];
  overrides: { kind: string; person: string; by: string; at: string; reason: string }[];
}

const EVENT: Record<string, string> = {
  opened: "Detected", notified: "Reviewer notified", clarification_requested: "Clarification requested", resubmitted: "Clarification given",
  recommendation: "Recommendation recorded", divestment_submitted: "Divestment evidence submitted", recheck: "Re-check required",
  override: "Override recorded",
};
const OVERRIDE: Record<string, string> = { access_block: "Access unblocked", team_picker: "Team picker override", prohibited_nas: "Prohibited service override" };

const Th = ({ w, children }: { w: string; children: string }) => <Text style={[s.th, { width: w }]}>{children}</Text>;
const Td = ({ w, children, bold, mono }: { w: string; children: string; bold?: boolean; mono?: boolean }) =>
  <Text style={[s.td, { width: w }, bold ? { fontFamily: "Helvetica-Bold" } : {}, mono ? { fontFamily: "Courier", fontSize: 7.5 } : {}]}>{children}</Text>;

/** Engagement independence pack (S25): one engagement's team, declarations, conflicts, EQCR and overrides. */
export async function engagementPackPdf(p: EngagementPack, l: Letterhead, by: string): Promise<Buffer> {
  const g = p.engagement, c = p.client;
  const eqcr = p.team.filter((m) => m.role === "eqcr");
  const cleared = p.team.filter((m) => m.status === "cleared" || m.status === "safeguards").length;
  return renderToBuffer(
    <Document title={`${g.code} independence pack`} author={l.firmName} creator="Nishpaksh">
      <Page size="A4" style={s.page}>
        <View style={s.header}>
          <View style={s.brandRow}>
            <View style={s.logo}><Text style={{ fontFamily: "Helvetica-Bold", fontSize: 12, color: "#fff" }}>N</Text></View>
            <View><Text style={s.firm}>{l.firmName}</Text><Text style={s.sub}>{l.firmDescription} · {l.firmCity}</Text></View>
          </View>
          <View>
            <Text style={s.right}>Engagement independence pack</Text>
            <Text style={s.right}>Generated {fmtDateTime(new Date().toISOString())}</Text>
            <Text style={s.right}>by {by}</Text>
          </View>
        </View>
        <Text style={s.h1}>{g.code} · {c.name}</Text>
        <Text style={s.lead}>{g.type} · {g.period} · prepared under SQC 1, SA 220 and the ICAI Code of Ethics</Text>

        <Text style={s.h2}>ENGAGEMENT</Text>
        <View style={s.grid}>
          <Field k="Engagement Partner" v={g.engagement_partner} />
          <Field k="EQCR" v={eqcr.map((m) => m.name).join(", ") || (c.is_pie ? "Not yet assigned" : "Not required")} />
          <Field k="Status" v={g.status[0].toUpperCase() + g.status.slice(1)} />
          <Field k="Listed / PIE" v={`${c.is_listed ? "Listed" : "Unlisted"} · ${c.is_pie ? "PIE" : "Not a PIE"}`} />
          <Field k="Client group" v={c.group ? `${c.group}${c.relation ? ` (${c.relation})` : ""}` : "None"} />
          <Field k="Partner on this client since" v={g.partner_start_year ? String(g.partner_start_year) : "—"} />
        </View>
        {c.group_entities.length > 0 && <Text style={s.detail}>Group entities checked for independence: {c.group_entities.join(", ")}</Text>}

        <Text style={s.h2}>TEAM DECLARATIONS · {cleared} OF {p.team.length} CLEARED</Text>
        <View style={s.thead} fixed>
          <Th w="22%">Person</Th><Th w="13%">Role</Th><Th w="15%">Annual</Th><Th w="17%">This engagement</Th><Th w="13%">Filed</Th><Th w="20%">Certificate</Th>
        </View>
        {p.team.map((m, i) => (
          <View style={s.tr} key={i} wrap={false}>
            <View style={[s.td, { width: "22%" }]}><Text style={{ fontFamily: "Helvetica-Bold" }}>{m.name}</Text>{m.designation ? <Text style={s.detail}>{m.designation}</Text> : null}</View>
            <Td w="13%">{ROLE_LABEL[m.role] ?? m.role}</Td>
            <Td w="15%">{memberLabel(m.annual)}</Td>
            <Td w="17%" bold>{memberLabel(m.status)}</Td>
            <Td w="13%">{m.submitted_at ? fmtDateTime(m.submitted_at).split(",")[0] : "—"}</Td>
            <View style={[s.td, { width: "20%" }]}>
              <Text style={{ fontFamily: "Courier", fontSize: 7.5 }}>{m.certificate_id ?? "—"}</Text>
              {m.sha256 ? <Text style={{ fontFamily: "Courier", fontSize: 6.5, color: "#475467" }}>{m.sha256.slice(0, 16)}…</Text> : null}
            </View>
          </View>
        ))}

        <Text style={s.h2}>CONFLICTS AND SAFEGUARDS</Text>
        {p.conflicts.length === 0 ? <Text>No conflicts recorded for this engagement team and client group.</Text> : p.conflicts.map((k, i) => (
          <View key={i} style={{ marginBottom: 6 }} wrap={false}>
            <Text><Text style={s.v}>{k.person}</Text> · {k.client} · {k.source === "holding" ? "holding" : "declaration answer"} · detected {fmtDateTime(k.opened_on).split(",")[0]} · <Text style={s.v}>{CONFLICT_CHIP[k.status]?.label ?? k.status}</Text>{k.closed_on ? ` · closed ${fmtDateTime(k.closed_on).split(",")[0]}` : ""}</Text>
            {(k.events ?? []).filter((e) => e.action !== "opened" && e.action !== "notified").map((e, j) => {
              const sg = safeguardList(e.safeguards);
              return <Text key={j} style={s.detail}>{fmtDateTime(e.at).split(",")[0]} · {DECISION[e.action] ?? EVENT[e.action] ?? e.action} by {e.by}{e.notes ? ` – ${e.notes}` : ""}{sg.length ? ` · Safeguards: ${sg.join("; ")}` : ""}</Text>;
            })}
          </View>
        ))}

        <Text style={s.h2}>OVERRIDES</Text>
        {p.overrides.length === 0 ? <Text>No overrides.</Text> : p.overrides.map((o, i) => (
          <Text key={i} style={{ marginBottom: 3 }}>{fmtDateTime(o.at).split(",")[0]} · {OVERRIDE[o.kind] ?? o.kind} for {o.person} by {o.by}: {o.reason}</Text>
        ))}

        <View style={s.footer} fixed>
          <Text style={{ color: "#4A5565" }}>{l.disclaimer}</Text>
          <View style={{ flexDirection: "row", justifyContent: "space-between", marginTop: 3, color: "#4A5565" }}>
            <Text>{g.code} independence pack · Nishpaksh</Text>
            <Text render={({ pageNumber, totalPages }) => `Page ${pageNumber} of ${totalPages}`} />
          </View>
        </View>
      </Page>
    </Document>,
  );
}
