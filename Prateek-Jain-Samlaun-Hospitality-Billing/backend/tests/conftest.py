import sys
from pathlib import Path

# Ensure backend/ is on sys.path when running pytest from repo root or backend/
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
