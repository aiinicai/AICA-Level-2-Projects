"""Job Tracker desktop app. Run with no arguments for the window, or --run for no window."""
import json
import os
import queue
import sys
import threading
import traceback
from datetime import date, datetime
from pathlib import Path

import engine
from report import write_report

HOME = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
REPORTS = HOME / "Reports"
HISTORY = HOME / "seen_jobs.json"
SITES = ["linkedin", "indeed", "naukri"]


def load_seen():
    try:
        return set(json.loads(HISTORY.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return set()


def run(sites, days, only_new, log):
    config = engine.load_config(HOME)
    seen = load_seen()
    rows, status = engine.search(sites, days, config, log)
    jobs, left_out = engine.process(rows, days, config, seen if only_new else set(), log)
    REPORTS.mkdir(exist_ok=True)
    path = REPORTS / f"Job_Report_{datetime.now():%Y-%m-%d_%H%M%S}.docx"
    write_report(path, jobs, left_out, status, days, config["min_experience_years"])
    HISTORY.write_text(json.dumps(sorted(seen | {j["key"] for j in jobs})), encoding="utf-8")
    log(f"Done: {len(jobs)} job(s). Saved {path}")
    return path


def selftest():
    """Offline check with made-up ads: proves filtering and the Word file work."""
    engine.load_jobspy()
    from jobspy.model import Country, JobPost, Location
    from curl_cffi import requests
    requests.Session(impersonate="chrome").close()
    engine.patch_indeed()
    today = date.today()
    rows = [
        {"site": "indeed", "title": "Head of Internal Audit", "company": "SAMPLE Bank",
         "job_url": "https://example.com/1", "location": "Mumbai, MH, IN", "date_posted": today,
         "description": "You will lead internal audit and report to the Audit Committee. "
                        "15+ years of experience in banking. SOX and enterprise risk."},
        {"site": "indeed", "title": "Compliance Director", "company": "SAMPLE Co",
         "job_url": "https://example.com/2", "location": "Pune, IN", "date_posted": today,
         "description": "Requires 8 years of experience."},
    ]
    # A real job record, converted the same way as search results
    record = JobPost(title="Chief Risk Officer", company="SAMPLE NBFC",
                     job_url="https://example.com/3", date_posted=today,
                     location=Location(city="Mumbai", state="MH", country=Country.INDIA),
                     min_amount=5000000, currency="INR", interval="yearly",
                     description="Needs 18 years of experience in enterprise risk.")
    rows.append(dict(record.model_dump(), site="naukri"))
    config = dict(engine.DEFAULT_CONFIG)
    jobs, left_out = engine.process(rows, 1, config, set(), print, today=today)
    assert any("INR" in j["salary"] and "India" in j["location"] for j in jobs), jobs
    assert len(jobs) == 2 and len(left_out) == 1, (jobs, left_out)
    path = HOME / "SELFTEST_report.docx"
    write_report(path, jobs, left_out, {"indeed": "made-up test data"}, 1, 15)
    (HOME / "selftest_ok.txt").write_text(f"OK match={jobs[0]['match']}\n", encoding="utf-8")


def window(smoke=False):
    import tkinter as tk
    from tkinter import messagebox, ttk

    root = tk.Tk()
    root.title("Job Tracker - Internal Audit, Risk and Compliance")
    root.geometry("760x520")
    messages, state = queue.Queue(), {"report": None}

    top = ttk.Frame(root, padding=10)
    top.pack(fill="x")
    ttk.Label(top, text="Search:").grid(row=0, column=0, sticky="w")
    picks = {}
    for column, site in enumerate(SITES, 1):
        picks[site] = tk.BooleanVar(value=True)
        ttk.Checkbutton(top, text={"linkedin": "LinkedIn"}.get(site, site.title()),
                        variable=picks[site]).grid(row=0, column=column, sticky="w", padx=6)
    ttk.Label(top, text="Posted in last (days):").grid(row=1, column=0, sticky="w", pady=6)
    days = tk.StringVar(value="1")
    ttk.Combobox(top, textvariable=days, values=["1", "3", "7", "14"], width=5,
                 state="readonly").grid(row=1, column=1, sticky="w", padx=6)
    only_new = tk.BooleanVar(value=True)
    ttk.Checkbutton(top, text="Only jobs not in earlier reports", variable=only_new).grid(
        row=1, column=2, columnspan=3, sticky="w", padx=6)

    buttons = ttk.Frame(root, padding=(10, 0))
    buttons.pack(fill="x")
    box = tk.Text(root, height=20, wrap="word", state="disabled")

    def show(text):
        box.configure(state="normal")
        box.insert("end", text + "\n")
        box.see("end")
        box.configure(state="disabled")

    def work(sites, span, new_only):
        try:
            messages.put(("done", run(sites, span, new_only, lambda t: messages.put(("log", t)))))
        except PermissionError:
            messages.put(("error", "Could not save the file. Close any open report and try again."))
        except Exception:
            messages.put(("error", traceback.format_exc()))

    def start():
        sites = [s for s in SITES if picks[s].get()]
        if not sites:
            messagebox.showinfo("Job Tracker", "Tick at least one job board.")
            return
        go.configure(state="disabled")
        show("Searching. This takes several minutes; you can keep working.")
        threading.Thread(target=work, args=(sites, int(days.get()), only_new.get()),
                         daemon=True).start()

    def open_path(path):
        if path:
            try:
                os.startfile(path)
            except OSError as error:
                messagebox.showerror("Job Tracker", f"Could not open {path}\n{error}")

    def open_folder():
        REPORTS.mkdir(exist_ok=True)
        open_path(REPORTS)

    go = ttk.Button(buttons, text="Find jobs now", command=start)
    go.pack(side="left")
    opener = ttk.Button(buttons, text="Open report", state="disabled",
                        command=lambda: open_path(state["report"]))
    opener.pack(side="left", padx=8)
    ttk.Button(buttons, text="Open reports folder", command=open_folder).pack(side="left")
    box.pack(fill="both", expand=True, padx=10, pady=10)

    def poll():
        while not messages.empty():
            kind, value = messages.get()
            if kind == "log":
                show(value)
            elif kind == "done":
                state["report"] = value
                opener.configure(state="normal")
                go.configure(state="normal")
                open_path(value)
            else:
                show(value)
                go.configure(state="normal")
                messagebox.showerror("Job Tracker", "The search stopped. See the window for details.")
        root.after(200, poll)

    poll()
    if smoke:
        def finish():
            (HOME / "window_ok.txt").write_text("OK\n", encoding="utf-8")
            root.destroy()
        root.after(1500, finish)
    root.mainloop()


if __name__ == "__main__":
    try:
        if "--selftest" in sys.argv:
            selftest()
        elif "--run" in sys.argv:
            run(SITES, 1, True, lambda t: print(t, flush=True) if sys.stdout else None)
        else:
            window(smoke="--smoke" in sys.argv)
    except Exception:
        (HOME / "error_log.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise SystemExit(1)
