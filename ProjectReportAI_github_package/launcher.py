"""Starts ProjectReport.AI. Used as the entry point when the app is packaged as an .exe."""
import os
import sys

# Listed so that PyInstaller bundles them; the app itself is run by Streamlit.
import docx, openpyxl, xlsxwriter, pypdf, pandas  # noqa: E401,F401


def here(name):
    return os.path.join(getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__))), name)


if __name__ == '__main__':
    from streamlit.web import cli
    sys.argv = ['streamlit', 'run', here('ProjectReportAI.py'), '--global.developmentMode=false', '--server.fileWatcherType=none',
                '--browser.gatherUsageStats=false', '--server.port=8501']
    sys.exit(cli.main())
