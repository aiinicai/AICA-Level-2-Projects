"""
search.py - offline search over the Act and the Rules (BM25 ranking, no internet).

The library holds the statutory text with printed page numbers, so every answer can be
opened in the book and checked. Old section numbers are understood and translated.
"""
import gzip
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from . import law

LIB = Path(__file__).resolve().parent.parent / "data" / "law_library.json.gz"
_STOP = set("a an the of to in on for is are be by or and as at from with what which when who how whether i my we our do does "
            "if it its this that under any such shall per can will section sec rule act tax income income-tax there "
            "tell me about please explain new old now".split())
_SYN = {"tds": "deduct source", "contractor": "contract work", "ca": "accountant professional", "lawyer": "legal professional",
        "disallowance": "disallowed deduction allowed 30%", "disallowed": "deduction allowed 30%", "penal": "penalty",
        "late": "fail default", "fee": "fees", "deposit": "paid credit central government", "challan": "paid credit government",
        "threshold": "limit exceeds", "pan": "permanent account number", "tan": "deduction collection account number",
        "salary": "salaries", "transporter": "goods carriages contractor declaration", "partner": "partner firm remuneration", "tcs": "collect source"}
# Where to look for well-known topics: (words, section/rule)
_HINTS = [(r"late (filing )?fee|fee for (late|default)|234e", "Section", "427"), (r"interest .*(late|delay|default|not deduct)|201\(?1a|(late|delay).*interest", "Section", "398"),
          (r"disallow|40\(?a\)?", "Section", "35"), (r"no pan|without pan|206aa|pan (is )?(not|missing)", "Section", "397"),
          (r"due date|deposit|when .*(pay|deposit)", "Rule", "218"), (r"quarterly|statement|return.*tds|26q|24q", "Rule", "219"),
          (r"15g|15h|declaration", "Rule", "211"), (r"26a\b|accountant.*certificate", "Rule", "221"),
          (r"part of a month|rounding of interest|119a", "Rule", "269"), (r"271c|penalty.*deduct", "Section", "448"),
          (r"specified person|designated person|meaning of|definition", "Section", "402"), (r"transporter|goods carriage", "Section", "393"),
          (r"lower (deduction )?certificate|nil certificate|\b197\b", "Section", "395")]

# Short ready answers, written from the text of the Act and Rules: (pattern, answer, reference)
QUICK = [
    (r"(late|fee).*(statement|return|filing|26q)|234e", "₹200 for every day of delay, limited to the amount of tax deductible. It is paid before the statement is delivered.", "Section 427(1) and (2), Act page 572"),
    (r"interest.*(late|delay|default|not deduct|non.?deduct)|(late|delay).*interest|201\(?1a", "1% per month or part of a month from the date tax was deductible to the date it is deducted, and 1.5% per month or part of a month from the date of deduction to the date of payment. The tax is rounded down to ₹100 for this purpose and a part of a month counts as a full month.", "Section 398(3), Act page 542; rule 269, Rules page 345"),
    (r"disallow|40\(?a\)?\(?ia", "30% of the sum payable to a resident is disallowed if tax was not deducted, or was deducted but not paid by the due date of the return. It is allowed later in the tax year in which the tax is paid.", "Section 35(b)(i), Act page 73"),
    (r"no pan|without pan|206aa|pan .*(not|missing|absent)|not .*pan", "Tax is deducted at the higher of the normal rate and 20%. The figure is 5% instead of 20% for purchase of goods [Sl. 8(ii)] and e-commerce [Sl. 8(v)].", "Section 397(2)(b)(i), Act page 539"),
    (r"(due date|when|last date).*(deposit|pay|challan)|deposit.*(due|date|march)", "Within 7 days from the end of the month of deduction. For amounts credited or paid in March, the date is 30 April.", "Rule 218(2), Rules page 227"),
    (r"(due date|when|last date).*(statement|return|26q|140|file)", "Q1: 31 July. Q2: 31 October. Q3: 31 January. Q4: 31 May.", "Rule 219(4), Rules page 229"),
    (r"15g|15h|nil declaration|form 121", "Form 121 has replaced Forms 15G and 15H. It covers items such as rent [Sl. 2(ii)] and interest [Sl. 5]. A company or firm cannot give it.", "Section 393(6), Act page 533; rule 211, Rules page 221"),
    (r"specified person", "Every person other than an individual or HUF. An individual or HUF is included if turnover in the preceding tax year was above ₹1 crore (business) or gross receipts above ₹50 lakh (profession).", "Section 402(37), Act page 550"),
    (r"transporter|goods carriage", "No deduction if the contractor plies, hires or leases goods carriages, owned ten or fewer at any time in the tax year, and gives a declaration with PAN. The payer must also report the particulars.", "Section 393(4) Table Sl. 8, Act page 529"),
    (r"manpower", "Supply of manpower to work under the payer's supervision, control or direction is 'work'. It falls under contract, not professional or technical fees.", "Section 402(47)(f), Act page 551"),
    (r"26a\b|payee.*(paid|filed)|accountant.*certificate", "The payer is not treated as in default if the payee filed the return, included the sum and paid the tax, and an accountant certifies this in Form 149. Interest at 1% is still payable up to the date of the payee's return.", "Section 398(2) and (3)(c), Act pages 541-542; rule 221"),
    (r"271c|penalty.*(not|non|fail).*deduct|penalty for tds", "The Assessing Officer may impose a penalty equal to the tax that was not deducted.", "Section 448, Act pages 584-585"),
]


