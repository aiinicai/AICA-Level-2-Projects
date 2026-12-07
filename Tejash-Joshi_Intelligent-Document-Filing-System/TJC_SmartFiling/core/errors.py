"""Standard error codes, file statuses and corrective-action text."""
from __future__ import annotations

ERRORS = {
    "E001": ("Identification", "Client not identified", "No verified client identifier or name was found in the document.", "Pick the client in the Exception Centre, or add the client's GSTIN/PAN/name in the Client Master."),
    "E002": ("Identification", "Document type not identified", "No document category scored high enough.", "Choose the client, destination folder and filename to file it as an other document."),
    "E003": ("Extraction", "Document date unavailable", "The date required for the folder/filename could not be read reliably.", "Enter the document date manually."),
    "E004": ("Identification", "Multiple clients matched", "More than one client matched, or ownership of the document is ambiguous.", "Choose the correct client manually."),
    "E005": ("Reading", "Password-protected document", "The document is encrypted and no valid password was supplied.", "Enter the password (kept in memory only) and retry."),
    "E006": ("Reading", "OCR failure", "Text could not be read from the scanned document (OCR engine missing or no text found).", "Check OCR status in Diagnostics, or rescan at higher quality."),
    "E007": ("Destination", "Destination folder unavailable", "The destination folder does not exist and automatic folder creation is off, or the drive is unreachable.", "Create the folder, enable automatic folder creation, or check the network drive."),
    "E008": ("Duplicate", "Duplicate document", "An identical file (same SHA-256) was already filed, or a business-level duplicate exists.", "Review the duplicate and delete or keep it manually."),
    "E009": ("File", "Filename conflict", "Every available variant of the target filename already exists.", "Rename manually or choose another destination."),
    "E010": ("File", "File permission error", "The file could not be opened or modified (permission or lock).", "Close programs using the file, check permissions, then retry."),
    "E011": ("Reading", "Unsupported document format", "The format cannot be read reliably (for example legacy .doc).", "Convert to PDF/DOCX and drop it in the download folder again."),
    "E012": ("File", "File movement failed", "The move or integrity check failed. The original was preserved.", "Check the journal in Diagnostics; retry the file."),
    "E013": ("Destination", "Folder mapping unavailable", "No destination template resolves for this document.", "Define a template in the Folder Structure Master."),
    "E014": ("File", "File still being downloaded", "The file was modified very recently or is locked.", "It will be picked up on the next run."),
    "E015": ("Extraction", "Multiple documents detected", "The PDF appears to contain several independent documents.", "Split the PDF manually, then reprocess."),
    "E016": ("Extraction", "Multiple periods in document", "The document spans several months or years and the months hold a similar number of entries (or the policy is 'review').", "Choose the period manually."),
    "E017": ("Identification", "Client needs verification", "The client was recognised but is not verified in the Client Master, or the match score is below the threshold.", "Verify the client or confirm the suggestion in the Exception Centre."),
    "E020": ("Identification", "Not certain enough to file", "Something about the type, client, date or number was not read with full certainty, so the file was not put in a client folder.", "Check the file in MANUAL CHECK and file it from the Exception Centre."),
    "E019": ("Reading", "Document could not be read", "The document is corrupt or unreadable.", "Open the file manually to check it."),
}

# Final statuses of a file inside a batch. Every detected file ends in exactly one.
ST_MOVED = "Moved"
ST_PREVIEW = "Preview - ready to file"
ST_REVIEW = "Manual review"
ST_DUPLICATE = "Duplicate"
ST_ERROR = "Error"
ST_SKIPPED = "Skipped"
ST_UNDONE = "Undone"

ALL_STATUSES = [ST_MOVED, ST_PREVIEW, ST_REVIEW, ST_DUPLICATE, ST_ERROR, ST_SKIPPED, ST_UNDONE]


def describe(code: str) -> dict:
    cat, title, reason, action = ERRORS[code]
    return {"code": code, "category": cat, "title": title, "reason": reason, "action": action}
