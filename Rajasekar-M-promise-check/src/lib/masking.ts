import type { MaskingSummary } from '../types';

export interface MaskingResult {
  maskedText: string;
  summary: MaskingSummary;
  totalMasked: number;
}

/**
 * Masks sensitive personal details strictly in the browser BEFORE anything
 * is sent to the server. Preserves `[[PAGE N]]` markers so page references work.
 */
export function maskSensitiveDetails(rawText: string): MaskingResult {
  const summary: MaskingSummary = {
    names: 0,
    policyNumbers: 0,
    phones: 0,
    emails: 0,
    pan: 0,
    aadhaar: 0,
    datesOfBirth: 0,
    addresses: 0,
  };

  // Temporarily protect [[PAGE N]] markers from number regexes.
  const pageTokens: string[] = [];
  let text = rawText.replace(/\[\[\s*PAGE\s+\d+\s*\]\]/gi, (m) => {
    const idx = pageTokens.push(m) - 1;
    return `<<<PAGE_MARKER_${idx}>>>`;
  });

  // 1. Email addresses
  text = text.replace(
    /\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g,
    () => {
      summary.emails += 1;
      return '[EMAIL HIDDEN]';
    }
  );

  // 2. PAN numbers (e.g., ABCDE1234F)
  text = text.replace(/\b[A-Z]{5}[0-9]{4}[A-Z]\b/g, () => {
    summary.pan += 1;
    return '[PAN HIDDEN]';
  });

  // 3. Aadhaar-like 12-digit numbers (grouped 4-4-4, hyphenated, or continuous)
  // Also catches partially masked Aadhaar like XXXX XXXX 1234
  text = text.replace(
    /\b(?:[Xx*]{4}[\s-][Xx*]{4}[\s-][0-9]{4}|[0-9]{4}[\s-][0-9]{4}[\s-][0-9]{4}|[2-9][0-9]{11})\b/g,
    (match) => {
      // Avoid touching obvious ISO dates like 2026-01-01... (won't match 4-4-4 anyway)
      // Avoid pure repeating zeroes.
      if (/^0+$/.test(match.replace(/[\s-]/g, ''))) return match;
      summary.aadhaar += 1;
      return '[AADHAAR-LIKE NO. HIDDEN]';
    }
  );

  // 4. Policy numbers, Proposal numbers, Certificate numbers, Member IDs, Customer IDs, UHID
  const policyLabelRegex =
    /((?:Master\s+|Previous\s+|Old\s+|New\s+|Renewal\s+|Health\s+|Group\s+)?(?:Policy|Certificate|Proposal|Application|Quote|Endorsement|Member|Customer|Client|Patient|UHID|Folio|Card|TPAs?\s*ID)\s*(?:No\.?|Number|Num\.?|ID|Code|Ref\.?)?\s*[:#\-–]\s*)([A-Za-z0-9][A-Za-z0-9\/\-_.]{4,30})/gi;
  text = text.replace(policyLabelRegex, (full, label: string, value: string) => {
    if (/^\[\s*[A-Z ]+HIDDEN\s*\]$/i.test(value)) return full;
    // Skip plain English words mistakenly after a colon like "Policy: Individual"
    if (/^[A-Za-z]{4,}$/.test(value) && !/\d/.test(value)) return full;
    summary.policyNumbers += 1;
    return `${label}[POLICY NO. HIDDEN]`;
  });

  // Also catch standalone policy-style alphanumeric codes containing slashes/hyphens and digits
  // e.g. POL/2026/1234567 or OG-26-1901-8401-00001234
  text = text.replace(
    /\b(?:POL|OG|HL|HI|MED|STAR|HDFC|ICICI|NIVA|CARE|BAJAJ|TATA)[\/\-][A-Z0-9][A-Z0-9\/\-]{6,26}\b/gi,
    () => {
      summary.policyNumbers += 1;
      return '[POLICY NO. HIDDEN]';
    }
  );

  // 5. Dates of birth after common DOB labels
  const dobRegex =
    /((?:Date\s+of\s+Birth|D\.?\s*O\.?\s*B\.?|Birth\s*Date|Born\s+On)\s*[:\-–]?\s*)(\d{1,2}[\/\-.]\d{1,2}[\/\-.]\d{2,4}|\d{4}[\/\-.]\d{1,2}[\/\-.]\d{1,2}|\d{1,2}[\s\-][A-Za-z]{3,9}[\s\-,]+\d{2,4})/gi;
  text = text.replace(dobRegex, (_full, label: string) => {
    summary.datesOfBirth += 1;
    return `${label}[DOB HIDDEN]`;
  });

  // 6. Phone / Mobile numbers (Indian +91/0/10-digit & labeled numbers)
  const labeledPhoneRegex =
    /((?:Mobile|Phone|Tel(?:ephone)?|Contact|WhatsApp|Cell|Ph|Mob)\s*(?:No\.?|Number|#)?\s*[:\-–]\s*)(\+?\d[\d\s\-().]{7,18}\d)/gi;
  text = text.replace(labeledPhoneRegex, (_full, label: string) => {
    summary.phones += 1;
    return `${label}[PHONE HIDDEN]`;
  });

  // Standalone Indian mobile numbers (+91 followed by 10 digits or 10 digits starting with 6-9)
  text = text.replace(
    /(?<![A-Za-z0-9])(?:\+91[\s\-]?|91[\s\-]|0)?[6-9]\d{4}[\s\-]?\d{5}(?![A-Za-z0-9])/g,
    (match) => {
      const digitsOnly = match.replace(/\D/g, '');
      if (digitsOnly.length < 10 || digitsOnly.length > 13) return match;
      summary.phones += 1;
      return '[PHONE HIDDEN]';
    }
  );

  // 7. Addresses after labels (spans up to blank line, next obvious label, or max 4 lines)
  const addressLabelRegex =
    /((?:Residential|Communication|Correspondence|Permanent|Mailing|Postal|Billing|Home|Registered|Current|Insured(?:'s)?|Proposer(?:'s)?|Customer(?:'s)?)\s+Address|Address(?:\s+of\s+(?:the\s+)?(?:Insured|Proposer|Policyholder|Member|Customer))?)\s*[:\-–]\s*([^\n]+(?:\n(?!(?:Policy|Name|Insured|Proposer|Mobile|Phone|Tel|Email|E-mail|PAN|Aadhaar|DOB|Date\s+of\s+Birth|Sum\s+Insured|Period|Premium|Plan|Nominee|Gender|Age|Occupation|Relation|Member|GSTIN|CIN|IRDAI|Branch|Agent|Broker|Intermediary|<<<PAGE_MARKER_)[A-Za-z\s.'’]*[:#\-–]|\s*$)[^\n]+){0,3})/gi;
  text = text.replace(addressLabelRegex, (full, label: string, body: string) => {
    // Do not mask insurer's own Registered Office address headings like "Registered Office Address"
    if (/Registered\s+Office/i.test(label)) return full;
    if (body.trim().length < 6) return full;
    // Do not swallow lines that already are just a placeholder
    if (/^\[.*HIDDEN\]$/i.test(body.trim())) return full;
    summary.addresses += 1;
    return `${label}: [ADDRESS HIDDEN]`;
  });

  // 8. Names after common labels
  // Capture name value up to next tab/double-space label, comma-label, newline, or delimiter.
  const nameLabelRegex =
    /((?:(?:Full|First|Last|Insured|Proposer|Policyholder|Primary|Applicant|Member|Patient|Customer|Client|Nominee|Holder|Spouse|Child|Dependent|Beneficiary|Dependent\s+Member|Lead|Family\s+Head|Sum\s+Proposer|Mr\/Ms|Self|Parent)(?:'s)?\s+)*Name(?:\s+of\s+(?:the\s+)?(?:Insured|Proposer|Policyholder|Member|Patient|Customer|Nominee|Applicant))?|Policyholder|Proposer|Insured\s+Person)\s*[:\-–]\s*((?:(?:Mr|Mrs|Ms|Miss|Dr|Shri|Smt|Kumari|Prof)\.?\s+)?[A-Za-z][A-Za-z .'\-]{1,55})/gi;
  text = text.replace(nameLabelRegex, (full, label: string, rawValue: string) => {
    const trimmed = rawValue.trim();
    // Skip insurer/company/plan labels so we don't hide useful policy text like "Name of the Product: ..."
    if (
      /\b(?:Product|Plan|Scheme|Company|Insurer|Hospital|TPA|Intermediary|Broker|Agency|City|State|Country|Branch|Office|Disease|Illness|Procedure|Surgery|Benefit|Rider|Section|Clause|Document|Policy|Bank)\b/i.test(
        label
      )
    ) {
      return full;
    }
    // Trim off trailing common field headers captured on the same line (e.g., "Rahul Sharma Age 34")
    const stopMatch = trimmed.match(
      /^(.+?)(?=\s+(?:Age|DOB|Date|Gender|Sex|Relation|Relationship|Sum|Mobile|Phone|Email|Address|PAN|Policy|Member|Client|ID|Status|Occupation|Valid|From|To)\b|$)/i
    );
    const namePart = (stopMatch?.[1] ?? trimmed).trim();
    const rest = trimmed.slice(namePart.length);

    if (
      !namePart ||
      namePart.length < 2 ||
      /^\[.*HIDDEN\]$/i.test(namePart) ||
      /^(?:as\s+per|mentioned|stated|above|below|same|not\s+applicable|n\/?a|none|nil|self|individual|family|floater|yes|no)$/i.test(
        namePart
      )
    ) {
      return full;
    }

    summary.names += 1;
    const sepMatch = full.slice(label.length).match(/^\s*[:\-–]\s*/);
    const sep = sepMatch?.[0] ?? ': ';
    return `${label}${sep}[NAME HIDDEN]${rest}`;
  });

  // 9. Honorific-prefixed names (e.g. "Mr. Rajesh Kumar Verma", "Smt. Sunita Devi")
  text = text.replace(
    /\b((?:Mr|Mrs|Ms|Miss|Shri|Smt)\.?\s+)([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\b/g,
    (full, prefix: string, maybeName: string) => {
      if (
        /^(?:High\s+Court|Supreme\s+Court|Health\s+Insurance|State\s+Bank|New\s+India|United\s+India|National\s+Insurance|Oriental\s+Insurance)/i.test(
          maybeName
        )
      ) {
        return full;
      }
      summary.names += 1;
      return `${prefix}[NAME HIDDEN]`;
    }
  );

  // Restore [[PAGE N]] markers intact
  text = text.replace(/<<<PAGE_MARKER_(\d+)>>>/g, (_m, idxStr: string) => {
    const idx = Number.parseInt(idxStr, 10);
    return pageTokens[idx] ?? '';
  });

  const totalMasked =
    summary.names +
    summary.policyNumbers +
    summary.phones +
    summary.emails +
    summary.pan +
    summary.aadhaar +
    summary.datesOfBirth +
    summary.addresses;

  return {
    maskedText: text,
    summary,
    totalMasked,
  };
}

export function formatMaskingSummary(summary: MaskingSummary): string[] {
  const parts: string[] = [];
  if (summary.names > 0) parts.push(`${summary.names} ${summary.names === 1 ? 'name' : 'names'}`);
  if (summary.policyNumbers > 0)
    parts.push(`${summary.policyNumbers} policy ${summary.policyNumbers === 1 ? 'number' : 'numbers'}`);
  if (summary.phones > 0) parts.push(`${summary.phones} phone ${summary.phones === 1 ? 'number' : 'numbers'}`);
  if (summary.emails > 0) parts.push(`${summary.emails} ${summary.emails === 1 ? 'email' : 'emails'}`);
  if (summary.pan > 0) parts.push(`${summary.pan} PAN`);
  if (summary.aadhaar > 0)
    parts.push(`${summary.aadhaar} Aadhaar-like ${summary.aadhaar === 1 ? 'number' : 'numbers'}`);
  if (summary.datesOfBirth > 0)
    parts.push(`${summary.datesOfBirth} ${summary.datesOfBirth === 1 ? 'date of birth' : 'dates of birth'}`);
  if (summary.addresses > 0)
    parts.push(`${summary.addresses} ${summary.addresses === 1 ? 'address' : 'addresses'}`);
  return parts;
}
