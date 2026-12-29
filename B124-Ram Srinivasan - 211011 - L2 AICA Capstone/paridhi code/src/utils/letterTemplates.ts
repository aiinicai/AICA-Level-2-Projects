import type { Engagement, Staff, TimeEntry } from '../types';
import { formatDateShort, formatHours, formatINR } from './format';

export type ActionLetterType = 'scope_amendment' | 'staff_notice' | 'clarification';

export const FIRM_LETTERHEAD = {
  firmName: 'Kulkarni, Nair & Co.',
  subtitle: 'Chartered Accountants',
  frn: 'FRN: 108412W  |  Peer Review Cert: 014892',
  offices: 'Mumbai  ·  Pune  ·  Bengaluru  ·  Hyderabad  ·  Chennai',
  contact: 'audit@kulkarninair.in  ·  +91 22 4091 2800  ·  www.kulkarninair.in',
  address: '4th Floor, Nariman Chambers, Backbay Reclamation, Mumbai – 400 021',
};

export function getNextBestAction(entry: TimeEntry): {
  type: ActionLetterType;
  label: string;
  shortLabel: string;
  description: string;
} | null {
  if (entry.outcome === 'Not permitted') {
    return {
      type: 'staff_notice',
      label: 'Send letter to staff',
      shortLabel: 'Letter to staff',
      description: 'Sec 144 independence advisory & stop-work letter on firm letterhead',
    };
  }
  if (entry.outcome === 'Unclear') {
    return {
      type: 'clarification',
      label: 'Ask for more details',
      shortLabel: 'Ask for details',
      description: 'Internal clarification request on firm letterhead before classifying',
    };
  }
  if (entry.review_status === 'Approved') {
    return {
      type: 'scope_amendment',
      label: 'Draft scope amendment',
      shortLabel: 'Scope amendment',
      description: 'Client fee recovery & scope amendment letter on firm letterhead',
    };
  }
  return null;
}

export interface GeneratedLetter {
  type: ActionLetterType;
  refNo: string;
  dateStr: string;
  toBlock: string[];
  subject: string;
  greeting: string;
  paragraphs: string[];
  clauseBoxTitle: string;
  clauseRef: string;
  quote: string;
  feeBreakdown?: {
    hours: number;
    rate: number;
    subtotal: number;
    gst: number;
    total: number;
    includeGst: boolean;
  };
  closingBullets?: string[];
  signOffLabel: string;
  signatoryName: string;
  signatoryTitle: string;
  ccLine?: string;
}

