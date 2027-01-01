"""Get case documents: GST returns, Form 26AS / 168, AIS and TIS into the client's folder.

Demo data: makes clearly fictitious files. Real data: opens the portal in Chrome,
fills the login, and files every download under the item being fetched. You type
the CAPTCHA / OTP and open each page; the app does not click through the portal.
"""
import queue
import re
import threading
from datetime import date
from pathlib import Path

import gst_notice_desk as core

ITEMS = {  # name: (portal, where to find it)
    "GSTR-3B": ("GST", "Services > Returns > Returns Dashboard. Choose year and month, open GSTR-3B, download."),
    "GSTR-1": ("GST", "Returns Dashboard. Choose year and month, open GSTR-1, download the PDF."),
    "GSTR-2B": ("GST", "Returns Dashboard. Choose year and month, GSTR-2B, download Excel."),
    "GSTR-2A": ("GST", "Returns Dashboard. Choose year and month, GSTR-2A, download."),
    "GSTR-9": ("GST", "Services > Returns > Annual Return. Choose the year and download."),
    "Form 26AS": ("IT", "e-File > Income Tax Returns > View Form 26AS (Form 168 from Tax Year 2026-27), then TRACES."),
    "AIS": ("IT", "Open AIS from the portal menu, Proceed, AIS, download PDF."),
    "TIS": ("IT", "On the same AIS page, open Taxpayer Information Summary and download."),
}


def suggest(case):
    """Ticks chosen from the questions in the notice."""
    text = " ".join(case["queries"]).lower() + " " + case["section"].lower()
    if case["tax"] == "GST":
        chosen = ["GSTR-3B"]
        rules = (("GSTR-1", r"gstr.?1|outward|turnover"), ("GSTR-2B", r"itc|input tax|2b|2a|supplier"),
                 ("GSTR-2A", r"2a"), ("GSTR-9", r"annual|gstr.?9"))
    else:
        chosen = ["Form 26AS", "AIS"]
        rules = (("TIS", r"143\(1\)|salary|interest income|capital gain"), ("GSTR-3B", r"gst"), ("GSTR-1", r"gst"))
    return chosen + [name for name, words in rules if re.search(words, text)]


def folder(root, client, year):
    path = Path(root) / "Client documents" / core.safe(client) / core.safe(year or "year not set")
    path.mkdir(parents=True, exist_ok=True)
    return path


def demo_files(root, client, year, items):
    target = folder(root, client, year)
    for name in items:
        core.make_pdf(target / f"{core.safe(name)}_DEMO.pdf",
                      ["FICTITIOUS SPECIMEN - NOT DOWNLOADED FROM ANY PORTAL", f"Document: {name}",
                       f"Client: {client}", f"Financial year: {year}", "For demonstration only."])
    return target


def unlock(path, pan, dob):
    """AIS / TIS PDFs open with PAN (small letters) + DDMMYYYY. Save an open copy beside it."""
    if path.suffix.lower() != ".pdf" or not dob:
        return
    with core.pymupdf.open(path) as doc:
        if doc.needs_pass and doc.authenticate(pan.lower() + dob):
            doc.save(path.with_name(path.stem + "_open.pdf"), encryption=core.pymupdf.PDF_ENCRYPT_NONE)


