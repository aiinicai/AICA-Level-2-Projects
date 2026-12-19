/**
 * Phase 5 screen helpers: comparing questionnaire versions (S24), describing audit entries
 * (S27), report filters and CSV safety (S25), certificates (S09) and the dashboard (S03).
 */
import { describe, expect, it } from "vitest";
import {
  diffCounts, diffVersions, draftProblems, toDraft, toPayload, wordDiff, type DraftSection, type StoredQuestion,
} from "@/lib/rules/questionnaire-admin";
import { changedFields, describeAudit, rangeStart, type AuditEntry, type AuditLookups } from "@/lib/rules/audit";
import { csvCell, filterSummary, fyOptions, fyRange, inFy, toCsv } from "@/lib/rules/reports";
import { canDownload, shortHash } from "@/lib/rules/certificates";
import { adminKpis, declarationsPending, notCleared } from "@/lib/rules/dashboard";

const q = (id: string, code: string, text: string, extra: Partial<StoredQuestion> = {}): StoredQuestion => ({
  id, section_no: Number(code.split(".")[0]), section_title: "Family", order_no: Number(code.split(".")[1]), code, text, help_text: null,
  type: "yes_no_na", options: null, is_required: true, trigger_answer: "yes", parent_question_id: null, show_if_answer: null,
  code_of_ethics_ref: null, is_locked: false, copied_from: null, ...extra,
});

describe("comparing questionnaire versions", () => {
  const v1 = [q("a1", "1.1", "Loans from the client"), q("a2", "1.2", "Is any immediate family member a director of the client?"), q("a3", "1.3", "Gifts from the client")];
  const v2 = [
    q("b1", "1.1", "Loans from the client", { copied_from: "a1" }),
    q("b2", "1.2", "Is any immediate or close family member a director of the client group?", { copied_from: "a2" }),
    q("b4", "1.3", "Give the family member's designation", { parent_question_id: "b2", show_if_answer: "yes", type: "long_text", trigger_answer: null }),
  ];

  it("matches questions by where they were copied from, and finds added, changed and removed ones", () => {
    const rows = diffVersions(v1, v2);
    expect(rows.map((r) => `${r.kind}:${r.old?.code ?? "-"}>${r.new?.code ?? "-"}`)).toEqual(["same:1.1>1.1", "changed:1.2>1.2", "removed:1.3>-", "added:->1.3"]);
    expect(rows[1].changes).toEqual(["wording"]);
    expect(diffCounts(rows)).toEqual({ added: 1, changed: 1, removed: 1, same: 1 });
  });

  it("shows reworded text word by word", () => {
    const d = wordDiff("any immediate family member", "any immediate or close family member");
    expect(d.old.filter((p) => p.t === "del")).toEqual([]);
    expect(d.new.filter((p) => p.t === "ins").map((p) => p.s.trim())).toEqual(["or close"]);
    const e = wordDiff("gifts from the client", "hospitality from the client");
    expect(e.old.find((p) => p.t === "del")?.s).toBe("gifts");
    expect(e.new.find((p) => p.t === "ins")?.s).toBe("hospitality");
  });

  it("round-trips stored questions through the builder, keeping follow-ups under their parent", () => {
    const sections = toDraft(v2);
    expect(sections).toHaveLength(1);
    expect(sections[0].questions).toHaveLength(2);
    expect(sections[0].questions[1].children.map((c) => c.text)).toEqual(["Give the family member's designation"]);
    const payload = toPayload(sections) as unknown as { questions: { copied_from: string | null; children: unknown[] }[] }[];
    // A draft question keeps pointing to the published question it was copied from.
    expect(payload[0].questions.map((x) => x.copied_from)).toEqual(["a1", "a2"]);
    expect(payload[0].questions[1].children).toHaveLength(1);
  });

  it("lists what must be fixed before a draft can be saved", () => {
    const empty: DraftSection[] = [{ key: "s", title: "", questions: [] }];
    expect(draftProblems(empty)).toContain("Add at least one question.");
    const untitled = toDraft(v1);
    untitled[0].title = " ";
    untitled[0].questions[0].text = "";
    const p = draftProblems(untitled, 2);
    expect(p.some((x) => x.includes("Section 2"))).toBe(true);
    expect(p.some((x) => x.includes("2.1"))).toBe(true);
  });
});

