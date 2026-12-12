"""Search job boards, filter for Jiten's profile and score each job."""
import json
import random
import re
import sys
import time
import types
from datetime import date, timedelta
from pathlib import Path

DEFAULT_CONFIG = {
    "min_experience_years": 15,
    "results_per_search": 25,
    "search_terms": [
        "head of internal audit", "internal audit director", "vice president internal audit",
        "chief risk officer", "enterprise risk management director", "operational risk director",
        "head of compliance", "compliance director", "governance risk compliance SOX",
        "risk and controls director", "process excellence director",
    ],
}

SKILLS = [
    "internal audit", "enterprise risk", "sox", "internal financial control", "operational risk",
    "governance", "regulatory", "audit committee", "fraud", "risk-based", "process improvement",
    "sop", "stakeholder", "control testing", "risk assessment", "risk appetite", "root cause",
    "team leadership", "quality assurance", "rcsa",
]

RELEVANT = re.compile(
    r"\b(audit|auditor|risk|compliance|governance|sox|icfr|ifc|grc|assurance|fraud|"
    r"internal controls?|controls|process (excellence|improvement|transformation)|"
    r"business excellence|operational excellence)\b", re.I)
IRRELEVANT = re.compile(
    r"\b(sales|construction|actuar\w*|software|developer|engineer\w*|nurse|medical|clinical|"
    r"quality control|document controls?|inventory|access control|pest|controls? engineer|"
    r"project controls|relationship manager|underwrit\w*|collections?)\b", re.I)
JUNIOR = re.compile(
    r"\b(intern|trainee|junior|fresher|analyst|executive assistant|article(ship)?|"
    r"assistant manager|deputy manager)\b", re.I)
NOT_SENIOR = re.compile(r"\b(assistant vice president|assistant general manager|avp|agm)\b", re.I)
SENIOR = re.compile(
    r"\b(director|head|chief|cro|cae|cco|vice[- ]president|vp|svp|evp|partner|president|"
    r"general manager)\b", re.I)
INDIA = re.compile(
    r"\b(india|mumbai|bombay|bengaluru|bangalore|gurugram|gurgaon|delhi|noida|hyderabad|pune|"
    r"chennai|kolkata|ahmedabad|kochi|jaipur|indore|chandigarh|gift city|gandhinagar|thane|"
    r"navi mumbai|ncr)\b", re.I)


def load_config(folder):
    path = Path(folder) / "config.json"
    config = dict(DEFAULT_CONFIG)
    if path.exists():
        config.update(json.loads(path.read_text(encoding="utf-8-sig")))
    else:
        path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return config


def clean(value):
    """Turn pandas blanks into None."""
    if value is None or (isinstance(value, float) and value != value):
        return None
    text = str(value).strip()
    return None if text in ("", "nan", "None", "NaT") else value


def plain(text):
    text = re.sub(r"\\([+\-.&#()*_\[\]!>])", r"\1", str(text or ""))
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return re.sub(r"[*#_`>]+", " ", text)


def min_experience(description, experience_range=None):
    """Lowest number of years the ad asks for, or None if it does not say."""
    if experience_range:
        match = re.search(r"\d{1,2}", str(experience_range))
        if match:
            return int(match.group())
    text = re.sub(r"\s+", " ", plain(description))
    found = []
    pattern = (r"(?<![\d.,])(\d{1,2})\s*(?:\+|plus)?\s*(?:years?|yrs?)?\s*"
               r"(?:(?:-|–|—|to)\s*\d{1,2}\s*\+?\s*)?(?:\+\s*)?(?:years?|yrs?)\b")
    for match in re.finditer(pattern, text, re.I):
        before = text[max(0, match.start() - 70):match.start()].lower()
        after = text[match.end():match.end() + 70].lower()
        if not re.search(r"experien|\bexp\b|pqe|post[- ]qualification", before + " " + after):
            continue
        if re.search(r"\b(our|we have|we've|company|firm has|group has)\b[^.]*$", before):
            continue
        years = int(match.group(1))
        if 0 < years <= 35:
            found.append(years)
    return max(found) if found else None


def posted_salary(row, description):
    """Salary only when the posting states one; otherwise an empty string."""
    low, high = clean(row.get("min_amount")), clean(row.get("max_amount"))
    if low or high:
        amounts = " - ".join(f"{float(a):,.0f}" for a in dict.fromkeys([low, high]) if a)
        return " ".join(str(p) for p in (clean(row.get("currency")), amounts,
                                         clean(row.get("interval"))) if p)
    number = r"\d[\d,]*(?:\.\d+)?"
    money = r"(?:₹|INR|Rs\.?)"
    text = plain(description)
    match = re.search(
        rf"{number}\s*(?:-|–|to)\s*{number}\s*(?:LPA\b|lakhs? per annum|lacs? per annum)"
        rf"|(?:salary|ctc|compensation|package)[^.\n]{{0,40}}?"
        rf"(?:{money}\s?{number}(?:\s*(?:-|–|to)\s*{money}?\s?{number})?"
        rf"(?:\s*(?:LPA|lakhs?|lacs?|crores?|per annum|p\.a\.))?"
        rf"|{number}\s*(?:LPA|lakhs?|lacs?|crores?))", text, re.I)
    return match.group(0).strip() if match else ""


