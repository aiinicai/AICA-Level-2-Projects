"""
The stand-up Word parser on the real sample file.
Rule from the brief: every employee line must parse correctly or be flagged — none silently dropped.
"""
import datetime as dt
from collections import Counter
from pathlib import Path

import pytest

from standup.parser import (_paragraphs, clean, classify, default_keywords, find_date, find_leave, parse_docx,
                            poster_name, resolve_yesterday, split_days)

SAMPLE = Path(__file__).resolve().parent.parent / "sample_data" / "Standup_Pointers.docx"
DEC1 = dt.date(2026, 12, 1)


@pytest.fixture(scope="module")
def parsed():
    return parse_docx(SAMPLE)


def entry(parsed, poster, name):
    for p in parsed.posts:
        if p.poster == poster:
            for e in p.entries:
                if e.name == name:
                    return p, e
    raise AssertionError(f"{name} not found in {poster}'s post")


# ------------------------------------------------------------ the whole file
def test_every_line_is_accounted_for(parsed):
    """Each non-empty line is a poster, header, person line (or part of one), an unused line or noise."""
    expected = Counter()
    for idx, text, bold in _paragraphs(SAMPLE):
        for line in text.split("\n"):
            if clean(line):
                expected[clean(line)] += 1
    seen = Counter()
    for p in parsed.posts:
        seen[clean(p.poster)] += 1
        for line in p.header_lines + p.unused:
            seen[clean(line)] += 1
        for e in p.entries:
            if not e.is_self or e.raw_lines:
                for line in e.raw_lines:
                    seen[clean(line)] += 1
    for _, line in parsed.noise:
        seen[clean(line)] += 1
    assert not parsed.orphan_lines
    missing = expected - seen
    # poster lines carry chat noise ("Gopal BV  Follow") that is removed from the name
    missing = {k: v for k, v in missing.items() if poster_name(k) is None}
    assert not missing, f"lines not accounted for: {list(missing)[:10]}"


def test_post_count_dates_and_projects(parsed):
    assert len(parsed.posts) == 62
    assert len(parsed.entries) == 365
    assert all(p.date for p in parsed.posts)
    odd = {(p.poster, p.date) for p in parsed.posts if p.date != DEC1}
    assert odd == {("Alok Aarav", dt.date(2026, 11, 30)), ("Gopal BV", dt.date(2026, 10, 1)),
                   ("Radha Mehul Ghanshyam", dt.date(2026, 11, 25))}
    projects = {p.poster: p.project for p in parsed.posts}
    assert projects["Ruchi Rekha"] == "Polaris Connect : Profiling Team 3 (12X Monitoring)"
    assert projects["Vaishali Mathur"] == "Polaris Connect - (Profiling Team 2)"
    assert projects["Abhijit Babita"] == "Project Meadow"            # project before the date
    assert projects["Chandan Gagan"] == "WMP - Special Initiatives"  # project and date on one line
    assert projects["Riddhima Pandey"] == "Implementation (ESG)"
    assert projects["Udit Dwivedi"] == "Human Resources"
    assert projects["Mohini Bala"] == "Project Cobalt"
    assert projects["Shaila Daya"] == ""


def test_poster_noise_removed(parsed):
    posters = [p.poster for p in parsed.posts]
    assert "Gopal BV" in posters and "Subodh" in posters and "Balraj" in posters
    assert not any("Follow" in p or "Reply" in p for p in posters)


def test_no_empty_or_odd_names(parsed):
    for p, e in parsed.entries:
        assert e.name and e.name[0].isupper(), (p.poster, e.name)
        assert e.status.first, (p.poster, e.name)
    names = {e.name for _, e in parsed.entries}
    for wrong in ("Current Hiring Positions", "Products", "Co", "Polaris Connect", "Finance", "Mumbai office relocation"):
        assert wrong not in names


