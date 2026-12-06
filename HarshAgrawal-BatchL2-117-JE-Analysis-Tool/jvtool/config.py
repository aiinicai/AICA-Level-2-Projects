"""Standard input formats, column aliases and default analysis parameters."""

APP_TITLE = "JE Analysis Tool - Journal Entry Testing & TB Reconciliation"
HOST = "127.0.0.1"
PORT = 8765

# ---------------------------------------------------------------------------
# STANDARD INPUT FORMAT (kept minimal on purpose)
# ---------------------------------------------------------------------------
# Trial balance (one file for opening, one for closing)
TB_REQUIRED = ["Account_Code", "Debit", "Credit"]
TB_OPTIONAL = ["Account_Name"]

# Combined TB (single file carrying opening and closing columns) is also accepted
TB_COMBINED_REQUIRED = ["Account_Code", "Opening_Debit", "Opening_Credit",
                        "Closing_Debit", "Closing_Credit"]

# GL entry dump (one row per journal line)
GL_REQUIRED = ["Journal_No", "Posting_Date", "Account_Code", "Debit", "Credit"]
GL_OPTIONAL = ["Entry_Time", "Account_Name", "Narration", "Source", "User", "Period"]

# Accepted header spellings (compared after lower-casing and removing
# spaces, underscores, dots, hyphens and slashes).
ALIASES = {
    "Account_Code": ["accountcode", "account", "accountno", "accountnumber", "acno",
                     "accode", "glcode", "glaccount", "glaccountno", "gl", "ledgercode",
                     "ledger", "accounthead", "accountid"],
    "Account_Name": ["accountname", "accountdescription", "glname", "ledgername",
                     "accountheadname", "description_account", "acname"],
    "Debit": ["debit", "debitamount", "dr", "dramount", "debitamt", "debitinr"],
    "Credit": ["credit", "creditamount", "cr", "cramount", "creditamt", "creditinr"],
    "Amount": ["amount", "signedamount", "netamount", "amountinr", "amt"],
    "Opening_Debit": ["openingdebit", "opdebit", "opendr", "openingdr", "opdr"],
    "Opening_Credit": ["openingcredit", "opcredit", "opencr", "openingcr", "opcr"],
    "Closing_Debit": ["closingdebit", "cldebit", "closedr", "closingdr", "cldr"],
    "Closing_Credit": ["closingcredit", "clcredit", "closecr", "closingcr", "clcr"],
    "Journal_No": ["journalno", "journalnumber", "journal", "jeno", "jenumber", "je",
                   "jvno", "jvnumber", "voucherno", "vouchernumber", "voucher",
                   "documentno", "documentnumber", "docno", "entryno"],
    "Posting_Date": ["postingdate", "date", "jedate", "voucherdate", "entrydate",
                     "documentdate", "transactiondate", "glDate".lower(), "effectivedate"],
    "Entry_Time": ["entrytime", "time", "postingtime", "createdtime", "entrydatetime",
                   "createdon", "createddatetime", "timestamp"],
    "Narration": ["narration", "description", "comment", "comments", "remarks",
                  "linedescription", "jedescription", "particulars", "text"],
    "Source": ["source", "journalsource", "jesource", "vouchertype", "journaltype",
               "doctype", "documenttype", "module", "category"],
    "User": ["user", "createdby", "preparedby", "enteredby", "username", "userid",
             "postedby", "maker"],
    "Period": ["period", "fiscalperiod", "postingperiod", "month"],
}

# ---------------------------------------------------------------------------
# DEFAULT PARAMETERS (all editable from the UI / CLI)
# ---------------------------------------------------------------------------
DEFAULT_PARAMS = {
    "period_start": "",            # blank = earliest GL posting date
    "period_end": "",              # blank = latest GL posting date
    "fy_end": "03-31",             # MM-DD of financial year end (India: 31-Mar)
    "business_hours_start": "09:00",
    "business_hours_end": "19:00",
    "round_multiple": 1000,        # amount is an exact multiple of this
    "round_min_amount": 10000,     # ...and at least this large
    "large_amount_threshold": 0,   # 0 = auto (99th percentile of line amounts)
    "weekend_days": "Sat,Sun",
    "specific_dates": "",          # comma separated, e.g. 31-03-2025, 2025-01-26
    "include_national_holidays": True,  # 26-Jan, 15-Aug, 2-Oct
    "include_fy_end": True,             # financial year end date
    "comment_keywords": ("reversal,reverse,adjust,correction,error,rectif,write off,"
                         "writeoff,manual,suspense,misc,plug,per cfo,per md,urgent,"
                         "as discussed,dummy,cancel,reclass,one time,one-time"),
    "flag_blank_narration": True,
    "ending_digits": "999",
    "rare_combination_max": 2,     # account pairs used <= N times are flagged
    "missing_seq_min_journals": 10,  # only test prefixes with at least N journals
    "tolerance": 1.0,              # out-of-balance / reconciliation tolerance
}

WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