describe("audit entries in plain words", () => {
  const l: AuditLookups = {
    people: new Map([["u1", "Omkar Dhole"], ["u2", "Neha Joshi"]]),
    clients: new Map([["c1", "Ather Energy Ltd"]]),
    engagements: new Map([["e1", "ENG-0142"]]),
  };
  const entry = (x: Partial<AuditEntry>): AuditEntry => ({ id: 1, at: "2026-12-14T10:00:00Z", actor_id: "u2", action: "insert", entity: "profiles", entity_id: null, before: null, after: null, ...x });

  it("describes a conflict status change with readable statuses", () => {
    const v = describeAudit(entry({ action: "update", entity: "conflicts", entity_id: "k1",
      before: { status: "pending_review", user_id: "u1", client_id: "c1" }, after: { status: "approved_with_safeguards", user_id: "u1", client_id: "c1" } }), l);
    expect(v).toEqual({ action: "Conflict status changed", record: { label: "Conflict · Omkar Dhole · Ather Energy Ltd", href: "/conflicts/k1" },
      before: "Conflict — review needed", after: "Approved with safeguards" });
  });

  it("describes questionnaire submission, team changes and new joiners from the sync", () => {
    expect(describeAudit(entry({ action: "update", entity: "questionnaire_versions", entity_id: "v1", before: { status: "draft", version_no: 2 }, after: { status: "pending_approval", version_no: 2 } }), l).action)
      .toBe("Questionnaire submitted for approval");
    expect(describeAudit(entry({ entity: "engagement_members", after: { engagement_id: "e1", user_id: "u1", engagement_role: "eqcr" } }), l))
      .toMatchObject({ action: "Added to engagement team", record: { label: "ENG-0142 · Omkar Dhole", href: "/engagements/e1" }, after: "EQCR" });
    expect(describeAudit(entry({ actor_id: null, after: { full_name: "Sneha Pawar", firm_role: "staff", designation: "Article" } }), l))
      .toMatchObject({ action: "Person added by Microsoft 365 sync", after: "Staff · Article" });
  });

  it("ignores timestamps when listing what changed", () => {
    expect(changedFields({ a: 1, updated_at: "x" }, { a: 2, updated_at: "y" })).toEqual(["a"]);
  });

  it("date ranges count back from now; 'all' has no limit", () => {
    const now = new Date("2026-12-14T00:00:00Z");
    expect(rangeStart("7", now)).toBe("2026-12-07T00:00:00.000Z");
    expect(rangeStart(undefined, now)).toBe("2026-11-14T00:00:00.000Z");
    expect(rangeStart("all", now)).toBeNull();
  });
});

describe("reports", () => {
  it("knows the dates of a financial year", () => {
    expect(fyRange("FY 2026-27")).toEqual({ from: "2026-04-01", to: "2027-03-31" });
    expect(inFy("2027-03-31T10:00:00Z", "FY 2026-27")).toBe(true);
    expect(inFy("2026-03-31", "FY 2026-27")).toBe(false);
    expect(fyOptions("FY 2026-27", ["FY 2025-26", null, "junk", "FY 2026-27"])).toEqual(["FY 2026-27", "FY 2025-26"]);
  });

  it("summarises filters in words", () => {
    expect(filterSummary({ fy: "FY 2026-27" }, {})).toBe("FY 2026-27 · all partners");
    expect(filterSummary({ fy: "FY 2026-27", partner: "p", client: "c" }, { partner: "CA Anjali Gokhale", client: "Ather Energy Ltd" }))
      .toBe("FY 2026-27 · CA Anjali Gokhale · Ather Energy Ltd");
  });

  it("CSV cells are quoted when needed and cannot start a spreadsheet formula", () => {
    expect(csvCell('He said "hi", then left')).toBe('"He said ""hi"", then left"');
    expect(csvCell("=HYPERLINK(\"x\")")).toBe('"\'=HYPERLINK(""x"")"');
    expect(csvCell("-5")).toBe("'-5");
    expect(toCsv(["a", "b"], [[1, null]])).toBe("a,b\r\n1,\r\n");
  });
});

describe("certificates and dashboard", () => {
  it("a certificate can be downloaded once cleared, not while a conflict is open", () => {
    expect(canDownload("cleared")).toBe(true);
    expect(canDownload("safeguards")).toBe(true);
    expect(canDownload("conflict")).toBe(false);
    expect(shortHash("a".repeat(64))).toBe("aaaaaaaa…aaaaaa");
  });

  it("'Engagements not cleared' leaves out closed engagements and empty teams", () => {
    const base = { team_size: 3, cleared: 1, safeguards: 0, conflicts: 0, clarifications: 0, declared: 1 };
    const rows = [
      { id: "1", status: "active", ...base },
      { id: "2", status: "completed", ...base },
      { id: "3", status: "draft", ...base, team_size: 0, cleared: 0, declared: 0 },
      { id: "4", status: "active", ...base, cleared: 3, declared: 3 },
    ];
    expect(notCleared(rows).map((r) => r.id)).toEqual(["1"]);
  });

  it("'Engagement compliance' counts engagements whose whole team has declared, and opens the pending ones", () => {
    const base = { team_size: 4, cleared: 4, safeguards: 0, conflicts: 0, clarifications: 0, declared: 4 };
    const rows = [
      { id: "1", status: "active", ...base },                                  // everyone declared and cleared
      { id: "2", status: "active", ...base, cleared: 2, conflicts: 2 },         // declared, two blocked: still completed
      { id: "3", status: "active", ...base, cleared: 3, declared: 3 },          // one declaration pending
      { id: "4", status: "draft", ...base, team_size: 0, cleared: 0, declared: 0 }, // no team yet
      { id: "5", status: "completed", ...base, cleared: 0, declared: 0 },       // closed: left out
    ];
    expect(declarationsPending(rows).map((r) => r.id)).toEqual(["3", "4"]);
    const k = adminKpis({ people: 1, annualSubmitted: 1, overdue: 0, conflicts: [], engagements: rows });
    expect(k).toMatchObject({ liveEngagements: 4, completedEngagements: 2, pendingEngagements: 2, engagementPct: 50 });
  });
});
