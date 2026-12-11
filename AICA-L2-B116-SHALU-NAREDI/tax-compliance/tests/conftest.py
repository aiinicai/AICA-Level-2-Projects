import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in (
    ROOT,
    os.path.join(ROOT, "apps"),
    os.path.join(ROOT, "packages/core/src"),
    os.path.join(ROOT, "packages/msme/src"),
    os.path.join(ROOT, "packages/tds_recon/src"),
    os.path.join(ROOT, "packages/gst_rag/src"),
):
    if p not in sys.path:
        sys.path.insert(0, p)