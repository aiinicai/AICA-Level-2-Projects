/** Questionnaire screen logic (S06): visibility, section states, R32 submit gate, group wording. */
import { describe, expect, it } from "vitest";
import { ANNUAL_V1 } from "@/scripts/seed/questionnaires";
import { canSubmit, cleanAnswers, groupWording, isVisible, progress, sections, sectionState, type Question } from "@/lib/rules/questionnaire";
import { allNo } from "../db/phase3-fixture";

const QS: Question[] = ANNUAL_V1.map((q, i) => ({
  id: q.code, section_no: q.section_no, section_title: q.section_title, order_no: i + 1, code: q.code, text: q.text,
  help_text: q.help_text ?? null, type: q.type, options: (q.options as string[]) ?? null, is_required: q.is_required ?? true,
  trigger_answer: q.trigger_answer ?? null, parent_code: q.parent ?? null, show_if_answer: q.show_if ?? null,
  code_of_ethics_ref: q.ref ?? null, is_locked: !!q.is_locked,
}));
const S = sections(QS, true);

describe("annual questionnaire", () => {
  it("has ten sections, the first being personal details", () => {
    expect(S.map((s) => `${s.no}. ${s.title}`)).toEqual([
      "1. Personal details", "2. Financial interests", "3. Holdings", "4. Loans and guarantees",
      "5. Employment and family relationships", "6. Business relationships", "7. Gifts and hospitality",
      "8. Non-audit services", "9. Other", "10. Undertaking",
    ]);
  });

  it("shows 'Give details' only after a Yes", () => {
    const details = QS.find((q) => q.code === "2.2.a")!;
    expect(isVisible(details, { "2.2": "no" })).toBe(false);
    expect(isVisible(details, { "2.2": "yes" })).toBe(true);
  });

  it("keeps the undertaking locked until every other section is complete (R32)", () => {
    const und = S.at(-1)!;
    expect(sectionState(und, {}, true, S)).toBe("locked");
    const a = allNo(ANNUAL_V1, { "10.1": undefined, "10.2": undefined });
    expect(sectionState(und, a, true, S)).toBe("in_progress");
    expect(canSubmit(S, a, true)).toBe(false);
    expect(canSubmit(S, { ...a, "10.1": true, "10.2": true }, true)).toBe(true);
  });

  it("a Yes needs details and, on the annual declaration, the client concerned", () => {
    const base = allNo(ANNUAL_V1);
    const fin = S.find((s) => s.no === 7)!;
    expect(sectionState(fin, { ...base, "7.1": "yes" }, true, S)).toBe("in_progress");
    expect(sectionState(fin, { ...base, "7.1": "yes", "7.1.a": "Hamper" }, true, S)).toBe("in_progress");
    expect(sectionState(fin, { ...base, "7.1": "yes", "7.1.a": "Hamper", "7.1.client": "c1" }, true, S)).toBe("complete");
  });

  it("counts progress by section", () => {
    expect(progress(S, {}, true)).toEqual({ done: 2, total: 10 }); // personal details and holdings
  });

  it("drops hidden follow-up answers before submit", () => {
    expect(cleanAnswers(QS, { "2.2": "no", "2.2.a": "old text", "2.1": "no" })).toEqual({ "2.2": "no", "2.1": "no" });
  });
});

describe("engagement wording", () => {
  it("names the client group's companies", () => {
    expect(groupWording("any financial interest in any entity of this client group?", ["Indrayani Motors Ltd", "Indrayani Components Pvt Ltd"]))
      .toBe("any financial interest in Indrayani Motors Ltd or Indrayani Components Pvt Ltd?");
    expect(groupWording("a loan from any entity of this client group?", ["Ather Energy Ltd"])).toBe("a loan from Ather Energy Ltd?");
  });
});
