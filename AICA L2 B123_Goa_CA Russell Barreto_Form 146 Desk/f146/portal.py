"""
portal.py - guided upload of Form 146 JSON files to the e-filing portal, driving the user's own Chrome
or Edge through Selenium.

Rules this module keeps:
  * It never reads, types or stores a password. At the password screen and at DSC signing it stops,
    tells the user what to do, and waits until the page shows the step is done.
  * No captcha or OTP is handled by code.
  * Every step has a manual fallback: if the page layout has changed and an element is not found, the
    user is asked to click it themselves and press Continue in the app.

The page selectors live in STEPS / SEL so that a portal change means editing one table.
"""
import os
import time

from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

LOGIN_URL = "https://eportal.incometax.gov.in/iec/foservices/#/login"
FORMS_URL = "https://eportal.incometax.gov.in/iec/foservices/#/dashboard/fileIncomeTaxForm"

# Selectors to be confirmed on the live portal (Russ at the PC). XPaths match visible text where possible.
SEL = {
    "user_id": (By.ID, "panAdhaarUserId"),
    "continue": (By.XPATH, "//button[contains(normalize-space(.),'Continue')]"),
    "logged_in": (By.XPATH, "//*[contains(normalize-space(.),'Dashboard') or contains(@class,'dashboard')]"),
    "form_search": (By.XPATH, "//input[contains(@placeholder,'Search')]"),
    "form_146_card": (By.XPATH, "//*[contains(normalize-space(.),'Form 146') or contains(normalize-space(.),'Form No. 146')]"
                                "/ancestor-or-self::*[self::a or self::button or contains(@class,'card')][1]"),
    "offline_mode": (By.XPATH, "//*[contains(normalize-space(.),'Offline')]/ancestor-or-self::*[self::label or self::input or self::button][1]"),
    "file_input": (By.CSS_SELECTOR, "input[type='file']"),
    "submit": (By.XPATH, "//button[contains(normalize-space(.),'Submit') or contains(normalize-space(.),'Proceed')]"),
    "dsc_done": (By.XPATH, "//*[contains(normalize-space(.),'successfully') or contains(normalize-space(.),'Acknowledgement')]"),
    "ack_number": (By.XPATH, "//*[contains(normalize-space(.),'Acknowledgement Number')]"),
    # View Filed Forms (e-File > Income Tax Forms > View Filed Forms)
    "menu_efile": (By.XPATH, "//*[self::a or self::span or self::button][normalize-space(.)='e-File']"),
    "menu_forms": (By.XPATH, "//*[self::a or self::span or self::button][contains(normalize-space(.),'Income Tax Forms')]"),
    "menu_view_filed": (By.XPATH, "//*[self::a or self::span or self::button][contains(normalize-space(.),'View Filed Forms')]"),
    "filed_search": (By.XPATH, "//input[contains(@placeholder,'Search') or contains(@placeholder,'search')]"),
    # UDIN portal (ICAI)
    "udin_logged_in": (By.XPATH, "//*[contains(normalize-space(.),'Logout') or contains(normalize-space(.),'Log Out')]"),
    "udin_list": (By.XPATH, "//*[self::a or self::span or self::button][contains(normalize-space(.),'List of UDIN') "
                            "or contains(normalize-space(.),'View UDIN') or contains(normalize-space(.),'Search UDIN')]"),
}

# Buttons inside one filed-form row/card, matched relative to the row.
ROW_BUTTONS = [".//*[self::a or self::button][contains(normalize-space(.),'Download Form')]",
               ".//*[self::a or self::button][contains(normalize-space(.),'Download Receipt') "
               "or contains(normalize-space(.),'Acknowledgement')][not(contains(normalize-space(.),'Number'))]"]
# Smallest element that contains the ack number and a Download button = that filing's row/card.
ROW_FOR_ACK = ("//*[contains(normalize-space(.),'{ack}')][.//*[self::a or self::button]"
               "[contains(normalize-space(.),'Download')]][not(.//*[contains(normalize-space(.),'{ack}')]"
               "[.//*[self::a or self::button][contains(normalize-space(.),'Download')]])]")
UDIN_URL = "https://udin.icai.org/"


class StepFailed(Exception):
    pass


