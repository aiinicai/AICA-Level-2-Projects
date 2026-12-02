"""Preparer details printed on every report. Defaults are the author's; editable in Settings."""
AUTHOR = {
    "name": "CA Reetesh Kumar Jain",
    "membership_no": "407513",
    "batch": "AICA-LVB113",
    "firm": "",
}
PREPARER = dict(AUTHOR)


def set_preparer(name=None, membership_no=None, firm=None):
    PREPARER["name"] = (name or "").strip() or AUTHOR["name"]
    PREPARER["membership_no"] = (membership_no or "").strip() or AUTHOR["membership_no"]
    PREPARER["firm"] = (firm or "").strip()


def prepared_by():
    s = f"Prepared by {PREPARER['name']}, M. No. {PREPARER['membership_no']}"
    if PREPARER["firm"]:
        s += f", {PREPARER['firm']}"
    return s


def credit_line():
    return (f"CMA Assist - AICA Level 2 capstone project by {AUTHOR['name']} "
            f"(M. No. {AUTHOR['membership_no']}, {AUTHOR['batch']})")
