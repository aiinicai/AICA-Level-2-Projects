"""
Launcher Script for D I T & Company. Task Delegation App
Starts the Streamlit application on http://localhost:8501
"""

import os
import subprocess
import sys


def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    app_path = os.path.join(base_dir, "app.py")

    print("=" * 68)
    print("  D I T & Company. — Chartered Accountants")
    print("  Task Delegation, Team Tracking & Billing Automation App")
    print("=" * 68)
    print(f"Launching Streamlit app: {app_path}\n")

    cmd = [sys.executable, "-m", "streamlit", "run", app_path]
    try:
        subprocess.run(cmd)
    except KeyboardInterrupt:
        print("\nApplication stopped.")


if __name__ == "__main__":
    main()
