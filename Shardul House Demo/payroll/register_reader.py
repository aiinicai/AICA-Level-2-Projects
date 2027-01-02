"""
Reads the handwritten register with Anthropic's Claude service and prepares
the attendance sheet. Nothing read here enters payroll until you import it.

Only this file uses the internet, and only when you ask it to read a register.
"""
import base64
import io
import json
import math
import statistics
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageOps

from . import attendance_excel as sheet
from .database import to_date
from .service import Problem

URL = "https://api.anthropic.com/v1/messages"
MODEL = "claude-opus-5-6"
LONGEST, TILES = 2576, 4784         # largest picture the service reads in full detail
MAX_PAGES = 6


# ------------------------------------------------------------ pictures
def open_pages(path):
    """Pages of a PDF, or one photo, turned upright as far as can be guessed."""
    try:
        if str(path).lower().endswith(".pdf"):
            import pypdfium2
            pdf = pypdfium2.PdfDocument(str(path))
            try:
                if len(pdf) > MAX_PAGES:
                    raise Problem(f"This PDF has {len(pdf)} pages. Please choose the register of one month only.")
                pages = []
                for page in pdf:
                    scale = 3300 / max(page.get_size())
                    pages.append(page.render(scale=scale).to_pil().convert("RGB"))
            finally:
                pdf.close()
        else:
            pages = [ImageOps.exif_transpose(Image.open(path)).convert("RGB")]
    except Problem:
        raise
    except Exception:
        raise Problem("This file could not be opened. Please choose a PDF or a photo of the register.")
    # an open register is wider than tall, so a tall page is lying on its side
    return [p.rotate(90, expand=True) if p.height > p.width else p for p in pages]


def _tiles(width, height):
    return math.ceil(width / 28) * math.ceil(height / 28)


def _for_sending(picture):
    scale = min(1, LONGEST / max(picture.size))
    while _tiles(int(picture.width * scale), int(picture.height * scale)) > TILES:
        scale *= 0.98
    if scale < 1:
        picture = picture.resize((int(picture.width * scale), int(picture.height * scale)), Image.LANCZOS)
    out = io.BytesIO()
    picture.save(out, "JPEG", quality=90)
    return base64.b64encode(out.getvalue()).decode()


def views(page):
    """The whole page, then its left and right halves enlarged, slightly overlapping."""
    w, h = page.size
    return [("The whole page", page), ("Left half, enlarged", page.crop((0, 0, int(w * 0.55), h))),
            ("Right half, enlarged", page.crop((int(w * 0.45), 0, w, h)))]


# ------------------------------------------------------------- request
def build_request(page, names, types, days, model=MODEL):
    text = {"type": "string"}
    day = {"type": "object", "additionalProperties": False,
           "properties": {"day": {"type": "integer"}, "time_in": text, "time_out": text, "leave": text,
                          "half_day": {"type": "boolean"}, "note": text, "unsure": {"type": "boolean"}},
           "required": ["day", "time_in", "time_out", "leave", "half_day", "note", "unsure"]}
    schema = {"type": "object", "additionalProperties": False, "required": ["columns"],
              "properties": {"columns": {"type": "array", "items": {
                  "type": "object", "additionalProperties": False, "required": ["heading", "employee", "days"],
                  "properties": {"heading": text, "employee": {"type": "string", "enum": names + ["not in list"]},
                                 "days": {"type": "array", "items": day}}}}}}
    sundays = ", ".join(str(d.day) for d in days if d.weekday() == 6)
    instructions = f"""This is an office's handwritten attendance register for {days[0]:%B %Y}, which has {len(days)} days. \
Each employee has a column with an in time and an out time; each row is one date. Copy it exactly.

Employees in the payroll: {", ".join(names)}. The register usually has first names only. \
For a heading that matches nobody, use "not in list".

How to read it:
- Date numbers may be written at the edge of only one of the two facing pages. The rows run across both pages, so \
follow the ruled lines. Sundays this month are {sundays}; use the word "Sunday" in the rows to confirm the alignment.
- Copy times as written, as hour:minute with two digits for the minutes: 11:5 is 11:05. Do not add am or pm.
- Never fill in, correct or estimate a time. If a time is missing, give an empty string. If you cannot read it clearly, \
give your best reading and set unsure to true. Also set unsure to true if the row it belongs to is uncertain.
- Where something is struck out or written over, use the final entry.
- Circles, boxes, ticks and the running numbers beside leaves are only office marks. Ignore them.
- For a leave, put the type in "leave": one of {", ".join(types)}. If only "Leave" is written, use Leave. If another \
type is written, copy its words. Leave the times empty.
- For a holiday, put Holiday in "leave" and the words written in "note".
- "1/2" or 0.5 beside a day means half_day is true; give its times too.
- If times are written on a Sunday, the person worked that Sunday: copy them.
- Skip a Sunday with no times. Otherwise give every date, 1 to {len(days)}, including blank ones.
- Put other words, such as WFH, in "note"."""
    content = []
    for title, picture in views(page):
        content += [{"type": "text", "text": title + ":"},
                    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                 "data": _for_sending(picture)}}]
    content.append({"type": "text", "text": instructions})
    return {"model": model, "max_tokens": 64000, "stream": True,
            "messages": [{"role": "user", "content": content}],
            "output_config": {"format": {"type": "json_schema", "schema": schema}}}


