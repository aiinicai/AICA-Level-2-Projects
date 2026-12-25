import os, io, sqlite3, random, datetime as dt
import pandas as pd, streamlit as st, plotly.express as px
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table
from reportlab.lib.styles import getSampleStyleSheet
from pptx import Presentation

DATA = os.path.join(os.path.expanduser("~"), "ICFR_USBank_Data")
os.makedirs(DATA + "/evidence", exist_ok=True)
st.set_page_config("Sample US Bank Inc", layout="wide")
src = st.sidebar.radio("Data source", ["From system","From Excel"])
db = sqlite3.connect(DATA + ("/icfr.db" if src == "From system" else "/excel.db"))
today = dt.date.today()

def save(name, df, mode="replace"): df.to_sql(name, db, if_exists=mode, index=False)
def load(name): return pd.read_sql(f"select * from {name}", db)
def log(user, action): save("audit", pd.DataFrame([[str(dt.datetime.now())[:19], user, action]], columns=["time","user","action"]), "append")

def seed():
    random.seed(1)
    rcm = [("C01","Wire Transfers","New York","Unauthorized wire","Dual authorization of wires","Occurrence","11 Control activities","Emma","Daily","Key","Automated"),
     ("C02","BSA/AML","Dallas","Missed CTR filing","Review cash over $10,000 and structuring","Completeness","10 Selects control activities","James","Daily","Key","Manual"),
     ("C03","CECL Allowance","Charlotte","Misstated credit loss allowance","Committee reviews CECL model and overlays","Valuation","7 Identifies and analyzes risk","Olivia","Quarterly","Key","Manual"),
     ("C04","Deposits","Chicago","Dormant account misuse","Review activity on dormant accounts","Occurrence","16 Ongoing evaluations","Noah","Weekly","Non-key","Manual"),
     ("C05","ITGC Core Banking","New York","Unauthorized access","Quarterly user access review","Existence","11 Technology controls","Ava","Quarterly","Key","Manual")]
    save("rcm", pd.DataFrame(rcm, columns="id process entity risk control assertion coso owner frequency key type".split()))
    tx = [[f"T{i:03}", str(today-dt.timedelta(random.randint(1,60))), random.choice(["Alpha","Beta","Gamma","Delta"]), random.randint(5,95)*1000+random.randint(1,999), random.choice(["u1","u2"]), random.choice(["u3","u4"]), "Active"] for i in range(1,121)]
    tx[5][2:4] = tx[4][2:4]; tx[5][1] = tx[4][1]; tx[10][5] = tx[10][4]; tx[20][3] = 99500; tx[30][3] = 500000; tx[50][3] = 9800; tx[51][3] = 9900; tx[40][6] = "Dormant"
    save("bank", pd.DataFrame(tx, columns="txn date vendor amount maker checker account".split()))
    save("users", pd.DataFrame([["asha","Vendor Master","Active","Active","No"],["asha","Payments","Active","Active","No"],["ravi","Journal Post","Active","Active","No"],["kiran","Payments","Left","Active","No"],["admin2","DB Admin","Active","Active","Yes"],["meena","Journal Approve","Active","Active","No"]], columns="user role hr_status access privileged".split()))
    save("changes", pd.DataFrame([["CH1","dev1","mgr1","Yes"],["CH2","dev1","dev1","Yes"],["CH3","dev2","","No"]], columns="change developer approver tested".split()))
    save("tests", pd.DataFrame(columns="id period samples exceptions result tester reviewer status evidence".split()))
    save("defs", pd.DataFrame([["D1","C01","Dual authorization missing",1500000,"Possible","Emma","Enforce system block",str(today-dt.timedelta(45)),"Open"],["D2","C02","Late CTR review",300000,"Possible","James","Add daily queue",str(today-dt.timedelta(100)),"Open"],["D3","C03","Overlay not documented",6000000,"Possible","Olivia","Document overlays",str(today-dt.timedelta(20)),"Open"],["D4","C05","Access review late",50000,"Remote","Ava","Calendar reminder",str(today-dt.timedelta(70)),"Closed"]], columns="id control issue amount likelihood owner action raised status".split()))
    save("certs", pd.DataFrame(columns="quarter owner response remarks date".split()))
    save("audit", pd.DataFrame(columns="time user action".split()))