class Portal(threading.Thread):
    """One visible Chrome window for one portal. Downloads are filed under self.item."""

    def __init__(self, portal, login, target, pan="", dob=""):
        super().__init__(daemon=True)
        self.portal, self.login, self.target = portal, login, target
        self.pan, self.dob, self.item = pan, dob, "document"
        self.commands, self.messages = queue.Queue(), queue.Queue()

    def save(self, download):
        try:
            name = Path(download.suggested_filename)
            stem, n = f"{core.safe(self.item)}__{core.safe(name.stem)}", 1
            path = self.target / (stem + name.suffix.lower())
            while path.exists():
                n += 1
                path = self.target / f"{stem}_{n}{name.suffix.lower()}"
            download.save_as(path)
            unlock(path, self.pan, self.dob)
            self.messages.put(f"Saved {path.name}")
        except Exception as exc:
            self.messages.put(f"DOWNLOAD FAILED: {exc}")

    def fill(self, page):
        user, password = self.login
        if self.portal == "GST":
            page.locator("#username").click(timeout=20000)
            page.locator("#username").press_sequentially(user, delay=60)
            page.locator("#user_pass").press_sequentially(password, delay=40)
            page.click("#captcha", timeout=3000)
            return True
        box = page.locator("#panAdhaarUserId, input[name*='pan' i], input[id*='userid' i]").first
        box.press_sequentially(user, delay=60, timeout=20000)
        box.press("Enter")
        return False  # password box appears on the next screen

    def run(self):
        import income_tax
        url = core.LOGIN_URL if self.portal == "GST" else income_tax.LOGIN_URL
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as play:
                browser = play.chromium.launch(channel="chrome", headless=False)
                context = browser.new_context(accept_downloads=True)
                context.on("page", lambda pg: pg.on("download", self.save))
                page = context.new_page()
                page.goto(url, timeout=60000)
                filled = False
                try:
                    filled = self.fill(page)
                except Exception:
                    self.messages.put("Could not fill the login boxes. Type them yourself in Chrome.")
                self.messages.put("In Chrome: finish the login (CAPTCHA / OTP), then open the page shown above.")
                while context.pages:
                    try:
                        if self.commands.get_nowait() == "close":
                            break
                    except queue.Empty:
                        pass
                    if not filled and self.portal == "IT" and not page.is_closed() and "/login" in page.url:
                        secret = page.locator("input[type='password']").first
                        if secret.is_visible() and secret.is_enabled():
                            secret.press_sequentially(self.login[1], delay=40)
                            filled = True
                    context.pages[0].wait_for_timeout(300)
                browser.close()
        except Exception as exc:
            if "closed" not in str(exc).lower():
                self.messages.put(f"Browser problem: {str(exc).splitlines()[0]}")
        self.messages.put("Portal window closed.")


def logins(root, case, master):
    """{portal: (login, dob)} for whichever of the two is saved for this client."""
    import income_tax
    out = {}
    if (Path(root) / "vault.bin").exists():
        for gstin, login in core.open_vault(Path(root), master).items():
            if gstin == case["gstin"] or (not case["gstin"] and gstin[2:12] == case["pan"]):
                out["GST"] = (tuple(login), "")
    if (income_tax.base(root) / "vault_it.bin").exists():
        secret = income_tax.open_vault(root, master).get(case["pan"])
        if secret:
            out["IT"] = ((case["pan"], secret[0]), secret[1])
    return out


