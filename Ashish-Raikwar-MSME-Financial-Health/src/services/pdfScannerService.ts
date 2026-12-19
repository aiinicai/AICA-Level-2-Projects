import * as pdfjsLib from 'pdfjs-dist';
import pdfWorkerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import { buildPdfScanSummaryFromTexts } from '../engines/pdfExtractorEngine';
import { PdfPageScanResult } from '../types/pdfExtractor';

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

/**
 * Extract embedded text from every page of a PDF locally in the browser
 * to auto-detect key financial statement pages (Balance Sheet, P&L, Cash Flow)
 * and Standalone vs Consolidated headers without uploading the full document.
 */
export async function scanPdfFileLocally(
  pdfBytes: Uint8Array,
  onProgress?: (currentPage: number, totalPages: number) => void
): Promise<PdfPageScanResult> {
  // Pass a copy so pdfjs worker transfer never detaches caller's Uint8Array buffer
  const dataCopy = new Uint8Array(pdfBytes);
  const loadingTask = pdfjsLib.getDocument({
    data: dataCopy,
    useSystemFonts: true,
  });

  const pdfDoc = await loadingTask.promise;
  try {
    const totalPages = pdfDoc.numPages;
    const pageTexts: string[] = [];

    for (let pageNum = 1; pageNum <= totalPages; pageNum++) {
      onProgress?.(pageNum, totalPages);
      const page = await pdfDoc.getPage(pageNum);
      const textContent = await page.getTextContent();
      const parts: string[] = [];
      for (const item of textContent.items) {
        if (typeof item === 'object' && item !== null && 'str' in item) {
          const str = (item as { str?: unknown }).str;
          if (typeof str === 'string' && str.trim()) {
            parts.push(str);
          }
        }
      }
      pageTexts.push(parts.join(' '));
      page.cleanup();
    }

    return buildPdfScanSummaryFromTexts(pageTexts);
  } finally {
    await loadingTask.destroy();
  }
}
