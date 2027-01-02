import 'dotenv/config';
import express from 'express';
import type { Request, Response, NextFunction } from 'express';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { analyzePolicyWithGemini, askPolicyWithGemini } from './server/gemini.ts';
import { createRateLimiter, hashVisitorKey } from './server/rateLimit.ts';
import {
  normalizeVerdict,
  parsePolicyPages,
  verifyQuoteInPolicy,
} from './server/verify.ts';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const PORT = Number.parseInt(process.env.PORT ?? '3000', 10) || 3000;
const IS_PROD = process.env.NODE_ENV === 'production';

// Strict input bounds to protect visitor privacy, latency, and quota.
const MAX_POLICY_CHARS = 120_000;
const MIN_POLICY_CHARS = 100;
const MAX_PROMISES = 15;
const MAX_PROMISE_CHARS = 250;
const MAX_QUESTION_CHARS = 500;

const analyzeLimiter = createRateLimiter({
  windowMs: 15 * 60 * 1000,
  maxRequests: 6,
});

const askLimiter = createRateLimiter({
  windowMs: 15 * 60 * 1000,
  maxRequests: 15,
});

const globalApiLimiter = createRateLimiter({
  windowMs: 15 * 60 * 1000,
  maxRequests: 25,
});

function formatFriendlyAiError(err: unknown): { status: number; message: string } {
  const status =
    (err as { statusCode?: number; status?: number })?.statusCode ??
    (err as { status?: number })?.status;
  const rawMessage = err instanceof Error ? err.message : '';

  if (status === 503 || rawMessage.includes('not configured')) {
    return {
      status: 503,
      message:
        'The policy checker service is not configured right now. Please try again later.',
    };
  }
  if (status === 429 || /RESOURCE_EXHAUSTED|quota|rate limit/i.test(rawMessage)) {
    return {
      status: 429,
      message:
        'Too many checks are happening right now. Please wait a minute and try again.',
    };
  }
  if (status === 401 || status === 403 || /API_KEY_INVALID|PERMISSION_DENIED/i.test(rawMessage)) {
    return {
      status: 502,
      message:
        'Could not connect to the AI reading service. Please contact the app owner.',
    };
  }
  if (/timeout|ETIMEDOUT|ECONNRESET|fetch failed/i.test(rawMessage)) {
    return {
      status: 504,
      message:
        'The policy took too long to read. Please try again in a moment.',
    };
  }
  return {
    status: 502,
    message:
      'We could not finish reading your policy just now. Please try again.',
  };
}

function applyApiHeaders(_req: Request, res: Response, next: NextFunction): void {
  res.setHeader('Cache-Control', 'no-store, no-cache, must-revalidate, private');
  res.setHeader('Pragma', 'no-cache');
  res.setHeader('X-Content-Type-Options', 'nosniff');
  res.setHeader('Referrer-Policy', 'no-referrer');
  next();
}

const app = express();
app.disable('x-powered-by');
app.set('trust proxy', 1);

app.use((_req, res, next) => {
  res.setHeader('X-Content-Type-Options', 'nosniff');
  res.setHeader('Referrer-Policy', 'no-referrer');
  next();
});

app.use(express.json({ limit: '512kb' }));

app.use('/api', applyApiHeaders, (req, res, next) => {
  const key = hashVisitorKey(req);
  const check = globalApiLimiter(key);
  if (!check.allowed) {
    res.setHeader('Retry-After', String(check.retryAfterSeconds));
    res.status(429).json({
      error: `You have made too many requests. Please wait about ${Math.ceil(
        check.retryAfterSeconds / 60
      )} minute(s) and try again.`,
    });
    return;
  }
  next();
});

app.get('/api/health', (_req, res) => {
  res.json({ ok: true });
});

