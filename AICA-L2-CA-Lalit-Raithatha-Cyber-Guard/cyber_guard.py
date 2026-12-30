# -*- coding: utf-8 -*-
"""
Cyber Guard - cyber risk warnings and safety tips for Windows 10/11.

Uses only the Python standard library. It READS Windows settings and warns.
It never changes a security setting and never sends anything over a network.
The only things it writes are:
  * its own folder  %LOCALAPPDATA%\\CyberGuard  (settings, log, siren sound)
  * if YOU turn Auto-protect on: one "Run" entry for your own login and one
    scheduled task. Turning Auto-protect off removes both.

Command line:
  cyber_guard.py               open the dashboard
  cyber_guard.py --background  start hidden (used by Auto-protect)
  cyber_guard.py --test-siren  play the siren for 10 seconds
  cyber_guard.py --make-icon F write the program icon to file F (for the EXE)
"""
import ctypes
import datetime
import hashlib
import json
import logging
import logging.handlers
import math
import os
import queue
import re
import struct
import subprocess
import sys
import threading
import time
import traceback
import wave
import zlib
from xml.sax.saxutils import escape

IMPORT_ERROR = None
try:
    import tkinter as tk
    from tkinter import messagebox, ttk
    import winreg
    import winsound
except ImportError as exc:            # reported clearly in main()
    IMPORT_ERROR = exc
    tk = None

APP = "Cyber Guard"
VERSION = "1.0"

FAST_SECONDS = 10                     # files and USB drives
SLOW_SECONDS = 5 * 60                 # status cards, auto-start, hosts file
RETRY_SECONDS = 60                    # quicker re-check after a failed read
REPEAT_SECONDS = 4 * 60 * 60          # repeat an unresolved warning
TIP_SECONDS = 60 * 60
SIREN_SECONDS = 30
UPDATE_LIMIT_DAYS = 45
SIGNATURE_LIMIT_DAYS = 7
STARTUP_GRACE_SECONDS = 5 * 60        # Windows Security reports late after boot
MAX_ENTRIES = 20000                   # per watched folder
MAX_DEPTH = 3                         # sub-folder levels inside a watched folder
HISTORY_LIMIT = 200

OK, RISK, UNKNOWN = "OK", "AT RISK", "Not known"

RUN_VALUE = "CyberGuard"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED_KEY = (r"Software\Microsoft\Windows\CurrentVersion\Explorer"
                r"\StartupApproved\Run")
NO_WINDOW = 0x08000000

log = logging.getLogger("cyberguard")
log.addHandler(logging.NullHandler())

CARDS = [
    ("firewall", "Firewall"),
    ("av_on", "Antivirus running"),
    ("av_new", "Antivirus up to date"),
    ("updates", "Windows updates"),
    ("rdp", "Remote Desktop"),
    ("uac", "User Account Control"),
]

CARD_ADVICE = {
    "firewall": "Open Windows Security > Firewall & network protection and "
                "turn it on.",
    "av_on": "Open Windows Security > Virus & threat protection and turn "
             "real-time protection on, or open your antivirus program.",
    "av_new": "Open your antivirus program and run its update.",
    "updates": "Open Settings > Windows Update and click Check for updates.",
    "rdp": "If you do not use it, turn it off in Settings > System > "
           "Remote Desktop.",
    "uac": "Search 'Change User Account Control settings' in the Start menu "
           "and move the slider up.",
}

TIPS = [
    ("Never share an OTP",
     "No bank, government office or courier will ask for your OTP, UPI PIN or "
     "CVV. You never need a PIN or OTP to RECEIVE money."),
    ("'Digital arrest' is a fraud",
     "Police, CBI, ED, customs or courts do not arrest anyone on a video call "
     "or ask for money to close a case. Cut the call and report it on 1930 or "
     "cybercrime.gov.in."),
    ("Money lost to fraud? Call 1930 at once",
     "The earlier you report, the better the chance of the bank holding the "
     "money. Keep the transaction number and screenshots ready."),
    ("Check before you click",
     "Phishing emails create urgency: refund, notice, KYC, blocked account. "
     "Check the sender's full address and type the website address yourself."),
    ("Use strong, different passwords",
     "Use a long phrase of several unrelated words, and never the same "
     "password on two sites. A password manager remembers them for you."),
    ("Turn on two-factor login",
     "Switch it on for email first, then banking, tax portals and cloud "
     "storage. An authenticator app is safer than SMS."),
    ("Keep a backup that is not connected",
     "Copy important files to an external drive and unplug it afterwards. "
     "Ransomware also locks drives that stay connected. Test a restore."),
    ("Do not plug in unknown pen drives",
     "A found or borrowed pen drive can infect the PC. Scan every drive with "
     "your antivirus before opening any file on it."),
    ("Screen-sharing apps give away control",
     "Do not install AnyDesk, TeamViewer, QuickSupport or similar because a "
     "caller asked you to. They can then see your OTPs and use your PC."),
    ("Changed bank details? Phone to confirm",
     "If an email or message says a supplier or client has a new bank account, "
     "call them on a number you already had before paying."),
    ("Remove the DSC token after signing",
     "Take the digital signature USB token out as soon as you finish, lock it "
     "away, and never share its PIN."),
    ("Lock the screen when you get up",
     "Press Windows key + L every time you leave the desk."),
    ("Show file extensions",
     "In File Explorer choose View > Show > File name extensions. Then "
     "'invoice.pdf.exe' can no longer pretend to be a PDF."),
    ("Do not enable macros from email",
     "If a Word or Excel file asks you to 'Enable Content', first confirm with "
     "the sender by phone that they really sent it."),
]

# ------------------------------------------------------------ risky files

PROGRAM_EXT = {"exe", "com", "scr", "pif", "msi", "msp", "msix", "msixbundle",
               "appx", "appxbundle", "appinstaller", "application", "cpl",
               "jar", "hta", "gadget", "xll", "chm"}
SCRIPT_EXT = {"bat", "cmd", "ps1", "psm1", "vbs", "vbe", "js", "jse", "wsf",
              "wsh", "sct", "reg", "py", "pyw"}
MACRO_EXT = {"docm", "dotm", "xlsm", "xltm", "xlam", "xlsb", "pptm", "potm",
             "ppam", "ppsm", "sldm"}
IMAGE_EXT = {"iso", "img", "vhd", "vhdx"}
DECOY_EXT = {"pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "rtf",
             "csv", "jpg", "jpeg", "png", "gif", "bmp", "zip", "rar", "7z",
             "mp3", "mp4", "htm", "html", "xml", "json"}
RUNNABLE_EXT = PROGRAM_EXT | SCRIPT_EXT | {"lnk"}


def risky_reason(name, shortcuts=True):
    """Why a file name is risky, or None. Looks at the name only."""
    if any(c in name for c in "\u202e\u202d\u2066\u2067"):
        return "Hidden characters disguise the real file type"
    # Windows ignores trailing dots and spaces.
    clean = name.rstrip(" .").lower()
    stem, dot, ext = clean.rpartition(".")
    if not dot:
        return None
    ext = ext.strip()
    if ext in RUNNABLE_EXT:
        inner = stem.rstrip(" ._").rpartition(".")
        if inner[1] and inner[2].strip() in DECOY_EXT:
            return ("Double extension: looks like .%s but is really .%s"
                    % (inner[2].strip(), ext))
    if ext in PROGRAM_EXT:
        return "Program file (.%s)" % ext
    if ext in SCRIPT_EXT:
        return "Script file (.%s)" % ext
    if ext in MACRO_EXT:
        return "Office file with macros (.%s)" % ext
    if ext in IMAGE_EXT:
        return "Disk image (.%s)" % ext
    if ext == "lnk" and shortcuts:
        return "Shortcut file (.lnk) - can start hidden commands"
    return None


class FolderScan:
    """Result of reading one watched folder."""
    def __init__(self, label, root):
        self.label, self.root = label, root
        self.error = None          # the folder itself could not be read
        self.partial = None        # some of it could not be read
        self.files = {}            # key -> (shown path, signature, reason)


def scan_folder(label, root, shortcuts=True, depth=MAX_DEPTH, skip=()):
    result = FolderScan(label, root)
    if not root:
        result.error = "Windows did not give the folder location"
        return result
    skip = {os.path.normcase(p) for p in skip}
    pending, count = [(root, 0)], 0
    while pending:
        folder, level = pending.pop()
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    count += 1
                    if count > MAX_ENTRIES:
                        result.partial = ("more than %d items; the rest were "
                                          "not checked" % MAX_ENTRIES)
                        return result
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            tag = getattr(entry.stat(follow_symlinks=False),
                                          "st_reparse_tag", 0)
                            # skip links and junctions, but not OneDrive folders
                            if level < depth and tag not in (0xA000000C,
                                                             0xA0000003):
                                pending.append((entry.path, level + 1))
                            continue
                        reason = risky_reason(entry.name, shortcuts)
                        key = os.path.normcase(entry.path)
                        if reason and key not in skip:
                            st = entry.stat(follow_symlinks=False)
                            result.files[key] = (
                                entry.path,
                                "%d:%d" % (st.st_size, int(st.st_mtime)),
                                reason)
                    except FileNotFoundError:
                        continue           # deleted while we were reading
        except OSError as exc:
            if level == 0:
                result.error = exc.strerror or str(exc)
                return result
            if not isinstance(exc, FileNotFoundError):
                result.partial = "cannot open %s" % folder
    return result


# --------------------------------------------------------- Windows helpers