if not db.execute("select 1 from sqlite_master where name='audit'").fetchone(): seed()

def classify(r, mat):
    if r.likelihood == "Remote": return "Control Deficiency"
    if r.amount >= mat: return "Material Weakness"
    return "Significant Deficiency" if r.amount >= 0.2*mat else "Control Deficiency"

def add_def(control, issue, amount, user):
    n = len(load("defs")) + 1
    save("defs", pd.DataFrame([[f"D{n}",control,issue,amount,"Possible",user,"To be decided",str(today),"Open"]], columns=load("defs").columns), "append")
    log(user, f"Deficiency D{n} logged")

st.sidebar.markdown("## Sample US Bank Inc")
TABLES = ["rcm","bank","users","changes","defs","tests","certs"]
if src == "From Excel":
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        for t in TABLES: load(t).to_excel(w, sheet_name=t, index=False)
    st.sidebar.download_button("Download Excel template", buf.getvalue(), "SampleUSBank_template.xlsx")
    up = st.sidebar.file_uploader("Upload Excel", type="xlsx")
    if up and st.sidebar.button("Import Excel"):
        try:
            book = pd.read_excel(up, sheet_name=None); good = {}
            for t in [t for t in TABLES if t in book]:
                d = book[t]; cols = list(load(t).columns)
                if not set(cols) <= set(d.columns): raise ValueError(f"Sheet {t} needs columns: {cols}")
                d = d[cols].copy()
                for c in ["date","raised"]:
                    if c in d:
                        if d[c].isna().any(): raise ValueError(f"Sheet {t}: blank {c}")
                        d[c] = pd.to_datetime(d[c]).dt.date.astype(str)
                if "amount" in d: d["amount"] = pd.to_numeric(d["amount"]).fillna(0)
                good[t] = d
            if not good: raise ValueError("No matching sheets found")
            for t, d in good.items(): save(t, d)
            save("imported", pd.DataFrame({"file":[up.name]})); log("Excel import", up.name); st.sidebar.success("Imported: " + ", ".join(good))
        except Exception as e: st.sidebar.error(str(e))
    if db.execute("select 1 from sqlite_master where name='imported'").fetchone(): st.sidebar.info("Using: " + load("imported").file[0])
    else: st.sidebar.warning("No Excel imported yet. Showing sample data.")
user = st.sidebar.text_input("Your name", "Auditor")
mat = st.sidebar.number_input("Materiality ($)", 1, value=5000000)
st.markdown("""<style>
[data-testid="stSidebar"]{background:linear-gradient(160deg,#0b1f4d,#5b2a86)}
[data-testid="stSidebar"] h2,[data-testid="stSidebar"] p,[data-testid="stSidebar"] label{color:#fff}
[data-testid="stSidebar"] input{color:#111}
[data-testid="stSidebar"] [role=radiogroup] label{background:#ffffff22;border-radius:10px;padding:8px 12px;margin:3px 0;width:100%}
.card{border-radius:14px;padding:16px;color:#fff;text-align:center}.card b{font-size:30px;display:block}
</style>""", unsafe_allow_html=True)
menu = {"0":"🏦 Executive Dashboard","1":"📋 Risk & Control Matrix","2":"🧪 Control Testing","3":"📡 Continuous Monitoring","4":"🛠️ Deficiencies","5":"🔐 ITGC & Access","6":"✍️ SOX 302 Certification","7":"📊 Audit Committee MIS","8":"🤖 AI Assistant"}
page = st.sidebar.radio("Menu", [f"{k} {v}" for k, v in menu.items()])
st.title(page[2:]); st.caption("Sample US Bank Inc - demonstration model. All data is fictitious. Source: " + src)
defs = load("defs")
defs["class"] = [classify(r, mat) for r in defs.itertuples()]
defs["age_days"] = [(today - dt.date.fromisoformat(d)).days for d in defs.raised]