export function buildActionLetter(params: {
  type: ActionLetterType;
  entry: TimeEntry;
  engagement: Engagement;
  staff: Staff;
  partner: Staff | undefined;
  extraNote: string;
  includeGst: boolean;
}): GeneratedLetter {
  const { type, entry, engagement, staff, partner, extraNote, includeGst } =
    params;

  const today = new Date().toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'long',
    year: 'numeric',
  });
  const subtotal = Math.round(entry.hours * staff.rate_inr_per_hour);
  const gst = includeGst ? Math.round(subtotal * 0.18) : 0;
  const total = subtotal + gst;
  const partnerName = partner?.name ?? 'CA Ramasubramaniam Srinivasan';
  const noteTrimmed = extraNote.trim();

  const refPrefix =
    type === 'scope_amendment'
      ? 'KNC/SA-ADD'
      : type === 'staff_notice'
        ? 'KNC/IND-144'
        : 'KNC/CLR';
  const refNo = `${refPrefix}/${engagement.financial_year.replace('FY ', '')}/${entry.entry_id}`;

  if (type === 'scope_amendment') {
    const isInScope = entry.outcome === 'In scope';
    return {
      type,
      refNo,
      dateStr: today,
      toBlock: [
        'To,',
        'The Chief Financial Officer & Audit Committee Chair,',
        engagement.client_name,
        `${engagement.city}  |  CIN / LLPIN: ${engagement.cin}`,
      ],
      subject: isInScope
        ? `Scope Confirmation & Audit Effort Record — ${engagement.engagement_type} (${engagement.financial_year})`
        : `Addendum to Engagement Letter: Scope Amendment & Additional Fee — ${engagement.engagement_type} (${engagement.financial_year})`,
      greeting: 'Dear Sir / Madam,',
      paragraphs: [
        isInScope
          ? `With reference to our signed Engagement Letter dated ${engagement.letter_date} for ${engagement.client_name} (${engagement.financial_year}), we write to formally document the audit work completed below as part of our statutory engagement record.`
          : `With reference to our signed Engagement Letter dated ${engagement.letter_date} for the ${engagement.engagement_type} of ${engagement.client_name} (${engagement.financial_year}), our engagement team has logged additional effort falling under “${entry.outcome}” based on the terms mutually agreed in Clause ${entry.clause}.`,
        `Work performed (${formatDateShort(entry.date)}): ${entry.description}. ${entry.reason}`,
        ...(noteTrimmed ? [`Partner note: ${noteTrimmed}`] : []),
        isInScope
          ? 'This entry remains covered within the agreed fixed fee. Kindly retain this confirmation note with your engagement records.'
          : 'In accordance with the engagement letter terms, we kindly request your written acknowledgement of this scope amendment and approval to raise a supplemental invoice for the incremental effort summarized below prior to final Audit Committee sign-off.',
      ],
      clauseBoxTitle: `Referenced Engagement Letter Clause (${entry.clause})`,
      clauseRef: `Clause ${entry.clause}`,
      quote: entry.quote,
      feeBreakdown: isInScope
        ? undefined
        : {
            hours: entry.hours,
            rate: staff.rate_inr_per_hour,
            subtotal,
            gst,
            total,
            includeGst,
          },
      signOffLabel: 'For and on behalf of Kulkarni, Nair & Co.',
      signatoryName: partnerName,
      signatoryTitle: `FCA · Engagement Partner  |  ${engagement.engagement_id}`,
      ccLine: `CC: Audit Manager, ${engagement.client_name} Finance Controller`,
    };
  }

  if (type === 'staff_notice') {
    return {
      type,
      refNo,
      dateStr: today,
      toBlock: [
        'INTERNAL COMPLIANCE MEMORANDUM',
        `To: ${staff.name} (${staff.role}, ${staff.employee_id})`,
        `Engagement: ${engagement.client_name} (${engagement.engagement_id})`,
        `Financial Year: ${engagement.financial_year}  |  Entry: ${entry.entry_id}`,
      ],
      subject: `URGENT — Immediate Stop-Work Notice & Section 144 Independence Advisory (Clause ${entry.clause})`,
      greeting: `Dear ${staff.name.split(' ')[0]},`,
      paragraphs: [
        `During the weekly Paridhi scope and independence review, your timesheet entry dated ${formatDateShort(entry.date)} for ${formatHours(entry.hours)} (estimated cost ${formatINR(subtotal)}) on ${engagement.client_name} was flagged as “Not permitted” under Section 144 of the Companies Act, 2013 and Clause ${entry.clause} of our signed engagement letter.`,
        `Logged activity: ${entry.description}. Basis of flag: ${entry.reason}`,
        ...(noteTrimmed ? [`Partner direction: ${noteTrimmed}`] : []),
      ],
      clauseBoxTitle: `Breached Independence Prohibition (${entry.clause})`,
      clauseRef: `Clause ${entry.clause}`,
      quote: entry.quote,
      closingBullets: [
        'Stop all work on this specific activity immediately and do not submit drafts, schedules, or entries to client personnel.',
        'Do not retain or modify client-side accounting books, journal entries, or management workflows.',
        'Confirm in writing to the Engagement Partner within 24 hours the exact status of files exchanged so our Quality Control team can document independence safeguards.',
        'Ensure future client requests outside audit testing are escalated to the Manager or Partner prior to logging hours.',
      ],
      signOffLabel: 'Issued under Firm Quality & Independence Policy',
      signatoryName: partnerName,
      signatoryTitle: 'FCA · Engagement Partner & Independence Officer',
      ccLine: 'CC: Firm Quality Control Partner · Engagement Manager',
    };
  }

  // clarification
  return {
    type,
    refNo,
    dateStr: today,
    toBlock: [
      'INTERNAL CLARIFICATION REQUEST',
      `To: ${staff.name} (${staff.role}, ${staff.employee_id})`,
      `Engagement: ${engagement.client_name} (${engagement.engagement_id})`,
      `Financial Year: ${engagement.financial_year}  |  Entry: ${entry.entry_id}`,
    ],
    subject: `Request for Additional Details & Scope Clarification — ${entry.entry_id} (Clause ${entry.clause})`,
    greeting: `Dear ${staff.name.split(' ')[0]},`,
    paragraphs: [
      `Thank you for submitting your timesheet for ${formatDateShort(entry.date)} covering ${formatHours(entry.hours)} (${formatINR(subtotal)}) on ${engagement.client_name}. Before we can approve billing or classify this entry under our engagement letter, we require additional factual details.`,
      `Entry description: ${entry.description}. Current review note: ${entry.reason}`,
      ...(noteTrimmed ? [`Additional reviewer note: ${noteTrimmed}`] : []),
    ],
    clauseBoxTitle: `Relevant Engagement Letter Boundary (${entry.clause})`,
    clauseRef: `Clause ${entry.clause}`,
    quote: entry.quote,
    closingBullets: [
      'Who initiated this request (client CFO, Audit Committee, or internal audit team), and do we have written email confirmation?',
      'Does this task go beyond standalone statutory audit procedures into subsidiary, prior-year, or separate advisory territory?',
      'Were any draft calculations, schedules, or recommendations shared outside standard audit inquiry?',
      'Please reply with supporting email references and workpaper link within 2 business days so Paridhi can finalize classification.',
    ],
    signOffLabel: 'For and on behalf of Kulkarni, Nair & Co.',
    signatoryName: partnerName,
    signatoryTitle: `FCA · Engagement Partner  |  ${engagement.engagement_id}`,
    ccLine: 'CC: Engagement Manager · Paridhi Review Desk',
  };
}