def system_path(*parts):
    root = os.environ.get("SystemRoot") or r"C:\Windows"
    return os.path.join(root, "System32", *parts)


def data_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "CyberGuard")


def oem_decode(raw):
    try:
        return raw.decode("cp%d" % ctypes.windll.kernel32.GetOEMCP(),
                          "replace")
    except (LookupError, AttributeError):
        return raw.decode("utf-8", "replace")


def run_hidden(args, timeout):
    """Run a Windows tool without a console window -> (code, out, err)."""
    p = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=timeout,
                       creationflags=NO_WINDOW)
    return p.returncode, oem_decode(p.stdout), oem_decode(p.stderr)


def known_folder(guid):
    """Real folder location, also when OneDrive has moved the Desktop."""
    import uuid
    buf = (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(guid).bytes_le)
    ptr = ctypes.c_void_p()
    fn = ctypes.windll.shell32.SHGetKnownFolderPath
    fn.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p,
                   ctypes.POINTER(ctypes.c_void_p)]
    if fn(buf, 0, None, ctypes.byref(ptr)) != 0 or not ptr.value:
        return None
    try:
        return ctypes.wstring_at(ptr.value)
    finally:
        free = ctypes.windll.ole32.CoTaskMemFree
        free.argtypes = [ctypes.c_void_p]
        free.restype = None
        free(ptr)


DOWNLOADS_ID = "374DE290-123F-4565-9164-39C4925E467B"
DESKTOP_ID = "B4BFCC3A-DB2C-424C-B029-7FE99A87C641"


def scan_watched_folders():
    own = [os.path.abspath(sys.executable if is_frozen() else __file__)]
    return [scan_folder("Downloads", known_folder(DOWNLOADS_ID), True,
                        skip=own),
            scan_folder("Desktop", known_folder(DESKTOP_ID), False, skip=own)]


def reg_read(root, path, name):
    """Registry value, or None when the key or value does not exist."""
    try:
        with winreg.OpenKey(root, path, 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            return winreg.QueryValueEx(key, name)[0]
    except FileNotFoundError:
        return None


def uptime_seconds():
    fn = ctypes.windll.kernel32.GetTickCount64
    fn.restype = ctypes.c_ulonglong
    return fn() / 1000.0


def service_running(name):
    """True / False, or None if Windows does not tell."""
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    adv.OpenSCManagerW.restype = adv.OpenServiceW.restype = ctypes.c_void_p
    adv.OpenSCManagerW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p,
                                   ctypes.c_uint32]
    adv.OpenServiceW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p,
                                 ctypes.c_uint32]
    adv.QueryServiceStatus.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    adv.CloseServiceHandle.argtypes = [ctypes.c_void_p]
    manager = adv.OpenSCManagerW(None, None, 1)          # connect only
    if not manager:
        return None
    try:
        service = adv.OpenServiceW(manager, name, 4)     # query status only
        if not service:
            return None
        try:
            status = (ctypes.c_uint32 * 7)()
            if not adv.QueryServiceStatus(service, status):
                return None
            return status[1] == 4
        finally:
            adv.CloseServiceHandle(service)
    finally:
        adv.CloseServiceHandle(manager)


# ------------------------------------------------------------ USB drives

def is_usb_disk(letter):
    """True if a 'fixed' drive is on the USB bus (external hard disk)."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = ctypes.c_void_p
    k.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32,
                              ctypes.c_uint32, ctypes.c_void_p,
                              ctypes.c_uint32, ctypes.c_uint32,
                              ctypes.c_void_p]
    k.DeviceIoControl.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                                  ctypes.c_void_p, ctypes.c_uint32,
                                  ctypes.c_void_p, ctypes.c_uint32,
                                  ctypes.c_void_p, ctypes.c_void_p]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    # access 0 = ask about the device only, not read or write it
    handle = k.CreateFileW("\\\\.\\%s:" % letter, 0, 3, None, 3, 0, None)
    if handle in (None, ctypes.c_void_p(-1).value):
        return False
    try:
        query = (ctypes.c_uint32 * 3)(0, 0, 0)
        out = (ctypes.c_ubyte * 1024)()
        got = ctypes.c_uint32()
        if not k.DeviceIoControl(handle, 0x2D1400, query, 12, out, 1024,
                                 ctypes.byref(got), None) or got.value < 32:
            return False
        return struct.unpack_from("<I", bytes(out), 28)[0] == 7   # BusTypeUsb
    finally:
        k.CloseHandle(handle)


def list_usb_drives():
    """{drive letter: (volume name, serial)} for USB / removable drives."""
    k = ctypes.windll.kernel32
    found, mask = {}, k.GetLogicalDrives()
    if not mask:
        raise OSError("Windows did not list the drives")
    system = (os.environ.get("SystemDrive") or "C:")[0].upper()
    for i in range(26):
        letter = chr(65 + i)
        if not mask & (1 << i) or letter == system:
            continue
        root = letter + ":\\"
        kind = k.GetDriveTypeW(ctypes.c_wchar_p(root))
        if kind == 2 or (kind == 3 and is_usb_disk(letter)):
            name = ctypes.create_unicode_buffer(261)
            serial = ctypes.c_uint32()
            if k.GetVolumeInformationW(ctypes.c_wchar_p(root), name, 261,
                                       ctypes.byref(serial), None, None,
                                       None, 0):
                found[letter] = (name.value, "%08X" % serial.value)
    return found


class UsbWatcher:
    """Lists drives every time, but reads a drive's files only on connection."""
    def __init__(self):
        self.cache = {}

    def scan(self):
        drives, result = list_usb_drives(), {}
        for letter, (name, serial) in drives.items():
            old = self.cache.get(letter)
            if old and old["serial"] == serial:
                result[letter] = old
                continue
            scan = scan_folder(letter, letter + ":\\", True, depth=1)
            names = sorted(os.path.relpath(v[0], letter + ":\\")
                           for v in scan.files.values())
            if os.path.exists(letter + ":\\autorun.inf"):
                names.insert(0, "autorun.inf")
            sig = hashlib.sha256(json.dumps(sorted(
                [k[2:], v[1]] for k, v in scan.files.items())
                + ["autorun.inf" in names]).encode()).hexdigest()[:16]
            result[letter] = {"letter": letter, "name": name,
                              "serial": serial, "risky": names, "sig": sig,
                              "error": scan.error or scan.partial}
        self.cache = result
        return result


# ---------------------------------------------------------- status checks

# One read-only query. No double quotes inside, so it passes safely as an
# argument. Every part can fail on its own without hiding the others.
PS_QUERY = r"""
$ErrorActionPreference='Stop'
$r=@{}
try{$r.av=@(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct|ForEach-Object{@{n=[string]$_.displayName;s=[int]$_.productState}})}catch{$r.av_err=[string]$_}
try{$r.fw=@(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName FirewallProduct|ForEach-Object{@{n=[string]$_.displayName;s=[int]$_.productState}})}catch{$r.fw_err=[string]$_}
try{$m=Get-MpComputerStatus;$r.mp=@{mode=[string]$m.AMRunningMode;on=[bool]$m.AntivirusEnabled;rt=[bool]$m.RealTimeProtectionEnabled;age=[long]$m.AntivirusSignatureAge}}catch{$r.mp_err=[string]$_}
try{$r.fix=@(Get-HotFix|ForEach-Object{try{$d=$_.InstalledOn;if($d){'{0}-{1}-{2}' -f $d.Year,$d.Month,$d.Day}}catch{}})}catch{$r.fix_err=[string]$_}
try{$q=(New-Object -ComObject Microsoft.Update.Session).CreateUpdateSearcher();$n=$q.GetTotalHistoryCount();if($n -gt 300){$n=300};$r.hist=@(if($n -gt 0){$q.QueryHistory(0,$n)|Where-Object{$_.Operation -eq 1 -and $_.ResultCode -eq 2}|ForEach-Object{$d=$_.Date;@{t=[string]$_.Title;d=('{0}-{1}-{2}' -f $d.Year,$d.Month,$d.Day)}}})}catch{$r.hist_err=[string]$_}
ConvertTo-Json -InputObject $r -Compress -Depth 4
"""


def query_windows():
    """Ask Windows for antivirus and update facts -> dict (may be partial)."""
    exe = system_path("WindowsPowerShell", "v1.0", "powershell.exe")
    code, out, err = run_hidden(
        [exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command",
         PS_QUERY.strip().replace("\n", ";")], 120)
    start = out.find("{")
    if start < 0:
        raise RuntimeError("no answer from Windows (code %s) %s"
                           % (code, err.strip()[:200]))
    data = json.loads(out[start:out.rfind("}") + 1])
    for name in ("av_err", "fw_err", "mp_err", "fix_err", "hist_err"):
        if data.get(name):
            log.info("query %s: %s", name, data[name][:200])
    return data


def product_on(p):
    return (p.get("s") or 0) & 0xF000 == 0x1000