def quick_answer(q):
    for pat, ans, ref in QUICK:
        if re.search(pat, q.lower()):
            return ans, ref
    return None


def _tok(t):
    out = []
    for w in re.findall(r"[a-z]+|\d+%?", t.lower()):
        if w in _STOP:
            continue
        for s in ("ing", "ed", "es", "s"):
            if w.endswith(s) and len(w) - len(s) >= 4:
                w = w[: -len(s)]
                break
        out.append(w)
    return out


class LawLibrary:
    def __init__(self):
        with gzip.open(LIB, "rt", encoding="utf-8") as f:
            self.docs = json.load(f)
        self.post, self.len = defaultdict(list), []
        for i, d in enumerate(self.docs):
            c = Counter(_tok(d["t"] + " " + d["t"] + " " + d["x"]))
            self.len.append(sum(c.values()))
            for w, n in c.items():
                self.post[w].append((i, n))
        self.avg = sum(self.len) / len(self.len)

    def rate_cards(self, q):
        """Rows of the section navigator that match the question."""
        ql = re.sub(r"(19\d)[\s-]+(?=[a-z]{1,2}\b)", r"\1", q.lower()).replace("-", "")
        olds = {r[0] for r in law.NAVIGATOR if re.search(r"(?<!\d)" + re.escape(r[0].lower().replace("-", "")) + r"(?![a-z0-9(])", ql)}
        words = set(_tok(q)) - {"rate", "limit", "threshold", "code", "payment", "pay", "deduct", "tds", "form", "other", "not", "what", "person", "specifi", "individual", "individu", "year", "sum"}
        rows = []
        for r in law.NAVIGATOR:
            hit = (2 if r[0] in olds else 0) + (2 if re.search(r"\b" + r[5] + r"\b", q) else 0)
            hit += len(words & set(_tok(r[1])))
            if hit:
                rows.append((hit, r))
        rows.sort(key=lambda x: -x[0])
        best = rows[0][0] if rows else 0
        return [r for h, r in rows if h == best][:4]

    def search(self, q, k=5):
        ql = q.lower()
        terms = Counter(_tok(q))
        for w in re.findall(r"[a-z]+", ql):
            for s in _tok(_SYN.get(w, "")):
                terms[s] += 0.4
        for r in self.rate_cards(q)[:2]:
            for w in _tok(r[1]):
                terms[w] += 0.5
        score, N = defaultdict(float), len(self.docs)
        for w, qn in terms.items():
            p = self.post.get(w, ())
            idf = math.log(1 + (N - len(p) + 0.5) / (len(p) + 0.5))
            for i, n in p:
                score[i] += qn * idf * n * 2.2 / (n + 1.2 * (0.25 + 0.75 * self.len[i] / self.avg))
        named = set(re.findall(r"(?:section|sec|s|u/s)\.?\s*(\d{1,3})\b", ql))
        named_rules = set(re.findall(r"rule\s*(\d{1,3})\b", ql))
        hints = {(kd, n) for pat, kd, n in _HINTS if re.search(pat, ql)}
        tds = bool(re.search(r"\btds\b|deduct|19[2-6]|rent|contract|commission|professional|\b10\d\d\b", ql))
        for i in list(score):
            d = self.docs[i]
            if d["k"] == "Section" and d["n"] in named or d["k"] == "Rule" and d["n"] in named_rules:
                score[i] = score[i] * 2 + 15
            if (d["k"], d["n"]) in hints:
                score[i] = score[i] * 1.6 + 8
            if tds and d["k"] == "Section" and 390 <= int(d["n"]) <= 402:
                score[i] *= 1.5
        best = sorted(score, key=lambda i: -score[i])[:k]
        top = score[best[0]] if best else 0
        return [{"kind": self.docs[i]["k"], "no": self.docs[i]["n"], "title": self.docs[i]["t"], "page": self.docs[i]["p"],
                 "text": self.docs[i]["x"], "score": round(score[i], 1)} for i in best if score[i] > 0.35 * top]

    def section(self, kind, no):
        return [d for d in self.docs if d["k"] == kind and d["n"] == str(no)]
