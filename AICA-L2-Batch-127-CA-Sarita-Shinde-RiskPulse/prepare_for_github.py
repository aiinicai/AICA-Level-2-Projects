"""Makes a clean, upload-ready copy of this project and checks it against GitHub's limits.

    python prepare_for_github.py --name AICA-L2-Batch-123-Your-Name-RiskPulse
    python prepare_for_github.py --name AICA-L2-Batch-123-Your-Name-RiskPulse --lite    (also leaves out the 5 MB sample HTML)

It creates a folder NEXT TO this project. Drag that folder (the folder itself, not its contents) into
GitHub's "Upload files" page. Nothing is sent anywhere by this script.
"""
import argparse
import shutil
import sys
from pathlib import Path

SKIP_DIRS = {"__pycache__", ".pytest_cache", ".git", "output", ".venv", "venv"}
LIMIT_BROWSER_MB, LIMIT_GIT_MB, LIMIT_FILES = 25, 100, 100

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="AICA-L2-Batch-XXX-Your-Name-RiskPulse", help="folder name to create")
    ap.add_argument("--lite", action="store_true", help="leave out sample_output/*.html (about 5 MB)")
    a = ap.parse_args()
    src = Path(__file__).parent.resolve()
    dst = src.parent / a.name
    if dst.exists():
        sys.exit(f"{dst} already exists. Delete it or choose another --name.")
    files = []
    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src)
        if p.is_dir() or any(part in SKIP_DIRS for part in rel.parts) or p.suffix == ".pyc":
            continue
        if a.lite and rel.parts[0] == "sample_output" and p.suffix == ".html":
            continue
        files.append(rel)
    for rel in files:
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src / rel, dst / rel)
    sizes = {rel: (dst / rel).stat().st_size / 1e6 for rel in files}
    print(f"Created: {dst}\nFiles: {len(files)}   Total: {sum(sizes.values()):.1f} MB   Largest: "
          f"{max(sizes, key=sizes.get)} ({max(sizes.values()):.1f} MB)")
    problems = []
    if len(files) > LIMIT_FILES:
        problems.append(f"{len(files)} files: upload in two batches (the browser handles about {LIMIT_FILES} at a time)")
    problems += [f"{r} is {s:.0f} MB: over the {LIMIT_BROWSER_MB} MB browser-upload limit" for r, s in sizes.items() if s > LIMIT_BROWSER_MB]
    problems += [f"{r} is {s:.0f} MB: over GitHub's {LIMIT_GIT_MB} MB limit" for r, s in sizes.items() if s > LIMIT_GIT_MB]
    problems += [f"Non-ASCII or very long name: {r}" for r in files if not str(r).isascii() or len(str(r)) > 150]
    if not (dst / "README.md").exists():
        problems.append("README.md is missing: GitHub will not show the project description")
    print("\nPre-flight checks:")
    print("  " + ("\n  ".join("PROBLEM: " + x for x in problems) if problems else "PASS: under every limit; names are clean; README.md present"))
    hidden = [str(r) for r in files if any(part.startswith(".") for part in r.parts)]
    if hidden:
        print(f"\nHidden (dot) files included: {', '.join(hidden)}\n  If your browser skips them, the project still works; they only switch Streamlit's usage statistics off.")
    print("\nNext: open your GitHub fork > Add file > Upload files > drag the folder above. Then check that README.md shows on the folder page.")


if __name__ == "__main__":
    main()
