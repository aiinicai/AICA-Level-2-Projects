"""GUI smoke test: opens the real window, loads the three test statements,
processes them, visits every page, then closes the window the same way the
user's X button does (destroy only, no sys.exit). Message boxes are
auto-answered so the test never waits for a click."""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import bank_statement_categoriser as app_mod
from tkinter import messagebox

messagebox.askyesno = lambda *a, **k: True
messagebox.showinfo = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
errors = []
messagebox.showerror = lambda *a, **k: errors.append(a)


def pump(app, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        app.update()
        if not app.tasks.busy:
            # give queued callbacks a moment
            for _ in range(20):
                app.update()
                time.sleep(0.01)
            if not app.tasks.busy:
                return True
        time.sleep(0.02)
    return False


# The client-name question after every upload is a modal dialog; answer it
# automatically here (detected name, else a test name) and record the call.
NAME_ASKED = []


def _fake_prompt(self, detected, current, source):
    NAME_ASKED.append((detected, source))
    return detected or current or "Test Client"


app_mod.App.prompt_client_name = _fake_prompt
app = app_mod.App()
print("UI toolkit:", "customtkinter" if app_mod.HAS_CTK else "tkinter/ttk", "| drag-drop:", app_mod.HAS_DND)
print("title:", app.title())
files = [os.path.join(HERE, n) for n in ("SBI_9723_FY25-26.xlsx", "HDFC_6789_FY25-26.csv", "ICICI_4455_FY25-26.pdf")]
app.add_files(files)
for fe in app.files:
    pump(app)
for fe in app.files:
    print(" ", fe.name, "->", fe.status)
app.process()
pump(app, 120)
n = sum(len(s.rows) for s in app.statements)
print("processed rows:", n, "sheets:", len(app.statements))
for page in app.PAGES:
    app.show_page(page)
    app.update()
app.refresh_review()
app.update_counter()
app.refresh_export()
app.update()
print("counter:", app.counter_var.get() if hasattr(app, "counter_var") else "(n/a)")
# Category mode switch + auto-built list shown on the Client page
print("category mode:", app.catmode_var.get(), "| profile:", app.profile.category_mode,
      "| receipt heads:", len(app.profile.category_names("C")), "| payment heads:", len(app.profile.category_names("D")))
app.catmode_var.set([v for v in ("My list — use the categories below as they are",)][0])
app.sync_profile_from_ui()
assert app.profile.category_mode == "manual", "mode switch did not reach the profile"
# PDF to Excel tab with a PDF that holds several statements (optional,
# only if the sample is on this PC)
MULTI = os.environ.get("MULTI_PDF", "")
if MULTI and os.path.exists(MULTI):
    import tempfile
    from tkinter import filedialog
    out_x = os.path.join(tempfile.gettempdir(), "gui_multi_pdf_converted.xlsx")
    filedialog.asksaveasfilename = lambda *a, **k: out_x
    app.pdf_path_var.set(MULTI)
    app.pdf_convert()
    pump(app, 180)
    print("pdf tab:", app.pdf_info_var.get()[:160])
    app_mod.SavedDialog = lambda *a, **k: None
    app.pdf_save()
    import openpyxl
    print("pdf sheets:", openpyxl.load_workbook(out_x, read_only=True).sheetnames)
app._on_close()
try:
    app.winfo_exists()
    print("window still exists?!")
except Exception:
    print("window destroyed cleanly (no sys.exit)")
print("error dialogs:", errors or "none")
