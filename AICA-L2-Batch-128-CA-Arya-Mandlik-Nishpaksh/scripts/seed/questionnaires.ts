/**
 * Questionnaires, version 1 (DEVELOPMENT_PLAN.md §1 "Questionnaires"; screens S06).
 *
 * Wording follows the frozen designs. References point to the ICAI Code of Ethics
 * 2026 (13th edition, from 1 April 2026; Arya's decision 15 Dec 2026), SQC 1 (paragraph 23) and the Companies Act, 2013. Every reference is stored with
 * ref_verified = false: a partner must check each one against the ICAI text before
 * it is quoted in the report (DEVELOPMENT_PLAN.md §11). Trigger answers mark the
 * answer that opens a conflict for review (R7).
 */

export interface SeedQuestion {
  code: string;
  section_no: number;
  section_title: string;
  text: string;
  type: "yes_no_na" | "short_text" | "long_text" | "date" | "dropdown" | "holdings_table" | "file_upload" | "undertaking" | "affirmation";
  help_text?: string;
  options?: unknown;
  trigger_answer?: string;
  ref?: string;
  is_required?: boolean;
  is_locked?: boolean;
  /** Conditional follow-up: shown when the parent question (by code) has this answer. */
  parent?: string;
  show_if?: string;
}

const COE = "ICAI Code of Ethics 2026";
const YES_DETAILS = (parent: string, section_no: number, section_title: string, n: number): SeedQuestion[] => [
  { code: `${parent}.a`, section_no, section_title, text: "Give details", type: "long_text", parent, show_if: "yes", help_text: "Required because you answered Yes." },
  ...(n > 1
    ? [{ code: `${parent}.b`, section_no, section_title, text: "Supporting document (optional)", type: "file_upload" as const, parent, show_if: "yes", is_required: false, help_text: "Attach PDF or image, max 10 MB" }]
    : []),
];

const UNDERTAKING = (section_no: number): SeedQuestion[] => [
  { code: `${section_no}.1`, section_no, section_title: "Undertaking", type: "undertaking", is_locked: true,
    text: "I undertake to update this declaration immediately if any of my circumstances change during the year." },
  { code: `${section_no}.2`, section_no, section_title: "Undertaking", type: "affirmation", is_locked: true,
    text: "I affirm that the answers in this declaration are true and complete to the best of my knowledge." },
];