export function letterToPlainText(letter: GeneratedLetter): string {
  const lines: string[] = [
    `${FIRM_LETTERHEAD.firmName.toUpperCase()}`,
    `${FIRM_LETTERHEAD.subtitle}  |  ${FIRM_LETTERHEAD.frn}`,
    `${FIRM_LETTERHEAD.address}`,
    `${FIRM_LETTERHEAD.offices}`,
    `${FIRM_LETTERHEAD.contact}`,
    `====================================================================`,
    `Ref: ${letter.refNo}    Date: ${letter.dateStr}`,
    ``,
    ...letter.toBlock,
    ``,
    `Subject: ${letter.subject}`,
    ``,
    letter.greeting,
    ``,
    ...letter.paragraphs.flatMap((p) => [p, ``]),
    `${letter.clauseBoxTitle}:`,
    `"${letter.quote}"`,
    ``,
  ];

  if (letter.feeBreakdown) {
    lines.push(
      `ESTIMATED ADDITIONAL FEE SUMMARY`,
      `- Incremental Effort: ${formatHours(letter.feeBreakdown.hours)} @ ${formatINR(letter.feeBreakdown.rate)}/hr`,
      `- Professional Fee: ${formatINR(letter.feeBreakdown.subtotal)}`,
      ...(letter.feeBreakdown.includeGst
        ? [
            `- Add: GST @ 18%: ${formatINR(letter.feeBreakdown.gst)}`,
            `- Total Recoverable Fee: ${formatINR(letter.feeBreakdown.total)}`,
          ]
        : [`- Total Recoverable Fee (excl. GST): ${formatINR(letter.feeBreakdown.total)}`]),
      ``
    );
  }

  if (letter.closingBullets && letter.closingBullets.length > 0) {
    lines.push(`REQUIRED NEXT STEPS:`);
    letter.closingBullets.forEach((b, i) => lines.push(`${i + 1}. ${b}`));
    lines.push(``);
  }

  lines.push(
    letter.signOffLabel,
    ``,
    letter.signatoryName,
    letter.signatoryTitle
  );

  if (letter.ccLine) {
    lines.push(``, letter.ccLine);
  }

  return lines.join('\n');
}
