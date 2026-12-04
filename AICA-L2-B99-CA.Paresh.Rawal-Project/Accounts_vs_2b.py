"""Desktop GST reconciliation and reporting by Paresh Rawal & Associates."""

import sys
import os
import re
import datetime
import traceback
from html import escape
from pathlib import Path

from typing import Dict, List, Tuple, Any, Optional

APP_NAME = "Accounts vs 2b"
FIRM_NAME = "Paresh Rawal & Associates"
FIRM_LINE = "Chartered Accountants"
TALLY_TAXABLE_LEDGER = re.compile(
    r"^(?:(?:IGST|GST) Purchases?\s*@?\s*\d+(?:\.\d+)?\s*%|"
    r"\d+(?:\.\d+)?\s*%\s+Purchases?|Audit Fees)$",
    re.IGNORECASE,
)
GSTIN_PATTERN = r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][A-Z0-9]Z[A-Z0-9]"


# Core Data Manipulation & Excel Tooling
import pandas as pd
import numpy as np
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# Universal PyQt Integration Layer (PyQt5 & PyQt6 cross-compatible)
try:
    from PyQt5 import QtCore, QtGui, QtWidgets, QtPrintSupport
    from PyQt5.QtCore import Qt, QThread, pyqtSignal, QDate, QSize
    from PyQt5.QtGui import QColor, QFont, QIcon, QPainter, QLinearGradient, QBrush, QPen, QPalette
    from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                                 QLabel, QPushButton, QFileDialog, QTableWidget, QTableWidgetItem,
                                 QHeaderView, QTabWidget, QFrame, QProgressBar, QMessageBox,
                                 QLineEdit, QComboBox, QDoubleSpinBox, QCheckBox, QSplitter,
                                 QScrollArea, QSizePolicy, QGridLayout, QTextEdit, QGroupBox)
    QT_API = "PyQt5"
except ImportError:
    from PyQt6 import QtCore, QtGui, QtWidgets, QtPrintSupport
    from PyQt6.QtCore import Qt, QThread, pyqtSignal, QDate, QSize
    from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QLinearGradient, QBrush, QPen, QPalette
    from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                                 QLabel, QPushButton, QFileDialog, QTableWidget, QTableWidgetItem,
                                 QHeaderView, QTabWidget, QFrame, QProgressBar, QMessageBox,
                                 QLineEdit, QComboBox, QDoubleSpinBox, QCheckBox, QSplitter,
                                 QScrollArea, QSizePolicy, QGridLayout, QTextEdit, QGroupBox)
    QT_API = "PyQt6"

# Cross-version enum handlers
def qt_align(center=False, right=False, left=False):
    if QT_API == "PyQt6":
        if right:
            return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        if left:
            return Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        return Qt.AlignmentFlag.AlignCenter
    else:
        if right:
            return Qt.AlignRight | Qt.AlignVCenter
        if left:
            return Qt.AlignLeft | Qt.AlignVCenter
        return Qt.AlignCenter

def qt_item_flag_selectable():
    if QT_API == "PyQt6":
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
    else:
        return Qt.ItemIsEnabled | Qt.ItemIsSelectable

def qt_select_rows():
    if QT_API == "PyQt6":
        return QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows
    else:
        return QtWidgets.QAbstractItemView.SelectRows

def qt_header_interactive():
    if QT_API == "PyQt6":
        return QHeaderView.ResizeMode.Interactive
    else:
        return QHeaderView.Interactive


# ======================================================================================
# 2. VIBRANT LUXURY THEME & COLOR PALETTE
#    - Theme: Imperial Midnight Sapphire, Sovereign Gold & Rich Jewel Tones
#    - Emerald Jade (Matches), Imperial Gold (Summary), Ruby Crimson (At Risk), 
#      Electric Cyan (Unclaimed ITC), Amethyst Purple (Variances)
# ======================================================================================
APP_STYLESHEET = """
QMainWindow, QTabWidget::pane { background: #F3F6FA; }
QWidget { color: #172C43; font: 9pt "Segoe UI"; }
QFrame#HeaderCard { background: #142D46; border-bottom: 3px solid #B28A4A; }
QLabel#AppTitle { color: white; font-size: 23px; font-weight: 700; }
QLabel#AppGoldSub { color: #E2C99E; font-size: 12px; }
QLabel#FirmTitle { color: white; font-size: 15px; font-weight: 700; }
QTabWidget::pane { border: 1px solid #D7E0EA; top: -1px; }
QTabBar::tab { background: #E7EDF4; color: #344C65; padding: 11px 13px;
               border-bottom: 2px solid transparent; }
QTabBar::tab:selected { background: white; color: #173C58; border-bottom-color: #287A73; }
QTabBar::tab:hover:!selected { background: #DCE8F3; }
QFrame.LuxuryCard, QFrame.StatCard, QGroupBox { background: #FFFFFF; border: 1px solid #D7E0EA; border-radius: 8px; }
QGroupBox { margin-top: 10px; padding-top: 7px; font-weight: 700; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }
QPushButton { background: #FFFFFF; border: 1px solid #A9BCCE; border-radius: 5px; padding: 7px 12px; font-weight: 600; }
QPushButton:hover { background: #EAF4F6; border-color: #287A73; }
QPushButton#GoldActionBtn, QPushButton#EmeraldRunBtn, QPushButton#CyanReportBtn {
    background: #175C58; color: #FFFFFF; border: 1px solid #175C58;
}
QPushButton#GoldActionBtn:hover, QPushButton#EmeraldRunBtn:hover, QPushButton#CyanReportBtn:hover { background: #104843; }
QPushButton:disabled, QPushButton#GoldActionBtn:disabled, QPushButton#EmeraldRunBtn:disabled,
QPushButton#CyanReportBtn:disabled { background: #E8EDF2; color: #586A7D; border-color: #D4DFEA; }
QLineEdit, QComboBox, QDoubleSpinBox, QTextEdit {
    background: #FFFFFF; color: #172C43; border: 1px solid #ADBDCE; border-radius: 5px; padding: 6px;
    selection-background-color: #C9E3EB; selection-color: #142D46;
}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QTextEdit:focus { border-color: #287A73; }
QComboBox QAbstractItemView { background: #FFFFFF; selection-background-color: #C9E3EB; selection-color: #142D46; }
QTableWidget { background: #FFFFFF; alternate-background-color: #F0F5FA; color: #172C43;
               gridline-color: #E3EAF2; border: 1px solid #D7E0EA;
               selection-background-color: #C8E0F1; selection-color: #102A43; }
QTableWidget::item { padding: 3px 7px; }
QHeaderView::section { background: #223F5B; color: #FFFFFF; padding: 6px;
                        border: 0; border-right: 1px solid #526B83; }
QProgressBar { background: #E4EBF3; border: 1px solid #C5D0DE; border-radius: 4px; text-align: center; }
QProgressBar::chunk { background: #287A73; }
QStatusBar { background: #E7EDF4; color: #344C65; }
"""


class GSTReconCategories:
    EXACT_MATCH = "MATCHED - EXACT"                         # Emerald Green
    VALUE_MISMATCH = "MISMATCH - TAX/VALUE DIFF"            # Amber Gold
    TAX_HEAD_MISMATCH = "TAX HEAD MISMATCH (IGST vs CGST)"  # Orange Coral
    PROBABLE_MATCH = "PROBABLE MATCH - INV/DATE DIFF"       # Royal Purple
    MISSING_IN_2B = "ACTION REQUIRED - MISSING IN 2B"       # Ruby Crimson
    MISSING_IN_BOOKS = "OPPORTUNITY - MISSING IN BOOKS"     # Electric Cyan
    INELIGIBLE_2B = "INELIGIBLE ITC - 2B BLOCKED"           # Dark Maroon


STATUS_COLORS = {
    GSTReconCategories.EXACT_MATCH: ("E2F3EB", "18583F"),
    GSTReconCategories.VALUE_MISMATCH: ("FFF0D7", "744B15"),
    GSTReconCategories.TAX_HEAD_MISMATCH: ("FDE9DD", "833E22"),
    GSTReconCategories.PROBABLE_MATCH: ("EAE8F8", "473C77"),
    GSTReconCategories.MISSING_IN_2B: ("FAE8E8", "862E34"),
    GSTReconCategories.MISSING_IN_BOOKS: ("E1F1F4", "175A68"),
    GSTReconCategories.INELIGIBLE_2B: ("F3E5F2", "743969"),
}


class GSTDataNormalizer:
    """Enterprise text & numeric standardizer for GST ledgers."""

    @staticmethod
    def clean_gstin(value: Any) -> str:
        if pd.isna(value):
            return ""
        s = str(value).strip().upper()
        # Some Excel exports preserve a carriage return as literal _x000D_ text.
        s = re.sub(r'(?:_X000[AD]_\s*)+$', '', s)
        return re.sub(r'[^A-Z0-9]', '', s)

    @staticmethod
    def clean_invoice_no(value: Any) -> Tuple[str, str, str]:
        if pd.isna(value):
            return "", "", ""
        s = str(value).strip().upper()
        if s.endswith(".0"):
            s = s[:-2]

        normalized = re.sub(r'[^A-Z0-9]', '', s)
        normalized_core = normalized.lstrip('0')
        if not normalized_core and normalized:
            normalized_core = "0"

        num_match = re.search(r'(\d+)$', s)
        trailing_numeric = num_match.group(1).lstrip('0') if num_match else ""
        return s, normalized_core, trailing_numeric

    @staticmethod
    def parse_numeric(value: Any) -> float:
        if pd.isna(value) or value is None:
            return 0.0
        if isinstance(value, (int, float)):
            return float(value)
        s = str(value).strip().replace(',', '').replace('₹', '').replace('$', '')
        if s.startswith('(') and s.endswith(')'):
            s = '-' + s[1:-1]
        try:
            return float(s)
        except ValueError:
            return 0.0

    @staticmethod
    def parse_date(value: Any) -> str:
        if pd.isna(value) or value is None:
            return ""
        if isinstance(value, (datetime.datetime, datetime.date, pd.Timestamp)):
            return value.strftime("%d-%m-%Y")
        s = str(value).strip()
        for fmt in ("%Y-%m-%d %H:%M:%S", "%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%b-%Y", "%d-%b-%y"):
            try:
                dt = datetime.datetime.strptime(s, fmt)
                return dt.strftime("%d-%m-%Y")
            except ValueError:
                pass
        return ""


class SmartColumnMapper:
    """Maps varied ERP headers (Tally, SAP, Busy, Oracle, Zoho, GST Portal)."""

    SYNONYMS = {
        'section': ['section'],
        'gstin': [
            'supplier gstin', 'gstin of supplier', 'party gstin', 'vendor gstin',
            'gstin of supplier and trade name', 'gstin', 'gstin/uin', 'gst no', 'party gst', 'supplier gst'
        ],
        'trade_name': [
            'trade/legal name', 'legal name', 'trade name', 'party name',
            'particulars', 'supplier name', 'vendor name', 'name of supplier', 'party', 'vendor'
        ],
        'invoice_no': [
            'invoice number', 'invoice no', 'inv no', 'bill no', 'doc no',
            'voucher no', 'invoice/note no', 'document number', 'note number', 'inv num'
        ],
        'invoice_date': [
            'invoice date', 'inv date', 'bill date', 'date', 'doc date',
            'voucher date', 'invoice/note date', 'note date'
        ],
        'doc_type': [
            'invoice type', 'inv type', 'doc type', 'document type', 'note type', 'voucher type', 'type'
        ],
        'taxable_value': [
            'taxable value', 'taxable value (₹)', 'taxable amount', 'taxable amt',
            'assessable value', 'basic amt', 'taxable'
        ],
        'igst': [
            'integrated tax', 'integrated tax (₹)', 'igst amount', 'igst amt',
            'igst', 'integrated tax amount'
        ],
        'cgst': [
            'central tax', 'central tax (₹)', 'cgst amount', 'cgst amt',
            'cgst', 'central tax amount'
        ],
        'sgst': [
            'state/ut tax', 'state/ut tax (₹)', 'sgst amount', 'sgst amt',
            'sgst', 'state tax', 'utgst', 'sgst/utgst'
        ],
        'cess': [
            'cess', 'cess (₹)', 'cess amount', 'cess amt'
        ],
        'total_value': [
            'invoice value', 'invoice value (₹)', 'total invoice value',
            'total amount', 'total amt', 'gross amt', 'gross total', 'net amt', 'bill amt'
        ],
        'itc_availability': [
            'itc availability', 'itc available', 'eligibility', 'eligible itc'
        ]
    }

    @classmethod
    def map_columns(cls, df: pd.DataFrame) -> Dict[str, str]:
        detected_map = {}
        def normalize(label):
            return re.sub(r"[^\w/]+", " ", str(label).lower()).strip()

        cleaned_headers = {normalize(col): col for col in df.columns}

        for std_key, patterns in cls.SYNONYMS.items():
            for pat in patterns:
                if normalize(pat) in cleaned_headers:
                    detected_map[std_key] = cleaned_headers[normalize(pat)]
                    break
            if std_key not in detected_map:
                for col_name_lower, actual_col in cleaned_headers.items():
                    if std_key in ('igst', 'cgst', 'sgst', 'cess') and 'purchase' in col_name_lower:
                        continue
                    if any(re.search(r'(?<!\w)' + re.escape(normalize(p)) + r'(?!\w)', col_name_lower)
                           for p in patterns):
                        detected_map[std_key] = actual_col
                        break

        return detected_map


