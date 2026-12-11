"""Local AI for ExpenseZest. Everything runs on this machine; no receipt data is sent anywhere.

reader.py      reads text from PDF receipts and images (PDF text layer, then on-device OCR)
extract.py     finds amount, currency, dates, invoice number, vendor and type-specific fields
type_model.py  predicts the expense type and learns from every line employees confirm
risk.py        advisory claim-risk scores for reviewers (never approves or blocks anything)
"""
