from __future__ import annotations

import csv
import threading
import tkinter as tk
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from activity_tracker.tracker import ActivityDatabase, ActivityTracker

APP_DIR = Path(__file__).resolve().parent
DB_PATH = APP_DIR / "activity_log.db"


class TrackerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Computer Activity Tracker")
        self.root.geometry("900x620")
        self.root.minsize(760, 520)
        self.db = ActivityDatabase(DB_PATH)
        self.tracker = ActivityTracker(self.db, interval=5)
        self._build_ui()
        self.refresh()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_ui(self):
        outer = ttk.Frame(self.root, padding=14)
        outer.pack(fill="both", expand=True)

        header = ttk.Frame(outer)
        header.pack(fill="x")
        ttk.Label(header, text="Computer Activity Tracker",
                  font=("Segoe UI", 18, "bold")).pack(side="left")
        self.status = ttk.Label(header, text="● Stopped", foreground="#a33")
        self.status.pack(side="right")

        ttk.Label(
            outer,
            text="Tracks the foreground application and file events only in folders you select. "
                 "No keystrokes, screenshots, or browser contents are recorded.",
            wraplength=850
        ).pack(anchor="w", pady=(8, 12))

        controls = ttk.LabelFrame(outer, text="Tracking controls", padding=10)
        controls.pack(fill="x")
        self.start_btn = ttk.Button(controls, text="Start tracking", command=self.start)
        self.start_btn.pack(side="left", padx=(0, 8))
        self.stop_btn = ttk.Button(controls, text="Stop tracking", command=self.stop, state="disabled")
        self.stop_btn.pack(side="left", padx=(0, 8))
        ttk.Button(controls, text="Refresh", command=self.refresh).pack(side="left")

        folders = ttk.LabelFrame(outer, text="Folders monitored for file activity", padding=10)
        folders.pack(fill="x", pady=12)
        self.folder_list = tk.Listbox(folders, height=3, activestyle="dotbox")
        self.folder_list.pack(side="left", fill="x", expand=True)
        folder_buttons = ttk.Frame(folders)
        folder_buttons.pack(side="left", padx=(10, 0), fill="y")
        ttk.Button(folder_buttons, text="Add folder", command=self.add_folder).pack(fill="x", pady=2)
        ttk.Button(folder_buttons, text="Remove selected", command=self.remove_folder).pack(fill="x", pady=2)

        activity_frame = ttk.LabelFrame(outer, text="Recent activity", padding=8)
        activity_frame.pack(fill="both", expand=True)
        columns = ("time", "type", "application", "title", "file", "details")
        self.tree = ttk.Treeview(activity_frame, columns=columns, show="headings", height=12)
        headings = {
            "time": ("Timestamp", 150), "type": ("Activity", 120),
            "application": ("Application", 130), "title": ("Window title", 190),
            "file": ("File path", 220), "details": ("Details", 160)
        }
        for col, (label, width) in headings.items():
            self.tree.heading(col, text=label)
            self.tree.column(col, width=width, minwidth=70, anchor="w")
        yscroll = ttk.Scrollbar(activity_frame, orient="vertical", command=self.tree.yview)
        xscroll = ttk.Scrollbar(activity_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.tree.pack(side="top", fill="both", expand=True)
        yscroll.pack(side="right", fill="y")
        xscroll.pack(side="bottom", fill="x")

        footer = ttk.Frame(outer)
        footer.pack(fill="x", pady=(10, 0))
        ttk.Button(footer, text="Export CSV", command=self.export_csv).pack(side="left")
        ttk.Button(footer, text="Generate Word report", command=self.generate_report).pack(side="left", padx=8)
        ttk.Label(footer, text=f"Local database: {DB_PATH.name}").pack(side="right")

    def start(self):
        try:
            self.tracker.start()
            self.status.config(text="● Tracking", foreground="#17803d")
            self.start_btn.config(state="disabled")
            self.stop_btn.config(state="normal")
            self.refresh()
        except Exception as exc:
            messagebox.showerror("Could not start", str(exc))

    def stop(self):
        self.tracker.stop()
        self.status.config(text="● Stopped", foreground="#a33")
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        self.refresh()

    def add_folder(self):
        folder = filedialog.askdirectory(title="Choose a folder to monitor")
        if not folder:
            return
        try:
            path = self.tracker.add_folder(folder)
            self._sync_folders()
            if not self.tracker.running:
                messagebox.showinfo("Folder added", "Folder will be monitored when tracking starts.")
        except Exception as exc:
            messagebox.showerror("Invalid folder", str(exc))

    def remove_folder(self):
        selection = self.folder_list.curselection()
        if not selection:
            return
        folder = self.folder_list.get(selection[0])
        self.tracker.remove_folder(folder)
        self._sync_folders()

    def _sync_folders(self):
        self.folder_list.delete(0, tk.END)
        for folder in self.tracker._watched_folders:
            self.folder_list.insert(tk.END, folder)

    def refresh(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for row in self.db.fetch(limit=300):
            self.tree.insert("", tk.END, values=row)
        self._sync_folders()

    def export_csv(self):
        destination = filedialog.asksaveasfilename(
            defaultextension=".csv", filetypes=[("CSV files", "*.csv")],
            initialfile="activity_log.csv"
        )
        if not destination:
            return
        rows = self.db.fetch()
        with open(destination, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(["Timestamp", "Activity", "Application", "Window title", "File path", "Details"])
            writer.writerows(reversed(rows))
        messagebox.showinfo("Export complete", f"CSV saved to:\n{destination}")

    def generate_report(self):
        try:
            from docx import Document
            from docx.shared import Inches, Pt
        except ImportError:
            messagebox.showerror("Missing package", "Install dependencies using:\npip install -r requirements.txt")
            return

        destination = filedialog.asksaveasfilename(
            defaultextension=".docx", filetypes=[("Word document", "*.docx")],
            initialfile=f"Activity_Report_{datetime.now():%Y%m%d_%H%M}.docx"
        )
        if not destination:
            return

        rows = list(reversed(self.db.fetch()))
        doc = Document()
        doc.add_heading("Computer Activity Report", 0)
        doc.add_paragraph(f"Generated: {datetime.now().astimezone():%d %B %Y, %I:%M %p %Z}")
        doc.add_paragraph("This report contains foreground application samples and file events "
                          "from user-selected folders. It does not contain keystrokes or screenshots.")

        doc.add_heading("Summary", level=1)
        app_counts = {}
        event_counts = {}
        for row in rows:
            event_counts[row[1]] = event_counts.get(row[1], 0) + 1
            if row[1] == "APP_USAGE" and row[2]:
                app_counts[row[2]] = app_counts.get(row[2], 0) + 1
        doc.add_paragraph(f"Total recorded events: {len(rows)}")
        doc.add_paragraph("Application usage is estimated from five-second foreground-window samples.")
        if app_counts:
            table = doc.add_table(rows=1, cols=2)
            table.style = "Light Shading Accent 1"
            table.rows[0].cells[0].text = "Application"
            table.rows[0].cells[1].text = "Samples"
            for app, count in sorted(app_counts.items(), key=lambda x: x[1], reverse=True):
                cells = table.add_row().cells
                cells[0].text, cells[1].text = app, str(count)

        doc.add_heading("Activity Log", level=1)
        table = doc.add_table(rows=1, cols=5)
        table.style = "Table Grid"
        headers = ["Timestamp", "Activity", "Application", "Window / File", "Details"]
        for cell, value in zip(table.rows[0].cells, headers):
            cell.text = value
        for row in rows[-1000:]:
            cells = table.add_row().cells
            values = [row[0], row[1], row[2] or "", row[3] or row[4] or "", row[5] or ""]
            for cell, value in zip(cells, values):
                cell.text = str(value)[:500]

        doc.save(destination)
        messagebox.showinfo("Report generated", f"Word report saved to:\n{destination}")

    def on_close(self):
        self.tracker.stop()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    try:
        from tkinter import ttk
        ttk.Style().theme_use("clam")
    except Exception:
        pass
    TrackerApp(root)
    root.mainloop()
