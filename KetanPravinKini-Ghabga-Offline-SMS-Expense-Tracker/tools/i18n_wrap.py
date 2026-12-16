"""Wrap user-visible string literals in Kotlin UI files with tr(...) and append new keys to assets/i18n/en.txt.

Usage: python -I tools/i18n_wrap.py <project-root> <file> [<file> ...]   (files in priority order)
       python -I tools/i18n_wrap.py <project-root> --extract <file> ...  (only collect existing tr() keys)
Re-running is safe: literals already inside tr(...) are left alone; en.txt is append-only.
"""
import re
import sys
from pathlib import Path

SKIP_BEFORE = re.compile(
    r"(==|!=|\bfmt\(|ofPattern\(|Regex\(|getString\(|putString\(|getBoolean\(|navigate\(|composable\(|key\s*=|const\s+val\s+\w+\s*=|"
    r"startsWith\(|endsWith\(|contains\(|equals\(|split\(|replace\(|byKey\(|label\s*=|testTag\(|Log\.\w\(|tr\(|"
    r"getSharedPreferences\(|open\(|\b(?:name|note|merchant|institution|provider|store|appName|status|kind)\s*=|\bin\s+setOf\(|@\w+\(|substringAfter\(|substringBefore\(|indexOf\(|mimeType|setType\(|putExtra\()\s*$"
)
SKIP_AFTER = re.compile(r'^\s*((,\s*"[^"\n]*"\s*)*->|to\s+Regex\()')  # when-branch values, "x" to Regex(...)
REGEXY = re.compile(r"\\\\[bsdwSDW]|\(\?|\[0-9|\^|%\d*[sdx]|%0")
DATE_PAT = re.compile(r"^[EMdyHhmsa ,:'./-]+$")


def scan_literals(src):
    """Yield (start, end, body) of each plain "..." literal outside comments / raw strings / chars."""
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if src.startswith("//", i):
            i = src.find("\n", i); i = n if i < 0 else i; continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2); i = n if j < 0 else j + 2; continue
        if src.startswith('"""', i):
            j = src.find('"""', i + 3); i = n if j < 0 else j + 3; continue
        if c == "'":
            j = i + 1
            while j < n and src[j] != "'":
                j += 2 if src[j] == "\\" else 1
            i = j + 1; continue
        if c == '"':
            j = i + 1; depth = 0
            while j < n:
                ch = src[j]
                if ch == "\\": j += 2; continue
                if ch == "$" and j + 1 < n and src[j + 1] == "{":
                    # skip a template expression, which may itself contain strings
                    k = j + 2; d = 1
                    while k < n and d:
                        if src[k] == "{": d += 1
                        elif src[k] == "}": d -= 1
                        elif src[k] == '"':
                            k += 1
                            while k < n and src[k] != '"':
                                k += 2 if src[k] == "\\" else 1
                        k += 1
                    j = k; continue
                if ch == '"' or ch == "\n": break
                j += 1
            yield i, j + 1, src[i + 1:j]
            i = j + 1; continue
        i += 1


def unescape(body):
    out, i = [], 0
    while i < len(body):
        c = body[i]
        if c == "\\" and i + 1 < len(body):
            d = body[i + 1]
            if d == "u":
                out.append(chr(int(body[i + 2:i + 6], 16))); i += 6; continue
            out.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\", "$": "$", "'": "'"}.get(d, d)); i += 2; continue
        out.append(c); i += 1
    return "".join(out)


def split_template(body):
    """'On · ${n} app' -> ('On · {0} app', ['n']) ; None if an expression contains a string."""
    text, args, i = [], [], 0
    while i < len(body):
        c = body[i]
        if c == "\\": text.append(body[i:i + 2]); i += 2; continue
        if c == "$" and i + 1 < len(body) and body[i + 1] == "{":
            k, d = i + 2, 1
            while k < len(body) and d:
                if body[k] == "{": d += 1
                elif body[k] == "}": d -= 1
                k += 1
            expr = body[i + 2:k - 1]
            if '"' in expr or "'" in expr: return None
            text.append("{%d}" % len(args)); args.append(expr.strip()); i = k; continue
        if c == "$" and i + 1 < len(body) and (body[i + 1].isalpha() or body[i + 1] == "_"):
            m = re.match(r"[A-Za-z_][A-Za-z0-9_]*", body[i + 1:])
            text.append("{%d}" % len(args)); args.append(m.group(0)); i += 1 + len(m.group(0)); continue
        text.append(c); i += 1
    return "".join(text), args


