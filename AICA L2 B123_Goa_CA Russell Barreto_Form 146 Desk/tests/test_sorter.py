import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reportlab.pdfgen import canvas
from f146 import sorter

def mk(path, lines):
    c = canvas.Canvas(path); y = 800
    for l in lines: c.drawString(50, y, l); y -= 20
    c.save()

def test():
    src, root = tempfile.mkdtemp(), tempfile.mkdtemp()
    mk(f"{src}/a.pdf", ["FORM NO. 146", "Acknowledgement Number 123456789012345", "AAACD1234E"])
    mk(f"{src}/b.pdf", ["FORM NO. 145 PART C", "Form 146 acknowledgement 123456789012345"])
    mk(f"{src}/c.pdf", ["Unique Document Identification Number", "26123456ABCDEF1234"])
    mk(f"{src}/d.pdf", ["FORM NO. 146", "AAACD1234E Other Vendor Ltd 999.00"])
    forms = [{"id": 1, "ack_no": "123456789012345", "udin": "26123456ABCDEF1234", "client_pan": "AAACD1234E",
              "remittee_name": "Example Systems Ltd", "amount_foreign": 1200, "folder": "2026-12-30 DEMO - Example - GBP 1,200.00"}]
    res = sorter.sort_folder(src, root, forms)
    got = {r["file"]: (r["kind"], os.path.basename(r["moved_to"] or "-")) for r in res}
    assert got["a.pdf"] == ("146", "Form 146 - 123456789012345.pdf"), got
    assert got["b.pdf"][0] == "145" and got["b.pdf"][1].startswith("Form 145 - "), got
    assert got["c.pdf"] == ("UDIN", "UDIN - 26123456ABCDEF1234.pdf"), got
    assert got["d.pdf"] == ("146", "-"), got
    print("ok", got)


SAMPLES = os.environ.get("F146_SAMPLES", "/home/user/samples")


def test_real():
    """Real portal downloads (kept outside the project, never committed). Skipped when absent."""
    if not os.path.exists(f"{SAMPLES}/146_filed_a.pdf"):
        print("skip real samples"); return
    import shutil
    from f146 import importers
    forms = []
    for i, n in enumerate(["a", "b"], 1):
        c, r, d = importers.from_pdf(f"{SAMPLES}/146_filed_{n}.pdf")
        forms.append({"id": i, "ack_no": d["ack_no"], "client_pan": c["pan"], "remittee_name": r["name"],
                      "amount_foreign": d["remittance"]["amount_foreign"], "tds_amount": d["tds"]["amount"],
                      "net_foreign": d["tds"]["net_foreign"], "folder": f"F{i}"})
    for only_a in (True, False):
        src, root = tempfile.mkdtemp(), tempfile.mkdtemp()
        for f in ["146_filed_a", "146_arn_a", "145_arn_a", "udin_a"] + ([] if only_a else ["146_filed_b"]):
            shutil.copy(f"{SAMPLES}/{f}.pdf", src)
        res = {r["file"]: r for r in sorter.sort_folder(src, root, forms[:1] if only_a else forms)}
        k = {f: (r["kind"], r["form_id"], os.path.basename(r["moved_to"] or "-")) for f, r in res.items()}
        a = forms[0]["ack_no"]          # real numbers come from the samples, never from this file
        assert k["146_filed_a.pdf"] == ("146", 1, f"Form 146 - {a}.pdf"), k
        assert k["146_arn_a.pdf"] == ("146 ARN", 1, f"Form 146 ARN - {a}.pdf"), k
        assert k["udin_a.pdf"][:2] == ("UDIN", 1) and k["udin_a.pdf"][2].startswith("UDIN - "), k
        assert set(res["146_filed_a.pdf"]["learned"]) == {"udin"}, res
        if only_a:
            f145 = res["145_arn_a.pdf"]["learned"]["form145_ack"]
            assert k["145_arn_a.pdf"] == ("145 ARN", 1, f"Form 145 ARN - {f145}.pdf"), k
        else:
            assert k["146_filed_b.pdf"] == ("146", 2, f"Form 146 - {forms[1]['ack_no']}.pdf"), k
            assert k["145_arn_a.pdf"][1] is None, k   # two open forms: left for the user
        print("ok real", "only a" if only_a else "a+b", k)

if __name__ == "__main__":
    test()
    test_real()
