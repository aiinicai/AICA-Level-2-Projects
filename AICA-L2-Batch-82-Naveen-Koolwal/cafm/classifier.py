"""Multi-signal classification engine: identifiers, document type, FY/AY, client, learned rules."""
from __future__ import annotations
import os, re, difflib
from dataclasses import dataclass, field
from pathlib import Path
from . import patterns as P
from .db import jload, jdump, tx, audit


def sanitize_component(s: str) -> str:
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", s).strip().rstrip(". ")
    if s.upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}:
        s = "_" + s
    return s or "_"


def client_base_dir(cfg, client: dict) -> Path:
    if client.get("folder"):
        return Path(client["folder"])
    return Path(cfg["destination_root"]) / sanitize_component(cfg["folders"]["client_root"].format(client=client["name"]))


def destination_dir(cfg, client: dict, fy: str | None, doc_type: str | None) -> Path | None:
    f = cfg["folders"]
    dt = cfg["doc_types"].get(doc_type or "", {})
    cat = dt.get("category") or "Other Documents"
    base = client_base_dir(cfg, client)
    if cat == "PAN":
        return base / f["pan_folder_name"]
    if not fy:
        return None
    rel = f["category_template"].format(fy_folder=f["fy_folder"].format(fy=fy), category=cat, fy=fy)
    return base / Path(*[sanitize_component(x) for x in re.split(r"[\\/]", rel)])


def build_filename(cfg, client: dict | None, fy: str | None, doc_type: str | None, original: str, pan: str | None = None) -> str:
    """Rename pattern tokens: {client} {doc} {doc_code} {fy} {pan} {original}. Extension is always kept."""
    rc = cfg.get("rename", {})
    stem, ext = os.path.splitext(original)
    if not rc.get("enabled") or not client or not doc_type:
        return original
    label = cfg["doc_types"].get(doc_type, {}).get("label", doc_type)
    vals = {"client": client["name"], "doc": label, "doc_code": doc_type, "fy": (fy or "").replace("-", "_") if fy else "",
            "pan": pan or client.get("pan") or "", "original": stem}
    try:
        name = rc["pattern"].format(**vals)
    except (KeyError, IndexError, ValueError):
        return original
    name = re.sub(r'[<>:"/\|?*\x00-\x1f]', "_", name)
    name = re.sub(r"\s+", " ", name)
    name = re.sub(r"_+", "_", name).strip(" ._")
    if rc.get("keep_original") and "{original}" not in rc["pattern"]:
        name += f"_{stem}"
    name = name[: rc.get("max_length", 120)].rstrip(" ._")
    return (name + ext) if name else original


@dataclass
class Result:
    client_id: int | None = None
    client_conf: float = 0.0
    client_why: str = ""
    doc_type: str | None = None
    doc_conf: float = 0.0
    fy: str | None = None
    ay: str | None = None
    fy_conf: float = 0.0
    pan: str | None = None
    gstin: str | None = None
    cin: str | None = None
    confidence: float = 0.0
    reasons: list = field(default_factory=list)
    suggested_dest: str | None = None
    by: str = "auto"

    @property
    def uncertainty(self) -> str:
        return "; ".join(self.reasons)


