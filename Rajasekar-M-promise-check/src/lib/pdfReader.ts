import * as pdfjsLib from 'pdfjs-dist';
import pdfWorkerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

const MAX_FILE_BYTES = 15 * 1024 * 1024; // 15 MB
const MIN_TOTAL_CHARS = 200;
const MIN_CHARS_PER_PAGE = 30;

export interface PdfExtractionResult {
  text: string;
  pageCount: number;
  extractedChars: number;
  fileName: string;
}

interface TextItemLike {
  str?: string;
  hasEOL?: boolean;
  transform?: number[];
}

function reconstructPageText(items: unknown[]): string {
  let out = '';
  let lastY: number | null = null;

  for (const raw of items) {
    const item = raw as TextItemLike;
    if (typeof item?.str !== 'string') continue;
    const str = item.str;
    if (!str) {
      if (item.hasEOL && !out.endsWith('\n')) {
        out += '\n';
      }
      continue;
    }

    const y =
      Array.isArray(item.transform) && typeof item.transform[5] === 'number'
        ? Math.round(item.transform[5])
        : null;

    if (lastY !== null && y !== null && Math.abs(y - lastY) > 4) {
      if (!out.endsWith('\n')) {
        out += '\n';
      }
    } else if (out && !out.endsWith(' ') && !out.endsWith('\n') && !str.startsWith(' ')) {
      out += ' ';
    }

    out += str;
    if (item.hasEOL && !out.endsWith('\n')) {
      out += '\n';
    }
    if (y !== null) {
      lastY = y;
    }
  }

  return out
    .replace(/[ \t]+/g, ' ')
    .replace(/ *\n */g, '\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
}

export async function extractTextFromPdf(file: File): Promise<PdfExtractionResult> {
  const isPdfExtension = file.name.toLowerCase().endsWith('.pdf');
  const isPdfMime = file.type === '' || file.type === 'application/pdf';

  if (!isPdfExtension && !isPdfMime) {
    throw new Error('Please upload a PDF file (.pdf). Other file types are not supported.');
  }

  if (file.size === 0) {
    throw new Error('This file looks empty. Please choose your policy PDF again.');
  }

  if (file.size > MAX_FILE_BYTES) {
    throw new Error(
      'This PDF is larger than 15 MB. Please upload a smaller text-based policy PDF.'
    );
  }

  const buffer = await file.arrayBuffer();
  const bytes = new Uint8Array(buffer);

  // Verify the PDF magic header (%PDF-) before handing off to PDF.js
  const header = String.fromCharCode(
    bytes[0] ?? 0,
    bytes[1] ?? 0,
    bytes[2] ?? 0,
    bytes[3] ?? 0,
    bytes[4] ?? 0
  );
  if (header !== '%PDF-') {
    throw new Error(
      'This file does not appear to be a valid PDF document. Please check and try again.'
    );
  }

  const loadingTask = pdfjsLib.getDocument({
    data: bytes,
    useSystemFonts: true,
  });

  let pdfDocument: pdfjsLib.PDFDocumentProxy;
  try {
    pdfDocument = await loadingTask.promise;
  } catch (err) {
    void loadingTask.destroy().catch(() => {});
    const name = err instanceof Error ? err.name : '';
    const msg = err instanceof Error ? err.message : '';
    if (name === 'PasswordException' || /password/i.test(msg)) {
      throw new Error(
        'This PDF is locked with a password. Please remove the password (save an unlocked copy) and upload it again.'
      );
    }
    throw new Error(
      'We could not open this PDF in your browser. Please make sure it is not damaged and try again.'
    );
  }

  try {
    const pageCount = pdfDocument.numPages;
    if (pageCount === 0) {
      throw new Error('This PDF has no pages.');
    }

    const pageBlocks: string[] = [];
    let nonWhitespaceChars = 0;

    for (let pageNum = 1; pageNum <= pageCount; pageNum++) {
      const page = await pdfDocument.getPage(pageNum);
      const textContent = await page.getTextContent();
      const pageText = reconstructPageText(textContent.items);
      const strippedLen = pageText.replace(/\s+/g, '').length;
      nonWhitespaceChars += strippedLen;
      pageBlocks.push(`[[PAGE ${pageNum}]]\n${pageText}`);
      page.cleanup();
    }

    const avgPerPage = pageCount > 0 ? nonWhitespaceChars / pageCount : 0;
    if (nonWhitespaceChars < MIN_TOTAL_CHARS || (pageCount >= 2 && avgPerPage < MIN_CHARS_PER_PAGE)) {
      throw new Error(
        'Scanned PDFs are not supported yet. This file has very little selectable text. Please download the text-based PDF directly from your insurer.'
      );
    }

    const fullText = pageBlocks.join('\n\n').trim();
    return {
      text: fullText,
      pageCount,
      extractedChars: fullText.length,
      fileName: file.name,
    };
  } finally {
    await loadingTask.destroy().catch(() => {});
  }
}