# ======================================================================================
# 4. BACKGROUND RECONCILIATION & MULTI-REPORT WORKER
# ======================================================================================
def read_dealer_metadata(raw):
    fields = {"dealer name": "dealer_name", "gstin": "dealer_gstin",
              "period": "period", "finyear": "financial_year"}
    details = {}
    for values in raw.head(7).fillna("").itertuples(index=False, name=None):
        cells = [str(value).strip() for value in values if str(value).strip()]
        if not cells or ":" not in cells[0]:
            continue
        label, value = cells[0].split(":", 1)
        key = fields.get(label.strip().casefold())
        if key:
            details[key] = value.strip() or (cells[1] if len(cells) > 1 else "")
    if not (details.get("dealer_name") and re.fullmatch(GSTIN_PATTERN, details.get("dealer_gstin", "").upper())):
        return {}
    details["period"] = " / ".join(filter(None, (details.get("period"), details.pop("financial_year", ""))))
    return details


class ReconciliationWorker(QThread):
    progress_changed = pyqtSignal(int, str)
    finished_reconciliation = pyqtSignal(dict)
    error_occurred = pyqtSignal(str)

    def __init__(self, books_path: str, gstr2b_path: str, tolerance: float = 1.00):
        super().__init__()
        self.books_path = books_path
        self.gstr2b_path = gstr2b_path
        self.tolerance = tolerance

    def run(self):
        try:
            self.dealer_details = {}
            self.progress_changed.emit(5, "Reading Purchase Register (Books)...")
            df_books_raw = self._read_file(self.books_path, 'BOOKS')
            self.progress_changed.emit(15, "Reading GSTR-2B Statement...")
            df_2b_raw = self._read_file(self.gstr2b_path, 'GSTR2B')

            books_std, gstr2b_std = df_books_raw, df_2b_raw

            self.progress_changed.emit(50, "Executing Section 16(2)(aa) Multi-Tier Matching...")
            results = self._execute_reconciliation(books_std, gstr2b_std)

            self.progress_changed.emit(80, "Generating Vendor-wise Aggregations & Withholding Audit...")
            vendor_summary = self._compute_vendor_summary(results)

            self.progress_changed.emit(90, "Compiling GSTR-3B Table 4 & Multi-Report Metrics...")
            summary = self._compute_summary(results, books_std, gstr2b_std)

            payload = {
                'reconciled_df': results,
                'vendor_summary_df': vendor_summary,
                'books_df': books_std,
                'gstr2b_df': gstr2b_std,
                'summary': summary,
                'tolerance': self.tolerance,
                'dealer_details': self.dealer_details
            }

            self.progress_changed.emit(100, "Reconciliation & reports generated.")
            self.finished_reconciliation.emit(payload)

        except Exception as e:
            traceback.print_exc()
            self.error_occurred.emit(f"Reconciliation error: {str(e)}")

    def _read_file(self, file_path: str, source_type: str) -> pd.DataFrame:
        ext = Path(file_path).suffix.lower()
        if ext == '.csv':
            raw = pd.read_csv(file_path, header=None, dtype=str, encoding='utf-8-sig',
                              keep_default_na=False, skip_blank_lines=False)
            sheets = {Path(file_path).name: raw}
        elif ext in ('.xlsx', '.xlsm', '.xls'):
            try:
                with pd.ExcelFile(file_path) as workbook:
                    sheets = {name: pd.read_excel(workbook, sheet_name=name, header=None, dtype=object)
                              for name in workbook.sheet_names}
            except ImportError as exc:
                raise ValueError(f"Cannot read {Path(file_path).name}. Save it as .xlsx and retry.") from exc
        else:
            raise ValueError(f"Unsupported file format: {ext}")

        if source_type == 'GSTR2B':
            for raw in sheets.values():
                self.dealer_details = read_dealer_metadata(raw)
                if self.dealer_details:
                    break
        frames = {}
        for name, raw in sheets.items():
            frame = self._read_smart_excel_sheet(raw, name, source_type)
            if not frame.empty:
                frames[name] = self._standardize_dataset(frame, source_type)
        if not frames:
            raise ValueError(f"{Path(file_path).name}: no invoice rows found. "
                             "Check the supplier GSTIN, invoice number and taxable/tax headings.")
        portal_names = {'B2B', 'B2BA', 'CDNR', 'CDNRA'}
        portal_frames = [df for name, df in frames.items() if name.strip().upper() in portal_names]
        if source_type == 'GSTR2B' and portal_frames:
            return pd.concat(portal_frames, ignore_index=True)
        if len(frames) > 1:
            raise ValueError(f"{Path(file_path).name}: multiple invoice sheets found "
                             f"({', '.join(frames)}). Supply a workbook with one invoice sheet.")
        return next(iter(frames.values()))

    @staticmethod
    def _read_smart_excel_sheet(raw: pd.DataFrame, sheet: str, source_type: str) -> pd.DataFrame:
        # GST portal exports can split group headings and field headings across two rows.
        columns = None
        supplier_name = supplier_gstin = ""
        records = []
        previous = []
        for excel_row, values in enumerate(raw.fillna('').itertuples(index=False, name=None), 1):
            labels = [str(value).strip() for value in values]
            heading = next((label for label in labels if label.lower().startswith('supplier name:')), None)
            if source_type == 'GSTR2B' and heading:
                supplier_name = heading.split(':', 1)[1].strip()
                supplier_gstin = next((label.split(':', 1)[1].strip() for label in labels
                                      if re.match(r'^gstin(?:uid|/uin)?\s*:', label, re.I)), '')
                columns = None
                previous = []
                continue

            headers = [label or f'Column {i + 1}' for i, label in enumerate(labels)]
            mapper = SmartColumnMapper.map_columns(pd.DataFrame(columns=headers))
            if previous and 'invoice_no' not in mapper:
                parent = ''
                combined = []
                for upper, lower, fallback in zip(previous, labels, headers):
                    parent = upper or parent
                    if lower.casefold() in {'number', 'no.', 'no', 'date', 'type', 'value'} and parent:
                        combined.append(f'{parent} {lower}')
                    else:
                        combined.append(lower or upper or fallback)
                combined_map = SmartColumnMapper.map_columns(pd.DataFrame(columns=combined))
                if 'invoice_no' in combined_map:
                    headers, mapper = combined, combined_map
            tally = source_type == 'BOOKS' and any(
                TALLY_TAXABLE_LEDGER.fullmatch(label) for label in labels
            )
            two_row_header = previous and any(
                label.casefold() in {'number', 'no.', 'no', 'date', 'type', 'value'} for label in labels
            )
            if ('invoice_no' in mapper and ('gstin' in mapper or supplier_name)
                    and ('taxable_value' in mapper or tally)
                    and (any(key in mapper for key in ('igst', 'cgst', 'sgst')) or tally)
                    and (not two_row_header or headers != labels or not records)):
                columns = headers
                previous = []
                continue
            previous = labels
            if columns is None or not any(labels):
                continue
            if any(label.casefold() in {'total', 'grand total', 'sub total', 'subtotal'}
                   for label in labels[:6]):
                continue
            record = dict(zip(columns, values))
            if supplier_name:
                record['Supplier GSTIN'] = supplier_gstin
                record['Supplier Name'] = supplier_name
            if sheet.strip().upper() in {'B2B', 'B2BA', 'CDNR', 'CDNRA'}:
                record.setdefault('Section', sheet.strip().upper())
            record['_Excel_Row'] = excel_row
            record['_Sheet'] = sheet
            records.append(record)
        return pd.DataFrame(records)

    def _standardize_dataset(self, df: pd.DataFrame, source_type: str) -> pd.DataFrame:
        mapper = SmartColumnMapper.map_columns(df)
        taxable_ledgers = [col for col in df if source_type == 'BOOKS' and
                           TALLY_TAXABLE_LEDGER.fullmatch(str(col).strip())]
        tax_ledgers = {
            head: [col for col in df if re.match(rf'^{head}\s*@', str(col), re.I)]
            for head in ('igst', 'cgst', 'sgst', 'cess')
        }
        invalid_rows = []
        std_rows = []

        for _, row in df.iterrows():
            if row.isna().all():
                continue

            raw_gstin = row.get(mapper.get('gstin', ''), '')
            gstin = GSTDataNormalizer.clean_gstin(raw_gstin)

            raw_inv = row.get(mapper.get('invoice_no', ''), '')
            orig_inv, clean_inv, trailing_num = GSTDataNormalizer.clean_invoice_no(raw_inv)
            if not re.fullmatch(r'[0-9]{2}[A-Z0-9]{13}', gstin) or not orig_inv:
                invalid_rows.append(int(row['_Excel_Row']))
                continue

            raw_name = row.get(mapper.get('trade_name', ''), '')
            trade_name = '' if pd.isna(raw_name) else str(raw_name).strip()

            inv_date = GSTDataNormalizer.parse_date(row.get(mapper.get('invoice_date', ''), ''))
            doc_type = str(row.get(mapper.get('doc_type', ''), 'INV')).upper()

            taxable = GSTDataNormalizer.parse_numeric(row.get(mapper.get('taxable_value', 0.0), 0.0))
            if 'taxable_value' not in mapper:
                taxable = sum(GSTDataNormalizer.parse_numeric(row[col]) for col in taxable_ledgers)
            taxes = {}
            for head, ledgers in tax_ledgers.items():
                mapped = mapper.get(head)
                cols = ledgers if ledgers and (mapped is None or mapped in ledgers) else [mapped]
                taxes[head] = sum(GSTDataNormalizer.parse_numeric(row.get(col, 0.0)) for col in cols)
            igst, cgst, sgst, cess = (taxes[head] for head in ('igst', 'cgst', 'sgst', 'cess'))
            total_val = GSTDataNormalizer.parse_numeric(row.get(mapper.get('total_value', 0.0), 0.0))

            if total_val == 0.0:
                total_val = taxable + igst + cgst + sgst + cess

            # Section 34 Credit Notes adjustment
            is_credit_note = any(x in doc_type for x in ['CR', 'CREDIT', 'CN']) or ('credit' in str(raw_inv).lower())
            if is_credit_note:
                taxable, igst, cgst, sgst, cess, total_val = (
                    -abs(value) for value in (taxable, igst, cgst, sgst, cess, total_val)
                )

            section = str(row.get(mapper.get('section', ''), '')).strip().upper()
            raw_eligibility = row.get(mapper.get('itc_availability', ''), '')
            itc_avail = '' if pd.isna(raw_eligibility) else str(raw_eligibility).strip().upper()
            is_eligible = not (itc_avail.startswith('N') or 'NO' in itc_avail or 'INELIGIBLE' in itc_avail)

            std_rows.append({
                'Source': source_type,
                'GSTIN': gstin,
                'Supplier_Name': trade_name,
                'Invoice_No': orig_inv,
                'Clean_Inv': clean_inv,
                'Trailing_Num': trailing_num,
                'Invoice_Date': inv_date,
                'Doc_Type': doc_type,
                'Is_Credit_Note': is_credit_note,
                'Is_Amendment': section in ('B2BA', 'CDNRA'),
                'Eligibility_Known': itc_avail in {'Y', 'YES', 'N', 'NO', 'ELIGIBLE', 'INELIGIBLE'},
                'Taxable_Value': taxable,
                'IGST': igst,
                'CGST': cgst,
                'SGST': sgst,
                'CESS': cess,
                'Total_Tax': (igst + cgst + sgst + cess),
                'Total_Value': total_val,
                'Eligible_ITC': is_eligible
            })

        if invalid_rows:
            locations = ', '.join(str(row) for row in invalid_rows[:10])
            raise ValueError(f"{df['_Sheet'].iloc[0]}: {len(invalid_rows)} invoice row(s) "
                             f"with missing or malformed supplier GSTIN or invoice number. "
                             f"Excel row(s): {locations}. Correct the source and retry.")
        if not std_rows:
            raise ValueError(f"{source_type}: no usable invoice rows.")
        return pd.DataFrame(std_rows)

    def _execute_reconciliation(self, df_b: pd.DataFrame, df_2b: pd.DataFrame) -> pd.DataFrame:
        matched_results = []
        books_used_indices = set()
        gstr2b_used_indices = set()
        tol = self.tolerance

        gstr2b_by_gstin = {}
        for idx, row in df_2b.iterrows():
            gstr2b_by_gstin.setdefault(row['GSTIN'], []).append((idx, row))

        # PASS 1: GSTIN + Clean Invoice No
        for b_idx, b_row in df_b.iterrows():
            b_gstin = b_row['GSTIN']

            candidates = gstr2b_by_gstin.get(b_gstin, [])
            best_match_idx = None
            best_diff = float('inf')

            for (idx_2b, r_2b) in candidates:
                if idx_2b in gstr2b_used_indices:
                    continue
                if (r_2b['Invoice_No'] == b_row['Invoice_No']
                        and r_2b['Invoice_Date'] == b_row['Invoice_Date']
                        and r_2b['Is_Credit_Note'] == b_row['Is_Credit_Note']):
                    tax_diff = abs(b_row['Total_Tax'] - r_2b['Total_Tax'])
                    if tax_diff < best_diff:
                        best_diff = tax_diff
                        best_match_idx = idx_2b

            if best_match_idx is not None:
                r_2b = df_2b.loc[best_match_idx]
                books_used_indices.add(b_idx)
                gstr2b_used_indices.add(best_match_idx)

                diff_taxable = round(b_row['Taxable_Value'] - r_2b['Taxable_Value'], 2)
                diff_igst = round(b_row['IGST'] - r_2b['IGST'], 2)
                diff_cgst = round(b_row['CGST'] - r_2b['CGST'], 2)
                diff_sgst = round(b_row['SGST'] - r_2b['SGST'], 2)
                diff_total_tax = round(b_row['Total_Tax'] - r_2b['Total_Tax'], 2)

                # Check tax-head mismatch (IGST vs CGST/SGST swaps under Section 77 / IGST Sec 19)
                is_head_swap = (
                    abs(diff_total_tax) <= (tol * 2) and
                    (b_row['IGST'] > 0 and r_2b['CGST'] > 0 or b_row['CGST'] > 0 and r_2b['IGST'] > 0)
                )

                if not r_2b['Eligible_ITC']:
                    status = GSTReconCategories.INELIGIBLE_2B
                    remarks = "Ineligible in GSTR-2B (e.g. POS Rule or Sec 16(4) time-barred)"
                elif is_head_swap:
                    status = GSTReconCategories.TAX_HEAD_MISMATCH
                    remarks = f"Tax Head Variance: Books (IGST={b_row['IGST']}, CGST={b_row['CGST']}) vs 2B (IGST={r_2b['IGST']}, CGST={r_2b['CGST']})"
                elif r_2b['Is_Amendment'] or not b_row['Invoice_Date']:
                    status = GSTReconCategories.PROBABLE_MATCH
                    remarks = "Review amendment linkage or missing invoice date against the source."
                elif (abs(diff_total_tax) <= tol and abs(diff_taxable) <= tol * 2
                      and all(abs(diff) <= tol for diff in (diff_igst, diff_cgst, diff_sgst,
                              round(b_row['CESS'] - r_2b['CESS'], 2)))):
                    status = GSTReconCategories.EXACT_MATCH
                    remarks = "Invoice number, date, taxable value and tax heads agree within the configured tolerance."
                else:
                    status = GSTReconCategories.VALUE_MISMATCH
                    remarks = f"Tax Discrepancy: Taxable Diff ₹{diff_taxable:,.2f}, Total Tax Diff ₹{diff_total_tax:,.2f}"

                matched_results.append(self._build_recon_record(
                    status=status,
                    remarks=remarks,
                    b_row=b_row,
                    r_2b=r_2b,
                    diff_taxable=diff_taxable,
                    diff_igst=diff_igst,
                    diff_cgst=diff_cgst,
                    diff_sgst=diff_sgst,
                    diff_total_tax=diff_total_tax
                ))

        # PASS 2: Fuzzy Trailing Digits Match (Invoice formatting variation)
        for b_idx, b_row in df_b.iterrows():
            if b_idx in books_used_indices:
                continue

            candidates = gstr2b_by_gstin.get(b_row['GSTIN'], [])
            possible_matches = []
            for idx_2b, r_2b in candidates:
                if idx_2b in gstr2b_used_indices or r_2b['Is_Amendment']:
                    continue
                if r_2b['Is_Credit_Note'] != b_row['Is_Credit_Note']:
                    continue
                same_invoice = b_row['Invoice_No'] == r_2b['Invoice_No']
                same_date = bool(b_row['Invoice_Date']) and b_row['Invoice_Date'] == r_2b['Invoice_Date']
                same_normalized = bool(b_row['Clean_Inv']) and b_row['Clean_Inv'] == r_2b['Clean_Inv']
                same_suffix = len(b_row['Trailing_Num']) >= 2 and b_row['Trailing_Num'] == r_2b['Trailing_Num']
                if (same_invoice or (same_date and (same_normalized or same_suffix))) and all(
                    abs(round(b_row[key] - r_2b[key], 2)) <= limit
                    for key, limit in (('Taxable_Value', tol * 2), ('Total_Tax', tol),
                                       ('IGST', tol), ('CGST', tol), ('SGST', tol), ('CESS', tol))
                ):
                    possible_matches.append(idx_2b)
            match_idx = possible_matches[0] if len(possible_matches) == 1 else None

            if match_idx is not None:
                r_2b = df_2b.loc[match_idx]
                books_used_indices.add(b_idx)
                gstr2b_used_indices.add(match_idx)

                diff_taxable = round(b_row['Taxable_Value'] - r_2b['Taxable_Value'], 2)
                diff_igst = round(b_row['IGST'] - r_2b['IGST'], 2)
                diff_cgst = round(b_row['CGST'] - r_2b['CGST'], 2)
                diff_sgst = round(b_row['SGST'] - r_2b['SGST'], 2)
                diff_total_tax = round(b_row['Total_Tax'] - r_2b['Total_Tax'], 2)

                matched_results.append(self._build_recon_record(
                    status=(GSTReconCategories.PROBABLE_MATCH if r_2b['Eligible_ITC']
                            else GSTReconCategories.INELIGIBLE_2B),
                    remarks="Review invoice number or date differences. Taxable value and tax heads agree within tolerance.",
                    b_row=b_row,
                    r_2b=r_2b,
                    diff_taxable=diff_taxable,
                    diff_igst=diff_igst,
                    diff_cgst=diff_cgst,
                    diff_sgst=diff_sgst,
                    diff_total_tax=diff_total_tax
                ))

        # PASS 3: Unmatched Books -> Missing in 2B (Sec 16(2)(aa) non-compliance)
        for b_idx, b_row in df_b.iterrows():
            if b_idx not in books_used_indices:
                matched_results.append(self._build_recon_record(
                    status=GSTReconCategories.MISSING_IN_2B,
                    remarks="No corresponding invoice identified in the supplied GSTR-2B.",
                    b_row=b_row,
                    r_2b=None,
                    diff_taxable=b_row['Taxable_Value'],
                    diff_igst=b_row['IGST'],
                    diff_cgst=b_row['CGST'],
                    diff_sgst=b_row['SGST'],
                    diff_total_tax=b_row['Total_Tax']
                ))

        # PASS 4: Unmatched 2B -> Missing in Books (Unclaimed ITC opportunity)
        for idx_2b, r_2b in df_2b.iterrows():
            if idx_2b not in gstr2b_used_indices:
                matched_results.append(self._build_recon_record(
                    status=(GSTReconCategories.MISSING_IN_BOOKS if r_2b['Eligible_ITC']
                            else GSTReconCategories.INELIGIBLE_2B),
                    remarks=("GSTR-2B amendment without a confirmed books match. Review the original and amendment."
                             if r_2b['Is_Amendment'] else "No corresponding invoice identified in the supplied books."),
                    b_row=None,
                    r_2b=r_2b,
                    diff_taxable=-r_2b['Taxable_Value'],
                    diff_igst=-r_2b['IGST'],
                    diff_cgst=-r_2b['CGST'],
                    diff_sgst=-r_2b['SGST'],
                    diff_total_tax=-r_2b['Total_Tax']
                ))

        return pd.DataFrame(matched_results)

    def _build_recon_record(self, status: str, remarks: str, b_row: Optional[pd.Series], 
                            r_2b: Optional[pd.Series], diff_taxable: float, diff_igst: float, 
                            diff_cgst: float, diff_sgst: float, diff_total_tax: float) -> Dict[str, Any]:
        return {
            'Recon_Status': status,
            'Audit_Remarks': remarks,
            'GSTIN': b_row['GSTIN'] if b_row is not None else r_2b['GSTIN'],
            'Supplier_Name': (b_row['Supplier_Name'] if b_row is not None and b_row['Supplier_Name'] 
                              else (r_2b['Supplier_Name'] if r_2b is not None else "")),
            
            'Books_Inv_No': b_row['Invoice_No'] if b_row is not None else "",
            'Books_Date': b_row['Invoice_Date'] if b_row is not None else "",
            'Books_Taxable': b_row['Taxable_Value'] if b_row is not None else 0.0,
            'Books_IGST': b_row['IGST'] if b_row is not None else 0.0,
            'Books_CGST': b_row['CGST'] if b_row is not None else 0.0,
            'Books_SGST': b_row['SGST'] if b_row is not None else 0.0,
            'Books_CESS': b_row['CESS'] if b_row is not None else 0.0,
            'Books_Total_Tax': b_row['Total_Tax'] if b_row is not None else 0.0,
            'Books_Total_Value': b_row['Total_Value'] if b_row is not None else 0.0,

            '2B_Inv_No': r_2b['Invoice_No'] if r_2b is not None else "",
            '2B_Date': r_2b['Invoice_Date'] if r_2b is not None else "",
            '2B_Taxable': r_2b['Taxable_Value'] if r_2b is not None else 0.0,
            '2B_IGST': r_2b['IGST'] if r_2b is not None else 0.0,
            '2B_CGST': r_2b['CGST'] if r_2b is not None else 0.0,
            '2B_SGST': r_2b['SGST'] if r_2b is not None else 0.0,
            '2B_CESS': r_2b['CESS'] if r_2b is not None else 0.0,
            '2B_Total_Tax': r_2b['Total_Tax'] if r_2b is not None else 0.0,
            '2B_Total_Value': r_2b['Total_Value'] if r_2b is not None else 0.0,
            '2B_ITC_Eligible': (r_2b['Eligible_ITC'] if r_2b is not None
                                and r_2b['Eligibility_Known'] else None),

            'Diff_Taxable': diff_taxable,
            'Diff_IGST': diff_igst,
            'Diff_CGST': diff_cgst,
            'Diff_SGST': diff_sgst,
            'Diff_Total_Tax': diff_total_tax
        }

    def _compute_vendor_summary(self, recon_df: pd.DataFrame) -> pd.DataFrame:
        """Groups data by Vendor GSTIN to audit supplier compliance & payment withholding."""
        rows = []
        for gstin, group in recon_df.groupby('GSTIN'):
            names = group.loc[group['Supplier_Name'].ne(''), 'Supplier_Name']
            name = names.mode().iloc[0] if not names.empty else ''
            total_inv = len(group)
            matched_inv = (group['Recon_Status'] == GSTReconCategories.EXACT_MATCH).sum()
            missing_2b_inv = (group['Recon_Status'] == GSTReconCategories.MISSING_IN_2B).sum()
            mismatch_inv = (group['Recon_Status'] == GSTReconCategories.VALUE_MISMATCH).sum()
            missing_books_inv = (group['Recon_Status'] == GSTReconCategories.MISSING_IN_BOOKS).sum()

            b_tax = group['Books_Total_Tax'].sum()
            t2b_tax = group['2B_Total_Tax'].sum()
            withhold_tax = group[group['Recon_Status'] == GSTReconCategories.MISSING_IN_2B]['Books_Total_Tax'].sum()

            compliance_score = round((matched_inv / total_inv * 100), 1) if total_inv > 0 else 0.0

            rows.append({
                'GSTIN': gstin,
                'Supplier_Name': name,
                'Total_Invoices': total_inv,
                'Matched_Count': matched_inv,
                'Missing_in_2B_Count': missing_2b_inv,
                'Tax_Mismatch_Count': mismatch_inv,
                'Missing_in_Books_Count': missing_books_inv,
                'Books_Tax_Sum': b_tax,
                '2B_Tax_Sum': t2b_tax,
                'Payment_Withhold_Amt': withhold_tax,
                'Compliance_Rating': f"{compliance_score}%"
            })

        df_v = pd.DataFrame(rows)
        if not df_v.empty:
            df_v = df_v.sort_values(by='Payment_Withhold_Amt', ascending=False)
        return df_v

    def _compute_summary(self, recon_df: pd.DataFrame, df_b: pd.DataFrame, df_2b: pd.DataFrame) -> Dict[str, Any]:
        exact_mask = recon_df['Recon_Status'] == GSTReconCategories.EXACT_MATCH
        mismatch_mask = recon_df['Recon_Status'] == GSTReconCategories.VALUE_MISMATCH
        head_mask = recon_df['Recon_Status'] == GSTReconCategories.TAX_HEAD_MISMATCH
        probable_mask = recon_df['Recon_Status'] == GSTReconCategories.PROBABLE_MATCH
        missing_2b_mask = recon_df['Recon_Status'] == GSTReconCategories.MISSING_IN_2B
        missing_books_mask = recon_df['Recon_Status'] == GSTReconCategories.MISSING_IN_BOOKS

        return {
            'total_books_records': len(df_b),
            'total_2b_records': len(df_2b),
            'total_books_tax': float(df_b['Total_Tax'].sum()),
            'total_2b_tax': float(df_2b['Total_Tax'].sum()),
            
            'matched_records': int(exact_mask.sum()),
            'matched_tax': float(recon_df.loc[exact_mask, 'Books_Total_Tax'].sum()),

            'value_mismatch_records': int(mismatch_mask.sum()),
            'value_mismatch_diff': float(recon_df.loc[mismatch_mask, 'Diff_Total_Tax'].sum()),

            'head_mismatch_records': int(head_mask.sum()),
            'head_mismatch_tax': float(recon_df.loc[head_mask, 'Books_Total_Tax'].sum()),

            'probable_records': int(probable_mask.sum()),
            'probable_tax': float(recon_df.loc[probable_mask, 'Books_Total_Tax'].sum()),

            'missing_in_2b_records': int(missing_2b_mask.sum()),
            'missing_in_2b_tax': float(recon_df.loc[missing_2b_mask, 'Books_Total_Tax'].sum()),

            'missing_in_books_records': int(missing_books_mask.sum()),
            'missing_in_books_tax': float(recon_df.loc[missing_books_mask, '2B_Total_Tax'].sum()),
        }