def editor(name, label):
    st.subheader(label)
    new = st.data_editor(load(name), num_rows="dynamic", key=name)
    if st.button("Save " + label):
        save(name, new); log(user, "Edited " + name); st.success("Saved")

if page[0] == "0":
    op = defs[defs.status == "Open"]; rcm = load("rcm")
    cards = [("Open issues", len(op), "#2563eb"), ("Material weaknesses", int((op["class"] == "Material Weakness").sum()), "#dc2626"), ("Significant deficiencies", int((op["class"] == "Significant Deficiency").sum()), "#d97706"), ("Open over 60 days", int((op.age_days > 60).sum()), "#7c3aed"), ("Key controls", int((rcm.key == "Key").sum()), "#059669")]
    for col, (n, v, clr) in zip(st.columns(5), cards):
        col.markdown(f'<div class="card" style="background:{clr}">{n}<b>{v}</b></div>', unsafe_allow_html=True)
    if (op["class"] == "Material Weakness").any(): st.error("Overall ICFR status: RED - an open material weakness means ICFR cannot be concluded effective.")
    elif (op["class"] == "Significant Deficiency").any(): st.warning("Overall status: AMBER - report significant deficiencies to the Audit Committee.")
    else: st.success("Overall status: GREEN")
    m = op.merge(rcm[["id","process","entity"]], left_on="control", right_on="id", how="left")
    colors = {"Material Weakness":"#dc2626","Significant Deficiency":"#f59e0b","Control Deficiency":"#2563eb"}
    x, y = st.columns(2)
    x.plotly_chart(px.pie(m, names="class", hole=.55, color="class", color_discrete_map=colors, title="Open issues by severity"))
    y.plotly_chart(px.bar(m, x="process", y="amount", color="class", color_discrete_map=colors, title="Exposure by process ($)"))
    x.plotly_chart(px.density_heatmap(m, x="entity", y="process", text_auto=True, color_continuous_scale="YlOrRd", title="Heatmap: open issues"))
    y.plotly_chart(px.bar(m, x="id_x" if "id_x" in m else "id", y="age_days", color="class", color_discrete_map=colors, title="Ageing of open issues (days)"))
    st.subheader("Items for management attention")
    st.dataframe(m.sort_values("amount", ascending=False)[["control","process","issue","class","amount","owner","action","age_days"]])
    st.caption("Frameworks: SOX 302/404, FDICIA / 12 CFR Part 363, COSO 2013, PCAOB AS 2201. Part 363 ICFR reporting applies from $5 billion of total assets (from 2026).")
elif page[0] == "1":
    editor("rcm", "Risk and control matrix")
elif page[0] == "2":
    rcm = load("rcm"); cid = st.selectbox("Control", rcm.id)
    c = rcm[rcm.id == cid].iloc[0]; st.write(c.control, "|", c.frequency)
    size = {"Daily":25,"Weekly":5,"Monthly":2,"Quarterly":2,"Annual":1}.get(c.frequency, 25)
    seed_no = st.number_input("Random seed", 1, value=42)
    bank = load("bank"); sample = bank.sample(min(size, len(bank)), random_state=int(seed_no))
    st.write("Test plan: inspect evidence for each sample (illustrative sample size:", size, ")"); st.dataframe(sample)
    ev = st.file_uploader("Evidence")
    exc = st.number_input("Exceptions found", 0, size)
    if st.button("Submit test"):
        path = ""
        if ev:
            path = f"{DATA}/evidence/{cid}_{os.path.basename(ev.name)}"
            open(path, "wb").write(ev.getbuffer())
        res = "Fail" if exc else "Pass"
        save("tests", pd.DataFrame([[cid,str(today),size,exc,res,user,"","Pending review",path]], columns=load("tests").columns), "append")
        log(user, f"Tested {cid}: {res}")
        if exc: add_def(cid, f"{exc} exception(s) in testing", 0, user)
    t = load("tests"); st.dataframe(t)
    if len(t):
        i = st.selectbox("Row to sign off", t.index)
        if st.button("Reviewer sign-off"):
            if user == t.tester[i]: st.error("Reviewer must differ from tester")
            else:
                t.loc[i, ["reviewer","status"]] = [user, "Signed off"]; save("tests", t); log(user, f"Signed off {t.id[i]}"); st.rerun()
