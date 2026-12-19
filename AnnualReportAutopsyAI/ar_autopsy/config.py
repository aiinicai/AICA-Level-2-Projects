"""Paths, hosts and field definitions."""
import os
import sys
from pathlib import Path

# NSE moved its website to nseindia.in in Nov 2026; .com is kept as a fallback.
NSE_HOSTS = ("https://www.nseindia.in", "https://www.nseindia.com")
NSE_ARCHIVES = ("https://nsearchives.nseindia.in", "https://nsearchives.nseindia.com")
ALLOWED_HOST_SUFFIXES = (".nseindia.in", ".nseindia.com")
GLEIF_API = "https://api.gleif.org/api/v1/lei-records"
CLAUDE_API = "https://api.anthropic.com/v1/messages"
CLAUDE_MODEL = os.environ.get("ARA_CLAUDE_MODEL", "claude-sonnet-5-5")
GEMINI_API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_MODEL = os.environ.get("ARA_GEMINI_MODEL", "gemini-3.8-flash")

USER_DIR = Path(os.environ.get("ARA_HOME") or Path.home() / "AnnualReportAutopsy")
CACHE_DIR = USER_DIR / "cache"
REPORT_DIR = USER_DIR / "reports"


def resource_dir() -> Path:
    """Project root, or PyInstaller's unpack directory inside the .exe."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


SAMPLE_DIR = resource_dir() / "sample_data"

# XBRL element names (SEBI in-bse-fin taxonomy). Money is stored in Rs crore.
BALANCE_FIELDS = (
    "Assets NoncurrentAssets CurrentAssets PropertyPlantAndEquipment CapitalWorkInProgress "
    "Goodwill OtherIntangibleAssets Inventories TradeReceivablesCurrent TradeReceivablesNoncurrent "
    "CashAndCashEquivalents BankBalanceOtherThanCashAndCashEquivalents CurrentInvestments "
    "NoncurrentInvestments EquityShareCapital OtherEquity Equity NonControllingInterest "
    "BorrowingsNoncurrent BorrowingsCurrent TradePayablesCurrent CurrentLiabilities "
    "NoncurrentLiabilities Liabilities").split()
FLOW_FIELDS = (
    "RevenueFromOperations OtherIncome CostOfMaterialsConsumed PurchasesOfStockInTrade "
    "ChangesInInventoriesOfFinishedGoodsWorkInProgressAndStockInTrade EmployeeBenefitExpense "
    "FinanceCosts DepreciationDepletionAndAmortisationExpense OtherExpenses Expenses "
    "ExceptionalItemsBeforeTax ProfitBeforeTax TaxExpense ProfitLossForPeriod "
    "ProfitOrLossAttributableToOwnersOfParent "
    "BasicEarningsLossPerShareFromContinuingAndDiscontinuedOperations "
    "CashFlowsFromUsedInOperatingActivities CashFlowsFromUsedInInvestingActivities "
    "CashFlowsFromUsedInFinancingActivities "
    "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities "
    "PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities "
    "DividendsPaidClassifiedAsFinancingActivities "
    "ProceedsFromBorrowingsClassifiedAsFinancingActivities "
    "RepaymentsOfBorrowingsClassifiedAsFinancingActivities").split()
EPS_FIELD = "BasicEarningsLossPerShareFromContinuingAndDiscontinuedOperations"
