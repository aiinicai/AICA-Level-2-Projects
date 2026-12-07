import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

NAVY="#1F2A44"; BLUE="#2a78d6"; ORANGE="#eb6834"; AQUA="#1baf7a"; GREY="#f1f0ed"; TXT="#0b0b0b"

def box(ax,x,y,w,h,text,fc,tc="white",fs=9,bold=False):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle="round,pad=0.02,rounding_size=0.08",fc=fc,ec="none"))
    ax.text(x+w/2,y+h/2,text,ha="center",va="center",color=tc,fontsize=fs,fontweight="bold" if bold else "normal",linespacing=1.3)

def arrow(ax,x1,y1,x2,y2):
    ax.add_patch(FancyArrowPatch((x1,y1),(x2,y2),arrowstyle="-|>",mutation_scale=12,color="#52514e",lw=1.3))

# ---------- 1. end-to-end flow ----------
fig,ax=plt.subplots(figsize=(13,7.2),dpi=140); ax.set_xlim(0,13); ax.set_ylim(0,7.2); ax.axis("off")
ax.text(0.1,6.95,"End-to-end trade reconciliation flow",fontsize=14,fontweight="bold",color=NAVY)
# sources
srcs=[("Internal books / OMS\ntrades, positions, cash",5.35),("Broker confirmations\n(7 exchanges, many brokers)",4.2),("Custodian\nsettlements, positions, cash",3.05),("FX rates & static data\ncalendars, ISIN master",1.9)]
for t,y in srcs: box(ax,0.2,y,2.5,0.85,t,GREY,TXT,8.5)
ax.text(0.2,6.35,"1  Inputs (daily)",fontsize=10,fontweight="bold",color=NAVY)
box(ax,3.4,3.1,1.7,1.9,"2  Validate\n\nrequired columns\nBUY/SELL values\nduplicate IDs\nFX loaded",NAVY,fs=8.5)
for _,y in srcs: arrow(ax,2.7,y+0.42,3.4,4.05)
ax.text(5.8,6.35,"3  Four reconciliations",fontsize=10,fontweight="bold",color=NAVY)
recs=[("Trades vs Broker\nreference match, key match,\nsplit fills, duplicates",BLUE,5.3),("Trades vs Custodian\nstatus, quantity, cash,\nFX rate, late / failed",ORANGE,4.15),("Positions\nbooks vs custodian\n(unexplained only)",AQUA,3.0),("Cash\nbooks vs custodian\n(unexplained only)",AQUA,1.85)]
for t,c,y in recs:
    box(ax,5.8,y,2.6,0.9,t,c,fs=8.2); arrow(ax,5.1,4.05,5.8,y+0.45)
ax.text(9.1,6.35,"4  Classify",fontsize=10,fontweight="bold",color=NAVY)
box(ax,9.1,3.1,1.8,1.9,"22 break types\nUSD value\nseverity\naging bucket\nowner + SLA\nsuggested action",NAVY,fs=8.5)
for _,_,y in recs: arrow(ax,8.4,y+0.45,9.1,4.05)
ax.text(11.2,6.35,"5  Resolve",fontsize=10,fontweight="bold",color=NAVY)
box(ax,11.2,4.5,1.6,0.85,"Owner investigates\nwithin SLA",GREY,TXT,8.5)
box(ax,11.2,3.4,1.6,0.85,"Escalate if SLA\nbreached or aged",GREY,TXT,8.5)
box(ax,11.2,2.3,1.6,0.85,"Fix at source,\nclose, log cause",GREY,TXT,8.5)
arrow(ax,10.9,4.05,11.2,4.9); arrow(ax,12,4.5,12,4.25); arrow(ax,12,3.4,12,3.15)
box(ax,5.8,0.45,7.0,0.8,"6  Reports: Excel exceptions workbook, dashboard, CSV, JSON  (management MI, audit trail)",NAVY,fs=8)
arrow(ax,10,3.1,9.5,1.25); 
fig.savefig("docs/img/process_flow.png",facecolor="white",bbox_inches="tight"); plt.close(fig)

# ---------- 2. break lifecycle ----------
fig,ax=plt.subplots(figsize=(13,3.4),dpi=140); ax.set_xlim(0,13); ax.set_ylim(0,3.4); ax.axis("off")
ax.text(0.1,3.1,"Break lifecycle and escalation",fontsize=14,fontweight="bold",color=NAVY)
steps=[("Detected\nby engine",BLUE),("Triage\nseverity, owner",NAVY),("Investigate\nroot cause",NAVY),("Resolve\nat source",AQUA),("Verify\nre-run clears it",AQUA),("Close\nlog root cause",AQUA)]
for i,(t,c) in enumerate(steps):
    x=0.2+i*2.1; box(ax,x,1.35,1.7,0.9,t,c,fs=9)
    if i<len(steps)-1: arrow(ax,x+1.7,1.8,x+2.1,1.8)
for i,(lab,t) in enumerate([("High","SLA 4 hours; escalate to Head of Ops\n+ Compliance if older than 2 days"),("Medium","SLA 24 hours;\nescalate to Operations Manager"),("Low","SLA 72 hours;\nescalate to Team Lead")]):
    ax.text(0.3+i*4.2,0.85,lab,fontsize=10,fontweight="bold",color=NAVY); ax.text(0.3+i*4.2,0.0,t,fontsize=8.2,color="#52514e",va="bottom")
fig.savefig("docs/img/break_lifecycle.png",facecolor="white",bbox_inches="tight"); plt.close(fig)
