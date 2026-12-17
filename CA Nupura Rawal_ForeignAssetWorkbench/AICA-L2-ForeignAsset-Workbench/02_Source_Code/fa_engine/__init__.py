"""ForeignAsset Workbench engine - pure Python, no AI in any computation."""
from .config import load_rules
from .fx import FxRates, MissingRateError
from .prices import PriceBook
from .engine import Case, compute