# ======================================================================================
# 5. MULTI-REPORT EXCEL AUDIT SUITE (7 Distinct Formatted Reports)
# ======================================================================================
class GSTExcelReportSuite:
    """Generates the master multi-tab workbook as well as standalone specialized reports."""

    @staticmethod
    def _finish_sheet(ws, header_row, *, ledger=False, vendor=False):
        ws.views.sheetView[0].showGridLines = False
        ws.sheet_properties.tabColor = "287A73" if ledger or vendor else "223F5B"
        ws.freeze_panes = f"{'E' if ledger else 'A'}{header_row + 1}"
        if ledger or vendor:
            ws.auto_filter.ref = f"A{header_row}:{get_column_letter(ws.max_column)}{ws.max_row}"
        headers = ws[header_row]
        for cell in headers:
            cell.fill = PatternFill("solid", fgColor="223F5B")
            cell.font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.row_dimensions[header_row].height = 33
        for index, row in enumerate(ws.iter_rows(min_row=header_row + 1), header_row + 1):
            for cell in row:
                background, foreground = ("F0F5FA" if index % 2 == 0 else "FFFFFF"), "172C43"
                bold = False
                if ledger and cell.column == 1:
                    background, foreground = STATUS_COLORS.get(cell.value, (background, foreground))
                    bold = True
                if vendor and cell.column in (5, 9) and isinstance(cell.value, (float, int)) and cell.value != 0:
                    background, foreground, bold = "FAE8E8", "862E34", True
                if ledger and cell.column == 23 and isinstance(cell.value, (float, int)) and cell.value != 0:
                    foreground, bold = "862E34", True
                cell.fill = PatternFill("solid", fgColor=background)
                cell.font = Font(name="Segoe UI", size=10, color=foreground, bold=bold)
                if cell.data_type == "f" and (ledger or vendor):
                    cell.data_type = "s"
        ws.oddFooter.center.text = FIRM_NAME.replace("&", "&&")
        ws.oddFooter.right.text = "Page &P"
        ws.print_title_rows = f"1:{header_row}"

    @classmethod
    def export_master_suite(cls, recon_df: pd.DataFrame, vendor_df: pd.DataFrame, 
                            summary: dict, output_path: str):
        wb = openpyxl.Workbook()
        wb.remove(wb.active)
        wb.properties.creator = FIRM_NAME
        wb.properties.title = APP_NAME

        cls._write_executive_summary_sheet(wb, summary)
        cls._write_gstr3b_table4_sheet(wb, summary)
        cls._write_vendor_audit_sheet(wb, vendor_df)
        cls._write_data_sheet(wb, "Missing in 2B (Withhold List)", recon_df[recon_df['Recon_Status'] == GSTReconCategories.MISSING_IN_2B])
        cls._write_data_sheet(wb, "Tax Mismatches & Variances", recon_df[recon_df['Recon_Status'] == GSTReconCategories.VALUE_MISMATCH])
        cls._write_data_sheet(wb, "Tax Head Swaps (Sec 77)", recon_df[recon_df['Recon_Status'] == GSTReconCategories.TAX_HEAD_MISMATCH])
        cls._write_data_sheet(wb, "Unclaimed ITC (Missing in Books)", recon_df[recon_df['Recon_Status'] == GSTReconCategories.MISSING_IN_BOOKS])
        cls._write_data_sheet(wb, "Exact Matches", recon_df[recon_df['Recon_Status'] == GSTReconCategories.EXACT_MATCH])
        cls._write_data_sheet(wb, "Master Consolidated Ledger", recon_df)

        wb.save(output_path)

    @classmethod
    def _write_executive_summary_sheet(cls, wb: openpyxl.Workbook, s: dict):
        ws = wb.create_sheet(title="Executive Summary")
        ws.views.sheetView[0].showGridLines = True

        dark_fill = PatternFill(start_color="0A1322", end_color="0A1322", fill_type="solid")
        gold_fill = PatternFill(start_color="F59E0B", end_color="F59E0B", fill_type="solid")
        sub_fill = PatternFill(start_color="162444", end_color="162444", fill_type="solid")

        white_title = Font(name="Segoe UI", size=14, bold=True, color="FFFFFF")
        gold_sub = Font(name="Segoe UI", size=10, bold=True, color="F59E0B")
        white_bold = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
        black_regular = Font(name="Segoe UI", size=10, color="000000")
        black_bold = Font(name="Segoe UI", size=10, bold=True, color="000000")

        thin = Side(border_style="thin", color="CBD5E1")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        ws.merge_cells("A1:D1")
        ws["A1"].value = f"{APP_NAME} | Executive Summary"
        ws["A1"].font = white_title
        ws["A1"].fill = dark_fill
        ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[1].height = 40

        ws.merge_cells("A2:D2")
        ws["A2"].value = f"Generated On: {datetime.datetime.now().strftime('%d-%b-%Y %I:%M %p')} | {FIRM_NAME}"
        ws["A2"].font = gold_sub
        ws["A2"].fill = dark_fill
        ws["A2"].alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[2].height = 24

        rows = [
            ("Audit Metric / Compliance Head", "Invoice Count", "Tax Impact (₹)", "Statutory Action / Significance"),
            ("1. Input Tax Credit as per Purchase Register (Books)", s['total_books_records'], s['total_books_tax'], "Total ITC entered in accounting records"),
            ("2. Input Tax Credit as per GSTR-2B (Govt Portal)", s['total_2b_records'], s['total_2b_tax'], "Auto-drafted ITC statement u/s 16(2)(aa)"),
            ("3. 100% Fully Matched Entries (Exact)", s['matched_records'], s['matched_tax'], "Matched books tax. Verify eligibility separately."),
            ("4. Value / Rate Discrepancies", s['value_mismatch_records'], s['value_mismatch_diff'], "Tax rate / amount mismatch; rectify with supplier"),
            ("5. Tax Head Swaps (IGST vs CGST/SGST)", s['head_mismatch_records'], s['head_mismatch_tax'], "Compare the tax heads and verify place of supply."),
            ("6. Probable Matches (Inv / Date Variance)", s['probable_records'], s['probable_tax'], "Review invoice references, dates or amendments."),
            ("7. At-Risk ITC: Missing in GSTR-2B", s['missing_in_2b_records'], s['missing_in_2b_tax'], "Review unmatched entries against the period statement."),
            ("8. Unclaimed ITC: Missing in Books", s['missing_in_books_records'], s['missing_in_books_tax'], "Check source documents and posting dates."),
        ]

        start_r = 4
        for r_i, r_data in enumerate(rows):
            curr_r = start_r + r_i
            ws.row_dimensions[curr_r].height = 25
            for c_i, val in enumerate(r_data):
                col_letter = get_column_letter(c_i + 1)
                cell = ws[f"{col_letter}{curr_r}"]
                cell.value = val
                cell.border = border

                if r_i == 0:
                    cell.font = white_bold
                    cell.fill = sub_fill
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                else:
                    if c_i == 0:
                        cell.font = black_bold
                    elif c_i == 1:
                        cell.font = black_regular
                        cell.number_format = '#,##0'
                        cell.alignment = Alignment(horizontal="center", vertical="center")
                    elif c_i == 2:
                        cell.font = black_bold
                        cell.number_format = '₹ #,##,##0.00'
                        cell.alignment = Alignment(horizontal="right", vertical="center")
                    else:
                        cell.font = black_regular

        cls._finish_sheet(ws, 4)
        for column, width in zip("ABCD", (55, 17, 20, 68)):
            ws.column_dimensions[column].width = width

    @classmethod
    def _write_gstr3b_table4_sheet(cls, wb: openpyxl.Workbook, s: dict):
        ws = wb.create_sheet(title="GSTR-3B Table 4 Ready")
        ws.views.sheetView[0].showGridLines = True

        dark_fill = PatternFill(start_color="111E34", end_color="111E34", fill_type="solid")
        white_bold = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
        black_bold = Font(name="Segoe UI", size=10, bold=True, color="000000")
        black_regular = Font(name="Segoe UI", size=10, color="000000")
        thin = Side(border_style="thin", color="CBD5E1")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        ws.merge_cells("A1:D1")
        ws["A1"].value = "FORM GSTR-3B TABLE 4 - RECONCILIATION REVIEW"
        ws["A1"].font = white_bold
        ws["A1"].fill = dark_fill
        ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[1].height = 30

        table_rows = [
            ("GSTR-3B Table 4 Head", "Description", "Filing Figure (₹)", "Reconciliation Notes"),
            ("4(A)(5)", "All other ITC", None,
             f"Matched books tax: ₹{s['matched_tax']:,.2f}. Verify period, tax heads and eligibility."),
            ("4(B)(2)", "Other reversals", None,
             f"Books tax without a confirmed 2B match: ₹{s['missing_in_2b_tax']:,.2f}. Review separately."),
            ("4(C)", "Net ITC available", None, "Requires verified ITC and reversal figures by tax head."),
            ("4(D)(2)", "Section 16(4) and place-of-supply restrictions", None,
             "Verify restriction amounts against the period's official GSTR-2B.")
        ]

        for idx, r_data in enumerate(table_rows, 3):
            ws.row_dimensions[idx].height = 24
            for c_idx, val in enumerate(r_data, 1):
                cell = ws.cell(row=idx, column=c_idx, value=val)
                cell.border = border
                if idx == 3:
                    cell.font = white_bold
                    cell.fill = dark_fill
                else:
                    if c_idx == 1 or c_idx == 3:
                        cell.font = black_bold
                        if c_idx == 3 and isinstance(val, (int, float)):
                            cell.number_format = '₹ #,##,##0.00'
                            cell.alignment = Alignment(horizontal="right", vertical="center")
                    else:
                        cell.font = black_regular

        cls._finish_sheet(ws, 3)
        for column, width in zip("ABCD", (23, 48, 22, 95)):
            ws.column_dimensions[column].width = width

    @classmethod
    def _write_vendor_audit_sheet(cls, wb: openpyxl.Workbook, df_v: pd.DataFrame):
        ws = wb.create_sheet(title="Vendor Withholding Audit")
        ws.views.sheetView[0].showGridLines = True

        header_fill = PatternFill(start_color="162444", end_color="162444", fill_type="solid")
        white_bold = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
        black_regular = Font(name="Segoe UI", size=10, color="000000")
        red_bold = Font(name="Segoe UI", size=10, bold=True, color="B91C1C")
        thin = Side(border_style="thin", color="CBD5E1")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        headers = [
            "Supplier GSTIN", "Supplier / Trade Name", "Total Invoices", "Matched Invoices",
            "Missing in 2B Count", "Tax Mismatch Count", "Books Total Tax (₹)", "2B Total Tax (₹)",
            "Payment Withhold Amount (₹)", "Compliance Rating"
        ]

        ws.row_dimensions[1].height = 28
        for c_i, h in enumerate(headers, 1):
            cell = ws.cell(row=1, column=c_i, value=h)
            cell.font = white_bold
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = border

        for r_i, row in df_v.iterrows():
            row_num = ws.max_row + 1
            ws.row_dimensions[row_num].height = 20
            vals = [
                row['GSTIN'], row['Supplier_Name'], row['Total_Invoices'], row['Matched_Count'],
                row['Missing_in_2B_Count'], row['Tax_Mismatch_Count'], row['Books_Tax_Sum'],
                row['2B_Tax_Sum'], row['Payment_Withhold_Amt'], row['Compliance_Rating']
            ]
            for c_i, v in enumerate(vals, 1):
                c = ws.cell(row=row_num, column=c_i, value=v)
                c.border = border
                c.font = red_bold if c_i == 9 and v > 0 else black_regular
                if isinstance(v, (int, float)):
                    if c_i in [7, 8, 9]:
                        c.number_format = '₹ #,##,##0.00'
                        c.alignment = Alignment(horizontal="right", vertical="center")
                    else:
                        c.number_format = '#,##0'
                        c.alignment = Alignment(horizontal="center", vertical="center")

        cls._finish_sheet(ws, 1, vendor=True)
        for column, width in enumerate((21, 36, 16, 16, 18, 18, 21, 21, 24, 21), 1):
            ws.column_dimensions[get_column_letter(column)].width = width

    @classmethod
    def _write_data_sheet(cls, wb: openpyxl.Workbook, title: str, filtered_df: pd.DataFrame):
        ws = wb.create_sheet(title=title[:30])
        ws.views.sheetView[0].showGridLines = True

        sub_fill = PatternFill(start_color="162444", end_color="162444", fill_type="solid")
        white_bold = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
        black_regular = Font(name="Segoe UI", size=10, color="000000")
        thin = Side(border_style="thin", color="CBD5E1")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        headers = [
            'Recon Status', 'Audit Remarks', 'GSTIN', 'Supplier Name',
            'Books Inv No', 'Books Date', 'Books Taxable', 'Books IGST', 'Books CGST', 'Books SGST', 'Books Total Tax',
            '2B Inv No', '2B Date', '2B Taxable', '2B IGST', '2B CGST', '2B SGST', '2B Total Tax',
            'Diff Taxable', 'Diff IGST', 'Diff CGST', 'Diff SGST', 'Diff Total Tax'
        ]

        ws.row_dimensions[1].height = 28
        for c_idx, h in enumerate(headers, 1):
            cell = ws.cell(row=1, column=c_idx, value=h)
            cell.font = white_bold
            cell.fill = sub_fill
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = border

        for _, row in filtered_df.iterrows():
            row_num = ws.max_row + 1
            ws.row_dimensions[row_num].height = 20
            data_vals = [
                row['Recon_Status'], row['Audit_Remarks'], row['GSTIN'], row['Supplier_Name'],
                row['Books_Inv_No'], row['Books_Date'], row['Books_Taxable'], row['Books_IGST'], row['Books_CGST'], row['Books_SGST'], row['Books_Total_Tax'],
                row['2B_Inv_No'], row['2B_Date'], row['2B_Taxable'], row['2B_IGST'], row['2B_CGST'], row['2B_SGST'], row['2B_Total_Tax'],
                row['Diff_Taxable'], row['Diff_IGST'], row['Diff_CGST'], row['Diff_SGST'], row['Diff_Total_Tax']
            ]
            for c_idx, val in enumerate(data_vals, 1):
                c = ws.cell(row=row_num, column=c_idx, value=val)
                c.font = black_regular
                c.border = border
                if isinstance(val, (int, float)):
                    c.number_format = '#,##,##0.00'
                    c.alignment = Alignment(horizontal="right", vertical="center")
                else:
                    c.alignment = Alignment(horizontal="left", vertical="center")

        cls._finish_sheet(ws, 1, ledger=True)
        widths = (38, 64, 21, 33, 20, 15, 17, 15, 15, 15, 18, 20, 15, 17, 15, 15, 15, 18, 17, 15, 15, 15, 18)
        for column, width in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(column)].width = width


