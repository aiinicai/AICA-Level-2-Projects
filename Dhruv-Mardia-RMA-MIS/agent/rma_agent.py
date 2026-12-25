"""
RMA MIS Activity Agent (prototype) - Windows

Records METADATA ONLY, per the firm's monitoring policy (DPDP):
  - active vs idle (no keyboard/mouse input for IDLE_SECONDS)
  - foreground application (process name)
  - browser website DOMAIN guessed from the window title (no full URL, no page content)
It never records keystrokes, screenshots, webcam, microphone, or email/chat content.

Every SAMPLE_SECONDS it samples the foreground window; every SEND_SECONDS it posts a
batch of events to the RMA MIS `agent-ingest` endpoint, authenticated by a per-device key.
If the server is unreachable, batches are queued to disk and retried.

Run:   python rma_agent.py            (real mode, Windows only)
       python rma_agent.py --simulate (any OS: generates fake activity for demo/testing)
Config: config.json next to this file (see config.example.json).
"""
import argparse
import ctypes
import datetime as dt
import json
import os
import random
import re
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
QUEUE_FILE = os.path.join(HERE, "queue.jsonl")

DEFAULT_CONFIG = {
    "ingest_url": "https://<your-app-url>/api/agent/ingest",
    "device_key": "PASTE-DEVICE-KEY-FROM-RMA-MIS",
    "anon_key": "",            # Supabase anon key (sent as apikey header if set)
    "sample_seconds": 15,
    "send_seconds": 60,
    "idle_seconds": 300,        # 5 minutes, per policy
    "office_hours": ["09:00", "20:00"],
}

BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe"}
# Common sites whose window titles reveal the site (title -> domain)
TITLE_HINTS = {
    "gmail": "gmail.com", "yahoo mail": "yahoo.com", "outlook.com": "outlook.com",
    "youtube": "youtube.com", "instagram": "instagram.com", "facebook": "facebook.com",
    "amazon": "amazon.in", "flipkart": "flipkart.com", "netflix": "netflix.com",
    "whatsapp": "web.whatsapp.com", "linkedin": "linkedin.com",
    "income tax": "incometax.gov.in", "e-filing": "incometax.gov.in",
    "goods and services tax": "gst.gov.in", "gst portal": "gst.gov.in",
    "mca": "mca.gov.in", "traces": "tdscpc.gov.in",
}
DOMAIN_RE = re.compile(r"\b([a-z0-9-]+\.)+(com|in|org|net|gov\.in|co\.in|io)\b", re.I)


def load_config():
    path = os.path.join(HERE, "config.json")
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            cfg.update(json.load(f))
    return cfg


# ---------------- Windows probes (ctypes only, no extra installs) ----------------
class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]


def idle_seconds_win():
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii))
    return ((ctypes.windll.kernel32.GetTickCount() - lii.dwTime) & 0xFFFFFFFF) / 1000.0


def foreground_win():
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    hwnd = user32.GetForegroundWindow()
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    title = buf.value
    pid = ctypes.c_ulong()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    exe = ""
    h = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if h:
        size = ctypes.c_ulong(260)
        pbuf = ctypes.create_unicode_buffer(260)
        if kernel32.QueryFullProcessImageNameW(h, 0, pbuf, ctypes.byref(size)):
            exe = os.path.basename(pbuf.value)
        kernel32.CloseHandle(h)
    return exe.lower(), title


def domain_from_title(title):
    t = title.lower()
    m = DOMAIN_RE.search(t)
    if m:
        return m.group(0)
    for hint, dom in TITLE_HINTS.items():
        if hint in t:
            return dom
    return None


# ---------------- Simulator (for demo on any OS) ----------------
SIM_APPS = [
    ("tally.exe", "Tally Prime - Gold", None, 18),
    ("excel.exe", "GSTR-1 working Oct 2026.xlsx - Excel", None, 25),
    ("chrome.exe", "GST Portal - Goods and Services Tax", "gst.gov.in", 14),
    ("chrome.exe", "e-Filing Home Page, Income Tax Department", "incometax.gov.in", 12),
    ("winword.exe", "Reply to notice u-s 143(2).docx - Word", None, 8),
    ("chrome.exe", "YouTube", "youtube.com", 4),
    ("chrome.exe", "Inbox - Gmail", "gmail.com", 2),
    ("chrome.exe", "Amazon.in: Online Shopping", "amazon.in", 2),
]


def sample_sim():
    apps = [a for a in SIM_APPS]
    weights = [a[3] for a in apps]
    exe, title, dom, _ = random.choices(apps, weights)[0]
    idle = random.random() < 0.12
    return exe, title, dom, idle


# ---------------- Transport ----------------
def post_batch(cfg, events):
    body = json.dumps({"device_key": cfg["device_key"], "events": events}).encode()
    req = urllib.request.Request(cfg["ingest_url"], data=body, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", "RMA-MIS-Agent/1.0")
    req.add_header("x-device-key", cfg["device_key"])
    if cfg.get("anon_key"):
        req.add_header("apikey", cfg["anon_key"])
        req.add_header("Authorization", "Bearer " + cfg["anon_key"])
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status


def flush(cfg, pending):
    queued = []
    if os.path.exists(QUEUE_FILE):
        with open(QUEUE_FILE, encoding="utf-8") as f:
            queued = [json.loads(l) for l in f if l.strip()]
    batch = queued + pending
    if not batch:
        return
    try:
        post_batch(cfg, batch)
        if os.path.exists(QUEUE_FILE):
            os.remove(QUEUE_FILE)
        print(f"[{dt.datetime.now():%H:%M:%S}] sent {len(batch)} events")
    except Exception as e:  # offline: keep on disk
        with open(QUEUE_FILE, "w", encoding="utf-8") as f:
            for ev in batch[-20000:]:
                f.write(json.dumps(ev) + "\n")
        print(f"[{dt.datetime.now():%H:%M:%S}] offline, queued {len(batch)} ({e})")


def in_office_hours(cfg):
    start, end = cfg["office_hours"]
    now = dt.datetime.now().strftime("%H:%M")
    return start <= now <= end


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--simulate", action="store_true", help="generate fake activity (demo)")
    ap.add_argument("--once", action="store_true", help="send one batch and exit")
    args = ap.parse_args()
    cfg = load_config()
    simulate = args.simulate or not sys.platform.startswith("win")
    print("RMA MIS agent started", "(SIMULATION)" if simulate else "", "- metadata only")

    pending, last_send = [], time.time()
    while True:
        if simulate or in_office_hours(cfg):
            if simulate:
                exe, title, dom, idle = sample_sim()
            else:
                exe, title = foreground_win()
                dom = domain_from_title(title) if exe in BROWSERS else None
                idle = idle_seconds_win() >= cfg["idle_seconds"]
            pending.append({
                "ts": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                "app": exe or "unknown",
                "domain": dom,
                "active": not idle,
                "seconds": cfg["sample_seconds"],
            })
        if args.once and simulate:
            # build a 60-minute batch quickly for demo
            for _ in range(int(3600 / cfg["sample_seconds"]) - 1):
                exe, title, dom, idle = sample_sim()
                pending.append({"ts": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                                "app": exe, "domain": dom, "active": not idle,
                                "seconds": cfg["sample_seconds"]})
            flush(cfg, pending)
            return
        if time.time() - last_send >= cfg["send_seconds"]:
            flush(cfg, pending)
            pending, last_send = [], time.time()
        time.sleep(cfg["sample_seconds"])


if __name__ == "__main__":
    main()