export const ANNUAL_V1: SeedQuestion[] = [
  // 1. Personal details are pre-filled from the person's profile; no questions.
  { code: "2.1", section_no: 2, section_title: "Financial interests", type: "yes_no_na", trigger_answer: "yes",
    text: "Do you, your spouse or dependants hold shares, debentures or other securities of any audit client of the firm or its group?",
    help_text: "Your holdings are also checked automatically against the client list.", ref: `${COE}, Section 510 – Financial Interests` },
  ...YES_DETAILS("2.1", 2, "Financial interests", 1),
  { code: "2.2", section_no: 2, section_title: "Financial interests", type: "yes_no_na", trigger_answer: "yes",
    text: "Do you or an immediate family member hold any other direct or material indirect financial interest in an audit client (for example through an HUF, trust or partnership firm)?",
    ref: `${COE}, Section 510 – Financial Interests (indirect interests)` },
  ...YES_DETAILS("2.2", 2, "Financial interests", 2),
  { code: "2.2.c", section_no: 2, section_title: "Financial interests", type: "dropdown", parent: "2.2", show_if: "yes",
    text: "Held by", options: ["Self", "Spouse", "Dependant"] },
  { code: "2.3", section_no: 2, section_title: "Financial interests", type: "date",
    text: "As of which date are your financial interests stated?", ref: "SQC 1, paragraph 23 – annual confirmation of independence" },
  { code: "2.4", section_no: 2, section_title: "Financial interests", type: "yes_no_na", trigger_answer: "yes",
    text: "Do you or your immediate family hold units of mutual funds that invest in audit clients?",
    help_text: "Mutual funds are answered here. They are not added to My holdings.", ref: `${COE}, Section 510 – Collective investment vehicles` },
  ...YES_DETAILS("2.4", 2, "Financial interests", 1),

  { code: "3.1", section_no: 3, section_title: "Holdings", type: "holdings_table",
    text: "Listed equity holdings of you, your spouse and dependants.",
    help_text: "Edit them in My holdings; this section shows what will be submitted.", ref: `${COE}, Section 510 – Financial Interests` },

  { code: "4.1", section_no: 4, section_title: "Loans and guarantees", type: "yes_no_na", trigger_answer: "yes",
    text: "Do you or an immediate family member have a loan from, or a guarantee given by, an audit client other than a bank or similar institution on normal commercial terms?",
    ref: `${COE}, Section 511 – Loans and Guarantees` },
  ...YES_DETAILS("4.1", 4, "Loans and guarantees", 1),
  { code: "4.2", section_no: 4, section_title: "Loans and guarantees", type: "yes_no_na", trigger_answer: "yes",
    text: "Have you or an immediate family member given a loan to, or guaranteed the borrowing of, an audit client or its directors or officers?",
    ref: `${COE}, Section 511 – Loans and Guarantees` },
  ...YES_DETAILS("4.2", 4, "Loans and guarantees", 1),

  { code: "5.1", section_no: 5, section_title: "Employment and family relationships", type: "yes_no_na", trigger_answer: "yes",
    text: "Is any immediate or close family member a director, officer or employee of an audit client in a position to influence its accounting records or financial statements?",
    ref: `${COE}, Section 521 – Family and Personal Relationships` },
  ...YES_DETAILS("5.1", 5, "Employment and family relationships", 1),
  { code: "5.2", section_no: 5, section_title: "Employment and family relationships", type: "yes_no_na", trigger_answer: "yes",
    text: "In the last two years, were you employed by, or a director or officer of, any audit client of the firm?",
    ref: `${COE}, Sections 522 and 523 – Recent Service; Serving as Director or Officer` },
  ...YES_DETAILS("5.2", 5, "Employment and family relationships", 1),
  { code: "5.3", section_no: 5, section_title: "Employment and family relationships", type: "yes_no_na", trigger_answer: "yes",
    text: "Are you in discussions about employment with any audit client of the firm?",
    ref: `${COE}, Section 524 – Employment with an Audit Client` },
  ...YES_DETAILS("5.3", 5, "Employment and family relationships", 1),

  { code: "6.1", section_no: 6, section_title: "Business relationships", type: "yes_no_na", trigger_answer: "yes",
    text: "Do you or an immediate family member have a close business relationship with an audit client or its management (for example a joint venture, or combining products or services)?",
    ref: `${COE}, Section 520 – Business Relationships` },
  ...YES_DETAILS("6.1", 6, "Business relationships", 1),

  { code: "7.1", section_no: 7, section_title: "Gifts and hospitality", type: "yes_no_na", trigger_answer: "yes",
    text: "In this financial year, have you accepted gifts or hospitality from an audit client that were more than trivial and inconsequential?",
    ref: `${COE}, Section 420 – Gifts and Hospitality` },
  ...YES_DETAILS("7.1", 7, "Gifts and hospitality", 1),

  { code: "8.1", section_no: 8, section_title: "Non-audit services", type: "yes_no_na", trigger_answer: "yes",
    text: "Have you personally provided any of the services prohibited by Section 144 of the Companies Act, 2013 to an audit client or its holding or subsidiary company?",
    help_text: "For example accounting and book keeping, internal audit, actuarial, investment advisory or management services.",
    ref: `Companies Act, 2013, Section 144; ${COE}, Section 600 – Provision of Non-assurance Services` },
  ...YES_DETAILS("8.1", 8, "Non-audit services", 1),

  { code: "9.1", section_no: 9, section_title: "Other", type: "yes_no_na", trigger_answer: "yes",
    text: "Is there anything else that could be seen as a threat to your independence from any client of the firm?",
    ref: `${COE}, Section 120 – The Conceptual Framework` },
  ...YES_DETAILS("9.1", 9, "Other", 2),

  ...UNDERTAKING(10),
];