app.post('/api/analyze', async (req, res) => {
  const key = hashVisitorKey(req);
  const limit = analyzeLimiter(key);
  if (!limit.allowed) {
    res.setHeader('Retry-After', String(limit.retryAfterSeconds));
    res.status(429).json({
      error: `You have reached the limit of policy checks for now. Please wait about ${Math.ceil(
        limit.retryAfterSeconds / 60
      )} minute(s) and try again.`,
    });
    return;
  }

  const body = req.body as {
    promises?: unknown;
    policyText?: unknown;
    consent?: unknown;
  };

  if (body?.consent !== true) {
    res.status(400).json({
      error: 'Please tick the consent box before sending your masked policy text.',
    });
    return;
  }

  if (typeof body.policyText !== 'string') {
    res.status(400).json({
      error: 'Policy text is missing. Please go back and upload your policy PDF.',
    });
    return;
  }

  const policyText = body.policyText.trim();
  if (policyText.length < MIN_POLICY_CHARS) {
    res.status(400).json({
      error:
        'There is too little text to check. Scanned PDFs are not supported yet.',
    });
    return;
  }

  if (policyText.length > MAX_POLICY_CHARS) {
    res.status(413).json({
      error: `Your policy text is too long (${policyText.length.toLocaleString()} characters). Please keep it under ${MAX_POLICY_CHARS.toLocaleString()} characters by removing extra pages like hospital lists.`,
    });
    return;
  }

  if (!Array.isArray(body.promises) || body.promises.length === 0) {
    res.status(400).json({
      error: 'Please select or add at least one promise to check.',
    });
    return;
  }

  if (body.promises.length > MAX_PROMISES) {
    res.status(400).json({
      error: `You can check up to ${MAX_PROMISES} promises at a time.`,
    });
    return;
  }

  const promises: string[] = [];
  for (const item of body.promises) {
    if (typeof item !== 'string') {
      res.status(400).json({ error: 'Invalid promise entry.' });
      return;
    }
    const clean = item.trim();
    if (!clean) continue;
    if (clean.length > MAX_PROMISE_CHARS) {
      res.status(400).json({
        error: `Each promise must be ${MAX_PROMISE_CHARS} characters or shorter.`,
      });
      return;
    }
    promises.push(clean);
  }

  if (promises.length === 0) {
    res.status(400).json({
      error: 'Please select or add at least one promise to check.',
    });
    return;
  }

  try {
    const raw = await analyzePolicyWithGemini(promises, policyText);
    const parsedPages = parsePolicyPages(policyText);

    const rawResults = Array.isArray(raw.results) ? raw.results : [];

    // Align one verified result per user-submitted promise in the original order.
    const verifiedResults = promises.map((userPromise, index) => {
      const matched =
        rawResults.find(
          (r) =>
            typeof r?.promise === 'string' &&
            r.promise.trim().toLowerCase() === userPromise.toLowerCase()
        ) ?? rawResults[index];

      if (!matched) {
        return {
          promise: userPromise,
          verdict: 'NOT FOUND' as const,
          explanation: 'Could not verify this in your policy.',
          quote: '',
          clauseNumber: 'Not stated',
          pageNumber: null,
          quoteVerified: false,
        };
      }

      const rawVerdict = normalizeVerdict(matched.verdict);
      const rawExplanation =
        typeof matched.explanation === 'string' ? matched.explanation.trim() : '';
      const rawClause =
        typeof matched.clauseNumber === 'string' && matched.clauseNumber.trim()
          ? matched.clauseNumber.trim()
          : 'Not stated';
      const hintedPage =
        typeof matched.pageNumber === 'number' && Number.isFinite(matched.pageNumber)
          ? matched.pageNumber
          : null;

      if (rawVerdict === 'NOT FOUND') {
        const optionalCheck = matched.quote
          ? verifyQuoteInPolicy(matched.quote, parsedPages, hintedPage)
          : { verified: false, detectedPageNumber: null, cleanedQuote: '' };

        return {
          promise: userPromise,
          verdict: 'NOT FOUND' as const,
          explanation:
            rawExplanation || 'Your policy document does not clearly mention this.',
          quote: optionalCheck.verified ? optionalCheck.cleanedQuote : '',
          clauseNumber: optionalCheck.verified ? rawClause : 'Not stated',
          pageNumber: optionalCheck.verified
            ? optionalCheck.detectedPageNumber
            : null,
          quoteVerified: optionalCheck.verified,
        };
      }

      const verification = verifyQuoteInPolicy(
        matched.quote,
        parsedPages,
        hintedPage
      );

      if (!verification.verified) {
        return {
          promise: userPromise,
          verdict: 'NOT FOUND' as const,
          explanation: 'Could not verify this in your policy.',
          quote: '',
          clauseNumber: 'Not stated',
          pageNumber: null,
          quoteVerified: false,
        };
      }

      return {
        promise: userPromise,
        verdict: rawVerdict,
        explanation:
          rawExplanation || 'Please read the quoted clause carefully below.',
        quote: verification.cleanedQuote,
        clauseNumber: rawClause,
        pageNumber: verification.detectedPageNumber,
        quoteVerified: true,
      };
    });

    // Only keep "Things nobody may have told you" items whose quotes genuinely appear in the policy.
    const rawHidden = Array.isArray(raw.hiddenTerms) ? raw.hiddenTerms : [];
    const seenQuotes = new Set<string>();
    const verifiedHiddenTerms = rawHidden
      .map((item) => {
        const hintedPage =
          typeof item?.pageNumber === 'number' && Number.isFinite(item.pageNumber)
            ? item.pageNumber
            : null;
        const verification = verifyQuoteInPolicy(
          item?.quote,
          parsedPages,
          hintedPage
        );
        if (!verification.verified) return null;

        const keyQuote = verification.cleanedQuote.toLowerCase().slice(0, 80);
        if (seenQuotes.has(keyQuote)) return null;
        seenQuotes.add(keyQuote);

        return {
          category:
            typeof item?.category === 'string' && item.category.trim()
              ? item.category.trim()
              : 'Other Condition',
          title:
            typeof item?.title === 'string' && item.title.trim()
              ? item.title.trim()
              : 'Important policy condition',
          explanation:
            typeof item?.explanation === 'string' ? item.explanation.trim() : '',
          quote: verification.cleanedQuote,
          clauseNumber:
            typeof item?.clauseNumber === 'string' && item.clauseNumber.trim()
              ? item.clauseNumber.trim()
              : 'Not stated',
          pageNumber: verification.detectedPageNumber,
        };
      })
      .filter((item): item is NonNullable<typeof item> => item !== null);

    // Do NOT log policy text, promises, or results.
    res.json({
      results: verifiedResults,
      hiddenTerms: verifiedHiddenTerms,
    });
  } catch (err) {
    const friendly = formatFriendlyAiError(err);
    res.status(friendly.status).json({ error: friendly.message });
  }
});

