import os, sys
from streamlit.web import cli
import openpyxl, pandas, plotly.express, reportlab.platypus, pptx, anthropic  # bundled into exe
base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
sys.argv = ["streamlit", "run", os.path.join(base, "app.py"), "--global.developmentMode=false", "--browser.gatherUsageStats=false", "--server.address=localhost"]
sys.exit(cli.main())
