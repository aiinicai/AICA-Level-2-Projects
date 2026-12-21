"""Safe file handling: names, hashing, write-once storage, path containment."""
import hashlib
import os
import re
import unicodedata
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError

_UNSAFE = re.compile(r"[^A-Za-z0-9._()-]+")


def safe_name(name, max_len=120):
    name = unicodedata.normalize("NFKD", os.path.basename(name or "file"))
    name = name.encode("ascii", "ignore").decode()
    name = _UNSAFE.sub("_", name).strip("._") or "file"
    stem, ext = os.path.splitext(name)
    return stem[: max_len - len(ext)] + ext.lower()


def ensure_inside(root, path):
    root = Path(root).resolve()
    target = Path(path).resolve()
    if os.path.normcase(str(target)) != os.path.normcase(str(root)) and not os.path.normcase(
        str(target)
    ).startswith(os.path.normcase(str(root)) + os.sep):
        raise ValidationError("Path escapes the configured folder.")
    return target


def validate_upload(f):
    ext = os.path.splitext(f.name)[1].lower()
    if ext not in settings.CA_ALLOWED_UPLOAD_EXT:
        raise ValidationError(f"File type {ext or '(none)'} is not allowed.")
    if f.size > settings.CA_MAX_UPLOAD_MB * 1024 * 1024:
        raise ValidationError(f"File is larger than {settings.CA_MAX_UPLOAD_MB} MB.")


def store_write_once(uploaded, root, subdir):
    """Write an uploaded file under root/subdir without overwriting; return (relpath, sha256, size)."""
    root = Path(root)
    folder = ensure_inside(root, root / subdir)
    folder.mkdir(parents=True, exist_ok=True)
    base = safe_name(uploaded.name)
    stem, ext = os.path.splitext(base)
    candidate, n = folder / base, 1
    while candidate.exists():
        n += 1
        candidate = folder / f"{stem}_v{n}{ext}"
    ensure_inside(root, candidate)
    h = hashlib.sha256()
    size = 0
    with open(candidate, "xb") as out:  # 'x' refuses to overwrite
        for chunk in uploaded.chunks():
            h.update(chunk)
            size += len(chunk)
            out.write(chunk)
    digest = h.hexdigest()
    # verify after write
    v = hashlib.sha256()
    with open(candidate, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            v.update(chunk)
    if v.hexdigest() != digest:
        raise ValidationError("Stored file failed hash verification.")
    return str(candidate.relative_to(root)).replace(os.sep, "/"), digest, size