app.post('/api/ask', async (req, res) => {
  const key = hashVisitorKey(req);
  const limit = askLimiter(key);
  if (!limit.allowed) {
    res.setHeader('Retry-After', String(limit.retryAfterSeconds));
    res.status(429).json({
      error: `You have asked several questions recently. Please wait about ${Math.ceil(
        limit.retryAfterSeconds / 60
      )} minute(s) and try again.`,
    });
    return;
  }

  const body = req.body as {
    question?: unknown;
    policyText?: unknown;
    consent?: unknown;
  };

  if (body?.consent !== true) {
    res.status(400).json({
      error: 'Please confirm consent before asking about your policy text.',
    });
    return;
  }

  if (typeof body.question !== 'string' || !body.question.trim()) {
    res.status(400).json({ error: 'Please type a question first.' });
    return;
  }

  const question = body.question.trim();
  if (question.length > MAX_QUESTION_CHARS) {
    res.status(400).json({
      error: `Please keep your question under ${MAX_QUESTION_CHARS} characters.`,
    });
    return;
  }

  if (typeof body.policyText !== 'string') {
    res.status(400).json({
      error: 'Policy text is missing. Please go back and upload your policy.',
    });
    return;
  }

  const policyText = body.policyText.trim();
  if (policyText.length < MIN_POLICY_CHARS || policyText.length > MAX_POLICY_CHARS) {
    res.status(400).json({
      error: `Policy text must be between ${MIN_POLICY_CHARS} and ${MAX_POLICY_CHARS.toLocaleString()} characters.`,
    });
    return;
  }

  try {
    const raw = await askPolicyWithGemini(question, policyText);
    const parsedPages = parsePolicyPages(policyText);

    if (!raw.found) {
      res.json({
        found: false,
        answer:
          typeof raw.answer === 'string' && raw.answer.trim()
            ? raw.answer.trim()
            : 'Your policy document does not clearly say this.',
        quote: '',
        clauseNumber: 'Not stated',
        pageNumber: null,
        quoteVerified: false,
      });
      return;
    }

    const hintedPage =
      typeof raw.pageNumber === 'number' && Number.isFinite(raw.pageNumber)
        ? raw.pageNumber
        : null;
    const verification = verifyQuoteInPolicy(raw.quote, parsedPages, hintedPage);

    if (!verification.verified) {
      res.json({
        found: false,
        answer:
          'Could not verify this in your policy. The uploaded text does not contain an exact matching clause for this answer.',
        quote: '',
        clauseNumber: 'Not stated',
        pageNumber: null,
        quoteVerified: false,
      });
      return;
    }

    res.json({
      found: true,
      answer:
        typeof raw.answer === 'string' && raw.answer.trim()
          ? raw.answer.trim()
          : 'Here is what your policy says:',
      quote: verification.cleanedQuote,
      clauseNumber:
        typeof raw.clauseNumber === 'string' && raw.clauseNumber.trim()
          ? raw.clauseNumber.trim()
          : 'Not stated',
      pageNumber: verification.detectedPageNumber,
      quoteVerified: true,
    });
  } catch (err) {
    const friendly = formatFriendlyAiError(err);
    res.status(friendly.status).json({ error: friendly.message });
  }
});

// Friendly handler for oversized JSON payloads
app.use((err: Error & { type?: string }, _req: Request, res: Response, next: NextFunction) => {
  if (err?.type === 'entity.too.large') {
    res.status(413).json({
      error: 'The policy text you sent is too large. Please trim extra pages and try again.',
    });
    return;
  }
  if (err instanceof SyntaxError && 'body' in err) {
    res.status(400).json({ error: 'Invalid request format.' });
    return;
  }
  next(err);
});

async function startServer() {
  if (!IS_PROD) {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distDir = path.resolve(__dirname, 'dist');
    app.use(express.static(distDir));
    app.get('*', (_req, res) => {
      const indexFile = path.resolve(distDir, 'index.html');
      if (fs.existsSync(indexFile)) {
        res.sendFile(indexFile);
      } else {
        res.status(404).send('Build not found.');
      }
    });
  }

  app.listen(PORT, '0.0.0.0', () => {
    console.log(`Promise Check server running on port ${PORT}`);
  });
}

startServer().catch(() => {
  console.error('Failed to start Promise Check server.');
  process.exit(1);
});
