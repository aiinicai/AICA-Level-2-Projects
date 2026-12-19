"""Security hygiene flags. Files are never executed or opened by an application."""
from __future__ import annotations
import os, re, zipfile

_DOUBLE = re.compile(r"\.(pdf|docx?|xlsx?|jpe?g|png|txt|csv|zip|gif)\s*\.(exe|scr|bat|cmd|com|js|vbs|vbe|ps1|msi|jar|lnk|pif|hta)$", re.I)


def flags_for(path: str, name: str, ext: str, cfg: dict) -> list[str]:
    s = cfg["security"]
    out: list[str] = []
    ext = ext.lower()
    if _DOUBLE.search(name):
        out.append("double_extension")
    parts = [p.lower() for p in re.split(r"[\\/]", os.path.dirname(path))]
    in_dl = any(d.lower() in parts for d in s["download_folder_names"])
    if ext in s["executable_ext"] and in_dl:
        out.append("executable_in_downloads")
    if ext in s["suspicious_ext"] and "double_extension" not in out:
        out.append("suspicious_extension")
    if ext in s["macro_ext"]:
        out.append("macro_enabled")
    elif ext in (".docx", ".xlsx", ".pptx"):
        try:  # an OOXML file carrying a VBA project despite a "safe" extension
            with zipfile.ZipFile(path) as z:
                if any(n.lower().endswith("vbaproject.bin") for n in z.namelist()):
                    out.append("macro_enabled")
        except zipfile.BadZipFile:
            # could be an encrypted OOXML container (OLE) or a mislabelled file
            try:
                with open(path, "rb") as f:
                    head = f.read(8)
                    if head.startswith(b"\xd0\xcf\x11\xe0"):
                        f.seek(0)
                        if b"EncryptedPackage" in f.read(1_000_000).replace(b"\x00", b""):
                            out.append("password_protected")
            except OSError:
                pass
        except OSError:
            pass
    return out


def describe(flag: str) -> str:
    return {
        "double_extension": "Double extension (document name hiding an executable)",
        "executable_in_downloads": "Executable file in Downloads",
        "suspicious_extension": "Suspicious file extension",
        "macro_enabled": "Macro-enabled document (not executed)",
        "password_protected": "Password-protected",
    }.get(flag, flag)