elif page[0] == "3":
    b = load("bank"); limit = st.number_input("Approval limit", value=100000)
    rules = {"Duplicate payment": b.duplicated(["date","vendor","amount"], keep=False),
      "Maker is checker": b.maker == b.checker,
      "Just below limit": b.amount.between(limit*0.98, limit-1),
      "Large round amount": (b.amount >= limit) & (b.amount % 10000 == 0),
      "Weekend posting": pd.to_datetime(b.date).dt.dayofweek >= 5,
      "Dormant account used": b.account == "Dormant",
      "Possible CTR structuring": b.amount.between(9000, 9999)}
    ex = pd.concat([b[m].assign(rule=n) for n, m in rules.items()])
    st.bar_chart(ex.rule.value_counts()); st.dataframe(ex)
    r = st.selectbox("Rule to log", list(rules))
    if st.button("Log as deficiency"):
        add_def("C02" if r == "Possible CTR structuring" else "C01", "CCM: " + r, int(b[rules[r]].amount.sum()), user); st.success("Logged")
    up = st.file_uploader("Replace bank data (CSV, same columns)", type="csv")
    if up and st.button("Import"):
        new = pd.read_csv(up)
        if set(b.columns) <= set(new.columns): save("bank", new); log(user, "Imported bank data"); st.rerun()
        else: st.error("Columns needed: " + ", ".join(b.columns))
elif page[0] == "4":
    st.info("Simplified scoring. Final classification needs professional judgment.")
    st.dataframe(defs); editor("defs", "Action plans")
elif page[0] == "5":
    u = load("users"); ch = load("changes")
    conflicts = [("Vendor Master","Payments"),("Journal Post","Journal Approve")]
    roles = u[u.access == "Active"].groupby("user").role.apply(set)
    st.subheader("SoD conflicts"); st.table([{"user":n,"conflict":f"{a} + {b}"} for n, r in roles.items() for a, b in conflicts if a in r and b in r])
    st.subheader("Terminated users with access"); st.dataframe(u[(u.hr_status == "Left") & (u.access == "Active")])
    st.subheader("Privileged access"); st.dataframe(u[u.privileged == "Yes"])
    st.subheader("Change management exceptions"); st.dataframe(ch[(ch.developer == ch.approver) | (ch.approver.fillna("") == "") | (ch.tested != "Yes")])
    editor("users", "User access review"); editor("changes", "Change register")
elif page[0] == "6":
    q = st.selectbox("Quarter", ["Q1 2026","Q2 2026","Q3 2026","Q4 2026"])
    owners = sorted(load("rcm").owner.dropna().unique()); certs = load("certs")
    o = st.selectbox("Control owner", owners)
    resp = st.radio("My controls operated effectively", ["Yes","With exceptions","No"]); rem = st.text_area("Remarks")
    if st.button("Submit certification"):
        save("certs", pd.DataFrame([[q,o,resp,rem,str(today)]], columns=certs.columns), "append"); log(user, f"Certification {q} by {o}"); st.rerun()
    st.dataframe(certs[certs.quarter == q])
    for p in [x for x in owners if x not in set(certs[certs.quarter == q].owner)]:
        st.download_button(f"Reminder email: {p}", f"Subject: Certification pending {q}\n\nDear {p},\nPlease submit your sub-certification.\n\nRegards,\n{user}", f"reminder_{p}.txt")
    st.subheader("Audit trail"); st.dataframe(load("audit"))