def title_ok(title):
    if not RELEVANT.search(title) or IRRELEVANT.search(title):
        return False
    return bool(SENIOR.search(title)) or not JUNIOR.search(title)


def is_senior(title):
    return bool(SENIOR.search(NOT_SENIOR.sub(" ", title)))


def score(title, company, description, industry, years):
    t = title.lower()
    body = plain(description).lower()
    if re.search(r"internal audit|chief audit", t):
        fit = 40
    elif re.search(r"credit risk|market risk|liquidity|cyber|information|technology|\bit\b|model risk", t):
        fit = 18
    elif re.search(r"statutory|external audit", t):
        fit = 22
    elif re.search(r"\baml\b|\bkyc\b|tax|trade compliance|legal", t):
        fit = 20
    elif re.search(r"audit|sox|\bifc\b|icfr|\bgrc\b|operational risk|enterprise risk|chief risk", t):
        fit = 36
    elif re.search(r"risk|governance|controls|assurance", t):
        fit = 32
    elif "compliance" in t:
        fit = 28
    elif re.search(r"process|excellence", t):
        fit = 24
    else:
        fit = 18

    senior = is_senior(title)
    seniority = (20 if senior else 14) if years else (15 if senior else 8)

    hits = [s for s in SKILLS if re.search(rf"\b{re.escape(s)}\b", body + " " + t)]
    skills = min(25, round(len(hits) * 3.5)) if body else 12

    sector = f"{company} {industry or ''} {body[:1500]}".lower()
    if re.search(r"bank|financial services|insurance|nbfc|fintech|capital market|asset management|payments", sector):
        sector_points = 15
    elif re.search(r"telecom|media|entertainment|retail|consulting|advisory", sector):
        sector_points = 13
    elif re.search(r"pharma|manufactur|automotive|chemical|mining|construction|healthcare|energy", sector):
        sector_points = 6
    else:
        sector_points = 8

    gaps = []
    for label, pattern in [
        ("CISA/CRISC/CISSP not held", r"\b(cisa|crisc|cissp|cism)\b"),
        ("CAMS not held", r"\bcams\b"),
        ("FRM not held", r"\bfrm\b"),
        ("CIA still in progress", r"certified internal auditor|\bcia\b"),
        ("technology/cyber depth", r"cyber ?security|information security|it general control|\bitgc\b"),
        ("AML/KYC specialism", r"anti[- ]money laundering|\baml\b"),
        ("credit/market risk depth", r"credit risk|market risk"),
        ("manufacturing/pharma domain", r"pharmaceutical|manufacturing plant|plant operations"),
    ]:
        if re.search(pattern, t + " " + body):
            gaps.append(label)
    if not body:
        gaps.insert(0, "description could not be read, score is approximate")
    return min(100, fit + seniority + skills + sector_points), gaps[:3]


def summarise(description, limit=220):
    text = re.sub(r"\s+", " ", plain(description)).strip()
    if not text:
        return "Open the link for the description."
    sentences = re.split(r"(?<=[.!?])\s+|\s[•·▪]\s", text)
    useful = [s for s in sentences if len(s) > 40 and re.search(
        r"\b(lead|manage|oversee|responsible|drive|develop|design|own|head)\w*", s, re.I)]
    summary = " ".join((useful or sentences)[:2]).strip()
    return summary if len(summary) <= limit else summary[:limit].rsplit(" ", 1)[0] + "..."


def fetch_linkedin(url, log):
    """Read the public job page: (description, salary text)."""
    from bs4 import BeautifulSoup
    from curl_cffi import requests
    try:
        response = requests.get(url, impersonate="chrome", timeout=25)
        if response.status_code != 200 or "/jobs/view/" not in str(response.url):
            return "", ""
        soup = BeautifulSoup(response.text, "html.parser")
        body = soup.find("div", class_="show-more-less-html__markup")
        pay = soup.find("div", class_="compensation__salary")
        return (body.get_text(" ", strip=True) if body else "",
                pay.get_text(" ", strip=True) if pay else "")
    except Exception as error:
        log(f"  Could not read one LinkedIn ad: {error}")
        return "", ""