def judge_antivirus(data):
    """-> ((state, text) for running, (state, text) for up to date)"""
    products, mp = data.get("av"), data.get("mp")
    if isinstance(products, dict):
        products = [products]
    defender_live = bool(mp and mp.get("on") and mp.get("rt"))
    defender_main = bool(mp and str(mp.get("mode", "")).lower() == "normal")
    age = mp.get("age") if mp else None

    def defender_updates():
        if age is None:
            return UNKNOWN, "Update date could not be read"
        if age > 10000:
            return RISK, "Virus definitions have never been updated"
        if age > SIGNATURE_LIMIT_DAYS:
            return RISK, "Virus definitions are %d days old" % age
        return OK, "Microsoft Defender updated %s" % (
            "today" if age <= 0 else "%d day%s ago" % (age, "s"[:age != 1]))

    if products is None:                       # Security Center not readable
        if defender_live:
            return (OK, "Microsoft Defender is on"), defender_updates()
        text = "Windows Security could not be read"
        return (UNKNOWN, text), (UNKNOWN, text)

    def is_defender(p):
        return "defender" in (p.get("n") or "").lower()

    active = [p for p in products if product_on(p)]
    # Defender can be listed as 'on' while its real-time protection is off.
    if mp and defender_main and not mp.get("rt"):
        active = [p for p in active if not is_defender(p)]
    if not active:
        if defender_live and not products:
            return (OK, "Microsoft Defender is on"), defender_updates()
        states = {(p.get("s") or 0) & 0xF000 for p in products}
        if 0x3000 in states:
            text = "Antivirus subscription has expired"
        elif 0x2000 in states:
            text = "Antivirus is paused"
        elif products:
            text = "%s is off" % (products[0].get("n") or "Antivirus")
        else:
            text = "No antivirus found"
        return (RISK, text), (RISK, "No antivirus is running")
    names = ", ".join(sorted({p.get("n") or "Antivirus" for p in active}))
    running = (OK, "%s is on" % names)
    fresh = [p for p in active if not (p.get("s") or 0) & 0xF0]
    if not fresh:
        return running, (RISK, "%s needs an update" % names)
    if all(is_defender(p) for p in active) and age is not None:
        return running, defender_updates()
    return running, (OK, "%s is current" % (fresh[0].get("n") or "Antivirus"))


# Updates that arrive on their own and say nothing about Windows patches:
# Defender definitions and platform, malware removal tool, Security app.
NOT_PATCHES = re.compile(r"KB(2267602|4052623|890830|5007651)\b", re.I)


def judge_updates(data, today):
    dates = []

    def add(text):
        try:
            d = datetime.date(*[int(x) for x in str(text).split("-")])
        except (ValueError, TypeError):
            return
        if d <= today + datetime.timedelta(days=1):
            dates.append(d)

    for item in data.get("fix") or []:
        add(item)
    for item in data.get("hist") or []:
        title = item.get("t") or ""
        # a KB number excludes drivers and Store apps
        if re.search(r"KB\d{6,}", title) and not NOT_PATCHES.search(title):
            add(item.get("d"))
    if not dates:
        return UNKNOWN, "No update date could be read"
    days = max(0, (today - max(dates)).days)
    when = max(dates).strftime("%d-%m-%Y")
    if days > UPDATE_LIMIT_DAYS:
        return RISK, "Last update %d days ago (%s)" % (days, when)
    return OK, "Last update %s" % when


FW_BASE = (r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters"
           r"\FirewallPolicy")
FW_POLICY = r"SOFTWARE\Policies\Microsoft\WindowsFirewall"
FW_PROFILES = [("Domain", "DomainProfile", "DomainProfile"),
               ("Private", "StandardProfile", "StandardProfile"),
               ("Public", "PublicProfile", "PublicProfile")]


def judge_firewall(profiles, service, products):
    """profiles: {name: 1/0/None}; service: True/False/None."""
    other = [p.get("n") or "Other firewall" for p in products or []
             if product_on(p)]
    off = [n for n, v in profiles.items() if v == 0]
    if (off or service is False) and other:
        return OK, "Managed by %s" % other[0]
    if service is False:
        return RISK, "The Windows firewall service is stopped"
    if off:
        return RISK, "Off for: %s networks" % ", ".join(off)
    if None in profiles.values() or service is None:
        return UNKNOWN, "Firewall setting could not be read"
    return OK, "On for all networks"


def check_firewall(data):
    profiles = {}
    for name, key, policy_key in FW_PROFILES:
        value = reg_read(winreg.HKEY_LOCAL_MACHINE,
                         FW_POLICY + "\\" + policy_key, "EnableFirewall")
        if value is None:
            value = reg_read(winreg.HKEY_LOCAL_MACHINE, FW_BASE + "\\" + key,
                             "EnableFirewall")
        profiles[name] = value
    return judge_firewall(profiles, service_running("mpssvc"),
                          data.get("fw"))


def check_rdp():
    value = reg_read(winreg.HKEY_LOCAL_MACHINE,
                     r"SOFTWARE\Policies\Microsoft\Windows NT"
                     r"\Terminal Services", "fDenyTSConnections")
    if value is None:
        value = reg_read(winreg.HKEY_LOCAL_MACHINE,
                         r"SYSTEM\CurrentControlSet\Control\Terminal Server",
                         "fDenyTSConnections")
    if value is None:
        return UNKNOWN, "Setting could not be read"
    if value == 0:
        return RISK, "On - others can log in over the network"
    return OK, "Off"


def check_uac():
    path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System"
    lua = reg_read(winreg.HKEY_LOCAL_MACHINE, path, "EnableLUA")
    ask = reg_read(winreg.HKEY_LOCAL_MACHINE, path,
                   "ConsentPromptBehaviorAdmin")
    if lua is None:
        return UNKNOWN, "Setting could not be read"
    if lua == 0:
        return RISK, "Off - programs can change the PC silently"
    if ask == 0:
        return RISK, "Set to 'Never notify'"
    return OK, "On"


def check_cards():
    """Read all six status cards -> {id: (state, text)}"""
    try:
        data = query_windows()
    except Exception as exc:
        log.warning("Windows query failed: %s", exc)
        data = {}

    def guard(fn, *args):
        try:
            return fn(*args)
        except Exception as exc:
            log.warning("%s failed: %s", fn.__name__, exc)
            return UNKNOWN, "Could not be read"

    try:
        av_on, av_new = judge_antivirus(data)
    except Exception as exc:
        log.warning("antivirus check failed: %s", exc)
        av_on = av_new = (UNKNOWN, "Could not be read")
    if uptime_seconds() < STARTUP_GRACE_SECONDS:
        late = (UNKNOWN, "Windows is still starting")
        av_on = late if av_on[0] == RISK else av_on
        av_new = late if av_new[0] == RISK else av_new
    return {
        "firewall": guard(check_firewall, data),
        "av_on": av_on, "av_new": av_new,
        "updates": guard(judge_updates, data, datetime.date.today()),
        "rdp": guard(check_rdp), "uac": guard(check_uac),
    }


# --------------------------------------------- auto-start and hosts file

def scan_autostart():
    """-> ({id: (command, place)}, [places that could not be read])"""
    items, failed = {}, []
    cv = r"Software\Microsoft\Windows\CurrentVersion"
    w64, w32 = winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY
    places = []
    for sub in ("Run", "RunOnce"):
        places += [
            ("This user " + sub, winreg.HKEY_CURRENT_USER, sub, w64),
            ("All users " + sub, winreg.HKEY_LOCAL_MACHINE, sub, w64),
            ("All users " + sub + " (32-bit)", winreg.HKEY_LOCAL_MACHINE,
             sub, w32)]
    for place, root, sub, view in places:
        try:
            with winreg.OpenKey(root, cv + "\\" + sub, 0,
                                winreg.KEY_READ | view) as key:
                for i in range(winreg.QueryInfoKey(key)[1]):
                    name, value, _ = winreg.EnumValue(key, i)
                    items["%s|%s" % (place, name)] = (str(value), place)
        except FileNotFoundError:
            pass                                  # key absent = nothing there
        except OSError as exc:
            log.warning("auto-start %s: %s", place, exc)
            failed.append(place)
    tail = r"Microsoft\Windows\Start Menu\Programs\Startup"
    for place, base in (("Startup folder (this user)", "APPDATA"),
                        ("Startup folder (all users)", "PROGRAMDATA")):
        folder = os.path.join(os.environ.get(base, ""), tail)
        try:
            with os.scandir(folder) as entries:
                for e in entries:
                    if e.name.lower() == "desktop.ini":
                        continue
                    st = e.stat(follow_symlinks=False)
                    items["%s|%s" % (place, e.name)] = (
                        "%s [%d:%d]" % (e.path, st.st_size,
                                        int(st.st_mtime)), place)
        except FileNotFoundError:
            pass
        except OSError as exc:
            log.warning("auto-start %s: %s", place, exc)
            failed.append(place)
    return items, failed


def read_hosts():
    """-> text of the hosts file ('' when there is none)"""
    folder = reg_read(winreg.HKEY_LOCAL_MACHINE,
                      r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters",
                      "DataBasePath")
    folder = (os.path.expandvars(folder) if folder
              else system_path("drivers", "etc"))
    try:
        with open(os.path.join(folder, "hosts"), "rb") as f:
            return f.read(1024 * 1024).decode("utf-8", "replace")
    except FileNotFoundError:
        return ""


# ----------------------------------------------------------------- engine

