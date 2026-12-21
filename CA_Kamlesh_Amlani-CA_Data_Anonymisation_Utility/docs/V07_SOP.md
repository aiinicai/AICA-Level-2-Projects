# v0.7 staff SOP — synthetic testing only
1. Extract ZIP to a private local directory. Use Python 3.11 and the declared dependencies. For OCR, separately provision trusted Tesseract and English traineddata on PATH.
2. Run python app.py. Choose Manual image masking / offline OCR.
3. Open a synthetic PNG/JPEG/BMP/TIFF (single frame only). Drag over all confidential regions. Clear masks to restart.
4. Save masked PNG under a neutral filename in a private review folder. Existing files are never overwritten. Inspect the entire output at full resolution. OCR preview is private and unverified.
5. Do not upload originals, OCR previews, vaults or unreviewed outputs. Scanned PDFs remain blocked in normal batch processing.
