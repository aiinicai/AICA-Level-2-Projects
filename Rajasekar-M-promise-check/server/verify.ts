export type Verdict = 'TRUE' | 'FALSE' | 'CONDITIONAL' | 'NOT FOUND';

export interface ParsedPolicyPages {
  fullNormalized: string;
  pages: Array<{ pageNumber: number; normalized: string }>;
}

/**
 * Normalizes text for resilient substring matching while ignoring
 * differences in spaces, line breaks, smart quotes, dashes, and page markers.
 */
export function normalizeForMatch(input: string): string {
  return input
    .replace(/\[\[\s*PAGE\s+\d+\s*\]\]/gi, ' ')
    .replace(/[\u2018\u2019\u201A\u201B\u2032]/g, "'")
    .replace(/[\u201C\u201D\u201E\u201F\u2033]/g, '"')
    .replace(/[\u2010\u2011\u2012\u2013\u2014\u2015\u2212]/g, '-')
    .replace(/\u00A0/g, ' ')
    .replace(/[\u200B-\u200D\uFEFF]/g, '')
    .replace(/-\s*\n\s*/g, '')
    .toLowerCase()
    .replace(/\s+/g, ' ')
    .trim();
}

function stripOuterQuotes(input: string): string {
  return input
    .trim()
    .replace(/^["'`]+/, '')
    .replace(/["'`]+$/, '')
    .trim();
}

/**
 * Parses `[[PAGE N]]` markers injected by PDF.js so we can verify quotes
 * across the entire document and identify the exact page number.
 */
export function parsePolicyPages(rawPolicyText: string): ParsedPolicyPages {
  const fullNormalized = normalizeForMatch(rawPolicyText);
  const pageRegex = /\[\[\s*PAGE\s+(\d+)\s*\]\]/gi;
  const matches: Array<{ index: number; end: number; pageNumber: number }> = [];

  let match: RegExpExecArray | null;
  while ((match = pageRegex.exec(rawPolicyText)) !== null) {
    matches.push({
      index: match.index,
      end: match.index + match[0].length,
      pageNumber: Number.parseInt(match[1], 10),
    });
  }

  const pages: Array<{ pageNumber: number; normalized: string }> = [];
  if (matches.length === 0) {
    pages.push({ pageNumber: 1, normalized: fullNormalized });
  } else {
    for (let i = 0; i < matches.length; i++) {
      const start = matches[i].end;
      const end = i + 1 < matches.length ? matches[i + 1].index : rawPolicyText.length;
      const slice = rawPolicyText.slice(start, end);
      pages.push({
        pageNumber: matches[i].pageNumber,
        normalized: normalizeForMatch(slice),
      });
    }
  }

  return { fullNormalized, pages };
}

export interface QuoteVerification {
  verified: boolean;
  detectedPageNumber: number | null;
  cleanedQuote: string;
}

/**
 * Checks in code that a quoted clause actually appears in the policy text.
 * Ignores differences in spaces, line breaks, and smart punctuation.
 */
export function verifyQuoteInPolicy(
  quote: string | undefined | null,
  parsed: ParsedPolicyPages,
  hintedPage?: number | null
): QuoteVerification {
  const cleanedQuote = stripOuterQuotes(typeof quote === 'string' ? quote : '');
  const normalizedQuote = normalizeForMatch(cleanedQuote);

  // Reject empty or overly short fragments that would match accidentally.
  if (!normalizedQuote || normalizedQuote.length < 10) {
    return {
      verified: false,
      detectedPageNumber: null,
      cleanedQuote,
    };
  }

  // Exact normalized substring check across the full policy (handles cross-page quotes too).
  if (!parsed.fullNormalized.includes(normalizedQuote)) {
    return {
      verified: false,
      detectedPageNumber: null,
      cleanedQuote,
    };
  }

  // Prefer the hinted page if the quote genuinely appears there.
  if (typeof hintedPage === 'number' && Number.isFinite(hintedPage)) {
    const hinted = parsed.pages.find((p) => p.pageNumber === hintedPage);
    if (hinted && hinted.normalized.includes(normalizedQuote)) {
      return {
        verified: true,
        detectedPageNumber: hinted.pageNumber,
        cleanedQuote,
      };
    }
  }

  // Otherwise locate the first page that contains the quote.
  const exactPage = parsed.pages.find((p) => p.normalized.includes(normalizedQuote));
  if (exactPage) {
    return {
      verified: true,
      detectedPageNumber: exactPage.pageNumber,
      cleanedQuote,
    };
  }

  // If the quote spans a page boundary, find the page containing its opening half.
  const probe = normalizedQuote.slice(0, Math.min(40, normalizedQuote.length)).trim();
  const startPage = probe
    ? parsed.pages.find((p) => p.normalized.includes(probe))
    : undefined;

  return {
    verified: true,
    detectedPageNumber: startPage?.pageNumber ?? (hintedPage ?? null),
    cleanedQuote,
  };
}

export function normalizeVerdict(raw: string | undefined | null): Verdict {
  const upper = (raw ?? '').toUpperCase().trim().replace(/\s+/g, ' ');
  if (upper === 'TRUE') return 'TRUE';
  if (upper === 'FALSE') return 'FALSE';
  if (upper === 'CONDITIONAL') return 'CONDITIONAL';
  return 'NOT FOUND';
}