/** Shorter engagement questionnaire (one for all engagement types in the demo). "the client group" is shown with its entities. */
export const ENGAGEMENT_V1: SeedQuestion[] = [
  { code: "1.1", section_no: 1, section_title: "Financial interests in the group", type: "yes_no_na", trigger_answer: "yes",
    text: "Apart from the holdings above, do you or an immediate family member have any financial interest in any entity of this client group?",
    help_text: "Your declared holdings are checked automatically against the group's ISINs.", ref: `${COE}, Section 510 – Financial Interests` },
  ...YES_DETAILS("1.1", 1, "Financial interests in the group", 2),

  { code: "2.1", section_no: 2, section_title: "Loans and guarantees", type: "yes_no_na", trigger_answer: "yes",
    text: "Do you or an immediate family member have a loan from, or a guarantee to or from, any entity of this client group?",
    ref: `${COE}, Section 511 – Loans and Guarantees` },
  ...YES_DETAILS("2.1", 2, "Loans and guarantees", 1),

  { code: "3.1", section_no: 3, section_title: "Employment and family relationships", type: "yes_no_na", trigger_answer: "yes",
    text: "Is any immediate or close family member a director, officer or employee of any entity of this client group?",
    ref: `${COE}, Section 521 – Family and Personal Relationships` },
  ...YES_DETAILS("3.1", 3, "Employment and family relationships", 1),
  { code: "3.2", section_no: 3, section_title: "Employment and family relationships", type: "yes_no_na", trigger_answer: "yes",
    text: "Have you been employed by, or served as a director of, any entity in this group in the last two years?",
    ref: `${COE}, Sections 522 and 523 – Recent Service; Serving as Director` },
  ...YES_DETAILS("3.2", 3, "Employment and family relationships", 1),
  { code: "3.3", section_no: 3, section_title: "Employment and family relationships", type: "yes_no_na", trigger_answer: "yes",
    text: "Are you in discussions about employment with any entity in this group?",
    ref: `${COE}, Section 524 – Employment with an Audit Client` },
  ...YES_DETAILS("3.3", 3, "Employment and family relationships", 1),

  { code: "4.1", section_no: 4, section_title: "Business relationships", type: "yes_no_na", trigger_answer: "yes",
    text: "Do you or an immediate family member have a business relationship with any entity of this client group or its management?",
    ref: `${COE}, Section 520 – Business Relationships` },
  ...YES_DETAILS("4.1", 4, "Business relationships", 1),

  { code: "5.1", section_no: 5, section_title: "Non-audit services", type: "yes_no_na", trigger_answer: "yes",
    text: "Have you provided, or are you providing, any non-audit service to any entity of this client group in this period?",
    ref: `Companies Act, 2013, Section 144; ${COE}, Section 600 – Provision of Non-assurance Services` },
  ...YES_DETAILS("5.1", 5, "Non-audit services", 1),

  ...UNDERTAKING(6),
];

/** Prospect questionnaire, sent to every partner when a prospect is created (R24). */
export const PROSPECT_V1: SeedQuestion[] = [
  { code: "1.1", section_no: 1, section_title: "Interests in the prospect", type: "yes_no_na", trigger_answer: "yes",
    text: "Do you or an immediate family member hold shares or any other financial interest in this prospect or its group?",
    ref: `${COE}, Section 510 – Financial Interests` },
  ...YES_DETAILS("1.1", 1, "Interests in the prospect", 1),
  { code: "1.2", section_no: 1, section_title: "Interests in the prospect", type: "yes_no_na", trigger_answer: "yes",
    text: "Do you or an immediate family member have a loan, business, employment or family relationship with this prospect, its group or its management?",
    ref: `${COE}, Sections 511, 520 and 521` },
  ...YES_DETAILS("1.2", 1, "Interests in the prospect", 1),
  { code: "1.3", section_no: 1, section_title: "Interests in the prospect", type: "yes_no_na", trigger_answer: "yes",
    text: "Has the firm or have you provided any service to this prospect in the last two years that would be prohibited if it became an audit client?",
    ref: "Companies Act, 2013, Section 144" },
  ...YES_DETAILS("1.3", 1, "Interests in the prospect", 1),
  ...UNDERTAKING(2),
];

export const QUESTIONNAIRES = [
  { kind: "annual", title: "Annual independence declaration", questions: ANNUAL_V1 },
  { kind: "engagement", title: "Engagement independence declaration", questions: ENGAGEMENT_V1 },
  { kind: "prospect", title: "Prospect independence declaration", questions: PROSPECT_V1 },
] as const;