class Classifier:
    def __init__(self, conn, cfg):
        self.conn, self.cfg = conn, cfg
        self.reload()

    # -- data ---------------------------------------------------------------
    def reload(self):
        c = self.conn
        self.clients = {r["id"]: dict(r) for r in c.execute("SELECT * FROM clients WHERE active=1")}
        self.by_pan = {r["pan"]: r["id"] for r in self.clients.values() if r["pan"]}
        self.by_cin = {r["cin"]: r["id"] for r in self.clients.values() if r["cin"]}
        self.by_gstin = {r["gstin"]: r["client_id"] for r in c.execute("SELECT gstin, client_id FROM client_gstins")
                         if r["client_id"] in self.clients}
        names: dict[str, int] = {}
        minlen = self.cfg["classification"]["name_min_length"]
        for cid, cl in self.clients.items():
            for v in P.name_variants(cl["name"]):
                if len(v) >= minlen:
                    names.setdefault(v, cid)
        for r in c.execute("SELECT client_id, alias FROM client_aliases"):
            if r["client_id"] in self.clients:
                for v in P.name_variants(r["alias"]):
                    if len(v) >= minlen:
                        names.setdefault(v, r["client_id"])
        self.names = names
        self.prefix_idx = {}
        for n in names:
            for tk in n.split():
                if len(tk) >= 4:
                    self.prefix_idx.setdefault(tk[:3], set()).add(n)
        self.name_rx = {n: re.compile(r"(?<![a-z0-9])" + re.escape(n) + r"(?![a-z0-9])") for n in names}
        self.rules = {r["pattern"]: dict(r) for r in c.execute("SELECT * FROM learned_rules WHERE kind='skeleton'")}
        self.dt = {}
        for code, d in self.cfg["doc_types"].items():
            def comp(lst):
                out = []
                for e in lst:
                    rx, w = (e, 0.6) if isinstance(e, str) else (e[0], float(e[1]))
                    try:
                        out.append((re.compile(rx, re.I), w))
                    except re.error:
                        pass
                return out
            self.dt[code] = {"text": comp(d.get("text", [])), "filename": comp(d.get("filename", []))}
        self.fn_rules = []
        for r in self.cfg.get("filename_patterns", []):
            try:
                self.fn_rules.append((re.compile(r["regex"], re.I), r["field"], r["value"]))
            except (re.error, KeyError):
                pass

    # -- doc type -----------------------------------------------------------
    def _score(self, pats, text):
        miss, hits = 1.0, 0
        for rx, w in pats:
            if rx.search(text):
                miss *= (1 - w)
                hits += 1
        return 1 - miss, hits

    def detect_doc_type(self, name: str, text: str):
        stem = os.path.splitext(name)[0]
        scores = {}
        sample = text[:40000]
        for code, d in self.dt.items():
            ts, th = self._score(d["text"], sample)
            fs, fh = self._score(d["filename"], stem)
            s = 1 - (1 - min(ts, .97)) * (1 - min(fs, .97))
            if s > 0:
                scores[code] = (round(min(s, .98), 3), th, fh)
        for rx, fld, val in self.fn_rules:
            if fld == "doc_type" and rx.search(stem):
                scores[val] = (max(scores.get(val, (0,))[0], .9), 0, 1)
        if not scores:
            return None, 0.0, []
        ranked = sorted(scores.items(), key=lambda kv: -kv[1][0])
        best, (s, _, _) = ranked[0]
        reasons = []
        if len(ranked) > 1 and ranked[1][1][0] >= s - 0.08 and s < .9:
            s = max(0.0, s - .15)
            reasons.append(f"ambiguous document type ({best} vs {ranked[1][0]})")
        return best, s, reasons

    # -- client -------------------------------------------------------------
    def match_client(self, name: str, text: str, ids_text: dict, ids_name: dict, meta: dict, path: str):
        ev: dict[int, list] = {}

        def add(cid, kind, w):
            ev.setdefault(cid, []).append((kind, w))
        for p in ids_text["pan"]:
            if p in self.by_pan:
                add(self.by_pan[p], "PAN in text", .95)
        for g in ids_text["gstin"]:
            if g in self.by_gstin:
                add(self.by_gstin[g], "GSTIN in text", .95)
        for c in ids_text["cin"]:
            if c in self.by_cin:
                add(self.by_cin[c], "CIN in text", .92)
        for p in ids_name["pan"]:
            if p in self.by_pan:
                add(self.by_pan[p], "PAN in filename", .9)
        for g in ids_name["gstin"]:
            if g in self.by_gstin:
                add(self.by_gstin[g], "GSTIN in filename", .9)
        for c in ids_name["cin"]:
            if c in self.by_cin:
                add(self.by_cin[c], "CIN in filename", .88)
        ntext = P.norm_name(text[:30000])
        nname = P.norm_name(os.path.splitext(name)[0])
        for n, cid in self.names.items():
            rx = self.name_rx[n]
            if rx.search(nname):
                add(cid, "client name in filename", .65)
            if ntext and rx.search(ntext):
                add(cid, "client name in text", .72)
        # supporting: folder name / metadata
        parts = [P.norm_name(x) for x in re.split(r"[\\/]", os.path.dirname(path))[-4:]]
        for n, cid in self.names.items():
            if n in parts:
                add(cid, "folder name", .6)
        meta_txt = P.norm_name(" ".join(str(meta.get(k, "")) for k in ("title", "author", "subject", "email_subject")))
        if meta_txt:
            for n, cid in self.names.items():
                if self.name_rx[n].search(meta_txt):
                    add(cid, "document metadata", .5)
        # learned rule
        rule = self.rules.get(P.skeleton(name))
        if rule and rule["client_id"] in self.clients:
            add(rule["client_id"], "learned rule", .9)

        scored = []
        for cid, items in ev.items():
            kinds = {}
            for k, w in items:
                kinds[k] = max(kinds.get(k, 0), w)
            top = max(kinds.values())
            conf = min(.99, top + .03 * (len(kinds) - 1))
            scored.append((conf, cid, sorted(kinds)))
        scored.sort(reverse=True)
        if not scored:
            return self._fuzzy(nname)
        conf, cid, kinds = scored[0]
        why = ", ".join(kinds)
        if len(scored) > 1 and scored[1][0] >= .6 and conf - scored[1][0] < .2:
            other = self.clients[scored[1][1]]["name"]
            return cid, min(conf, .45), f"ambiguous: also matches {other}", [f"multiple clients matched ({self.clients[cid]['name']} / {other})"]
        reasons = []
        if conf < .7:
            reasons.append(f"weak client evidence only ({why})")
        return cid, conf, why, reasons

    def _fuzzy(self, nname: str):
        """Suggestion-only fuzzy match, restricted by a 3-letter prefix index so it stays fast with thousands of clients."""
        cutoff = self.cfg["classification"]["fuzzy_cutoff"]
        toks = [t for t in nname.split() if len(t) >= 4 and not t.isdigit()]
        if not toks:
            return None, 0.0, "", ["no client identified"]
        cands = set()
        for t in toks:
            cands |= self.prefix_idx.get(t[:3], set())
        if len(cands) > 60:
            cands = set(list(cands)[:60])
        best, bid = 0.0, None
        words = nname.split()
        for n in cands:
            k = len(n.split())
            for size in {max(1, k - 1), k, k + 1}:
                for i in range(max(0, len(words) - size + 1)):
                    g = " ".join(words[i:i + size])
                    sm = difflib.SequenceMatcher(None, n, g)
                    if sm.real_quick_ratio() < cutoff or sm.quick_ratio() < cutoff:
                        continue
                    r = sm.ratio()
                    if r > best:
                        best, bid = r, self.names[n]
        if bid and best >= cutoff:
            # fuzzy evidence alone is NEVER enough for automatic assignment: confidence is capped
            return bid, .40, f"fuzzy name similarity {best:.0%} (suggestion only)", ["client suggested by fuzzy name match only"]
        return None, 0.0, "", ["no client identified"]

    # -- main ---------------------------------------------------------------
    def classify(self, path: str, text: str = "", meta: dict | None = None, ocr_conf=None, is_scanned=False,
                 pwd=False) -> Result:
        meta = meta or {}
        name = os.path.basename(path)
        r = Result()
        text = text or ""
        ids_t, ids_n = P.find_ids(text), P.find_ids(name)
        all_pan = ids_t["pan"] + [x for x in ids_n["pan"] if x not in ids_t["pan"]]
        # doc type / learned rule
        dt, dconf, why = self.detect_doc_type(name, text)
        r.reasons += why
        rule = self.rules.get(P.skeleton(name))
        if rule and rule["doc_type"] and (not dt or dconf < .88):
            dt, dconf = rule["doc_type"], .88
        r.doc_type, r.doc_conf = dt, dconf
        # FY / AY: text first, then filename
        fy, ay, src = P.find_fy_ay(text)
        fyc = .95 if fy else 0
        if not fy:
            fy, ay, src = P.find_fy_ay(os.path.splitext(name)[0], filename=True)
            fyc = .8 if src in ("AY label", "FY label", "AY compact", "FY compact") else (.6 if fy else 0)
        for rx, fld, val in self.fn_rules:
            if fld == "fy" and rx.search(name):
                fy, fyc = val, .85
                ay = P.fy_to_ay(fy)
        r.fy, r.ay, r.fy_conf = fy, ay, fyc
        # client
        cid, cconf, cwhy, creasons = self.match_client(name, text, ids_t, ids_n, meta, path)
        r.client_id, r.client_conf, r.client_why = cid, cconf, cwhy
        r.reasons += creasons
        if cid:
            cl = self.clients[cid]
            r.pan = cl["pan"] or (all_pan[0] if all_pan else None)
        else:
            r.pan = all_pan[0] if all_pan else None
        r.gstin = (ids_t["gstin"] or ids_n["gstin"] or [None])[0]
        r.cin = (ids_t["cin"] or ids_n["cin"] or [None])[0]
        # confidence
        w = self.cfg["classification"]["weights"]
        needs_fy = (self.cfg["doc_types"].get(dt or "", {}).get("category") != "PAN")
        fy_part = (fyc if needs_fy else 1.0)
        conf = w["client"] * cconf + w["doc_type"] * dconf + w["fy"] * fy_part
        if not dt:
            r.reasons.append("document type not recognised")
        if needs_fy and not fy:
            r.reasons.append("financial year not found")
        if is_scanned:
            thr = self.cfg["ocr"]["min_confidence"]
            if ocr_conf is None:
                r.reasons.append("scanned document and OCR unavailable")
                conf = min(conf, .6)
            elif ocr_conf < thr:
                r.reasons.append(f"low OCR confidence ({ocr_conf:.0f}%)")
                conf = min(conf, .6)
        if pwd:
            r.reasons.append("password-protected: content not readable")
            conf = min(conf, .6)
        if cid and dt and not (needs_fy and not fy):
            d = destination_dir(self.cfg, self.clients[cid], fy, dt)
            r.suggested_dest = str(d) if d else None
        r.confidence = round(max(0.0, min(conf, .99)), 3)
        if rule:
            r.by = "learned-rule"
        return r


def learn_from_correction(conn, filename: str, client_id: int | None, doc_type: str | None, fy: str | None = None):
    """Persist a user correction as a reusable rule keyed by the filename skeleton."""
    sk = P.skeleton(filename)
    if len(re.sub(r"[^a-z]", "", sk)) < 3:
        return False
    with tx(conn):
        conn.execute("INSERT INTO learned_rules(kind,pattern,client_id,doc_type,fy) VALUES('skeleton',?,?,?,?) "
                     "ON CONFLICT(kind,pattern) DO UPDATE SET client_id=excluded.client_id, doc_type=excluded.doc_type, "
                     "hits=hits+1", (sk, client_id, doc_type, fy))
        audit(conn, "rule_learned", f"{sk} -> client={client_id} doc={doc_type}")
    return True