def window(parent, root, case, say):
    import tkinter as tk
    from tkinter import messagebox, simpledialog
    import customtkinter as ctk
    import ui

    demo = "Demo" in Path(root).name
    box = tk.Toplevel(parent)
    box.title("Get case documents")
    box.configure(bg=ui.BG)
    card = ui.card(box)
    card.pack(fill="both", expand=True, padx=16, pady=16)

    def label(text, size=13, colour=ui.TEXT, bold=False):
        widget = ctk.CTkLabel(card, text=text, font=ui.head(size) if bold else ui.font(size), text_color=colour,
                              justify="left", anchor="w", wraplength=460)
        widget.pack(anchor="w", padx=18, pady=3)
        return widget

    label(case["client"], 15, bold=True)
    label("Ticked from the questions in the notice. Change if needed.", 12, ui.MUTED)
    now = date.today().year - (date.today().month < 4)
    years = [f"{y}-{str(y + 1)[2:]}" for y in range(now, now - 7, -1)]
    year = tk.StringVar(master=box, value=case["year"] or years[0])
    ctk.CTkOptionMenu(card, variable=year, values=years, width=140, fg_color=ui.SOFT, button_color=ui.SOFT,
                      text_color=ui.TEXT, font=ui.font(13)).pack(anchor="w", padx=18, pady=6)
    ticks, grid = {}, ctk.CTkFrame(card, fg_color="transparent")
    grid.pack(anchor="w", padx=18, pady=4)
    chosen = suggest(case)
    for i, name in enumerate(ITEMS):
        ticks[name] = tk.BooleanVar(master=box, value=name in chosen)
        ctk.CTkCheckBox(grid, text=name, variable=ticks[name], font=ui.font(13), text_color=ui.TEXT,
                        checkbox_width=18, checkbox_height=18, border_width=2
                        ).grid(row=i // 3, column=i % 3, sticky="w", padx=(0, 26), pady=4)
    status = ctk.CTkLabel(card, text="Demo data: files made here are fictitious." if demo else
                          "Opens the portal and files what you download. CAPTCHA and OTP stay with you.",
                          font=ui.font(12), text_color=ui.MUTED, justify="left", anchor="w", wraplength=460)
    run = {"session": None, "queue": [], "logins": {}, "waiting": []}

    def picked():
        names = [n for n in ITEMS if ticks[n].get()]
        if not names:
            raise ValueError("Tick at least one document.")
        return names

    def guard(action):
        def go():
            try:
                action()
            except Exception as exc:
                messagebox.showerror("Get documents", str(exc), parent=box)
        return go

    def show_item():
        session = run["session"]
        if not session:
            return
        name, left = run["waiting"][0], len(run["waiting"]) - 1
        session.item = f"{name} {year.get()}"
        status.configure(text=f"Now download: {name} for {year.get()}  ({left} more on this portal)\n"
                              f"{ITEMS[name][1]}\nThen press Next document.", text_color=ui.TEXT)

    def open_next():
        if not run["queue"]:
            run["session"] = None
            status.configure(text=f"Finished. Files are in: {folder(root, case['client'], year.get())}")
            return
        portal, names = run["queue"].pop(0)
        login, dob = run["logins"][portal]
        run["waiting"] = list(names)
        run["session"] = Portal(portal, login, folder(root, case["client"], year.get()), case["pan"], dob)
        run["session"].start()
        show_item()

    def start():
        names = picked()
        if demo:
            target = demo_files(root, case["client"], year.get(), names)
            status.configure(text=f"Demo: {len(names)} fictitious file(s) saved in\n{target}", text_color=ui.TEXT)
            say(f"Demo documents saved for {case['client']}: {', '.join(names)}")
            return
        if run["session"]:
            raise ValueError("A download is already open.")
        master = simpledialog.askstring("Vault", "Master password:", show="*", parent=box)
        if not master:
            return
        run["logins"] = logins(root, case, master)
        wanted = {p: [n for n in names if ITEMS[n][0] == p] for p in ("GST", "IT")}
        missing = [p for p, n in wanted.items() if n and p not in run["logins"]]
        if missing:
            raise ValueError("No saved login for: " + ", ".join("GST" if p == "GST" else "Income tax" for p in missing)
                             + ". Add the client login first, or untick those documents.")
        core.ensure({"playwright": "playwright>=1.45,<2"})
        run["queue"] = [(p, n) for p, n in wanted.items() if n]
        open_next()

    def next_item():
        session = run["session"]
        if not session:
            return
        run["waiting"].pop(0)
        if run["waiting"]:
            show_item()
        else:
            session.commands.put("close")

    def open_folder():
        target = folder(root, case["client"], year.get())
        core.os.startfile(target) if core.os.name == "nt" else say(str(target))

    line = ctk.CTkFrame(card, fg_color="transparent")
    line.pack(anchor="w", padx=18, pady=8)
    buttons = [("Download selected" if demo else "Open portal", start, "primary"), ("Open folder", open_folder, "soft")]
    if not demo:
        buttons.insert(1, ("Next document", next_item, "soft"))
    for text, action, kind in buttons:
        ui.button(line, text, guard(action), kind).pack(side="left", padx=(0, 8))
    status.pack(anchor="w", padx=18, pady=(4, 14))

    def watch():
        session = run["session"]
        while session and not session.messages.empty():
            say(session.messages.get())
        if session and not session.is_alive():
            open_next()
        if box.winfo_exists():
            box.after(400, watch)

    def closing(event):
        if event.widget is box and run["session"]:
            run["queue"].clear()
            run["session"].commands.put("close")

    box.bind("<Destroy>", closing)
    watch()
    return box