def _explain(code, body):
    try:
        said = json.loads(body)["error"]["message"]
    except Exception:
        said = ""
    if code == 401:
        return "The service did not accept the API key. Please check it in Settings."
    if code == 403:
        return "This API key is not allowed to use the service. " + said
    if code == 404:
        return "The service does not know this model name. Please check it in Settings. " + said
    if "credit" in said.lower():
        return "The API account has no credit left. Please add credit at platform.claude.com."
    if code == 429:
        return "The service's usage limit was reached. Please wait a few minutes and try again. " + said
    if code >= 500:
        return "The service is busy or unavailable. Please try again after a few minutes."
    return f"The service could not process this request ({code}). {said}"


def send(request, key, url=URL):
    """Sends one request and returns the text of the answer."""
    call = urllib.request.Request(url, json.dumps(request).encode(), {
        "content-type": "application/json", "anthropic-version": "2026-10-21", "authorization": f"Bearer {key}"})
    parts, reason = [], None
    try:
        with urllib.request.urlopen(call, timeout=300) as answer:
            for raw in answer:
                line = raw.decode("utf-8").strip()
                if not line.startswith("data:"):
                    continue
                event = json.loads(line[5:])
                if event["type"] == "content_block_delta" and event["delta"]["type"] == "text_delta":
                    parts.append(event["delta"]["text"])
                elif event["type"] == "message_delta":
                    reason = event["delta"].get("stop_reason") or reason
                elif event["type"] == "error":
                    raise Problem("The service stopped while reading. Please try again. "
                                  + event["error"].get("message", ""))
    except urllib.error.HTTPError as error:
        raise Problem(_explain(error.code, error.read()))
    except OSError:
        raise Problem("The service could not be reached. Please check the internet connection and try again.")
    if reason != "end_turn":
        raise Problem("The service did not finish reading this page. Please try again, or use a clearer scan.")
    return "".join(parts)


def test_connection(key, model=MODEL):
    send({"model": model, "max_tokens": 2000, "stream": True,
          "messages": [{"role": "user", "content": "Reply with the word Ready."}]}, key)


def read_page(page, names, types, days, key, model=MODEL, twice=True, url=URL):
    """One or two independent readings of a page."""
    request = build_request(page, names, types, days, model)
    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(send, request, key, url) for _ in range(2 if twice else 1)]
        try:
            return [json.loads(job.result()) for job in jobs]
        except ValueError:
            raise Problem("The service's answer was incomplete. Please try again.")


# ------------------------------------------------ checking the reading
def _tidy(readings, types):
    """{employee name: {day: entry}} from one reading; text that is not a time is kept as a doubt."""
    known = {t.lower(): t for t in types}
    found, skipped = {}, []
    for column in readings["columns"]:
        name = column["employee"]
        if name == "not in list":
            skipped.append(column["heading"])
            continue
        mine = found.setdefault(name, {})
        for d in column["days"]:
            x = dict(time_in=None, time_out=None, leave="", half=bool(d["half_day"]), note=d["note"].strip(), doubts=[])
            for key, leaving in (("time_in", False), ("time_out", True)):
                try:
                    x[key] = sheet.read_time(d[key], leaving)
                except ValueError:
                    x["doubts"].append(f"'{d[key]}' is not a time")
            leave = d["leave"].strip()
            if leave.lower() in known:
                x["leave"] = known[leave.lower()]
            elif leave and leave.lower() not in ("sunday", "holiday"):
                x["leave"] = "Leave"
                x["doubts"].append(f"register says '{leave}'")
            elif leave.lower() == "holiday":
                x["holiday"] = x["note"] or "Holiday"
            if d["unsure"]:
                x["doubts"].append("writing not clear")
            if x["leave"] and not x["half"] and (x["time_in"] is not None or x["time_out"] is not None):
                x["doubts"].append("both times and leave are written")
            mine[d["day"]] = x
    return found, skipped