def patch_indeed():
    """Stop Indeed's own salary ESTIMATE being shown as if the employer posted it."""
    load_jobspy()
    import jobspy.indeed as indeed
    original = indeed.get_compensation
    if getattr(original, "posted_only", False):
        return

    def posted_only(compensation):
        if not compensation.baseSalary:
            compensation.estimated = None
        return original(compensation)

    posted_only.posted_only = True
    indeed.get_compensation = posted_only


def load_jobspy():
    """Load the job board library without pandas/numpy, which would double the .exe size.

    Only its table output needs pandas; this app reads the job records directly.
    """
    sys.modules.setdefault("pandas", types.ModuleType("pandas"))
    import jobspy
    return jobspy


def board_search(site, term, days, wanted):
    """Search one board for one term. Returns (records, error text or None)."""
    jobspy = load_jobspy()
    from jobspy.model import Country, ScraperInput, Site
    from jobspy.util import configure_logging
    configure_logging(0)
    board = Site(site)
    scraper = jobspy.SCRAPER_MAPPING[board]()
    jobs = scraper.scrape(ScraperInput(
        site_name=[board], search_term=term, location="India", country_indeed=Country.INDIA,
        results_wanted=wanted, hours_old=days * 24, verbose=0))
    return [dict(job.model_dump(), site=site) for job in jobs], scraper.error


def search(sites, days, config, log):
    """Run every search term on every site. Returns (rows, status by site)."""
    load_jobspy()
    patch_indeed()
    rows, status = [], {}
    for site in sites:
        found, problem, failures = 0, "", 0
        for number, term in enumerate(config["search_terms"], 1):
            log(f"{site.title()}: '{term}' ({number}/{len(config['search_terms'])})")
            try:
                records, error = board_search(site, term, days, config["results_per_search"])
                if error:
                    problem = str(error)[:200]
                rows.extend(records)
                found += len(records)
                failures = failures + 1 if error and not records else 0
            except Exception as error:
                problem, failures = str(error)[:200], failures + 1
            if failures >= 3:
                log(f"{site.title()} is refusing searches; moving on.")
                break
            time.sleep(random.uniform(1.0, 2.5))
        status[site] = f"{found} raw results" + (f"; problem: {problem}" if problem else "")
        log(f"{site.title()}: {status[site]}")
    return rows, status


def job_key(company, title):
    return re.sub(r"[^a-z0-9]", "", f"{company}|{title}".lower())


def process(rows, days, config, seen, log, fetch=fetch_linkedin, today=None):
    """Filter, read descriptions and score. Returns (jobs, left_out)."""
    today = today or date.today()
    earliest = today - timedelta(days=days)
    jobs, left_out, keys = [], [], set()
    candidates = []
    for row in rows:
        title, company = str(clean(row.get("title")) or ""), str(clean(row.get("company")) or "Not named")
        url = str(clean(row.get("job_url")) or "")
        key = job_key(company, title)
        if not url or not title_ok(title) or key in keys or key in seen:
            continue
        posted = clean(row.get("date_posted"))
        posted = date.fromisoformat(str(posted)[:10]) if posted else None
        if posted and posted < earliest:
            continue
        location = str(clean(row.get("location")) or "")
        remote = clean(row.get("is_remote")) in (True, "True")
        if not INDIA.search(location) and not (remote and not location):
            continue
        keys.add(key)
        candidates.append((row, title, company, url, key, posted, location, remote))

    log(f"{len(candidates)} relevant titles to check for experience.")
    for number, (row, title, company, url, key, posted, location, remote) in enumerate(candidates, 1):
        description = str(clean(row.get("description")) or "")
        row = dict(row)
        page_salary = ""
        if not description and "linkedin.com" in url:
            log(f"Reading LinkedIn ad {number}/{len(candidates)}")
            description, page_salary = fetch(url, log)
            time.sleep(random.uniform(1.0, 2.5) if fetch is fetch_linkedin else 0)
        years = min_experience(description, clean(row.get("experience_range")))
        if years is not None and years < config["min_experience_years"]:
            left_out.append(f"{title} - {company} (asks {years}+ years)")
            continue
        if years is None and not is_senior(title):
            continue
        points, gaps = score(title, company, description, clean(row.get("company_industry")), years)
        jobs.append({
            "key": key, "title": title, "company": company, "url": url,
            "source": str(clean(row.get("site")) or "").title(),
            "location": location + (" (remote)" if remote and "remote" not in location.lower() else ""),
            "experience": f"{years}+ years" if years is not None else "Not stated",
            "posted": posted.strftime("%d %b %Y") if posted else "Not shown",
            "match": points, "gaps": gaps, "summary": summarise(description),
            "salary": page_salary or posted_salary(row, description),
        })
    jobs.sort(key=lambda j: j["match"], reverse=True)
    return jobs, left_out
