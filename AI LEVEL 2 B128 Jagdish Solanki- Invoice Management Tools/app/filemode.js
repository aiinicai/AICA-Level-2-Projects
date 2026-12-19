// When the tool is opened by double-clicking index.html, browsers block background workers.
// In that case load the PDF reader's worker inside the page, so digital PDFs still work.
if (location.protocol === 'file:') {
  document.write('<script src="libs/pdfjs-3.11.174/pdf.worker.min.js"><\/script>');
}
