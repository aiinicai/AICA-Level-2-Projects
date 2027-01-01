"""Lets the user choose where the NSE files are kept, and how a new folder starts."""
import ctypes
import shutil
import sys
import threading
from ctypes import wintypes
from datetime import timedelta
from pathlib import Path

import requests
import streamlit as st

import nse_data as nse
import ui
import update_data

SUB = "NSE data"  # made inside a chosen folder that already holds other files
# Price files go last, so a copy that was cut short shows as having fewer sessions.
PARTS = ["members", "actions", "market_cap", "meetings", "pe", "no_report_days.json", "lists_not_found.txt", "index", "eod"]


def locate(folder: Path) -> Path:
    """Where the files go for a chosen folder: existing NSE files are found, other files are never mixed in."""
    for f in (folder, folder / "data", folder / SUB):
        if (f / "eod").is_dir():
            return f
    return folder / SUB if folder.is_dir() and any(folder.iterdir()) else folder


def sessions(folder: Path | None) -> int:
    return len(list((folder / "eod").glob("*.parquet"))) if folder and (folder / "eod").is_dir() else 0


def copy_data(source: Path, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for name in PARTS:
        if (source / name).is_dir():
            shutil.copytree(source / name, target / name, dirs_exist_ok=True)
        elif (source / name).is_file():
            shutil.copy2(source / name, target / name)


def _dialog(title: str) -> str | None:
    """The Windows folder window. Runs in a thread of its own, as the window needs one."""
    class Info(ctypes.Structure):
        _fields_ = [("owner", wintypes.HWND), ("root", ctypes.c_void_p), ("name", wintypes.LPWSTR), ("title", wintypes.LPCWSTR),
                    ("flags", wintypes.UINT), ("callback", ctypes.c_void_p), ("param", wintypes.LPARAM), ("image", ctypes.c_int)]
    shell, ole, user = ctypes.WinDLL("shell32"), ctypes.WinDLL("ole32"), ctypes.WinDLL("user32")
    shell.SHBrowseForFolderW.argtypes, shell.SHBrowseForFolderW.restype = [ctypes.POINTER(Info)], ctypes.c_void_p
    shell.SHGetPathFromIDListW.argtypes = [ctypes.c_void_p, wintypes.LPWSTR]
    ole.CoTaskMemFree.argtypes, user.GetForegroundWindow.restype = [ctypes.c_void_p], wintypes.HWND
    out = []

    def run():
        ole.OleInitialize(None)
        try:
            name, path = ctypes.create_unicode_buffer(260), ctypes.create_unicode_buffer(1024)
            # Owned by the browser window, so it opens in front of it. 0x41: real folders only, with a New folder button.
            info = Info(user.GetForegroundWindow(), None, ctypes.cast(name, wintypes.LPWSTR), title, 0x41, None, 0, 0)
            item = shell.SHBrowseForFolderW(ctypes.byref(info))
            if item:
                if shell.SHGetPathFromIDListW(item, path):
                    out.append(path.value)
                ole.CoTaskMemFree(item)
        finally:
            ole.OleUninitialize()

    t = threading.Thread(target=run)
    t.start()
    t.join()
    return out[0] if out else None


def _browse():
    picked = _dialog("Choose the folder for NSE data")
    if picked:
        st.session_state["folder_path"] = picked


def _download(target: Path) -> str | None:
    """Get the last month from NSE. Returns a message if it could not finish."""
    bar = st.progress(0.0, "Starting")
    today = nse.today_ist()
    days = [d for d in (nse.first_day() + timedelta(i) for i in range(nse.HISTORY_DAYS + 1)) if d.weekday() < 5]
    days = [d for d in days if (today - d).days < nse.HISTORY_DAYS]
    try:
        update_data.get_days(days, lambda i, d: bar.progress(i / len(days), f"Getting {d:%d %b %Y} ({i + 1} of {len(days)} weekdays)"))
        if not nse.has_members("Nifty 50"):
            bar.progress(1.0, "Getting company lists")
            update_data.get_lists(confirmed=True)
    except nse.Paused as e:
        return f"NSE has paused downloads from this computer until {e}. What was fetched is saved. Try again after that."
    except requests.RequestException:
        return "NSE's server did not respond. What was fetched is saved. Check the internet connection and try again."
    return None if nse.stored_days() else "NSE had no reports for the last month. Try again later."


def page(can_cancel: bool) -> None:
    """Shown on first use, when the folder is missing or empty, and when the user asks to change it."""
    ui.section("Data folder", "Choose where this computer keeps the NSE files.", "indigo")
    if nse.CHOSEN and not nse.DATA.is_dir():
        st.warning(f"The data folder {nse.DATA} cannot be found. Connect its drive, or choose another folder.")
    if "folder_path" not in st.session_state:
        st.session_state["folder_path"] = str(nse.DATA)
    a, b = st.columns([4, 1], vertical_alignment="bottom")
    text = a.text_input("Folder", key="folder_path", help="Type a full path, or use Browse.")
    if sys.platform == "win32":
        b.button("Browse", on_click=_browse, icon=":material/folder_open:", width="stretch")
    folder = Path(text.strip().strip('"'))
    problem, target, have = None, folder, 0
    try:
        if not folder.is_absolute():
            problem = "Enter the full path, for example D:\\NSE data."
        elif folder.is_file():
            problem = "This is a file. Choose a folder."
        else:
            target = locate(folder)
            have = sessions(target)
            if nse.DATA.is_dir() and nse.DATA in target.parents:
                problem = "This is inside the current data folder. Choose a different one."
    except OSError:
        problem = "Windows cannot open this folder. Choose another one."
    if problem:
        st.warning(problem)
    start, current = None, sessions(nse.DATA)
    same = target == nse.DATA and current > 0
    if problem or same:
        if same and not problem:
            st.write(f"This is the folder in use now. It holds {current} sessions.")
    elif have:
        st.write(f"{target} already holds {have} sessions. They will be used as they are.")
    else:
        ways = {}
        if current:
            ways[f"Copy the {current} sessions I have now"] = nse.DATA
        elif sessions(nse.STARTER):
            ways[f"Use the data that came with the app ({sessions(nse.STARTER)} sessions)"] = nse.STARTER
        ways["Get the last month from NSE (a few minutes, needs internet)"] = None
        start = st.radio("How should this folder start?", list(ways))
        st.caption(f"Files will be kept in {target}. About 100 MB is enough for a year of data."
                   + (" The current folder is left as it is." if current else ""))
    a, b, _ = st.columns([1.2, 1, 3])
    go = a.button("Use this folder", type="primary", disabled=bool(problem), width="stretch")
    if can_cancel and b.button("Cancel", width="stretch"):
        _close()
    if not go:
        return
    failed = None
    try:
        target.mkdir(parents=True, exist_ok=True)
        nse.write(target / "write_test.tmp", b"ok")  # fails now rather than in the middle of a download
        (target / "write_test.tmp").unlink()
        if start and ways[start]:
            with st.spinner("Copying the files"):
                copy_data(ways[start], target)
        elif start:
            lists = next((f / "members" for f in (nse.DATA, nse.STARTER) if f and (f / "members").is_dir()), None)
            if lists:
                shutil.copytree(lists, target / "members", dirs_exist_ok=True)
        nse.use_folder(target, save=True)
        if start and not ways[start]:
            failed = _download(target)
    except OSError as e:
        failed = f"Windows did not allow this: {e.strerror or e}. Choose another folder."
    if failed:
        st.error(failed)
        return
    _close()


def _close():
    for k in ("folder_path", "choose_folder"):
        st.session_state.pop(k, None)
    st.rerun()
