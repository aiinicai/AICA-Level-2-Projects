"""Downloads the last month of NSE files slowly, newest day first. Safe to stop and run again.

    python update_data.py          download what is missing from the last 31 days
    python update_data.py --wait   the same, but wait and resume if NSE refuses a request
"""
import argparse
import sys
import time
from datetime import timedelta

import requests

import nse_data as nse
from indices import CONFIRMED, MEMBER_FILES


def fill_weekends(days):
    """Fetch a weekend session (such as Budget day) if Monday's previous close shows one is missing."""
    for a, b in zip(days, days[1:]):
        weekend = [a + timedelta(i) for i in range(1, (b - a).days) if (a + timedelta(i)).weekday() >= 5]
        weekend = [d for d in weekend if d not in nse.no_report_days()]
        if not weekend:
            continue
        x = nse.load_eod(a, False).merge(nse.load_eod(b, False), on="symbol")
        if (x["close_x"] != x["prev_y"]).mean() > 0.5:
            for d in weekend:
                try:
                    nse.load_eod(d, older=True)
                    nse.load_index_day(d, older=True)
                    print(f"{d:%d %b %Y}  weekend session added", flush=True)
                except nse.NoReport:
                    nse.mark_no_report(d)


def get_lists(confirmed):
    """Download missing company lists. Unconfirmed file names are tried once only."""
    tried = nse.DATA / "lists_not_found.txt"
    skip = set(tried.read_text(encoding="utf-8").splitlines()) if tried.exists() else set()
    for name in MEMBER_FILES:
        if (name in CONFIRMED) != confirmed or nse.has_members(name) or name in skip:
            continue
        if not nse.download_members(name):
            skip.add(name)
            nse.write(tried, "\n".join(sorted(skip)).encode("utf-8"))
    print(f"Company lists: {sum(map(nse.has_members, MEMBER_FILES))} of {len(MEMBER_FILES)}", flush=True)


def missing_days(start, end):
    """Weekdays in the range not stored yet, and whether they will join the latest stored history.

    Indicators need continuous days, so the range is stretched to meet the stored history when that keeps
    the download within 31 days. Otherwise the days stand on their own.
    """
    stored = set(nse.stored_days()) & set(nse.stored_days(nse.IDX))
    closed = nse.no_report_days()

    def gaps(a, b):
        a, b = max(a, nse.OLDEST), min(b, nse.today_ist())
        days = [a + timedelta(i) for i in range((b - a).days + 1)]
        return [d for d in days if d.weekday() < 5 and d not in stored and d not in closed]

    asked, run = gaps(start, end), nse.unbroken_days(max(stored)) if stored else []
    if not asked or not run:
        return asked, True
    wide = gaps(min(start, run[-1] + timedelta(1)), max(end, run[0] - timedelta(1)))
    return (wide, True) if (wide[-1] - wide[0]).days < nse.HISTORY_DAYS else (asked, False)


def get_days(days, tell=lambda done, day: None):
    """Download these days, at most 31 at a time. Returns the days NSE had."""
    if (days[-1] - days[0]).days >= nse.HISTORY_DAYS:
        raise ValueError("More than 31 days in one download")
    # Work outwards from the stored history, so that stopping early leaves no hole.
    stored = before = nse.stored_days(nse.IDX)
    if stored and days[0] < stored[-1]:
        days = days[::-1]
    got = []
    for i, day in enumerate(days):
        tell(i, day)
        try:
            nse.load_eod(day, older=True)
            nse.load_index_day(day, older=True)
            got.append(day)
        except nse.NoReport:
            if day < nse.today_ist():
                nse.mark_no_report(day)
    got.sort()
    week = lambda d: tuple(d.isocalendar())[:2]
    weeks = {week(d) for d in nse.stored_days(nse.PE)}
    for day in got[::-1]:
        if day == got[-1] or week(day) not in weeks:
            try:
                nse.load_bundle(day)
                nse.load_pe(day)
                weeks.add(week(day))
            except nse.NoReport:
                pass
    if got:
        near = [d for d in nse.stored_days() if got[0] - timedelta(5) <= d <= got[-1] + timedelta(5)]
        fill_weekends(near)
    return sorted(set(got) | (set(nse.stored_days(nse.IDX)) - set(before)))


def main():
    nse.TRIES = 3
    today = nse.today_ist()
    day, got = today, []
    week = lambda d: tuple(d.isocalendar())[:2]
    weeks = {week(d) for d in nse.stored_days(nse.PE)}
    while day >= nse.first_day():
        if day.weekday() < 5 and day not in nse.no_report_days():
            try:
                nse.load_eod(day)
                nse.load_index_day(day)
                got.append(day)
                # Weekly is enough here: each file lists ex-dates for the days that follow.
                if len(got) == 1 or week(day) not in weeks:
                    try:
                        nse.load_bundle(day)
                        nse.load_pe(day)
                        weeks.add(week(day))
                    except nse.NoReport:
                        pass
                if len(got) % 5 == 0:
                    print(f"{len(got)} sessions, back to {day:%d %b %Y}", flush=True)
            except nse.NoReport:
                if day < today:
                    nse.mark_no_report(day)
        day -= timedelta(days=1)
    fill_weekends(got[::-1])
    get_lists(confirmed=True)
    get_lists(confirmed=False)
    print(f"Done: {len(got)} sessions", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--wait", action="store_true", help="if NSE refuses, wait and resume, up to 3 times")
    args = ap.parse_args()
    waits = 0
    while True:
        try:
            main()
            break
        except nse.Paused as e:
            if not args.wait or waits == 3:
                sys.exit(f"NSE refused a request, so downloading is paused until {e}. "
                         "Progress is saved; run this again later.")
            waits += 1
            print(f"NSE refused a request. Waiting until {e}.", flush=True)
            while nse.paused_until():
                time.sleep(30)
        except requests.RequestException as e:
            sys.exit(f"Connection problem ({type(e).__name__}). Progress is saved; run this again.")
