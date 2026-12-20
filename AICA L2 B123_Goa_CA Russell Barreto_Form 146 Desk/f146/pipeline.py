"""
pipeline.py - where each Form 146 stands in the filing process, worked out from the database and the
files in its folder (so a step done by hand outside the app still counts).

Stages, in order:
  Draft > Ready for review > Approved > JSON generated > Uploaded and signed (146 ack)
  > 146 downloaded (filed form + ARN) > 145 filed (145 ack known) > 145 downloaded > UDIN downloaded > Complete
"""
import glob
import os

STAGES = ["Draft", "Ready for review", "Approved", "JSON generated", "Uploaded and signed",
          "146 downloaded", "145 filed", "145 downloaded", "UDIN downloaded", "Complete"]

# What the user has to do for a form to move past each stage.
NEXT_STEP = {
    "Draft": "Staff: complete and send for review",
    "Ready for review": "CA: review and approve",
    "Approved": "CA: run (generates JSON, uploads, DSC)",
    "JSON generated": "CA: run (upload and DSC)",
    "Uploaded and signed": "Run: download filed 146 and ARN",
    "146 downloaded": "Client files Form 145 quoting the 146 ack",
    "145 filed": "Run: download 145 from the client's login",
    "145 downloaded": "Run: download the UDIN page",
    "UDIN downloaded": "",
    "Complete": "",
}


def folder_path(root, form):
    return os.path.join(root, form["folder"]) if form.get("folder") else None


def _has(folder, prefix):
    return bool(folder and glob.glob(os.path.join(glob.escape(folder), prefix + "*.pdf")))


def checks(root, form):
    """Dict of step -> bool for one form row from db.forms()."""
    folder = folder_path(root, form)
    st = form.get("status") or "Draft"
    return {
        "approved": st in ("Approved", "Uploaded", "Filed"),
        "json": bool(folder and glob.glob(os.path.join(glob.escape(folder), "*_146_*.json"))) or bool(form.get("ack_no")),
        "uploaded": bool(form.get("ack_no")),
        "f146": _has(folder, "Form 146 - "),
        "a146": _has(folder, "Form 146 ARN - "),
        "filed145": bool(form.get("form145_ack")) or _has(folder, "Form 145"),
        "f145": _has(folder, "Form 145 - ") or _has(folder, "Form 145 ARN - "),
        "udin": _has(folder, "UDIN - "),
        # v2: the tracker needs the 145 form and its ARN separately
        "f145pdf": _has(folder, "Form 145 - "),
        "a145": _has(folder, "Form 145 ARN - "),
    }


def is_done(root, form):
    """v2: done once the UDIN (page in the folder), the 146 and 145 acks, both filed forms and both ARNs are in."""
    from .model import done_parts
    return all(done_parts(form, checks(root, form)).values())


def stage(root, form):
    """(stage name, next step text, checks)."""
    c = checks(root, form)
    st = form.get("status") or "Draft"
    if not c["approved"]:
        s = st if st in STAGES else "Draft"
    elif not c["json"]:
        s = "Approved"
    elif not c["uploaded"]:
        s = "JSON generated"
    elif not (c["f146"] and c["a146"]):
        s = "Uploaded and signed"
    elif not c["filed145"]:
        s = "146 downloaded"
    elif not c["f145"]:
        s = "145 filed"
    elif not c["udin"]:
        s = "145 downloaded"
    else:
        s = "Complete"
    return s, NEXT_STEP.get(s, ""), c


def needs(root, form):
    """Which run steps this form still needs: subset of {'upload', 'dl146', 'dl145', 'udin'}."""
    c = checks(root, form)
    out = set()
    if c["approved"] and not c["uploaded"]:
        out.add("upload")
    if c["uploaded"] and not (c["f146"] and c["a146"]):
        out.add("dl146")
    if c["uploaded"] and not c["f145"]:
        out.add("dl145")
    if (form.get("udin") or (form.get("data") or {}).get("udin")) and not c["udin"]:
        out.add("udin")
    return out