elif page[0] == "7":
    m = defs.merge(load("rcm")[["id","process","entity"]].rename(columns={"id":"control"}), on="control", how="left")
    op = m[m.status == "Open"]; colors = {"Material Weakness":"#b91c1c","Significant Deficiency":"#f59e0b","Control Deficiency":"#2563eb"}
    st.markdown('<div style="padding:18px;border-radius:16px;color:#fff;font-size:26px;font-weight:700;background:linear-gradient(90deg,#1d4ed8,#7c3aed,#be185d)">Sample US Bank Inc - Audit Committee MIS</div><br>', unsafe_allow_html=True)
    cards = [("Open issues",len(op),"#1d4ed8"),("Material weaknesses",int((op["class"]=="Material Weakness").sum()),"#b91c1c"),("Significant deficiencies",int((op["class"]=="Significant Deficiency").sum()),"#b45309"),("Open over 60 days",int((op.age_days>60).sum()),"#6d28d9"),("Tests done",len(load("tests")),"#047857")]
    for col, (n, v, c) in zip(st.columns(5), cards):
        col.markdown(f'<div style="background:{c};color:#fff;border-radius:16px;padding:16px">{n}<div style="font-size:34px;font-weight:700">{v}</div></div>', unsafe_allow_html=True)
    if len(op):
        x, y = st.columns(2)
        x.plotly_chart(px.bar(op, x="amount", y="process", color="class", orientation="h", color_discrete_map=colors, title="Exposure by process ($)"))
        y.plotly_chart(px.density_heatmap(op, x="entity", y="process", text_auto=True, color_continuous_scale=["#bbf7d0","#fde68a","#b91c1c"], title="Heatmap: open issues"))
        st.subheader("For the Committee's attention")
        t = op.sort_values("amount", ascending=False)[["issue","class","owner","age_days"]]
        st.dataframe(t.style.apply(lambda r: [f"background-color:{colors[r['class']]};color:white" if c == "class" else "" for c in r.index], axis=1), hide_index=True)
    st.subheader("Audit Committee pack"); rows = [["ID","Control","Class","Age","Status"]] + defs[["id","control","class","age_days","status"]].astype(str).values.tolist()
    pdf = io.BytesIO(); s = getSampleStyleSheet()
    SimpleDocTemplate(pdf).build([Paragraph("Sample US Bank Inc - Audit Committee Pack", s["Title"]), Table(rows)])
    st.download_button("Download PDF", pdf.getvalue(), "AC_pack.pdf")
    pr = Presentation(); sl = pr.slides.add_slide(pr.slide_layouts[1]); sl.shapes.title.text = "Sample US Bank Inc - Deficiencies"
    sl.placeholders[1].text = defs["class"].value_counts().to_string()
    ppt = io.BytesIO(); pr.save(ppt); st.download_button("Download PPT", ppt.getvalue(), "AC_pack.pptx")
else:
    task = st.radio("Task", ["Ask a question","Review control description","Draft deficiency"])
    key = st.text_input("Claude API key (optional, paid)", type="password")
    rcm = load("rcm")
    if task == "Draft deficiency":
        d = defs.loc[defs.id == st.selectbox("Deficiency", defs.id)].iloc[0]
        text = f"Condition: {d.issue} (control {d.control}).\nCriteria: control should operate as designed.\nCause: [to be confirmed].\nEffect: exposure ${d.amount}; classified {d['class']}.\nRecommendation: {d.action}."
        prompt = "Improve this draft without inventing facts:\n" + text
    else:
        text = st.text_area("Question or control description")
        words = text.lower().split()
        ctx = pd.concat([rcm.astype(str).agg(" | ".join, axis=1), defs.astype(str).agg(" | ".join, axis=1)])
        hits = [x for x in ctx if any(w in x.lower() for w in words if len(w) > 2)]
        prompt = f"Records:\n{chr(10).join(hits[:15])}\n\n{task}: {text}"
    if st.button("Run"):
        if key:
            try:
                import anthropic
                r = anthropic.Anthropic(api_key=key).messages.create(model="claude-sonnet-5-6", max_tokens=2000, messages=[{"role":"user","content":prompt}])
                st.write("".join(x.text for x in r.content if x.type == "text"))
            except Exception as e: st.error(str(e))
        elif task == "Draft deficiency": st.code(text)
        elif task == "Ask a question": st.write(hits or "No matching records")
        else:
            checks = {"Who":["manager","checker","owner","system"],"What":["review","approve","reconcil","block","match"],"When":["daily","weekly","monthly","quarter","every","annual"],"Evidence":["sign","log","report","evidence"]}
            for n, k in checks.items(): st.write(n, "✅" if any(x in text.lower() for x in k) else "❌ missing")