class Engine:
    """Decides what is new, unresolved, resolved or accepted.

    No windows and no Windows calls here. All methods run in the GUI thread.
    Each 'process' method returns the warnings that must be shown now.
    """
    def __init__(self, path, clock=time.time):
        self.path, self.clock = path, clock
        self.cards = {k: (None, "Checking...") for k, _ in CARDS}
        self.fails = {}                  # check -> failed reads in a row
        self.fast_done = self.slow_done = None
        self.save_failed = False
        self.note = None
        self.dirty = False
        self.s = self._load()

    # -- storage
    def _load(self):
        fresh = {"version": 1, "files": {}, "folders": [], "autostart": None,
                 "hosts": None, "usb": {}, "warnings": {}, "history": [],
                 "tip": 0, "last_tip": self.clock(), "asked": False,
                 "own_cmd": None}
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("not a settings file")
            for key, value in fresh.items():
                if key in data and value is not None \
                        and not isinstance(data[key], type(value)) \
                        and not isinstance(value, (int, float)):
                    raise ValueError("bad field " + key)
            fresh.update(data)
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            log.error("settings file unreadable: %s", exc)
            self.note = ("Cyber Guard's saved settings were damaged, so it "
                         "started afresh. Items already on this PC are now "
                         "treated as known.")
            try:
                os.replace(self.path, self.path + ".damaged")
            except OSError:
                pass
        return fresh

    def save(self):
        if not self.dirty:
            return
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.s, f, ensure_ascii=True, indent=0)
            os.replace(tmp, self.path)
            self.dirty = self.save_failed = False
        except OSError as exc:
            if not self.save_failed:
                log.error("cannot save settings: %s", exc)
            self.save_failed = True

    # -- warnings
    @property
    def warnings(self):
        return self.s["warnings"]

    def add_history(self, key, title, detail, status):
        self.s["history"].insert(0, {"time": self.clock(), "key": key,
                                     "title": title, "detail": detail,
                                     "status": status})
        del self.s["history"][HISTORY_LIMIT:]
        self.dirty = True

    def _status(self, key, status):
        for h in self.s["history"]:
            if h["key"] == key and h["status"] == "Active":
                h["status"] = status
        self.dirty = True

    def raise_(self, key, title, detail, sig="", accept=False):
        """New warning -> [warning]; one already active -> []."""
        old = self.warnings.get(key)
        if old:
            if (old["detail"], old["sig"]) != (detail, sig):
                old.update(detail=detail, sig=sig)
                for h in self.s["history"]:
                    if h["key"] == key and h["status"] == "Active":
                        h["detail"] = detail
                self.dirty = True
            return []
        w = {"key": key, "title": title, "detail": detail, "sig": sig,
             "accept": accept, "since": self.clock(), "alerted": self.clock()}
        self.warnings[key] = w
        self.add_history(key, title, detail, "Active")
        log.warning("WARNING %s | %s", title, detail)
        return [w]

    def resolve(self, key, status="Resolved"):
        w = self.warnings.pop(key, None)
        if w:
            self._status(key, status)
            log.info("%s: %s | %s", status, w["title"], w["detail"])

    def unreadable(self, check, title, detail):
        """Warn on the second failed read in a row, not on a single hiccup."""
        self.fails[check] = self.fails.get(check, 0) + 1
        if self.fails[check] >= 2:
            return self.raise_("unread:" + check, title, detail)
        return []

    def readable(self, check):
        self.fails.pop(check, None)
        self.resolve("unread:" + check)

    def due_repeats(self):
        now, due = self.clock(), []
        for w in self.warnings.values():
            if now - w["alerted"] >= REPEAT_SECONDS or w["alerted"] > now + 60:
                w["alerted"] = now
                due.append(w)
                self.dirty = True
        return due

    def accept(self, key):
        """The user checked this item: stop warning unless it changes."""
        w = self.warnings.get(key)
        if not w or not w["accept"]:
            return False
        kind, _, name = key.partition(":")
        if kind == "file":
            self.s["files"][name] = w["sig"]
        elif kind == "usb":
            self.s["usb"][name] = w["sig"]
        elif kind == "auto":
            self.s["autostart"][name] = w["sig"]
        elif kind == "hosts":
            self.s["hosts"] = w["sig"]
        self.resolve(key, "Checked by you")
        return True

    # -- scan results
    def process_files(self, scans):
        alerts = []
        for scan in scans:
            check = "folder " + scan.label
            if scan.error or scan.partial:
                alerts += self.unreadable(
                    check, "Check could not be read: %s" % scan.label,
                    "%s: %s" % (scan.label, scan.error or scan.partial))
                if scan.error:
                    continue
            else:
                self.readable(check)
            known = self.s["files"]
            root = os.path.normcase(scan.root).rstrip("\\/") + os.sep
            if root not in self.s["folders"]:
                self.s["folders"].append(root)
                for key, (_, sig, _) in scan.files.items():
                    known[key] = sig
                if scan.files:
                    self.add_history(
                        "", "Risky-type files already in %s: %d"
                        % (scan.label, len(scan.files)),
                        "They were there before Cyber Guard started watching, "
                        "so no alarm was given. Only new ones will be "
                        "reported.", "Note")
                self.dirty = True
                continue
            for key, (path, sig, reason) in scan.files.items():
                if known.get(key) != sig:
                    alerts += self.raise_(
                        "file:" + key,
                        "Risky new file in %s" % scan.label,
                        "%s\n%s" % (path, reason), sig, True)
                else:
                    self.resolve("file:" + key)
            if not scan.partial:
                for key in [k for k in known if k.startswith(root)
                            and k not in scan.files]:
                    del known[key]
                    self.dirty = True
                for key in [k for k in self.warnings
                            if k.startswith("file:" + root)
                            and k[5:] not in scan.files]:
                    self.resolve(key, "File gone")
        return alerts

    def process_usb(self, drives):
        alerts, present = [], set()
        if drives is None:
            return self.unreadable("usb", "Check could not be read: USB drives",
                                   "The list of drives could not be read.")
        self.readable("usb")
        for d in drives.values():
            key = "usb:" + d["serial"]
            present.add(key)
            if self.s["usb"].get(d["serial"]) == d["sig"]:
                continue
            text = "Drive %s: %s. Scan it with your antivirus before opening " \
                   "any file." % (d["letter"], d["name"] or "(no name)")
            if d["risky"]:
                more = len(d["risky"]) - 3
                text += "\nRisky files on it: " + ", ".join(d["risky"][:3])
                text += " and %d more" % more if more > 0 else ""
            if d["error"]:
                text += "\nIts files could not all be read: %s" % d["error"]
            alerts += self.raise_(key, "USB drive connected", text, d["sig"],
                                  True)
        for key in [k for k in self.warnings
                    if k.startswith("usb:") and k not in present]:
            self.resolve(key, "Drive removed")
        return alerts

    def process_cards(self, cards):
        alerts, names = [], dict(CARDS)
        for cid, (state, text) in cards.items():
            if self.cards.get(cid) != (state, text):
                log.info("status %s: %s - %s", names[cid], state, text)
            self.cards[cid] = (state, text)
            if state == UNKNOWN:
                alerts += self.unreadable(
                    cid, "Check could not be read: %s" % names[cid], text)
                continue
            self.readable(cid)
            if state == RISK:
                alerts += self.raise_("card:" + cid, "%s: AT RISK" % names[cid],
                                      "%s\n%s" % (text, CARD_ADVICE[cid]))
            else:
                self.resolve("card:" + cid)
        return alerts

    def process_autostart(self, items, failed, own_cmd=None):
        alerts = []
        if items is None:
            return self.unreadable("autostart", "Check could not be read: "
                                   "auto-start programs", "Could not be read.")
        if failed:
            alerts += self.unreadable(
                "autostart", "Check could not be read: auto-start programs",
                "Not readable: " + ", ".join(failed))
        else:
            self.readable("autostart")
        mine = {own_cmd, self.s["own_cmd"]} - {None}
        own_id = "This user Run|" + RUN_VALUE
        items = {k: v for k, v in items.items()
                 if not (k == own_id and v[0] in mine)}
        if self.s["autostart"] is None:
            if failed:
                return alerts            # wait for one complete reading
            self.s["autostart"] = {k: v[0] for k, v in items.items()}
            self.dirty = True
            return alerts
        known = self.s["autostart"]
        for key, (cmd, place) in items.items():
            if known.get(key) == cmd:
                self.resolve("auto:" + key)
                continue
            title = ("Auto-start program changed" if key in known
                     else "New auto-start program")
            shown = re.sub(r" \[\d+:\d+\]$", "", cmd)
            alerts += self.raise_("auto:" + key, title, "%s\n%s\nPlace: %s" % (
                key.partition("|")[2] or "(default)", shown, place), cmd, True)
        gone = lambda k: k not in items and k.partition("|")[0] not in failed
        for key in [k for k in known if gone(k)]:
            del known[key]
            self.dirty = True
        for key in [k for k in self.warnings
                    if k.startswith("auto:") and gone(k[5:])]:
            self.resolve(key, "Entry removed")
        return alerts

    def process_hosts(self, text):
        if text is None:
            return self.unreadable("hosts", "Check could not be read: hosts "
                                   "file", "The hosts file could not be read.")
        self.readable("hosts")
        if self.s["hosts"] is None:
            self.s["hosts"] = text
            self.dirty = True
        elif text != self.s["hosts"]:
            old = self.s["hosts"].splitlines()
            new = [l.strip() for l in text.splitlines()
                   if l.strip() and l not in old]
            shown = ("New lines: " + " | ".join(new[:3])[:220] if new
                     else "Lines were removed.")
            return self.raise_(
                "hosts:", "Hosts file changed",
                "This file can redirect websites, such as your bank, to a "
                "fake page.\n" + shown, text, True)
        else:
            self.resolve("hosts:")
        return []

    # -- overall state
    def banner(self):
        """-> (colour name, headline, explanation)"""
        risks = [w for k, w in self.warnings.items()
                 if not k.startswith("unread:")]
        if risks:
            n = len(risks)
            return ("red", "Risk found",
                    "%d warning%s need%s your attention. See the list below."
                    % (n, "s"[:n != 1], "s"[:n == 1]))
        now = self.clock()
        if self.fast_done is None or self.slow_done is None:
            return "grey", "Checking your PC", "The first scan is running."
        if any(state == UNKNOWN for state, _ in self.cards.values()) \
                or self.fails or self.save_failed:
            return ("amber", "A check failed",
                    "Something could not be read, so this PC cannot be called "
                    "safe. Click Scan now to try again.")
        if now - self.slow_done > 3 * SLOW_SECONDS \
                or now - self.fast_done > 180:
            return ("amber", "Checks are late",
                    "The last scan is old. Click Scan now.")
        return "green", "No risks found", ("All checks passed. Keep following "
                                           "the safety tips.")