def is_ui_text(plain):
    letters = re.sub(r"\{\d+\}", "", plain)
    if not re.search(r"[A-Za-z]{2,}", letters): return False
    if REGEXY.search(plain) or DATE_PAT.match(plain.strip()): return False
    s = letters.strip()
    if not s: return False
    if re.search(r"\{\d+\}", plain) and re.search(r"[A-Za-z]{3,}", s) and not re.search(r"[/_=]|\.\w", s):
        return True                                              # "{0} accounts", "pending {0}"
    if re.fullmatch(r"[A-Z0-9_]+", s): return False            # ENUM_NAME / codes
    if re.fullmatch(r"[a-z]{2,3}(-[A-Za-z0-9]{2,8})+", s): return False   # language tags (en-IN)
    if re.fullmatch(r"[a-z0-9_./:\-]+", s): return False       # keys, routes, paths
    if re.fullmatch(r"[a-z][A-Za-z0-9]*", s): return False      # camelCase identifiers
    if s.startswith(("http", "content:", "file:", "android.", "com.", "i18n/", "fonts/", "onboarding/")): return False
    if re.search(r"\.(svg|png|jpg|json|otf|ttf|txt|csv|zip)$", s): return False
    return True


def join_concats(src):
    # "abc " +\n   "def"  ->  "abc def"   (only plain literal + plain literal)
    pat = re.compile(r'"((?:[^"\\\n]|\\.)*)"\s*\+\s*\n\s*"((?:[^"\\\n]|\\.)*)"')
    prev = None
    while prev != src:
        prev = src
        src = pat.sub(lambda m: '"' + m.group(1) + m.group(2) + '"', src)
    return src


def process(path, keys, keyset, extract_only=False):
    src = path.read_text(encoding="utf-8")
    if not extract_only:
        src = join_concats(src)
    out, last, changed = [], 0, 0
    lits = list(scan_literals(src))
    # trn(count, "one", "other", ...) — collect both forms as keys
    for m in re.finditer(r"\btrn\(", src):
        two = [l for l in lits if l[0] > m.end()][:2]
        for _, _, body in two:
            st = split_template(body)
            if st: add_key(unescape(st[0]), keys, keyset)
    for a, b, body in lits:
        before = src[max(0, a - 60):a]
        if re.search(r"\btrn\([^\n]*$", before) and before.count('"') <= 2 and "trn(" in before[-200:]:
            continue
        if before.rstrip().endswith("tr(") or re.search(r"tr\(\s*$", before):
            key = split_template(body)
            if key: add_key(unescape(key[0]), keys, keyset)
            continue
        if extract_only: continue
        if SKIP_BEFORE.search(before) or SKIP_AFTER.match(src[b:b + 40]): continue
        st = split_template(body)
        if st is None: continue
        text, args = st
        plain = unescape(text)
        if not is_ui_text(plain): continue
        lit = '"' + text + '"'
        rep = "tr(" + lit + ("" if not args else ", " + ", ".join(args)) + ")"
        out.append(src[last:a]); out.append(rep); last = b; changed += 1
        add_key(plain, keys, keyset)
    if extract_only or not changed:
        return 0
    out.append(src[last:])
    new = "".join(out)
    if "import com.ghabga.app.i18n.tr" not in new:
        m = list(re.finditer(r"^import .*$", new, re.M))
        pos = m[0].start() if m else new.index("\n", new.index("package")) + 1
        new = new[:pos] + "import com.ghabga.app.i18n.tr\n" + new[pos:]
    path.write_text(new, encoding="utf-8")
    return changed


def add_key(plain, keys, keyset):
    k = plain.replace("\n", "\\n")
    if k not in keyset:
        keyset.add(k); keys.append(k)


def main():
    root = Path(sys.argv[1]); args = sys.argv[2:]
    extract = args and args[0] == "--extract"
    files = args[1:] if extract else args
    en = root / "app/src/main/assets/i18n/en.txt"
    en.parent.mkdir(parents=True, exist_ok=True)
    keys = en.read_text(encoding="utf-8").split("\n") if en.exists() else []
    if keys and keys[-1] == "": keys.pop()
    keyset = set(keys); before = len(keys)
    for f in files:
        n = process(Path(f), keys, keyset, extract)
        print(f"{n:4d} wrapped  {f}")
    en.write_text("\n".join(keys) + "\n", encoding="utf-8")
    print(f"keys: {before} -> {len(keys)}")


if __name__ == "__main__":
    main()