def _words(x):
    if x is None:
        return "nothing"
    times = f"{sheet.show_time(x['time_in']) or 'blank'} to {sheet.show_time(x['time_out']) or 'blank'}"
    if x["leave"]:
        return x["leave"] + (f" (half day), {times}" if x["half"] else "")
    return "nothing" if times == "blank to blank" else times


def combine(pages, staff, types, days, holidays):
    """
    pages: the readings of each page. staff: [(name, joined, left)].
    Returns (entries, doubts, notes): what goes in the sheet, and what to check.
    """
    entries, doubts, notes = {}, {}, []
    for readings in pages:
        tidy = [_tidy(r, types) for r in readings]
        for heading in {h for _, skipped in tidy for h in skipped}:
            notes.append(f"Column '{heading}' was not matched to any employee")
        for name in dict.fromkeys(n for found, _ in tidy for n in found):
            mine, why = entries.setdefault(name, {}), doubts.setdefault(name, {})
            for day in days:
                seen = [found.get(name, {}).get(day.day) for found, _ in tidy]
                x = next((s for s in seen if s), None)
                if x is None:
                    continue
                reasons = list(dict.fromkeys(d for s in seen if s for d in s["doubts"]))
                if len(seen) == 2 and _words(seen[0]) != _words(seen[1]):
                    reasons.append(f"two readings differ: {_words(seen[0])} / {_words(seen[1])}")
                if x.get("holiday") and day not in holidays:
                    reasons.append(f"register says '{x['holiday']}'; add it to Holidays in Settings, or choose a leave")
                leave = "0.5" if x["half"] else "1" if x["leave"] else "0"
                if _words(x) != "nothing" or x["half"]:
                    mine[day] = dict(time_in=x["time_in"], time_out=x["time_out"], leave_days=leave,
                                     leave_type=x["leave"] or "Leave", note=x["note"])
                if reasons:
                    why[day] = reasons
    for name, joined, left in staff:
        if name not in entries:
            continue
        mine, why = entries[name], doubts[name]
        usual = {k: statistics.median(v) for k in ("time_in", "time_out")
                 if (v := [x[k] for d, x in mine.items() if x[k] is not None and d.weekday() != 6])}
        for day in days:
            if day < joined or (left and day > left):
                continue
            x, off = mine.get(day), day.weekday() == 6 or day in holidays
            add = why.setdefault(day, []).append
            if x is None:
                if not off and not why[day]:
                    add("nothing read for this day")
            else:
                if off and x["leave_days"] == "0":
                    add("times on a Sunday or holiday: this earns a day of leave")
                elif x["leave_days"] == "0":
                    for key, what in (("time_in", "in"), ("time_out", "out")):
                        if x[key] is None:
                            add(f"{what} time is missing")
                        elif abs(x[key] - usual[key]) > 90:
                            add(f"{what} time is unusual for this person")
            if not why[day]:
                del why[day]
    return entries, doubts, notes


def make_sheet(payroll, year, month, pages, pictures, path):
    """Writes the Excel sheet. Returns (employees read, entries to check, notes)."""
    staff = payroll_staff(payroll, year, month)
    types = leave_types(payroll)
    days = payroll.days(year, month)
    holidays = {to_date(r["day"]) for r in payroll.db.rows("SELECT day FROM holidays")}
    entries, doubts, notes = combine(pages, staff, types, days, holidays)
    if not entries:
        raise Problem("No employee of this month was found in the register. Please check the month and the picture.")
    sheet.make_template(payroll, year, month, path, entries, doubts, pictures, notes)
    return list(entries), sum(len(d) for d in doubts.values()), notes


def payroll_staff(payroll, year, month):
    return [(e["name"], to_date(e["joined"]) or sheet.LONG_AGO, to_date(e["left_on"]))
            for e in sheet._staff(payroll, year, month)]


def leave_types(payroll):
    return [r["name"] for r in payroll.db.rows("SELECT name FROM leave_types ORDER BY discretionary, name")]