# ----------------------------------------------------------- Auto-protect

def is_frozen():
    return bool(getattr(sys, "frozen", False))


def is_store_python():
    return not is_frozen() and "\\windowsapps\\" in (
        sys.executable + "|" + sys.base_prefix + "\\").lower()


def own_program():
    """-> (program, arguments) that start this app hidden."""
    if is_frozen():
        return os.path.abspath(sys.executable), "--background"
    exe = sys.executable
    windowed = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if os.path.exists(windowed):
        exe = windowed
    return exe, '"%s" --background' % os.path.abspath(__file__)


def own_command():
    return '"%s" %s' % own_program()


def user_name():
    size = ctypes.c_ulong(256)
    buf = ctypes.create_unicode_buffer(256)
    try:
        if ctypes.windll.secur32.GetUserNameExW(2, buf, ctypes.byref(size)) \
                and buf.value:
            return buf.value
    except (AttributeError, OSError):
        pass
    return "%s\\%s" % (os.environ.get("USERDOMAIN", "."),
                       os.environ.get("USERNAME", ""))


def task_name():
    # tasks are shared by all users of a PC, so include the user name
    return "CyberGuard AutoProtect " + re.sub(
        r"[^\w.-]", "_", user_name().split("\\")[-1])


def task_xml(program, arguments, user, start):
    """A 5-minute repeating task: no admin rights, also on battery."""
    return """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Reopens Cyber Guard if it was closed. Turn Auto-protect off in Cyber Guard to remove this task.</Description>
  </RegistrationInfo>
  <Triggers>
    <TimeTrigger>
      <Repetition>
        <Interval>PT5M</Interval>
        <StopAtDurationEnd>false</StopAtDurationEnd>
      </Repetition>
      <StartBoundary>%s</StartBoundary>
      <Enabled>true</Enabled>
    </TimeTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>%s</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>5</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>%s</Command>
      <Arguments>%s</Arguments>
    </Exec>
  </Actions>
</Task>
""" % (escape(start), escape(user), escape('"%s"' % program),
       escape(arguments))


class AutoProtect:
    """Adds and removes the two things Auto-protect needs."""
    def __init__(self, folder):
        self.folder = folder
        self.schtasks = system_path("schtasks.exe")

    def _tasks(self, *args):
        return run_hidden([self.schtasks] + list(args), 30)

    def run_entry(self):
        return reg_read(winreg.HKEY_CURRENT_USER, RUN_KEY, RUN_VALUE)

    def task_exists(self):
        return self._tasks("/Query", "/TN", task_name())[0] == 0

    def status(self):
        """'on', 'off' or 'partial'"""
        entry, task = self.run_entry(), self.task_exists()
        if entry is None and not task:
            return "off"
        return "on" if entry == own_command() and task else "partial"

    def turn_on(self):
        """-> None, or a message saying what went wrong (nothing is left)."""
        command = own_command()
        if len(command) > 260:
            return ("The folder path is too long for Windows start-up. Move "
                    "Cyber Guard to a short folder such as C:\\CyberGuard.")
        xml_path = os.path.join(self.folder, "task.xml")
        problem = None
        try:
            program, arguments = own_program()
            start = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
            with open(xml_path, "w", encoding="utf-16") as f:
                f.write(task_xml(program, arguments, user_name(), start))
            code, out, err = self._tasks("/Create", "/TN", task_name(),
                                         "/XML", xml_path, "/F")
            if code != 0:
                problem = ("Windows did not accept the scheduled task.\n"
                           + (err or out).strip()[:300])
            else:
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                                      RUN_KEY) as key:
                    winreg.SetValueEx(key, RUN_VALUE, 0, winreg.REG_SZ,
                                      command)
                if self.status() != "on":
                    problem = "Windows did not keep the new entries."
        except (OSError, subprocess.SubprocessError) as exc:
            problem = "Windows refused the change: %s" % exc
        finally:
            try:
                os.remove(xml_path)
            except OSError:
                pass
        if problem:
            left = self.turn_off()
            return problem + ("\n" + left if left else "")
        return None

    def turn_off(self):
        """Remove everything turn_on added -> None or what is left."""
        left = []
        # Windows itself may note the Run entry in the second key.
        for path in (RUN_KEY, APPROVED_KEY):
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0,
                                    winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, RUN_VALUE)
            except FileNotFoundError:
                pass
            except OSError as exc:
                left.append("start-up entry (%s)" % exc)
        try:
            if self.task_exists():
                _, out, err = self._tasks("/Delete", "/TN", task_name(), "/F")
                if self.task_exists():
                    left.append("scheduled task '%s' (%s)" % (
                        task_name(), (err or out).strip()[:200]))
        except (OSError, subprocess.SubprocessError) as exc:
            left.append("scheduled task (%s)" % exc)
        return "Could not remove: " + "; ".join(left) if left else None


# ---------------------------------------------------- one copy only

class SingleCopy:
    """A named mutex allows one copy; a named event asks it to show itself."""
    MUTEX, EVENT = "Local\\CyberGuard_Running", "Local\\CyberGuard_Show"

    def __init__(self):
        k = self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        for fn in (k.CreateMutexW, k.CreateEventW, k.OpenEventW):
            fn.restype = ctypes.c_void_p
        k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                   ctypes.c_wchar_p]
        k.CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_wchar_p]
        k.OpenEventW.argtypes = [ctypes.c_uint32, ctypes.c_int,
                                 ctypes.c_wchar_p]
        k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        k.SetEvent.argtypes = k.CloseHandle.argtypes = [ctypes.c_void_p]
        ctypes.set_last_error(0)
        self.mutex = k.CreateMutexW(None, 0, self.MUTEX)
        error = ctypes.get_last_error()
        # 183 already exists; 5 = exists but belongs to an administrator copy
        self.first = bool(self.mutex) and error != 183
        self.event = (k.CreateEventW(None, 0, 0, self.EVENT)
                      if self.first else None)
        if not self.first:
            self.close()

    def ask_other_to_show(self):
        """-> True if the running copy received the request."""
        event = self.k.OpenEventW(2, 0, self.EVENT)
        if not event:
            return False
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
        done = bool(self.k.SetEvent(event))
        self.k.CloseHandle(event)
        return done

    def wait(self, callback):
        def loop():
            while self.k.WaitForSingleObject(self.event, 0xFFFFFFFF) == 0:
                callback()
        threading.Thread(target=loop, daemon=True).start()

    def close(self):
        if self.mutex:
            self.k.CloseHandle(self.mutex)
            self.mutex = None


# ------------------------------------------------------------------ siren

def write_siren(path):
    """Two-tone ambulance siren, 1.2 seconds, repeats without a click."""
    rate, frames = 22050, bytearray()
    for tone in (960, 720):                     # whole cycles in 0.6 seconds
        for i in range(int(rate * 0.6)):
            a = 2 * math.pi * tone * i / rate
            v = 0.72 * math.sin(a) + 0.2 * math.sin(3 * a)
            frames += struct.pack("<h", int(32000 * v))
    tmp = path + ".tmp"
    with wave.open(tmp, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    os.replace(tmp, path)


class Siren:
    def __init__(self, folder):
        self.path = os.path.join(folder, "siren.wav")

    def start(self):
        """-> True if Windows accepted the sound."""
        try:
            if not os.path.exists(self.path):
                write_siren(self.path)
            winsound.PlaySound(self.path, winsound.SND_FILENAME
                               | winsound.SND_ASYNC | winsound.SND_LOOP
                               | winsound.SND_NODEFAULT)
            return True
        except (RuntimeError, OSError) as exc:
            log.error("siren could not play: %s", exc)
            try:
                winsound.MessageBeep(winsound.MB_ICONHAND)
            except RuntimeError:
                pass
            return False

    def stop(self):
        try:
            winsound.PlaySound(None, 0)
        except RuntimeError:
            pass


# ------------------------------------------------------------------- icon

def icon_png(size=64):
    """Blue shield with a white tick, drawn in code."""
    def inside(x, y):                                  # 0..1 coordinates
        if not 0.06 <= y <= 0.96:
            return False
        half = 0.40 if y < 0.50 else 0.40 * math.sqrt(
            max(0.0, 1 - ((y - 0.50) / 0.46) ** 2))
        return abs(x - 0.5) <= half

    def near(x, y, x1, y1, x2, y2):
        t = ((x - x1) * (x2 - x1) + (y - y1) * (y2 - y1)) / (
            (x2 - x1) ** 2 + (y2 - y1) ** 2)
        t = min(1, max(0, t))
        return math.hypot(x - x1 - t * (x2 - x1),
                          y - y1 - t * (y2 - y1)) < 0.055

    raw = bytearray()
    for py in range(size):
        raw.append(0)
        for px in range(size):
            hit = tick = 0
            for sy in (0.17, 0.5, 0.83):
                for sx in (0.17, 0.5, 0.83):
                    x, y = (px + sx) / size, (py + sy) / size
                    if inside(x, y):
                        hit += 1
                        tick += (near(x, y, .30, .48, .45, .63)
                                 or near(x, y, .45, .63, .71, .34))
            t = tick / hit if hit else 0
            raw += bytes([int(c + (255 - c) * t) for c in (37, 99, 235)]
                         + [255 * hit // 9])

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data)))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6,
                                         0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def write_ico(path):
    images = [(s, icon_png(s)) for s in (16, 32, 48, 256)]
    head = struct.pack("<HHH", 0, 1, len(images))
    offset, body = 6 + 16 * len(images), b""
    for size, png in images:
        head += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32,
                            len(png), offset + len(body))
        body += png
    with open(path, "wb") as f:
        f.write(head + body)


