"""Entry point for the Windows .exe: starts the app on this computer only."""
import sys
from pathlib import Path

from streamlit.web import cli

import checker.analyse, checker.circulars, checker.extract, checker.redact, checker.report  # noqa: F401,E401 (bundled)

if __name__ == "__main__":
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    sys.argv = ["streamlit", "run", str(base / "app.py"), "--global.developmentMode=false",
                "--server.address=localhost", "--browser.gatherUsageStats=false"]
    sys.exit(cli.main())
