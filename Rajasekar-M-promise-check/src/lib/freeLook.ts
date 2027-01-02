import type { HiddenTerm, PromiseResult } from '../types';

export interface FreeLookStatus {
  daysRemaining: number;
  receivedDateFormatted: string;
  endDateFormatted: string;
  hasPassed: boolean;
  isLastDay: boolean;
  headline: string;
  detail: string;
}

const FREE_LOOK_DAYS = 30;
const MS_PER_DAY = 24 * 60 * 60 * 1000;

function parseIsoDateToUtcMs(isoDate: string): number | null {
  const match = isoDate.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!match) return null;
  const year = Number.parseInt(match[1], 10);
  const month = Number.parseInt(match[2], 10);
  const day = Number.parseInt(match[3], 10);
  if (month < 1 || month > 12 || day < 1 || day > 31) return null;
  return Date.UTC(year, month - 1, day);
}

function formatUtcDate(utcMs: number): string {
  return new Intl.DateTimeFormat('en-IN', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(new Date(utcMs));
}

export function calculateFreeLookStatus(receivedIsoDate: string): FreeLookStatus | null {
  const receivedUtc = parseIsoDateToUtcMs(receivedIsoDate);
  if (receivedUtc === null) return null;

  const now = new Date();
  const todayUtc = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
  const endUtc = receivedUtc + FREE_LOOK_DAYS * MS_PER_DAY;
  const daysRemaining = Math.round((endUtc - todayUtc) / MS_PER_DAY);

  const receivedDateFormatted = formatUtcDate(receivedUtc);
  const endDateFormatted = formatUtcDate(endUtc);

  if (daysRemaining > 0) {
    return {
      daysRemaining,
      receivedDateFormatted,
      endDateFormatted,
      hasPassed: false,
      isLastDay: false,
      headline: `${daysRemaining} ${daysRemaining === 1 ? 'day' : 'days'} left in your 30-day free-look period`,
      detail: `Counted from ${receivedDateFormatted} to ${endDateFormatted}.`,
    };
  }

  if (daysRemaining === 0) {
    return {
      daysRemaining: 0,
      receivedDateFormatted,
      endDateFormatted,
      hasPassed: false,
      isLastDay: true,
      headline: 'Today is the last day of your 30-day free-look period',
      detail: `Counted from ${receivedDateFormatted} to ${endDateFormatted}.`,
    };
  }

  const daysAgo = Math.abs(daysRemaining);
  return {
    daysRemaining,
    receivedDateFormatted,
    endDateFormatted,
    hasPassed: true,
    isLastDay: false,
    headline: `Your 30-day free-look period has passed (${daysAgo} ${daysAgo === 1 ? 'day' : 'days'} ago)`,
    detail: `Based on receipt date ${receivedDateFormatted}, 30 days ended on ${endDateFormatted}.`,
  };
}

/**
 * Generates plain, practical follow-up questions strictly from the verified findings.
 */
export function buildQuestionsForInsurer(
  results: PromiseResult[],
  hiddenTerms: HiddenTerm[]
): string[] {
  const questions: string[] = [];

  for (const item of results) {
    const ref =
      item.pageNumber !== null
        ? ` (Page ${item.pageNumber}${item.clauseNumber && item.clauseNumber !== 'Not stated' ? `, Clause ${item.clauseNumber}` : ''})`
        : item.clauseNumber && item.clauseNumber !== 'Not stated'
          ? ` (Clause ${item.clauseNumber})`
          : '';

    if (item.verdict === 'FALSE') {
      questions.push(
        `I was told "${item.promise}", but my policy says otherwise${ref}. Can you confirm in writing what is actually covered and whether any add-on changes this?`
      );
    } else if (item.verdict === 'CONDITIONAL') {
      questions.push(
        `For "${item.promise}"${ref}, what are the exact conditions, waiting periods, or limits I must know before making a claim?`
      );
    } else if (item.verdict === 'NOT FOUND') {
      questions.push(
        `Please show me in writing where my policy talks about "${item.promise}". I could not find a clear clause confirming it.`
      );
    }
  }

  for (const term of hiddenTerms.slice(0, 5)) {
    const ref =
      term.pageNumber !== null
        ? ` (Page ${term.pageNumber}${term.clauseNumber && term.clauseNumber !== 'Not stated' ? `, Clause ${term.clauseNumber}` : ''})`
        : '';
    questions.push(
      `Regarding "${term.title}"${ref}, can you explain with a simple example how much of a hospital bill I would have to pay myself?`
    );
  }

  questions.push(
    'Please share the written email confirmation of all answers above so I can keep it with my policy document.'
  );

  return questions;
}

/**
 * Generates a neutral free-look cancellation letter template with blanks
 * for the user to fill in after downloading or copying.
 * Does NOT advise the user whether to cancel.
 */
export function buildFreeLookLetterDraft(options: {
  receivedDateFormatted?: string;
  itemsToReference: PromiseResult[];
}): string {
  const today = new Intl.DateTimeFormat('en-IN', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  }).format(new Date());

  const notedPoints = options.itemsToReference
    .filter((r) => r.verdict === 'FALSE' || r.verdict === 'CONDITIONAL' || r.verdict === 'NOT FOUND')
    .slice(0, 5)
    .map((r, i) => {
      const ref =
        r.pageNumber !== null
          ? ` (Page ${r.pageNumber}${r.clauseNumber && r.clauseNumber !== 'Not stated' ? `, Clause ${r.clauseNumber}` : ''})`
          : '';
      return `   ${i + 1}. ${r.promise}${ref} — noted as: ${r.verdict}`;
    });

  const reasonBlock =
    notedPoints.length > 0
      ? `\nAfter reading the policy wording, the following terms differ from what I had expected or could not be confirmed clearly:\n${notedPoints.join('\n')}\n`
      : `\nAfter reading the policy wording, I do not wish to continue with this policy.\n`;

  const receiptLine = options.receivedDateFormatted
    ? options.receivedDateFormatted
    : '[Date You Received the Policy Document]';

  return `Date: ${today}

To,
The Grievance Redressal Officer / Customer Service Manager,
[Insurer Company Name]
[Insurer Branch / Office Address]
Email: [Insurer Customer Care / Grievance Email]

Subject: Request for Free-Look Cancellation of Health Insurance Policy No. [Your Policy Number]

Dear Sir / Madam,

I am writing to request the cancellation of my health insurance policy under the free-look period provision.

Policy details:
- Policyholder Name: [Your Full Name]
- Policy Number: [Your Policy Number]
- Plan / Product Name: [Plan Name]
- Date Policy Document Was Received: ${receiptLine}
- Registered Mobile Number: [Your Mobile Number]
- Registered Email Address: [Your Email Address]
${reasonBlock}
Please cancel this policy and process the refund as per the free-look terms stated in my policy document.

Bank details for refund (if required):
- Account Holder Name: [Name as in Bank Account]
- Bank Name: [Bank Name]
- Account Number: [Account Number]
- IFSC Code: [IFSC Code]

Please send me a written acknowledgement of this request with a reference number and confirm the refund amount and expected timeline.

Thank you.

Yours sincerely,

[Your Signature]
[Your Full Name]
[Your Mobile Number]
[Your Email Address]

Note: Check your policy document for the exact free-look period, email address, and required documents before sending.`.trim();
}