class Portal:
    """One browser session. `ui` is any object with .say(text) and .wait_user(text) -> bool (False = cancel)."""

    def __init__(self, ui, download_dir, browser="chrome"):
        self.ui = ui
        self.download_dir = download_dir
        os.makedirs(download_dir, exist_ok=True)
        prefs = {"download.default_directory": download_dir, "download.prompt_for_download": False,
                 "plugins.always_open_pdf_externally": True}
        if browser == "edge":
            opt = webdriver.EdgeOptions()
            opt.add_experimental_option("prefs", prefs)
            self.d = webdriver.Edge(options=opt)
        else:
            opt = webdriver.ChromeOptions()
            opt.add_experimental_option("prefs", prefs)
            opt.add_experimental_option("excludeSwitches", ["enable-logging"])
            self.d = webdriver.Chrome(options=opt)
        self.d.maximize_window()

    # ---------------- helpers ---------------------------------------------
    def find(self, key, timeout=15, clickable=False):
        cond = EC.element_to_be_clickable if clickable else EC.presence_of_element_located
        try:
            return WebDriverWait(self.d, timeout).until(cond(SEL[key]))
        except TimeoutException:
            return None

    def click_or_ask(self, key, what):
        el = self.find(key, clickable=True)
        if el:
            try:
                self.d.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
                el.click()
                return True
            except WebDriverException:
                pass
        return self.ui.wait_user(f"Please click {what} in the browser, then press Continue here.")

    def wait_for(self, key, timeout, message):
        """Show `message` and wait until `key` appears (user doing a manual step), or until Continue/Cancel."""
        self.ui.say(message)
        end = time.time() + timeout
        while time.time() < end:
            if self.find(key, timeout=2):
                return True
            if getattr(self.ui, "cancelled", False):
                return False
            if getattr(self.ui, "skip_wait", False):
                self.ui.skip_wait = False
                return True
        return self.ui.wait_user(message + "\n\nPress Continue when done.")

    # ---------------- flow -------------------------------------------------
    def login(self, user_id):
        self.d.get(LOGIN_URL)
        el = self.find("user_id", timeout=30)
        if el:
            el.clear()
            el.send_keys(user_id)
            self.click_or_ask("continue", "Continue")
        else:
            self.ui.wait_user(f"Type the user ID {user_id} and click Continue.")
        return self.wait_for("logged_in", 300,
                             "Your turn: tick the secure access message, TYPE YOUR PASSWORD and click Login.\n"
                             "The app does not see or store the password. It continues when the dashboard opens.")

    def upload_form146(self, json_path):
        self.d.get(FORMS_URL)
        s = self.find("form_search", timeout=20)
        if s:
            s.send_keys("146")
        if not self.click_or_ask("form_146_card", "the Form 146 tile, then File Now"):
            return None
        self.click_or_ask("offline_mode", "Offline as the filing mode")
        f = self.find("file_input", timeout=20)
        if f:
            f.send_keys(os.path.abspath(json_path))
        elif not self.ui.wait_user(f"Attach this file:\n{json_path}"):
            return None
        self.click_or_ask("submit", "Submit / Proceed")
        ok = self.wait_for("dsc_done", 600,
                           "Your turn: choose e-Verify with DSC, select your DSC in emBridge and TYPE THE DSC PASSWORD.\n"
                           "The app continues when the portal shows the acknowledgement.")
        if not ok:
            return None
        el = self.find("ack_number", timeout=5)
        txt = el.text if el else ""
        import re
        m = re.search(r"\d{15}", txt) or re.search(r"\d{15}", self.d.page_source)
        return m.group(0) if m else ""

    # ---------------- downloads ---------------------------------------------
    def _pdfs(self):
        return {f for f in os.listdir(self.download_dir) if f.lower().endswith(".pdf")}

    def wait_downloads(self, before, n, timeout=90):
        """Wait until n new PDFs have finished downloading. Returns the new file names."""
        end = time.time() + timeout
        while time.time() < end:
            busy = [f for f in os.listdir(self.download_dir) if f.endswith((".crdownload", ".tmp", ".partial"))]
            new = self._pdfs() - before
            if len(new) >= n and not busy:
                return sorted(new)
            time.sleep(1)
        return sorted(self._pdfs() - before)

    def open_filed_forms(self, form_label):
        """Go to e-File > Income Tax Forms > View Filed Forms and open the tile for form_label ('Form 146')."""
        self.d.get(FORMS_URL.rsplit("/", 1)[0])
        ok = (self.click_or_ask("menu_efile", "e-File in the top menu")
              and self.click_or_ask("menu_forms", "Income Tax Forms")
              and self.click_or_ask("menu_view_filed", "View Filed Forms"))
        if not ok:
            return False
        tile = (By.XPATH, f"//*[contains(normalize-space(.),'{form_label}')]"
                          "/ancestor-or-self::*[self::a or self::button or contains(@class,'card')][1]")
        try:
            el = WebDriverWait(self.d, 10).until(EC.element_to_be_clickable(tile))
            el.click()
        except (TimeoutException, WebDriverException):
            pass  # the list may already show all forms
        return True

    def _rows_for(self, ack):
        return self.d.find_elements(By.XPATH, ROW_FOR_ACK.format(ack=ack))

    def _click_row_downloads(self, row):
        n = 0
        for xp in ROW_BUTTONS:
            for b in row.find_elements(By.XPATH, xp)[:1]:
                try:
                    self.d.execute_script("arguments[0].scrollIntoView({block:'center'});", b)
                    b.click()
                    n += 1
                    time.sleep(2)
                except WebDriverException:
                    pass
        return n

    def download_filed(self, ack, form_label="Form 146"):
        """Download the filed form and its receipt (ARN) for one acknowledgement number."""
        if not self.open_filed_forms(form_label):
            return []
        before = self._pdfs()
        s = self.find("filed_search", timeout=5)
        if s:
            s.clear()
            s.send_keys(ack)
            time.sleep(2)
        rows = self._rows_for(ack)
        clicked = self._click_row_downloads(rows[0]) if rows else 0
        if clicked < 2 and not self.ui.wait_user(
                f"Please download the filed {form_label} AND its receipt for ack {ack} "
                f"(Download Form, Download Receipt), then press Continue."):
            return []
        return self.wait_downloads(before, 2)

    def download_145s(self, known_acks, since):
        """In a CLIENT's login: download every Form 145 filed on or after `since` (yyyy-mm-dd) whose ack is
        not already known. The sorter then files each one by the 146 ack it quotes."""
        import datetime as _d
        import re
        if not self.open_filed_forms("Form 145"):
            return []
        time.sleep(2)
        before = self._pdfs()
        acks = sorted(set(re.findall(r"\b\d{15}\b", self.d.find_element(By.TAG_NAME, "body").text)) - set(known_acks))
        clicked = 0
        for ack in acks:
            rows = self._rows_for(ack)
            if not rows:
                continue
            m = re.search(r"\d{2}-[A-Za-z]{3}-\d{4}", rows[0].text)
            if m and since:
                try:
                    if _d.datetime.strptime(m.group(0), "%d-%b-%Y").date() < _d.date.fromisoformat(since):
                        continue
                except ValueError:
                    pass
            clicked += self._click_row_downloads(rows[0])
        if not clicked and not self.ui.wait_user(
                f"Please download each Form 145 filed on or after {since or 'the 146 date'} "
                "(Download Form and Download Receipt), then press Continue."):
            return []
        return self.wait_downloads(before, max(clicked, 1))

    def logout(self):
        """Clear the session so the next login starts fresh."""
        try:
            self.d.get(LOGIN_URL)
            self.d.delete_all_cookies()
            self.d.execute_script("window.localStorage.clear(); window.sessionStorage.clear();")
        except WebDriverException:
            pass

    # ---------------- UDIN portal (ICAI) -------------------------------------
    def udin_login(self, mrn):
        self.d.get(UDIN_URL)
        return self.wait_for("udin_logged_in", 300,
                             f"Your turn on the UDIN portal: log in as {mrn or 'your MRN'}, TYPE YOUR PASSWORD and the OTP.\n"
                             "The app continues when you are logged in.")

    def udin_save(self, udin):
        """Save the UDIN's details page as 'UDIN - <udin>.pdf' (Chrome prints the page to PDF)."""
        import base64
        self.click_or_ask("udin_list", "the list / search of UDINs")
        s = self.find("filed_search", timeout=5)
        if s:
            s.send_keys(udin)
        if not self.ui.wait_user(f"Open the details page of UDIN {udin} (the page you normally print), "
                                 "then press Continue. The app saves it as PDF."):
            return []
        try:
            pdf = self.d.execute_cdp_cmd("Page.printToPDF", {"printBackground": True})
        except WebDriverException:
            self.ui.wait_user(f"Print or download the UDIN page for {udin} into {self.download_dir}, then Continue.")
            return []
        name = f"UDIN - {udin}.pdf"
        with open(os.path.join(self.download_dir, name), "wb") as fh:
            fh.write(base64.b64decode(pdf["data"]))
        return [name]

    def close(self):
        try:
            self.d.quit()
        except WebDriverException:
            pass