# ------------------------------------------------------------------ window

BG, PANEL, LINE = "#0b1220", "#141e31", "#24324d"
TEXT, MUTED = "#e8eef8", "#9fb0c9"
GREEN, RED, AMBER, BLUE, GREY = ("#15803d", "#c81e1e", "#b45309", "#1d4ed8",
                                 "#334155")
BANNER = {"green": GREEN, "red": RED, "amber": AMBER, "grey": GREY}
STATE_COLOUR = {OK: "#4ade80", RISK: "#f87171", UNKNOWN: "#fbbf24",
                None: MUTED}
FONT = "Segoe UI"


def work_area(root):
    """Screen area without the taskbar -> (left, top, right, bottom)"""
    rect = (ctypes.c_long * 4)()
    try:
        if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, rect, 0) \
                and rect[2] > rect[0]:
            return tuple(rect)
    except (AttributeError, OSError):
        pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight() - 48


class App:
    def __init__(self, folder, background, copy):
        self.folder, self.copy = folder, copy
        self.engine = Engine(os.path.join(folder, "settings.json"))
        self.siren = Siren(folder)
        self.auto = AutoProtect(folder)
        self.auto_state = None
        self.auto_busy = False
        self.queue = queue.Queue()
        self.fast_event, self.slow_event = threading.Event(), threading.Event()
        self.stopping = False
        self.siren_job = self.tip_job = None
        self.red = self.blue = None               # pop-up windows
        self.red_items = {}
        self.sound_failed = False
        self.started = time.time()
        self.rows = {}
        self.last_fast = {}

        self.root = root = tk.Tk()
        root.withdraw()
        root.title(APP)
        root.configure(bg=BG)
        root.report_callback_exception = self.on_error
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
        self.icon = tk.PhotoImage(data=icon_png(64))
        root.iconphoto(True, self.icon)
        self.build()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.show_tip_text()
        if self.engine.note:
            self.engine.add_history("", "Settings started afresh",
                                    self.engine.note, "Note")
        self.refresh()
        if not background:
            self.show()

        copy.wait(lambda: self.queue.put(("show", None)))
        for target in (self.fast_loop, self.slow_loop):
            threading.Thread(target=target, daemon=True).start()
        self.work(self.auto.status, self.set_auto_state)
        root.after(100, self.pump)
        root.after(1000, self.tick)
        if not background and not self.engine.s["asked"]:
            root.after(1500, self.first_question)

    def px(self, n):
        return int(round(n * self.scale))

    # -- layout
    def label(self, parent, text="", size=10, weight="normal", fg=TEXT,
              bg=None, **kw):
        return tk.Label(parent, text=text, font=(FONT, size, weight), fg=fg,
                        bg=bg or parent["bg"], anchor="w", justify="left",
                        **kw)

    def button(self, parent, text, command, bg=LINE, **kw):
        b = tk.Button(parent, text=text, command=command, bg=bg, fg="#ffffff",
                      activebackground=BLUE, activeforeground="#ffffff",
                      disabledforeground="#7c8aa3", relief="flat", bd=0,
                      font=(FONT, 10, "bold"), cursor="hand2",
                      padx=self.px(12), pady=self.px(6),
                      highlightthickness=self.px(2), highlightbackground=BG,
                      highlightcolor="#93c5fd", **kw)
        return b

    def build(self):
        px, root = self.px, self.root
        main = tk.Frame(root, bg=BG, padx=px(18), pady=px(12))
        main.pack(fill="both", expand=True)

        # The button row is packed first, at the bottom, so that it stays
        # visible on small screens.
        row = tk.Frame(main, bg=BG)
        row.pack(side="bottom", fill="x", pady=(px(10), 0))
        self.b_scan = self.button(row, "Scan now", self.scan_now, BLUE)
        self.b_auto = self.button(row, "Auto-protect: ...", self.toggle_auto)
        for b in (self.b_scan,
                  self.button(row, "Next tip", self.next_tip),
                  self.button(row, "Test alert", self.test_alert),
                  self.button(row, "Stop siren", self.stop_siren),
                  self.b_auto):
            b.pack(side="left", padx=(0, px(6)))
        self.button(row, "Exit", self.on_exit).pack(side="right")

        head = tk.Frame(main, bg=BG)
        head.pack(fill="x")
        self.small_icon = self.icon.subsample(2)
        tk.Label(head, image=self.small_icon, bg=BG).pack(side="left")
        self.label(head, APP, 18, "bold").pack(side="left", padx=px(10))
        self.l_scan = self.label(head, "Last scan: not yet", 10, fg=MUTED)
        self.l_scan.pack(side="right")

        self.banner = tk.Frame(main, bg=GREY, padx=px(18), pady=px(10))
        self.banner.pack(fill="x", pady=(px(10), px(10)))
        self.l_head = self.label(self.banner, "", 18, "bold", "#ffffff")
        self.l_head.pack(fill="x")
        self.l_sub = self.label(self.banner, "", 10, fg="#ffffff")
        self.l_sub.pack(fill="x")

        grid = tk.Frame(main, bg=BG)
        grid.pack(fill="x")
        self.card = {}
        for i, (cid, name) in enumerate(CARDS):
            grid.columnconfigure(i % 3, weight=1, uniform="card")
            outer = tk.Frame(grid, bg=PANEL)
            outer.grid(row=i // 3, column=i % 3, sticky="nsew",
                       padx=(0 if i % 3 == 0 else px(8), 0),
                       pady=(0 if i < 3 else px(8), 0))
            strip = tk.Frame(outer, bg=MUTED, width=px(5))
            strip.pack(side="left", fill="y")
            box = tk.Frame(outer, bg=PANEL, padx=px(12), pady=px(7))
            box.pack(side="left", fill="both", expand=True)
            top = tk.Frame(box, bg=PANEL)
            top.pack(fill="x")
            self.label(top, name, 10, "bold").pack(side="left")
            state = self.label(top, "", 10, "bold")
            state.pack(side="right")
            info = self.label(box, "", 9, fg=MUTED)
            info.pack(fill="x")
            info.bind("<Configure>", lambda e: e.widget.configure(
                wraplength=max(50, e.width - 4)))
            self.card[cid] = (strip, state, info)

        tip = tk.Frame(main, bg=PANEL, padx=px(14), pady=px(8))
        tip.pack(fill="x", pady=(px(10), px(10)))
        self.l_tip = self.label(tip, "", 11, "bold", "#93c5fd")
        self.l_tip.pack(fill="x")
        self.l_tip2 = self.label(tip, "", 10)
        self.l_tip2.pack(fill="x")
        self.l_tip2.bind("<Configure>", lambda e: e.widget.configure(
            wraplength=max(50, e.width - 4)))

        bar = tk.Frame(main, bg=BG)
        bar.pack(fill="x")
        self.label(bar, "Recent warnings", 11, "bold").pack(side="left")
        self.b_ok = self.button(bar, "I checked this, stop reminding",
                                self.accept_selected)
        self.b_ok.configure(font=(FONT, 9), pady=px(2), state="disabled")
        self.b_ok.pack(side="right")

        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("CG.Treeview", background=PANEL, foreground=TEXT,
                        fieldbackground=PANEL, borderwidth=0,
                        bordercolor=LINE, lightcolor=LINE, darkcolor=LINE,
                        font=(FONT, 9), rowheight=px(24))
        style.configure("CG.Treeview.Heading", background=LINE,
                        foreground=TEXT, relief="flat", font=(FONT, 9, "bold"))
        style.map("CG.Treeview", background=[("selected", BLUE)],
                  foreground=[("selected", "#ffffff")])
        style.map("CG.Treeview.Heading", background=[("active", LINE)])
        style.configure("CG.Vertical.TScrollbar", background=LINE,
                        troughcolor=PANEL, bordercolor=PANEL,
                        arrowcolor=TEXT, lightcolor=LINE, darkcolor=LINE)
        style.map("CG.Vertical.TScrollbar",
                  background=[("disabled", PANEL)],
                  arrowcolor=[("disabled", LINE)])
        box = tk.Frame(main, bg=PANEL)
        box.pack(fill="both", expand=True, pady=(px(4), 0))
        self.tree = ttk.Treeview(box, style="CG.Treeview", show="headings",
                                 height=5, columns=("t", "w", "d", "s"))
        for col, text, width, grow in (("t", "Time", 125, False),
                                       ("w", "Warning", 250, False),
                                       ("d", "Details", 380, True),
                                       ("s", "Status", 110, False)):
            self.tree.heading(col, text=text, anchor="w")
            self.tree.column(col, width=px(width), stretch=grow, anchor="w")
        scroll = ttk.Scrollbar(box, command=self.tree.yview,
                               style="CG.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.tag_configure("Active", foreground="#fca5a5")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.update_ok_button())
        self.tree.bind("<Double-1>", self.show_details)
        self.tree.bind("<Return>", self.show_details)

        l, t, r, b = work_area(root)
        w, h = min(px(960), r - l), min(px(690), b - t - px(32))
        root.geometry("%dx%d+%d+%d" % (w, h, l + (r - l - w) // 2,
                                       t + max(0, (b - t - px(32) - h) // 2)))
        root.minsize(min(px(820), w), min(px(560), h))

    # -- keeping the screen current
    def refresh(self):
        e = self.engine
        colour, head, sub = e.banner()
        bg = BANNER[colour]
        for w in (self.banner, self.l_head, self.l_sub):
            w.configure(bg=bg)
        self.l_head.configure(text=head)
        self.l_sub.configure(text=sub)
        for cid, (strip, state, info) in self.card.items():
            value, text = e.cards[cid]
            strip.configure(bg=STATE_COLOUR[value])
            state.configure(text=value or "...", fg=STATE_COLOUR[value])
            info.configure(text=text)
        done = [t for t in (e.fast_done, e.slow_done) if t]
        if done:
            self.l_scan.configure(text="Last scan: " + time.strftime(
                "%d-%m-%Y %H:%M:%S", time.localtime(max(done))))
        rows = [(time.strftime("%d-%m-%Y %H:%M", time.localtime(h["time"])),
                 h["title"], h["detail"].replace("\n", "  |  "), h["status"])
                for h in e.s["history"]]
        if rows != self.rows:
            picked = {self.shown[i]["key"] for i in map(
                int, self.tree.selection())} if self.rows else set()
            self.rows, self.shown = rows, list(e.s["history"])
            self.tree.delete(*self.tree.get_children())
            keep = []
            for i, row in enumerate(rows):
                self.tree.insert("", "end", iid=str(i), values=row,
                                 tags=(row[3],))
                if self.shown[i]["key"] in picked and row[3] == "Active":
                    keep.append(str(i))
            self.tree.selection_set(keep)
        self.update_ok_button()
        # a pop-up whose problem has gone closes itself
        if self.red_items:
            gone = [k for k in self.red_items
                    if k != "test" and k not in e.warnings]
            for k in gone:
                del self.red_items[k]
            if gone:
                self.draw_red() if self.red_items else self.close_red()
        e.save()

    def selected_keys(self):
        keys = {self.shown[int(i)]["key"] for i in self.tree.selection()}
        return [k for k in keys if k in self.engine.warnings
                and self.engine.warnings[k]["accept"]]

    def update_ok_button(self):
        on = bool(self.rows) and bool(self.selected_keys())
        self.b_ok.configure(state="normal" if on else "disabled")

    def accept_selected(self):
        for key in self.selected_keys():
            self.engine.accept(key)
        self.refresh()

    def show_details(self, _event=None):
        picked = self.tree.selection()
        if picked:
            h = self.shown[int(picked[0])]
            messagebox.showinfo(h["title"], "%s\n\nStatus: %s" % (
                h["detail"], h["status"]), parent=self.root)

    def show(self):
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(300, lambda: self.root.attributes("-topmost", False))

    def on_error(self, *exc):
        log.error("window error:\n%s",
                  "".join(traceback.format_exception(*exc)))

    # -- scanning (worker threads only read; the GUI thread decides)
    def fast_loop(self):
        usb = UsbWatcher()
        while not self.stopping:
            try:
                folders = scan_watched_folders()
            except Exception as exc:
                log.exception("folder scan failed")
                folders = []
                for label in ("Downloads", "Desktop"):
                    f = FolderScan(label, "")
                    f.error = str(exc)
                    folders.append(f)
            try:
                drives = usb.scan()
            except Exception:
                log.exception("USB scan failed")
                drives = None
            self.queue.put(("fast", (folders, drives)))
            self.fast_event.wait(FAST_SECONDS)
            self.fast_event.clear()

    def slow_loop(self):
        while not self.stopping:
            def attempt(fn, default):
                try:
                    return fn()
                except Exception:
                    log.exception("%s failed", fn.__name__)
                    return default
            cards = attempt(check_cards, {
                cid: (UNKNOWN, "Could not be read") for cid, _ in CARDS})
            items, failed = attempt(scan_autostart, (None, []))
            hosts = attempt(read_hosts, None)
            self.queue.put(("slow", (cards, items, failed, hosts)))
            bad = (items is None or failed or hosts is None
                   or any(s == UNKNOWN for s, _ in cards.values()))
            self.slow_event.wait(RETRY_SECONDS if bad else SLOW_SECONDS)
            self.slow_event.clear()

    def work(self, fn, done):
        """Run fn in a thread, then done(result) in the GUI thread."""
        def run():
            try:
                result = fn()
            except Exception as exc:
                log.exception("task failed")
                result = exc
            self.queue.put(("call", (done, result)))
        threading.Thread(target=run, daemon=True).start()

    def pump(self):
        """Handle messages from the worker threads."""
        try:
            while True:
                kind, value = self.queue.get_nowait()
                try:
                    self.handle(kind, value)
                except Exception:
                    log.exception("could not handle %s", kind)
        except queue.Empty:
            pass
        if not self.stopping:
            self.root.after(200, self.pump)

    def handle(self, kind, value):
        e, alerts = self.engine, []
        if kind == "show":
            self.show()
            return
        if kind == "call":
            value[0](value[1])
            return
        if kind == "fast":
            alerts += e.process_files(value[0])
            alerts += e.process_usb(value[1])
            e.fast_done = e.clock()
        elif kind == "slow":
            cards, items, failed, hosts = value
            alerts += e.process_cards(cards)
            alerts += e.process_autostart(items, failed, own_command())
            alerts += e.process_hosts(hosts)
            e.slow_done = e.clock()
            self.b_scan.configure(text="Scan now", state="normal")
        self.refresh()
        if alerts:
            self.alert(alerts)

    def scan_now(self):
        self.b_scan.configure(text="Scanning...", state="disabled")
        self.fast_event.set()
        self.slow_event.set()

    def tick(self):
        """Once a second: repeats, hourly tip, late-scan display."""
        try:
            due = self.engine.due_repeats()
            if due:
                self.alert(due)
            now, last = time.time(), self.engine.s["last_tip"]
            if (now - last >= TIP_SECONDS or last > now + 60) \
                    and now - self.started > 60:
                self.engine.s["last_tip"] = now
                self.next_tip()
                self.show_blue()
            state = self.engine.banner()
            if state != getattr(self, "last_banner", None):
                self.last_banner = state
                self.refresh()
        except Exception:
            log.exception("tick failed")
        if not self.stopping:
            self.root.after(1000, self.tick)

    # -- tips
    def tip(self):
        return TIPS[int(self.engine.s["tip"]) % len(TIPS)]

    def show_tip_text(self):
        title, text = self.tip()
        self.l_tip.configure(text="Safety tip: " + title)
        self.l_tip2.configure(text=text)

    def next_tip(self):
        self.engine.s["tip"] = (int(self.engine.s["tip"]) + 1) % len(TIPS)
        self.engine.dirty = True
        self.show_tip_text()
        self.engine.save()

    # -- pop-ups
    def popup(self, old, colour):
        if old is not None:
            old.destroy()
        win = tk.Toplevel(self.root, bg=colour)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        box = tk.Frame(win, bg=colour, padx=self.px(16), pady=self.px(12))
        box.pack(fill="both", expand=True, padx=self.px(2), pady=self.px(2))
        win.configure(bg="#ffffff")
        return win, box

    def place_popups(self):
        """Bottom right; the blue one sits above the red one."""
        _, _, right, bottom = work_area(self.root)
        gap = self.px(12)
        for win in (self.red, self.blue):
            if win is not None:
                win.update_idletasks()
                w, h = win.winfo_reqwidth(), win.winfo_reqheight()
                bottom -= h + gap
                win.geometry("+%d+%d" % (right - w - gap, max(0, bottom)))
                win.deiconify()
                win.lift()

    def show_blue(self):
        title, text = self.tip()
        self.blue, box = self.popup(self.blue, BLUE)
        self.label(box, "Safety tip", 9, fg="#dbeafe").pack(fill="x")
        self.label(box, title, 12, "bold", "#ffffff",
                   wraplength=self.px(330)).pack(fill="x")
        self.label(box, text, 10, fg="#ffffff",
                   wraplength=self.px(330)).pack(fill="x", pady=self.px(6))
        self.button(box, "Close", self.close_blue, "#1e3a8a").pack(anchor="e")
        self.place_popups()
        if self.tip_job:
            self.root.after_cancel(self.tip_job)
        self.tip_job = self.root.after(60000, self.close_blue)

    def close_blue(self):
        if self.tip_job:
            self.root.after_cancel(self.tip_job)
            self.tip_job = None
        if self.blue is not None:
            self.blue.destroy()
            self.blue = None

    def alert(self, warnings, dashboard=True):
        for w in warnings:
            self.red_items[w["key"]] = w
        if dashboard:
            self.show()
        self.sound_failed = not self.siren.start()
        if self.siren_job:
            self.root.after_cancel(self.siren_job)
        self.siren_job = self.root.after(SIREN_SECONDS * 1000,
                                         self.stop_siren)
        self.draw_red()

    def draw_red(self):
        self.red, box = self.popup(self.red, RED)
        items = list(self.red_items.values())[::-1]
        wrap = self.px(380)
        self.label(box, "WARNING" if len(items) == 1 else
                   "%d WARNINGS" % len(items), 15, "bold",
                   "#ffffff").pack(fill="x")
        for w in items[:3]:
            self.label(box, w["title"], 11, "bold", "#ffffff",
                       wraplength=wrap).pack(fill="x", pady=(self.px(6), 0))
            text = w["detail"]
            self.label(box, text[:320] + ("..." if len(text) > 320 else ""),
                       10, fg="#ffffff", wraplength=wrap).pack(fill="x")
        if len(items) > 3:
            self.label(box, "and %d more on the dashboard" % (len(items) - 3),
                       10, "bold", "#ffffff").pack(fill="x",
                                                   pady=(self.px(6), 0))
        if self.sound_failed:
            self.label(box, "The siren could not play. Check the speaker.", 9,
                       fg="#fee2e2").pack(fill="x", pady=(self.px(6), 0))
        row = tk.Frame(box, bg=RED)
        row.pack(fill="x", pady=(self.px(10), 0))
        self.button(row, "Close", self.close_red, "#7f1d1d").pack(side="right")
        self.button(row, "Open dashboard", self.open_from_red,
                    "#7f1d1d").pack(side="right", padx=self.px(6))
        if len(items) == 1 and items[0]["accept"]:
            self.button(row, "I checked this", self.accept_from_red,
                        "#7f1d1d").pack(side="left")
        self.place_popups()

    def open_from_red(self):
        self.close_red()
        self.show()

    def accept_from_red(self):
        for key in list(self.red_items):
            self.engine.accept(key)
        self.close_red()
        self.refresh()

    def close_red(self):
        self.stop_siren()
        self.red_items = {}
        if self.red is not None:
            self.red.destroy()
            self.red = None
        self.place_popups()

    def stop_siren(self):
        if self.siren_job:
            self.root.after_cancel(self.siren_job)
            self.siren_job = None
        self.siren.stop()

    def test_alert(self):
        self.alert([{"key": "test", "title": "TEST - this is not a real risk",
                     "detail": "A real warning looks and sounds like this. The "
                     "siren stops after %d seconds or when you click Close."
                     % SIREN_SECONDS, "accept": False}], dashboard=False)

    # -- Auto-protect
    ADDS = ("Auto-protect adds two things for your Windows login only:\n"
            "  1. a start-up entry, so Cyber Guard starts hidden at logon\n"
            "  2. a scheduled task that reopens it within 5 minutes if it is "
            "closed\n\nTurning Auto-protect off removes both.")

    def first_question(self):
        if self.auto_state is None:                 # still being read
            self.root.after(500, self.first_question)
            return
        self.engine.s["asked"] = True
        self.engine.dirty = True
        self.engine.save()
        if self.auto_state == "off":
            self.ask_turn_on()

    def set_auto_state(self, state):
        if isinstance(state, Exception):
            state = "error"
        self.auto_state, self.auto_busy = state, False
        text = {"on": "ON", "off": "OFF", "partial": "INCOMPLETE",
                "error": "Not known"}[state]
        self.b_auto.configure(text="Auto-protect: " + text, state="normal",
                              bg={"on": GREEN, "off": LINE}.get(state, AMBER))

    def ask_turn_on(self):
        extra = ""
        if is_store_python():
            extra = ("\n\nNote: this PC uses Python from the Microsoft Store, "
                     "which can block the start-up entry. Cyber Guard would "
                     "then start up to 5 minutes after logon. CyberGuard.exe "
                     "does not have this limit.")
        if messagebox.askyesno(APP, "Turn Auto-protect on?\n\n" + self.ADDS
                               + extra, parent=self.root):
            self.change_auto(True)

    def toggle_auto(self):
        if self.auto_busy or self.auto_state is None:
            return
        if self.auto_state == "off":
            self.ask_turn_on()
        elif self.auto_state == "on":
            if messagebox.askyesno(
                    APP, "Turn Auto-protect off?\n\nThe start-up entry and the "
                    "scheduled task will be removed. Cyber Guard will then run "
                    "only when you open it.", parent=self.root):
                self.change_auto(False)
        else:
            answer = messagebox.askyesnocancel(
                APP, "Auto-protect is incomplete. This happens if Cyber Guard "
                "was moved or one entry was deleted.\n\nYes = set it up again "
                "for this copy\nNo = remove everything it added",
                parent=self.root)
            if answer is not None:
                self.change_auto(answer)

    def change_auto(self, on):
        self.auto_busy = True
        self.b_auto.configure(text="Auto-protect: wait...", state="disabled")
        # remembered so that our own entry is not reported as a new program
        self.engine.s["own_cmd"] = own_command()
        self.engine.dirty = True

        def job():
            problem = self.auto.turn_on() if on else self.auto.turn_off()
            return problem, self.auto.status()

        def done(result):
            if isinstance(result, Exception):
                result = (str(result), "error")
            problem, state = result
            self.set_auto_state(state)
            log.info("Auto-protect asked %s -> %s %s", "on" if on else "off",
                     state, problem or "")
            if problem:
                messagebox.showerror(APP, "Auto-protect could not be %s.\n\n%s"
                                     % ("turned on" if on else
                                        "fully turned off", problem),
                                     parent=self.root)
        self.work(job, done)

    # -- closing
    def on_close(self):
        if self.auto_state == "on":
            if not self.engine.s.get("told_hidden"):
                self.engine.s["told_hidden"] = True
                self.engine.dirty = True
                messagebox.showinfo(
                    APP, "Cyber Guard keeps protecting in the background.\n\n"
                    "To see this window again, start Cyber Guard again.",
                    parent=self.root)
            self.root.withdraw()
        else:
            self.on_exit()

    def on_exit(self):
        if self.auto_state == "on":
            text = ("Auto-protect is on, so Cyber Guard will reopen within 5 "
                    "minutes.\nTo stop it fully, turn Auto-protect off first."
                    "\n\nExit now?")
        else:
            text = "Warnings stop when Cyber Guard is closed.\n\nExit now?"
        if messagebox.askyesno(APP, text, parent=self.root):
            self.quit()

    def quit(self):
        self.stopping = True
        self.stop_siren()
        self.engine.save()
        log.info("closed by the user")
        self.root.destroy()


# ------------------------------------------------------------------- start

def message(text, icon=0x10):
    """A plain Windows message box that works even if tkinter does not."""
    try:
        ctypes.windll.user32.MessageBoxW(None, text, APP, icon | 0x10000)
    except (AttributeError, OSError):
        if sys.stderr:
            sys.stderr.write(APP + ": " + text + "\n")


def start_log(folder):
    handler = logging.handlers.RotatingFileHandler(
        os.path.join(folder, "cyber_guard.log"), maxBytes=1000000,
        backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s "
                                           "%(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)


def siren_test_window(folder):
    root = tk.Tk()
    root.title(APP + " - siren test")
    root.configure(bg=BG)
    siren = Siren(folder)
    played = siren.start()
    text = ("Playing the siren for 10 seconds.\n\nIf you hear nothing, check "
            "that the speaker is on, the volume is up\nand Windows is not "
            "muted, then run this test again.") if played else (
            "Windows could not play the siren.\n\nCheck that a speaker or "
            "headphone is connected and working.\nDetails are in the log:\n"
            + os.path.join(folder, "cyber_guard.log"))
    label = tk.Label(root, text=text, bg=BG, fg=TEXT, font=(FONT, 11),
                     padx=30, pady=20, justify="left")
    label.pack()
    tk.Button(root, text="Stop and close", command=root.destroy, bg=BLUE,
              fg="#ffffff", relief="flat", font=(FONT, 10, "bold"), padx=14,
              pady=6).pack(pady=(0, 20))

    def finished():
        siren.stop()
        label.configure(text="Test finished.\n\nHeard it? The siren works.\n"
                        "Heard nothing? Check speaker, volume and mute.")
    if played:
        root.after(10000, finished)
    root.attributes("-topmost", True)
    root.mainloop()
    siren.stop()


def main(argv):
    if "--make-icon" in argv:
        write_ico(argv[argv.index("--make-icon") + 1])
        return 0
    if sys.platform != "win32":
        message("Cyber Guard runs on Windows 10 or 11 only.")
        return 1
    if sys.version_info < (3, 8):
        message("Cyber Guard needs Python 3.8 or newer. This PC has %s."
                % sys.version.split()[0])
        return 1
    if sys.getwindowsversion().major < 10:
        message("Cyber Guard needs Windows 10 or 11.")
        return 1
    if IMPORT_ERROR is not None:
        message("Cyber Guard cannot start because a part of Python is "
                "missing: %s\n\nInstall Python again from python.org and keep "
                "'tcl/tk and IDLE' ticked." % IMPORT_ERROR)
        return 1

    copy = None
    folder = data_dir()
    try:
        # no "insert a disk" boxes from empty card readers
        ctypes.windll.kernel32.SetErrorMode(1)
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
        os.makedirs(folder, exist_ok=True)
        if "--test-siren" in argv:
            siren_test_window(folder)
            return 0
        background = "--background" in argv
        copy = SingleCopy()
        if not copy.first:
            if not background and not copy.ask_other_to_show():
                message("Cyber Guard is already running.", 0x40)
            return 0
        start_log(folder)
        log.info("Cyber Guard %s started (%s) Windows %s Python %s", VERSION,
                 "background" if background else "window",
                 ".".join(map(str, sys.getwindowsversion()[:3])),
                 sys.version.split()[0])
        App(folder, background, copy).root.mainloop()
        return 0
    except Exception as exc:
        log.critical("could not start or keep running", exc_info=True)
        if copy:
            copy.close()
        message("Cyber Guard could not start.\n\n%s: %s\n\nLog file:\n%s"
                % (type(exc).__name__, exc,
                   os.path.join(folder, "cyber_guard.log")))
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
