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
    # poster lines carry chat noise ("Gunashree BV  Follow") that is removed from the name
    missing = {k: v for k, v in missing.items() if poster_name(k) is None}
    assert not missing, f"lines not accounted for: {list(missing)[:10]}"


def test_post_count_dates_and_projects(parsed):
    assert len(parsed.posts) == 62
    assert len(parsed.entries) == 365
    assert all(p.date for p in parsed.posts)
    odd = {(p.poster, p.date) for p in parsed.posts if p.date != DEC1}
    assert odd == {("Ana Aadil", dt.date(2026, 11, 30)), ("Gunashree BV", dt.date(2026, 10, 1)),
                   ("Raina Melisha Goveas", dt.date(2026, 11, 25))}
    projects = {p.poster: p.project for p in parsed.posts}
    assert projects["Rudra Rej"] == "PEP Connect : Profiling Team 3 (12X Monitoring)"
    assert projects["Varun Mathur"] == "PEP Connect - (Profiling Team 2)"
    assert projects["Abhishek Baghel"] == "Project Medeina"            # project before the date
    assert projects["Chanchal Gangwar"] == "WMP - Special Initiatives"  # project and date on one line
    assert projects["Rishabh Pandey"] == "Implementation (ESG)"
    assert projects["Utkarsh Dwivedi"] == "Human Resources"
    assert projects["Mohit Berry"] == "Project Crypto"
    assert projects["Shambhu Dayal"] == ""


def test_poster_noise_removed(parsed):
    posters = [p.poster for p in parsed.posts]
    assert "Gunashree BV" in posters and "Suhasinee" in posters and "Bhupesh" in posters
    assert not any("Follow" in p or "Reply" in p for p in posters)


def test_no_empty_or_odd_names(parsed):
    for p, e in parsed.entries:
        assert e.name and e.name[0].isupper(), (p.poster, e.name)
        assert e.status.first, (p.poster, e.name)
    names = {e.name for _, e in parsed.entries}
    for wrong in ("Current Hiring Positions", "Products", "Co", "PEP Connect", "Finance", "Mumbai office relocation"):
        assert wrong not in names


# ------------------------------------------------------------ statuses from the sample
@pytest.mark.parametrize("poster,name,status,yesterday", [
    ("Rudra Rej", "Sakshi Gupta", "EL", "P"),                          # present yesterday, leave today
    ("Rishabh Garg", "Chhavi Sharma", "P", "EL"),                      # Last Working Day was on Earned Leave
    ("Rishabh Garg", "Komal Rawat", "M", "P"),
    ("Rishabh Garg", "Rishabh Garg Vinod", "P", "P"),
    ("Boddu Shashi Kumar", "Neha Choudhary", "EL", "EL"),              # Today also on EL
    ("Boddu Shashi Kumar", "Aanya Aggarwal", "ML", "P"),
    ("Varun Mathur", "Kartik Singh", "SL", "P"),                       # Today's is on SL
    ("Paridhi Tiwari", "Anjali Singh", "ML", "P"),                     # On Monday …
    ("Paridhi Tiwari", "Khushboo Umakant Tiwari", "CL", "P"),
    ("Gunashree BV", "Deepak", "P", "P"),
    ("Gunashree BV", "Naveen Rawat", "SL", "P"),
    ("Shambhu Dayal", "Manveen Shah", "EX", None),                     # On Leave: no type
    ("Shambhu Dayal", "Riddhi Sharma", "P", None),                     # Making (CAN-ON) - 70
    ("Mohit Berry", "Md Mohsin", "P", None),                           # Name: Maintenance … (Target 100)
    ("Mohit Berry", "Zainab", "EX", None),
    ("Ajay Mahar", "Manisha Kumari", "EL", None),                      # On Earned Leave.
    ("Pooja Gaur", "Agam Singh Gujral", "BL", "BL"),
    ("Pratibha Singh", "Shivam Girase", "UL", "P"),
    ("Pratibha Singh", "Siddhi Mahipal", "P", "EL"),                   # "esterday" typo
    ("Ayush Vasisht", "Askandha Gupta", "ML", None),
    ("Ribhav Raghav Sharma", "Akash Pardeshi", "EX", None),            # Planned Leave: no type
    ("Gaurang Sahni", "Sumit Chaddha", "SL", None),
    ("Rohit Kumar Guha", "Akshat Jain", "P", None),                    # "ML TM design" is not maternity leave
    ("Nehal Mehta", "Jagjyot Kaur Oberoi", "P", None),                 # "ML explainability"
    ("Nehal Mehta", "Tarif Ali", "EX", None),                          # name line + "- on leave"
    ("Pragya Keshri", "Priyanka Yadav", "CL", "SL"),
    ("Pragya Keshri", "Manisha yadav", "BL", "BL"),
    ("Sanchita Pandey", "Prachi Priya", "SL", "P"),
    ("Disha Kanojia", "Shreya", "EX", None),                           # On-Leave
    ("Suhasinee", "Mahak", "EX", None),
    ("Utkarsh Dwivedi", "Gargi", "P", None),                           # numbered name, bullets below
    ("Bhupesh", "Shitiz Sharma", "EX", None),
    ("Subham Nath", "Diksha Solanki", "P", "P"),                       # "target is" without "Today"
])
def test_sample_statuses(parsed, poster, name, status, yesterday):
    _, e = entry(parsed, poster, name)
    assert e.status.first == status, (e.text, e.status)
    assert (e.yesterday_status.first if e.yesterday_status else None) == yesterday, e.text


def test_self_posts(parsed):
    selfs = {p.poster for p, e in parsed.entries if e.is_self}
    assert selfs == {"Aman Singh", "Srishti Dixit", "Kanika Prasad", "Praveen Sharma", "Shivam Gupta",
                     "Raina Melisha Goveas"}
    _, e = entry(parsed, "Aman Singh", "Aman Singh")
    assert e.status.first == "P" and "pricing page" in e.text


def test_yesterday_references(parsed):
    _, e = entry(parsed, "Paridhi Tiwari", "Paridhi Tiwari")
    assert e.yesterday_ref == "weekday:0"
    assert resolve_yesterday(DEC1, e.yesterday_ref, None) == dt.date(2026, 11, 30)
    _, e = entry(parsed, "Ayush Vasisht", "Femin Antony")
    assert resolve_yesterday(DEC1, e.yesterday_ref, None) == dt.date(2026, 11, 27)     # On Friday
    _, e = entry(parsed, "Nikhil Lakhanpal", "Nikhil Lakhanpal")
    assert e.yesterday_ref == "date:2026-11-30" and e.yesterday_status.first == "SL"
    _, e = entry(parsed, "Rudra Rej", "Aaysha Khan")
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