# ======================================================================================
# 6. APPLICATION WINDOW & MULTI-TAB WORKSPACE
# ======================================================================================
def notice_html(details, invoices, date_text):
    def text(key):
        return escape(details.get(key, ""))

    contact = " · ".join(text(key) for key in ("firm_phone", "firm_email") if details.get(key))
    reference = f"<br>Reference: {text('reference')}" if details.get("reference") else ""
    contact_line = f"<br>{contact}" if contact else ""
    rows = []
    total = 0.0
    for row in invoices:
        amount = float(row["Books_Total_Tax"])
        total += amount
        rows.append(
            "<tr>"
            f"<td>{escape(str(row['Books_Inv_No']))}</td>"
            f"<td>{escape(str(row['Books_Date']))}</td>"
            f"<td align='right'>{row['Books_IGST']:,.2f}</td>"
            f"<td align='right'>{row['Books_CGST']:,.2f}</td>"
            f"<td align='right'>{row['Books_SGST']:,.2f}</td>"
            f"<td align='right'>{row['Books_CESS']:,.2f}</td>"
            f"<td align='right'>{amount:,.2f}</td></tr>"
        )
    return f"""<!DOCTYPE html>
<html><body style="font-family:'Segoe UI'; font-size:10pt; color:#172c43; background-color:white">
<p align="center" style="font-size:17pt; color:#142d46; margin-bottom:2pt"><b>{escape(FIRM_NAME)}</b></p>
<p align="center" style="margin-top:0">{escape(FIRM_LINE)}<br>{text('firm_address')}{contact_line}</p>
<hr style="color:#b28a4a">
<p align="right">Date: {escape(date_text)}{reference}</p>
<p><b>To</b><br>{text('supplier_name')}<br>{text('supplier_address')}<br>
<b>Supplier GSTIN:</b> {text('supplier_gstin')}</p>
<p><b>Dealer:</b> {text('dealer_name')}<br><b>Dealer GSTIN:</b> {text('dealer_gstin')}<br>
<b>Dealer address:</b> {text('dealer_address')}<br><b>Reconciliation period:</b> {text('period')}</p>
<p><b>Subject: Request to verify invoices appearing in the purchase register</b></p>
<p>Dear Sir / Madam,</p>
<p>On review of the purchase register and GSTR-2B extract for the period shown above, we could not confirm
a match for the entries listed below. Please verify the invoice details and the recipient GSTIN
and share the relevant filing period and any amendment details.</p>
<table width="100%" border="1" cellspacing="0" cellpadding="4" style="font-size:8pt; border-color:#c4d0dc">
<thead><tr style="background-color:#e7edf4">
<th>Invoice</th><th>Date</th><th>IGST (₹)</th><th>CGST (₹)</th><th>SGST (₹)</th><th>Cess (₹)</th><th>GST (₹)</th>
</tr></thead><tbody>{''.join(rows)}
<tr><td colspan="6" align="right"><b>Total GST on listed entries</b></td>
<td align="right"><b>{total:,.2f}</b></td></tr></tbody></table>
<p>Please send the invoice copies or a brief explanation where the details differ.</p>
<p>Yours faithfully,<br><b>For {escape(FIRM_NAME)}</b></p>
<p>&nbsp;</p><p>{text('signatory') or 'Authorised signatory'}</p>
</body></html>"""

class GSTReconciliationApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} | {FIRM_NAME}")
        self.setMinimumSize(1000, 700)
        self.resize(1320, 850)
        self.setStyleSheet(APP_STYLESHEET)
        self.settings = QtCore.QSettings(FIRM_NAME, "GSTR 3B vs 2b Complete Solutions")

        self.reconciliation_data = None
        self.current_filtered_df = None

        self._build_ui()

    def _build_ui(self):
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QVBoxLayout(main_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Header Bar
        main_layout.addWidget(self._create_header())

        # Main Workspace Tabs
        self.tabs = QTabWidget()
        self.tabs.setContentsMargins(14, 10, 14, 14)

        self.tab_import = self._build_import_tab()
        self.tab_dashboard = self._build_dashboard_tab()
        self.tab_register = self._build_register_tab()
        self.tab_vendor_audit = self._build_vendor_audit_tab()
        self.tab_reports_center = self._build_reports_center_tab()
        self.tab_vendor_notice = self._build_vendor_notice_tab()

        self.tabs.addTab(self.tab_import, "Import and Reconcile")
        self.tabs.addTab(self.tab_dashboard, "Dashboard")
        self.tabs.addTab(self.tab_register, "Master Register")
        self.tabs.addTab(self.tab_vendor_audit, "Vendor Withholding Audit")
        self.tabs.addTab(self.tab_reports_center, "Reports")
        self.tabs.addTab(self.tab_vendor_notice, "Legal Notice")

        main_layout.addWidget(self.tabs)
        self.statusBar().showMessage("Load the Purchase Register and GSTR-2B to begin.")

    def _create_header(self) -> QWidget:
        header_card = QFrame()
        header_card.setObjectName("HeaderCard")
        layout = QHBoxLayout(header_card)
        layout.setContentsMargins(20, 8, 20, 8)

        left = QVBoxLayout()
        title = QLabel(APP_NAME)
        title.setObjectName("AppTitle")
        sub = QLabel("Purchase Register and GSTR-2B reconciliation")
        sub.setObjectName("AppGoldSub")
        left.addWidget(title)
        left.addWidget(sub)
        layout.addLayout(left)
        layout.addStretch()

        brand = QVBoxLayout()
        firm = QLabel(FIRM_NAME)
        firm.setObjectName("FirmTitle")
        profession = QLabel(FIRM_LINE)
        profession.setObjectName("AppGoldSub")
        brand.addWidget(firm, alignment=qt_align(right=True))
        brand.addWidget(profession, alignment=qt_align(right=True))
        layout.addLayout(brand)
        return header_card

    # --- TAB 1: FILE IMPORT & RUN ---
    def _build_import_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        banner = QFrame()
        banner.setProperty("class", "LuxuryCard")
        b_lay = QVBoxLayout(banner)
        b_t = QLabel("Step 1: Select Purchase Register & GSTR-2B Portal Statement")
        b_t.setStyleSheet("font-size: 16px; font-weight: 900; color: #172C43;")
        b_d = QLabel("Supports Excel (.xlsx, .xls) and CSV exports from Tally Prime, SAP ERP, Busy, Zoho Books, & GSTN Portal.\n"
                     "The app normalizes alphanumeric invoice numbers, detects GSTIN discrepancies, and flags at-risk ITC.")
        b_d.setStyleSheet("color: #4E647A; line-height: 1.4;")
        b_lay.addWidget(b_t)
        b_lay.addWidget(b_d)
        layout.addWidget(banner)

        pickers = QFrame()
        pickers.setProperty("class", "LuxuryCard")
        p_lay = QGridLayout(pickers)
        p_lay.setSpacing(14)

        l1 = QLabel("ITC - Books of Accounts (Purchase Register):")
        l1.setStyleSheet("font-weight: 800; color: #172C43;")
        self.txt_books_path = QLineEdit()
        self.txt_books_path.setPlaceholderText("Select Purchase Register Excel / CSV...")
        self.txt_books_path.setReadOnly(True)
        btn_b_books = QPushButton("Browse Books")
        btn_b_books.clicked.connect(self._browse_books)

        p_lay.addWidget(l1, 0, 0)
        p_lay.addWidget(self.txt_books_path, 0, 1)
        p_lay.addWidget(btn_b_books, 0, 2)

        l2 = QLabel("ITC - GSTR-2B Statement (Portal Technical/Excel):")
        l2.setStyleSheet("font-weight: 800; color: #172C43;")
        self.txt_2b_path = QLineEdit()
        self.txt_2b_path.setPlaceholderText("Select GSTR-2B Portal Download (.xlsx / .csv)...")
        self.txt_2b_path.setReadOnly(True)
        btn_b_2b = QPushButton("Browse GSTR-2B")
        btn_b_2b.clicked.connect(self._browse_2b)

        p_lay.addWidget(l2, 1, 0)
        p_lay.addWidget(self.txt_2b_path, 1, 1)
        p_lay.addWidget(btn_b_2b, 1, 2)

        l3 = QLabel("Statutory Rounding Tolerance (₹):")
        l3.setStyleSheet("font-weight: 800; color: #172C43;")
        self.spin_tolerance = QDoubleSpinBox()
        self.spin_tolerance.setRange(0.00, 50.00)
        self.spin_tolerance.setValue(1.00)
        self.spin_tolerance.setSingleStep(0.50)

        tol_h = QLabel("(Section 170 CGST Act rounding-off threshold)")
        tol_h.setStyleSheet("color: #64748B; font-size: 11px;")
        t_box = QHBoxLayout()
        t_box.addWidget(self.spin_tolerance)
        t_box.addWidget(tol_h)
        t_box.addStretch()

        p_lay.addWidget(l3, 2, 0)
        p_lay.addLayout(t_box, 2, 1)

        layout.addWidget(pickers)

        act_box = QHBoxLayout()
        self.btn_run_recon = QPushButton("⚡ RUN COMPREHENSIVE RECONCILIATION & GENERATE ALL REPORTS")
        self.btn_run_recon.setObjectName("GoldActionBtn")
        self.btn_run_recon.setMinimumHeight(46)
        self.btn_run_recon.clicked.connect(self._start_reconciliation)
        act_box.addStretch()
        act_box.addWidget(self.btn_run_recon)
        act_box.addStretch()
        layout.addLayout(act_box)

        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar)

        self.lbl_progress_status = QLabel("")
        self.lbl_progress_status.setStyleSheet("color: #79551B; font-weight: 700;")
        self.lbl_progress_status.setAlignment(qt_align(center=True))
        layout.addWidget(self.lbl_progress_status)

        layout.addStretch()
        return tab

    # --- TAB 2: EXECUTIVE ANALYTICS & GSTR-3B TABLE 4 ---
    def _build_dashboard_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        cards_grid = QGridLayout()
        cards_grid.setSpacing(12)

        self.card_books = self._create_kpi_card("ITC As Per Books", "₹ 0.00", "0 Invoices", "#185B84")
        self.card_2b = self._create_kpi_card("ITC As Per GSTR-2B", "₹ 0.00", "0 Invoices", "#484B88")
        self.card_matched = self._create_kpi_card("Matched Books Tax", "₹ 0.00", "0 Invoices", "#17624D")
        self.card_mismatch = self._create_kpi_card("Tax / Rate Differences", "₹ 0.00", "0 Invoices", "#79551B")
        self.card_missing_2b = self._create_kpi_card("Missing in 2B (At-Risk)", "₹ 0.00", "0 Invoices", "#963739")
        self.card_missing_books = self._create_kpi_card("Missing in Books (Unclaimed)", "₹ 0.00", "0 Invoices", "#17666B")

        cards_grid.addWidget(self.card_books, 0, 0)
        cards_grid.addWidget(self.card_2b, 0, 1)
        cards_grid.addWidget(self.card_matched, 0, 2)
        cards_grid.addWidget(self.card_mismatch, 1, 0)
        cards_grid.addWidget(self.card_missing_2b, 1, 1)
        cards_grid.addWidget(self.card_missing_books, 1, 2)
        layout.addLayout(cards_grid)

        # GSTR-3B Table 4 Box
        gstr3b_frame = QFrame()
        gstr3b_frame.setProperty("class", "LuxuryCard")
        g_lay = QVBoxLayout(gstr3b_frame)
        g_t = QLabel("Form GSTR-3B Table 4 - Reconciliation Review")
        g_t.setStyleSheet("font-size: 14px; font-weight: 800; color: #79551B;")
        self.lbl_gstr3b_details = QLabel("Run reconciliation to review matched and unmatched tax.")
        self.lbl_gstr3b_details.setStyleSheet("color: #172C43; line-height: 1.5;")
        self.lbl_gstr3b_details.setWordWrap(True)
        g_lay.addWidget(g_t)
        g_lay.addWidget(self.lbl_gstr3b_details)
        layout.addWidget(gstr3b_frame)

        layout.addStretch()
        return tab

    def _create_kpi_card(self, title: str, main_val: str, sub_val: str, accent_color: str) -> QFrame:
        card = QFrame()
        card.setProperty("class", "StatCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)

        lbl_t = QLabel(title)
        lbl_t.setStyleSheet(f"color: {accent_color}; font-weight: 800; font-size: 11px; text-transform: uppercase;")

        lbl_v = QLabel(main_val)
        lbl_v.setStyleSheet("font-size: 21px; font-weight: 900; color: #172C43; margin: 4px 0;")

        lbl_s = QLabel(sub_val)
        lbl_s.setStyleSheet("color: #4E647A; font-size: 11px;")

        layout.addWidget(lbl_t)
        layout.addWidget(lbl_v)
        layout.addWidget(lbl_s)

        card.lbl_val = lbl_v
        card.lbl_sub = lbl_s
        return card

    # --- TAB 3: MASTER RECONCILIATION REGISTER ---
    def _build_register_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        f_box = QHBoxLayout()
        l_s = QLabel("Search:")
        l_s.setStyleSheet("font-weight: bold;")
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Filter by GSTIN, Vendor Name, Invoice No...")
        self.txt_search.textChanged.connect(self._apply_grid_filters)

        l_c = QLabel("Filter By Category:")
        l_c.setStyleSheet("font-weight: bold; margin-left: 10px;")
        self.combo_category = QComboBox()
        self.combo_category.addItems([
            "All Entries",
            GSTReconCategories.EXACT_MATCH,
            GSTReconCategories.VALUE_MISMATCH,
            GSTReconCategories.TAX_HEAD_MISMATCH,
            GSTReconCategories.PROBABLE_MATCH,
            GSTReconCategories.MISSING_IN_2B,
            GSTReconCategories.MISSING_IN_BOOKS,
            GSTReconCategories.INELIGIBLE_2B
        ])
        self.combo_category.currentIndexChanged.connect(self._apply_grid_filters)

        f_box.addWidget(l_s)
        f_box.addWidget(self.txt_search, stretch=2)
        f_box.addWidget(l_c)
        f_box.addWidget(self.combo_category, stretch=1)
        layout.addLayout(f_box)

        self.table = QTableWidget()
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(qt_header_interactive())
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(qt_select_rows())
        layout.addWidget(self.table)

        self.lbl_table_count = QLabel("Showing 0 entries")
        self.lbl_table_count.setStyleSheet("color: #4E647A; font-size: 11px;")
        layout.addWidget(self.lbl_table_count)
        return tab

    # --- TAB 4: VENDOR PAYMENT WITHHOLDING AUDIT ---
    def _build_vendor_audit_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        v_desc = QLabel("Supplier-wise reconciliation. Highlighted amounts show books tax on entries without a 2B match.")
        v_desc.setWordWrap(True)
        v_desc.setStyleSheet("color: #4E647A; line-height: 1.4;")
        layout.addWidget(v_desc)

        self.table_vendor = QTableWidget()
        self.table_vendor.setAlternatingRowColors(True)
        self.table_vendor.horizontalHeader().setSectionResizeMode(qt_header_interactive())
        self.table_vendor.verticalHeader().setDefaultSectionSize(32)
        self.table_vendor.verticalHeader().setVisible(False)
        self.table_vendor.setSelectionBehavior(qt_select_rows())
        layout.addWidget(self.table_vendor)

        self.lbl_vendor_count = QLabel("Showing 0 vendors")
        self.lbl_vendor_count.setStyleSheet("color: #4E647A; font-size: 11px;")
        layout.addWidget(self.lbl_vendor_count)
        return tab

    # --- TAB 5: MULTI-REPORT EXPORT CENTER ---
    def _build_reports_center_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        b_frame = QFrame()
        b_frame.setProperty("class", "LuxuryCard")
        b_lay = QVBoxLayout(b_frame)
        t = QLabel("Export reports")
        t.setStyleSheet("font-size: 16px; font-weight: 900; color: #172C43;")
        d = QLabel("Export the master workbook or download an individual reconciliation report.")
        d.setStyleSheet("color: #4E647A;")
        b_lay.addWidget(t)
        b_lay.addWidget(d)
        layout.addWidget(b_frame)

        # Master Suite Export Button
        master_box = QFrame()
        master_box.setProperty("class", "StatCard")
        m_lay = QHBoxLayout(master_box)
        m_lbl = QLabel("Master audit workbook")
        m_lbl.setStyleSheet("font-weight: 800; font-size: 13px; color: #79551B;")
        self.btn_export_master = QPushButton("Export workbook (.xlsx)")
        self.btn_export_master.setObjectName("GoldActionBtn")
        self.btn_export_master.setEnabled(False)
        self.btn_export_master.clicked.connect(self._export_master_suite)
        m_lay.addWidget(m_lbl)
        m_lay.addStretch()
        m_lay.addWidget(self.btn_export_master)
        layout.addWidget(master_box)

        # Specialized Reports Grid
        grid = QGridLayout()
        grid.setSpacing(12)

        reports = [
            ("1. Missing in GSTR-2B (Vendor Demand List)", "Invoices claimed in Books but absent from GSTR-2B u/s 16(2)(aa).", self._export_missing_2b),
            ("2. Vendor Withholding & Risk Audit", "Aggregated supplier matrix showing payment withholding amounts.", self._export_vendor_audit),
            ("3. GSTR-3B Table 4 Review", "Review worksheet with matched and unmatched tax amounts.", self._export_gstr3b_sheet),
            ("4. Tax Head Discrepancies (IGST vs CGST)", "Place of Supply discrepancies under Section 77 & IGST Section 19.", self._export_head_mismatch),
            ("5. Unclaimed ITC (Missing in Books)", "Invoices found in GSTR-2B but never entered into accounting books.", self._export_missing_books),
            ("6. Value & Rate Variances Register", "Invoices with price or tax differences between Books and GSTR-2B.", self._export_value_mismatches)
        ]

        self.report_buttons = []
        for idx, (rep_title, rep_desc, rep_fn) in enumerate(reports):
            c = QFrame()
            c.setProperty("class", "LuxuryCard")
            c_lay = QVBoxLayout(c)
            l1 = QLabel(rep_title)
            l1.setStyleSheet("font-weight: 800; color: #172C43;")
            l2 = QLabel(rep_desc)
            l2.setWordWrap(True)
            l2.setStyleSheet("color: #4E647A; font-size: 11px;")
            btn = QPushButton("Download Report")
            btn.setObjectName("CyanReportBtn")
            btn.setEnabled(False)
            btn.clicked.connect(rep_fn)
            self.report_buttons.append(btn)

            c_lay.addWidget(l1)
            c_lay.addWidget(l2)
            c_lay.addWidget(btn)

            row = idx // 2
            col = idx % 2
            grid.addWidget(c, row, col)

        layout.addLayout(grid)
        layout.addStretch()
        return tab

    # --- TAB 6: VENDOR LEGAL NOTICE GENERATOR ---
    def _build_vendor_notice_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 12, 16, 16)
        layout.setSpacing(8)

        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel("Supplier"))
        self.combo_vendors = QComboBox()
        self.combo_vendors.setMinimumContentsLength(17)
        toolbar.addWidget(self.combo_vendors, stretch=1)
        for label, action in (("Copy text", self._copy_notice_to_clipboard),
                              ("Print…", self._print_notice), ("Save PDF…", self._save_notice_pdf)):
            button = QPushButton(label)
            if label == "Save PDF…":
                button.setObjectName("GoldActionBtn")
            button.clicked.connect(action)
            toolbar.addWidget(button)
        layout.addLayout(toolbar)

        self.notice_fields = {}
        groups = QHBoxLayout()
        for title, fields in (
            ("Firm letterhead", (("firm_address", "Office address"), ("firm_phone", "Phone (optional)"),
                                ("firm_email", "Email (optional)"), ("signatory", "Signatory (optional)"))),
            ("Dealer (recipient GSTIN)", (("dealer_name", "Dealer legal name"), ("dealer_gstin", "Dealer GSTIN"),
                                         ("dealer_address", "Dealer address"), ("period", "Reconciliation period"))),
            ("Supplier (letter addressee)", (("supplier_name", "Supplier legal name"),
                                           ("supplier_gstin", "Supplier GSTIN"), ("supplier_address", "Postal address"),
                                           ("reference", "Notice reference (optional)"))),
        ):
            group = QGroupBox(title)
            inputs = QVBoxLayout(group)
            for key, label in fields:
                field = QLineEdit()
                field.setPlaceholderText(label)
                field.setAccessibleName(label)
                field.setToolTip(label)
                if key.startswith("firm_") or key == "signatory":
                    field.setText(self.settings.value(f"letterhead/{key}", "", type=str))
                    field.editingFinished.connect(
                        lambda key=key, field=field: self.settings.setValue(f"letterhead/{key}", field.text().strip())
                    )
                if key == "supplier_gstin":
                    field.setReadOnly(True)
                self.notice_fields[key] = field
                inputs.addWidget(field)
            groups.addWidget(group, stretch=1)
        layout.addLayout(groups)

        self.notice_status = QLabel("Run reconciliation, then select a supplier to preview a notice.")
        self.notice_status.setWordWrap(True)
        layout.addWidget(self.notice_status)
        self.txt_notice_preview = QTextEdit()
        self.txt_notice_preview.setReadOnly(True)
        layout.addWidget(self.txt_notice_preview, stretch=1)
        self.combo_vendors.currentIndexChanged.connect(self._select_notice_supplier)
        for field in self.notice_fields.values():
            field.textChanged.connect(self._generate_vendor_notice)
        return tab

    # --- EVENT HANDLERS & LOGIC ---
    def _browse_books(self):
        f, _ = QFileDialog.getOpenFileName(self, "Select Purchase Register File", "", "Excel / CSV Files (*.xlsx *.xls *.csv)")
        if f:
            self.txt_books_path.setText(f)

    def _browse_2b(self):
        f, _ = QFileDialog.getOpenFileName(self, "Select GSTR-2B File", "", "Excel / CSV Files (*.xlsx *.xls *.csv)")
        if f:
            self.txt_2b_path.setText(f)

    def _start_reconciliation(self):
        b_p = self.txt_books_path.text().strip()
        g_p = self.txt_2b_path.text().strip()
        tol = self.spin_tolerance.value()

        if not b_p or not os.path.exists(b_p):
            QMessageBox.warning(self, "Missing File", "Please select a valid Purchase Register (Books) file.")
            return
        if not g_p or not os.path.exists(g_p):
            QMessageBox.warning(self, "Missing File", "Please select a valid GSTR-2B statement file.")
            return

        self.btn_run_recon.setEnabled(False)
        self.progress_bar.setValue(0)
        self.progress_bar.show()
        self.lbl_progress_status.setText("Starting reconciliation…")

        self.worker = ReconciliationWorker(b_p, g_p, tolerance=tol)
        self.worker.progress_changed.connect(self._on_progress_update)
        self.worker.finished_reconciliation.connect(self._on_reconciliation_complete)
        self.worker.error_occurred.connect(self._on_reconciliation_error)
        self.worker.start()

    def _on_progress_update(self, val: int, msg: str):
        self.progress_bar.setValue(val)
        self.lbl_progress_status.setText(msg)
        self.statusBar().showMessage(msg)

    def _on_reconciliation_error(self, msg: str):
        self.progress_bar.hide()
        self.btn_run_recon.setEnabled(True)
        self.lbl_progress_status.setText("Reconciliation halted.")
        QMessageBox.critical(self, "Reconciliation Error", msg)

    def _on_reconciliation_complete(self, payload: dict):
        self.progress_bar.hide()
        self.btn_run_recon.setEnabled(True)
        self.lbl_progress_status.setText("✨ Reconciliation & Multi-Reports Compiled Successfully!")
        self.statusBar().showMessage("Reconciliation process complete. Review Analytics, Vendor Audit, and Reports.")

        self.reconciliation_data = payload
        for key in ("dealer_name", "dealer_gstin", "period"):
            self.notice_fields[key].setText(payload["dealer_details"].get(key, ""))
        self.notice_fields["dealer_address"].clear()
        self.btn_export_master.setEnabled(True)
        for b in self.report_buttons:
            b.setEnabled(True)

        self._populate_dashboard(payload['summary'])
        self._populate_register_table(payload['reconciled_df'])
        self._populate_vendor_audit_table(payload['vendor_summary_df'])
        self._populate_vendor_list(payload['reconciled_df'])

        self.tabs.setCurrentIndex(1)
        QMessageBox.information(
            self, "Reconciliation Complete",
            f"Compared {payload['summary']['total_books_records']} Books entries and "
            f"{payload['summary']['total_2b_records']} GSTR-2B entries.\n"
            f"Reports are ready for review/export. Check ITC eligibility and amendments "
            f"against the original period statements before using the Table 4 worksheet."
        )

    def _populate_dashboard(self, s: dict):
        self.card_books.lbl_val.setText(f"₹ {s['total_books_tax']:,.2f}")
        self.card_books.lbl_sub.setText(f"{s['total_books_records']} Invoices")

        self.card_2b.lbl_val.setText(f"₹ {s['total_2b_tax']:,.2f}")
        self.card_2b.lbl_sub.setText(f"{s['total_2b_records']} Invoices")

        self.card_matched.lbl_val.setText(f"₹ {s['matched_tax']:,.2f}")
        self.card_matched.lbl_sub.setText(f"{s['matched_records']} Matched Invoices")

        self.card_mismatch.lbl_val.setText(f"₹ {s['value_mismatch_diff']:,.2f}")
        self.card_mismatch.lbl_sub.setText(f"{s['value_mismatch_records']} Invoices with Variance")

        self.card_missing_2b.lbl_val.setText(f"₹ {s['missing_in_2b_tax']:,.2f}")
        self.card_missing_2b.lbl_sub.setText(f"{s['missing_in_2b_records']} Books Entries Without a 2B Match")

        self.card_missing_books.lbl_val.setText(f"₹ {s['missing_in_books_tax']:,.2f}")
        self.card_missing_books.lbl_sub.setText(f"{s['missing_in_books_records']} 2B Entries Without a Books Match")

        details = (
            f"Matched books tax: ₹ {s['matched_tax']:,.2f}. Verify eligibility by filing period.\n"
            f"Books tax without a 2B match: ₹ {s['missing_in_2b_tax']:,.2f}. Review invoice details.\n"
            f"2B tax without a books match: ₹ {s['missing_in_books_tax']:,.2f}. Check posting and amendments.\n"
            f"Tax-head discrepancies: {s['head_mismatch_records']}."
        )
        self.lbl_gstr3b_details.setText(details)

    def _populate_register_table(self, df: pd.DataFrame):
        self.current_filtered_df = df
        self._apply_grid_filters()

    def _apply_grid_filters(self):
        if self.reconciliation_data is None:
            return

        df = self.reconciliation_data['reconciled_df']
        search_txt = self.txt_search.text().strip().lower()
        selected_cat = self.combo_category.currentText()

        filtered = df
        if selected_cat != "All Entries":
            filtered = filtered[filtered['Recon_Status'] == selected_cat]

        if search_txt:
            mask = (
                filtered['GSTIN'].str.lower().str.contains(search_txt, na=False) |
                filtered['Supplier_Name'].str.lower().str.contains(search_txt, na=False) |
                filtered['Books_Inv_No'].str.lower().str.contains(search_txt, na=False) |
                filtered['2B_Inv_No'].str.lower().str.contains(search_txt, na=False)
            )
            filtered = filtered[mask]

        self.current_filtered_df = filtered
        self._render_register_rows(filtered)

    def _render_register_rows(self, df: pd.DataFrame):
        cols = [
            "Status", "Audit Remarks", "GSTIN", "Supplier Name",
            "Books Inv", "Books Date", "Books Tax (₹)",
            "2B Inv", "2B Date", "2B Tax (₹)", "Tax Diff (₹)"
        ]

        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        self.table.setRowCount(len(df))

        for r_i, (_, row) in enumerate(df.iterrows()):
            stat = row['Recon_Status']
            bg, fg = STATUS_COLORS.get(stat, ("E7EDF4", "172C43"))

            vals = [
                row['Recon_Status'], row['Audit_Remarks'], row['GSTIN'], row['Supplier_Name'],
                row['Books_Inv_No'], row['Books_Date'], f"{row['Books_Total_Tax']:,.2f}",
                row['2B_Inv_No'], row['2B_Date'], f"{row['2B_Total_Tax']:,.2f}",
                f"{row['Diff_Total_Tax']:,.2f}"
            ]

            for c_i, v in enumerate(vals):
                item = QTableWidgetItem(str(v))
                item.setToolTip(str(v))
                item.setFlags(qt_item_flag_selectable())

                if c_i in [6, 9, 10]:
                    item.setTextAlignment(qt_align(right=True))
                else:
                    item.setTextAlignment(qt_align(left=True))

                if c_i == 0:
                    item.setBackground(QColor(f"#{bg}"))
                    item.setForeground(QColor(f"#{fg}"))
                    f = item.font()
                    f.setBold(True)
                    item.setFont(f)

                if c_i == 10 and abs(row['Diff_Total_Tax']) > self.spin_tolerance.value():
                    item.setForeground(QColor("#993437"))

                self.table.setItem(r_i, c_i, item)

        for column, width in enumerate((290, 255, 175, 220, 125, 115, 125, 120, 115, 125, 120)):
            self.table.setColumnWidth(column, width)
        self.table.setWordWrap(False)
        self.lbl_table_count.setText(f"Showing {len(df):,} of {len(self.reconciliation_data['reconciled_df']):,} entries")

    def _populate_vendor_audit_table(self, df_v: pd.DataFrame):
        cols = [
            "Supplier GSTIN", "Supplier / Trade Name", "Invoices", "Matched",
            "No 2B match", "Tax Diffs", "Books GST", "2B GST",
            "Unmatched (₹)", "Match %"
        ]

        self.table_vendor.setColumnCount(len(cols))
        self.table_vendor.setHorizontalHeaderLabels(cols)
        self.table_vendor.setRowCount(len(df_v))

        for r_i, (_, row) in enumerate(df_v.iterrows()):
            vals = [
                row['GSTIN'], row['Supplier_Name'], row['Total_Invoices'], row['Matched_Count'],
                row['Missing_in_2B_Count'], row['Tax_Mismatch_Count'],
                f"{row['Books_Tax_Sum']:,.2f}", f"{row['2B_Tax_Sum']:,.2f}",
                f"{row['Payment_Withhold_Amt']:,.2f}", row['Compliance_Rating']
            ]
            for c_i, v in enumerate(vals):
                item = QTableWidgetItem(str(v))
                item.setToolTip(str(v))
                item.setFlags(qt_item_flag_selectable())

                if c_i in [2, 3, 4, 5, 9]:
                    item.setTextAlignment(qt_align(center=True))
                elif c_i in [6, 7, 8]:
                    item.setTextAlignment(qt_align(right=True))
                else:
                    item.setTextAlignment(qt_align(left=True))

                if ((c_i == 8 and row["Payment_Withhold_Amt"] != 0)
                        or (c_i == 4 and row["Missing_in_2B_Count"] > 0)):
                    item.setBackground(QColor("#FAE8E8"))
                    item.setForeground(QColor("#993437"))
                    f = item.font()
                    f.setBold(True)
                    item.setFont(f)

                self.table_vendor.setItem(r_i, c_i, item)

        for column, width in enumerate((175, 215, 98, 82, 110, 110, 115, 108, 138, 98)):
            self.table_vendor.setColumnWidth(column, width)
        self.table_vendor.setWordWrap(False)
        self.lbl_vendor_count.setText(f"Displaying {len(df_v):,} unique suppliers audited")

    def _populate_vendor_list(self, df: pd.DataFrame):
        self.combo_vendors.clear()
        missing = df[df["Recon_Status"] == GSTReconCategories.MISSING_IN_2B]
        self.combo_vendors.addItem("Select supplier", None)
        for gstin, entries in missing.groupby("GSTIN", sort=True):
            name = entries.iloc[0]["Supplier_Name"]
            self.combo_vendors.addItem(f"{name} ({gstin}) · {len(entries)}", (gstin, name))

    def _select_notice_supplier(self):
        gstin, name = self.combo_vendors.currentData() or ("", "")
        self.notice_fields["supplier_address"].clear()
        self.notice_fields["supplier_name"].setText(name)
        self.notice_fields["supplier_gstin"].setText(gstin)
        self._generate_vendor_notice()

    def _generate_vendor_notice(self):
        vendor = self.combo_vendors.currentData()
        self.notice_markup = ""
        if not vendor or self.reconciliation_data is None:
            self.txt_notice_preview.clear()
            self.notice_status.setText("Select a supplier with unmatched books entries to preview a notice.")
            return

        details = {key: field.text().strip() for key, field in self.notice_fields.items()}
        for key in ("dealer_gstin", "supplier_gstin"):
            details[key] = details[key].upper()
        labels = {
            "firm_address": "firm office address", "dealer_name": "dealer legal name",
            "dealer_address": "dealer address", "period": "reconciliation period",
            "supplier_name": "supplier legal name", "supplier_address": "supplier postal address",
        }
        self.notice_missing = [label for key, label in labels.items() if not details[key]]
        for key, label in (("dealer_gstin", "valid dealer GSTIN"), ("supplier_gstin", "valid supplier GSTIN")):
            if not re.fullmatch(GSTIN_PATTERN, details[key]):
                self.notice_missing.append(label)
        if details["dealer_gstin"] == details["supplier_gstin"] and details["dealer_gstin"]:
            self.notice_missing.append("distinct dealer and supplier GSTINs")
        if self.notice_missing:
            self.notice_status.setText("Complete before printing: " + ", ".join(self.notice_missing) + ".")
        else:
            self.notice_status.setText("Review the preview before printing or saving the PDF.")

        df = self.reconciliation_data["reconciled_df"]
        invoices = df.loc[(df["GSTIN"] == vendor[0])
                          & (df["Recon_Status"] == GSTReconCategories.MISSING_IN_2B)]
        self.notice_markup = notice_html(details, invoices.to_dict("records"),
                                         datetime.date.today().strftime("%d %B %Y"))
        self.txt_notice_preview.setHtml(self.notice_markup)

    def _notice_ready(self):
        if not getattr(self, "notice_markup", ""):
            QMessageBox.information(self, "Legal Notice", "Select a supplier first.")
            return False
        if self.notice_missing:
            QMessageBox.warning(self, "Complete notice details", self.notice_status.text())
            return False
        return True

    def _copy_notice_to_clipboard(self):
        if self._notice_ready():
            QApplication.clipboard().setText(self.txt_notice_preview.toPlainText())
            self.statusBar().showMessage("Notice copied.", 4000)

    @staticmethod
    def _notice_printer(pdf=False):
        printer_type = QtPrintSupport.QPrinter
        mode = getattr(printer_type, "PrinterMode", printer_type)
        printer = printer_type(mode.HighResolution)
        if pdf:
            printer.setOutputFormat(getattr(printer_type, "OutputFormat", printer_type).PdfFormat)
        page = QtGui.QPageSize
        printer.setPageSize(page(getattr(page, "PageSizeId", page).A4))
        layout = printer.pageLayout()
        margins = QtCore.QMarginsF(16, 15, 16, 15)
        layout.setUnits(getattr(QtGui.QPageLayout, "Unit", QtGui.QPageLayout).Millimeter)
        layout.setMargins(margins)
        printer.setPageLayout(layout)
        printer.setDocName("GST invoice verification notice")
        return printer

    def _write_notice(self, printer):
        document = QtGui.QTextDocument()
        document.setHtml(self.notice_markup)
        render = getattr(document, "print", None) or document.print_
        render(printer)

    def _print_notice(self):
        if not self._notice_ready():
            return
        printer = self._notice_printer()
        dialog = QtPrintSupport.QPrintDialog(printer, self)
        run_dialog = getattr(dialog, "exec", None) or dialog.exec_
        if run_dialog():
            self._write_notice(printer)

    def _save_notice_pdf(self):
        if not self._notice_ready():
            return
        gstin = self.notice_fields["supplier_gstin"].text().strip()
        path, _ = QFileDialog.getSaveFileName(self, "Save notice PDF", f"GST_Notice_{gstin}.pdf", "PDF (*.pdf)")
        if path:
            output = Path(path)
            if output.suffix.lower() != ".pdf":
                output = output.with_suffix(".pdf")
            printer = self._notice_printer(pdf=True)
            printer.setOutputFileName(str(output))
            self._write_notice(printer)
            if output.is_file() and output.stat().st_size:
                self.statusBar().showMessage(f"Notice PDF saved to {output}", 7000)
            else:
                QMessageBox.critical(self, "PDF export failed", "The notice PDF could not be written.")


    # --- REPORT EXPORTERS ---
    def _export_master_suite(self):
        if self.reconciliation_data is None:
            return
        default_name = f"GST_Master_Audit_Report_{datetime.datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
        save_path, _ = QFileDialog.getSaveFileName(self, "Save Master Audit Report Suite", default_name, "Excel Files (*.xlsx)")
        if not save_path:
            return
        try:
            self.statusBar().showMessage("Compiling Master Audit Workbook...")
            GSTExcelReportSuite.export_master_suite(
                recon_df=self.reconciliation_data['reconciled_df'],
                vendor_df=self.reconciliation_data['vendor_summary_df'],
                summary=self.reconciliation_data['summary'],
                output_path=save_path
            )
            self.statusBar().showMessage("Master workbook exported successfully.")
            QMessageBox.information(self, "Export Complete", f"Master Multi-Report Workbook saved:\n{save_path}")
        except Exception as e:
            QMessageBox.critical(self, "Export Error", f"Failed to export:\n{str(e)}")

    def _export_missing_2b(self):
        self._export_single_category(GSTReconCategories.MISSING_IN_2B, "Missing_in_2B_Demand_List")

    def _export_vendor_audit(self):
        if self.reconciliation_data is None:
            return
        default_name = f"GST_Vendor_Withholding_Audit_{datetime.datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
        save_path, _ = QFileDialog.getSaveFileName(self, "Save Vendor Audit Report", default_name, "Excel Files (*.xlsx)")
        if not save_path:
            return
        try:
            wb = openpyxl.Workbook()
            wb.remove(wb.active)
            GSTExcelReportSuite._write_vendor_audit_sheet(wb, self.reconciliation_data['vendor_summary_df'])
            wb.save(save_path)
            QMessageBox.information(self, "Saved", f"Vendor Audit Report saved to:\n{save_path}")
        except Exception as e:
            QMessageBox.critical(self, "Export Error", str(e))

    def _export_gstr3b_sheet(self):
        if self.reconciliation_data is None:
            return
        default_name = f"GSTR3B_Table4_Computation_{datetime.datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
        save_path, _ = QFileDialog.getSaveFileName(self, "Save GSTR-3B Computation", default_name, "Excel Files (*.xlsx)")
        if not save_path:
            return
        try:
            wb = openpyxl.Workbook()
            wb.remove(wb.active)
            GSTExcelReportSuite._write_gstr3b_table4_sheet(wb, self.reconciliation_data['summary'])
            wb.save(save_path)
            QMessageBox.information(self, "Saved", f"GSTR-3B Computation saved to:\n{save_path}")
        except Exception as e:
            QMessageBox.critical(self, "Export Error", str(e))

    def _export_head_mismatch(self):
        self._export_single_category(GSTReconCategories.TAX_HEAD_MISMATCH, "Tax_Head_Mismatch_Report")

    def _export_missing_books(self):
        self._export_single_category(GSTReconCategories.MISSING_IN_BOOKS, "Unclaimed_ITC_Missing_in_Books")

    def _export_value_mismatches(self):
        self._export_single_category(GSTReconCategories.VALUE_MISMATCH, "Value_and_Rate_Mismatches")

    def _export_single_category(self, category: str, file_prefix: str):
        if self.reconciliation_data is None:
            return
        default_name = f"{file_prefix}_{datetime.datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
        save_path, _ = QFileDialog.getSaveFileName(self, f"Save {category} Report", default_name, "Excel Files (*.xlsx)")
        if not save_path:
            return
        try:
            df = self.reconciliation_data['reconciled_df']
            subset = df[df['Recon_Status'] == category]
            wb = openpyxl.Workbook()
            wb.remove(wb.active)
            GSTExcelReportSuite._write_data_sheet(wb, category, subset)
            wb.save(save_path)
            QMessageBox.information(self, "Saved", f"Report successfully saved to:\n{save_path}")
        except Exception as e:
            QMessageBox.critical(self, "Export Error", str(e))


# ======================================================================================
# 7. MAIN ENTRYPOINT
# ======================================================================================
def main():
    if hasattr(QtCore.Qt, 'AA_EnableHighDpiScaling'):
        QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling, True)
    if hasattr(QtCore.Qt, 'AA_UseHighDpiPixmaps'):
        QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(FIRM_NAME)

    window = GSTReconciliationApp()
    window.show()

    if hasattr(app, 'exec'):
        sys.exit(app.exec())
    else:
        sys.exit(app.exec_())


if __name__ == '__main__':
    main()