# ------------------------------------------------------------ statuses from the sample
@pytest.mark.parametrize("poster,name,status,yesterday", [
    ("Ruchi Rekha", "Sagar Gupta", "EL", "P"),                          # present yesterday, leave today
    ("Riddhima Garg", "Charan Sharma", "P", "EL"),                      # Last Working Day was on Earned Leave
    ("Riddhima Garg", "Kiara Rawat", "M", "P"),
    ("Riddhima Garg", "Riddhima Garg Vidya", "P", "P"),
    ("Bhanu Sheetal Kumar", "Nayan Choudhary", "EL", "EL"),              # Today also on EL
    ("Bhanu Sheetal Kumar", "Aarti Aggarwal", "ML", "P"),
    ("Vaishali Mathur", "Kajal Singh", "SL", "P"),                       # Today's is on SL
    ("Parag Tiwari", "Amar Singh", "ML", "P"),                     # On Monday …
    ("Parag Tiwari", "Khyati Uday Tiwari", "CL", "P"),
    ("Gopal BV", "Deepa", "P", "P"),
    ("Gopal BV", "Naveena Rawat", "SL", "P"),
    ("Shaila Daya", "Mamta Shah", "EX", None),                     # On Leave: no type
    ("Shaila Daya", "Reva Sharma", "P", None),                     # Making (CAN-ON) - 70
    ("Mohini Bala", "Md Mohinia", "P", None),                           # Name: Maintenance … (Target 100)
    ("Mohini Bala", "Zara", "EX", None),
    ("Ahana Madhu", "Malini Kumari", "EL", None),                      # On Earned Leave.
    ("Parth Gauri", "Abhilash Singh Gita", "BL", "BL"),
    ("Prateek Singh", "Shilpa Geeta", "UL", "P"),
    ("Prateek Singh", "Shruti Madhuri", "P", "EL"),                   # "esterday" typo
    ("Amit Vandana", "Ambika Gupta", "ML", None),
    ("Renu Rachna Sharma", "Aisha Pankaj", "EX", None),            # Planned Leave: no type
    ("Gayatri Sachin", "Sudha Chaitanya", "SL", None),
    ("Rishi Kumar Girish", "Aishwarya Jain", "P", None),                    # "ML TM design" is not maternity leave
    ("Neel Mehta", "Jagdish Kaur Ojas", "P", None),                 # "ML explainability"
    ("Neel Mehta", "Tanmay Ali", "EX", None),                          # name line + "- on leave"
    ("Pavan Kavish", "Puja Yadav", "CL", "SL"),
    ("Pavan Kavish", "Malini yadav", "BL", "BL"),
    ("Sakina Pandey", "Parul Prem", "SL", "P"),
    ("Deepti Kailash", "Shivani", "EX", None),                           # On-Leave
    ("Subodh", "Madhav", "EX", None),
    ("Udit Dwivedi", "Gaurav", "P", None),                           # numbered name, bullets below
    ("Balraj", "Shefali Sharma", "EX", None),
    ("Subhash Nath", "Deepika Smita", "P", "P"),                       # "target is" without "Today"
])
def test_sample_statuses(parsed, poster, name, status, yesterday):
    _, e = entry(parsed, poster, name)
    assert e.status.first == status, (e.text, e.status)
    assert (e.yesterday_status.first if e.yesterday_status else None) == yesterday, e.text


def test_self_posts(parsed):
    selfs = {p.poster for p, e in parsed.entries if e.is_self}
    assert selfs == {"Alka Singh", "Sneha Dixit", "Kabir Prasad", "Preeti Sharma", "Shilpa Gupta",
                     "Radha Mehul Ghanshyam"}
    _, e = entry(parsed, "Alka Singh", "Alka Singh")
    assert e.status.first == "P" and "pricing page" in e.text


def test_yesterday_references(parsed):
    _, e = entry(parsed, "Parag Tiwari", "Parag Tiwari")
    assert e.yesterday_ref == "weekday:0"
    assert resolve_yesterday(DEC1, e.yesterday_ref, None) == dt.date(2026, 11, 30)
    _, e = entry(parsed, "Amit Vandana", "Farah Amba")
    assert resolve_yesterday(DEC1, e.yesterday_ref, None) == dt.date(2026, 11, 27)     # On Friday
    _, e = entry(parsed, "Neelam Lajja", "Neelam Lajja")
    assert e.yesterday_ref == "date:2026-11-30" and e.yesterday_status.first == "SL"
    _, e = entry(parsed, "Ruchi Rekha", "Abhay Khan")
    assert resolve_yesterday(dt.date(2026, 12, 7), e.yesterday_ref, lambda d: d - dt.timedelta(days=3)) == dt.date(2026, 12, 4)


# ------------------------------------------------------------ small pieces
@pytest.mark.parametrize("text,date", [
    ("Stand Up Pointers – 1 - Dec - 2026 (Zoom Call)", DEC1),
    ("Daily Standup Pointers: Zoom Call - December 1, 2026, 9:20 AM", DEC1),
    ("Daily Stand up Pointers: Zoom Call - Dec. 1st, 2026", DEC1),
    ("WMP - Special Initiatives - 1-Dec-2026", DEC1),
    ("Daily Stand-Up – 01 Dec 2026", DEC1),
    ("Work Done | 7th December, 2026", dt.date(2026, 12, 7)),
    ("Stand-up 05/12/2026", dt.date(2026, 12, 5)),
    ("no date here, Team 12X", None),
])
def test_find_date(text, date):
    assert find_date(text)[0] == date


@pytest.mark.parametrize("text,code", [
    ("Today is on Earned Leave", "EL"), ("on EL", "EL"), ("Today's on BL.", "BL"), ("EL", "EL"),
    ("Maternity Leave.", "ML"), ("Today will be on Unpaid Leave", "UL"), ("on LWP", "UL"),
    ("ML TM design requirement", None), ("70 QC, 45 DM", None), ("Working on RBAC fixes", None),
    ("availed comp off", "CO"),
])
def test_find_leave(text, code):
    assert find_leave(text, default_keywords()) == code


@pytest.mark.parametrize("text,label", [
    ("Today target is 70", "P"), ("Today is on half day CL", "CL/P"), ("half day", "EX"),
    ("not well today", "EX"), ("will join late", "EX"), ("On Leave", "EX"), ("", "EX"),
    ("Working on leave policy document and target 3", "P"),
])
def test_classify(text, label):
    assert classify(text, default_keywords()).label == label


def test_split_days():
    sp = split_days("Yesterday was on EL, Today's Target is 70")
    assert sp.yesterday == "was on EL" and sp.today.startswith("Today") and sp.ref == "previous"
    assert split_days("Working on team calls").ref == ""
    assert split_days("On Friday was involved in N&C. Today will work").ref == "weekday:4"
