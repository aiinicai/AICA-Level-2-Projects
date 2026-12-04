# Samlaun — Presentation Script  
**AI-Built F&B Billing: Problem → Prompt → Demo → Conclusion**  
Suggested time: **8–12 minutes**

---

## Slide flow (what the audience sees)

| # | Title | Time |
|---|--------|------|
| 1 | Title | 30 sec |
| 2 | The Problem | 2–3 min |
| 3 | Why market software failed us | 1–2 min |
| 4 | The Prompt (how we built with AI) | 2 min |
| 5 | What we built | 1 min |
| 6 | Live Demo | 3–4 min |
| 7 | Conclusion | 1–2 min |

---

## 1. Title — speak this

> Good morning / afternoon.  
> Today I’ll present **Samlaun** — a Food & Beverages billing system we built for hospitality operations: invoices, kitchen orders, payments, print, and WhatsApp share.  
> What makes this story different is not only the software — it’s **how** we built it: by writing a clear problem, then a precise **AI prompt**, then shipping a working PC + Android application.  
> I’ll cover four parts: **Problem → Prompt → Demo → Conclusion.**

**On screen:**  
**Samlaun F&B Billing**  
*From paid cloud POS pain → to our own AI-built system*

---

## 2. Problem — speak this

> In hotels and restaurants, billing looks simple from outside: take order, print bill, collect payment.  
> In reality, the staff needs:
> - Kitchen KOT and sales invoice  
> - GST and MRP items on the same bill  
> - Discounts, round-off, advances, pending dues  
> - Guest / room tracking  
> - Thermal print and WhatsApp share to the customer  
> - Multiple counters — PC at front desk, phone in the dining area  
> - And data they **own**, not locked inside a vendor cloud they don’t control  

> One of my clients was already using a **paid billing software** available in the market. On paper it looked complete. In day-to-day use, it created serious problems.

### Pain points of that paid market software (say each clearly)

**1. Data sits on their cloud — compliance & trust risk**  
> All business data was stored on the vendor’s cloud. That means invoices, guest details, and sales figures live on someone else’s servers.  
> For a hospitality business, this is sensitive. There is always a worry: *Who can access this? Can it be shared or exposed — including toward tax authorities or third parties — without our control?*  
> The client wanted **data ownership**: keep billing local, sync only where *they* decide (for example their own Google Sheet), not forced into a black-box SaaS cloud.

**2. Not free — recurring cost for basic billing**  
> They were paying subscription / licence fees for features that are core to any restaurant: bill, print, pending dues.  
> Every month the cost continues, even when the product doesn’t match their way of working.

**3. Complex to use**  
> Staff at the counter are not accountants. The market app had too many screens, menus, and steps.  
> Training took time; mistakes increased; peak-hour billing slowed down.

**4. Forced to follow “their” app style — not ours**  
> The biggest frustration: we had to bend our **business process** to fit the software’s fixed workflow.  
> We could not implement *our* style — our bill format, our shortcuts (like F4 KOT, F5 Invoice), our discount habits, our offline phone-first flow.  
> Customisation was limited or expensive. So the tool owned the process; the client did not.

### Bridge to solution

> So the problem was clear:  
> **We needed billing that is simple, offline-capable, under our control, shaped around our workflow — without paying forever for a rigid cloud product.**  
> Instead of buying another package, we decided to **build Samlaun with AI**, starting from a carefully written prompt.

---

## 3. Prompt — speak this

> The key insight: AI doesn’t replace product thinking. AI **amplifies** a good specification.  
> We wrote a master prompt that describes the full product — not “make a POS”, but the exact system we needed.

**What the prompt contained (show RECREATE-PROMPT.md briefly):**

1. **Role & goal** — offline F&B billing for hospitality; PC + Android + Google Sheet  
2. **Tech stack** — FastAPI, React, Android WebView + local server, Apps Script  
3. **Roles** — Owner, CA, Kitchen (KOT), Staff — with permissions  
4. **Screens** — Invoice, KOT, Advance, Pending, Menu, Guests, Settings + function keys  
5. **Billing math** — GST vs MRP, discount, nearest-rupee round-off  
6. **Sync rules** — last-write-wins, never wipe data, phone works offline first  
7. **Print & WhatsApp** — thermal bill + share **invoice PDF**, not only text  
8. **Acceptance checklist** — so the AI (and we) know when it’s “done”

> This prompt is now saved as **`RECREATE-PROMPT.md`**.  
> Anyone — or any LLM — can use it to rebuild the same class of application.  
> That is the shift: **from buying locked software → to owning a prompt + codebase we can regenerate and improve.**

**One line for impact:**  
> *The prompt is the blueprint. The application is the proof.*

---

## 4. Application Demo — speak + click

> Let me show the live application.

### Demo script (follow in order)

**A. Open the app**  
- Double-click `start.bat` (or open already running http://localhost:5173)  
- Login as **Owner** / `Owner@123`  
> “This is the counter UI — designed for speed, not for looking like a generic SaaS dashboard.”

**B. New Invoice (F5)**  
- Add a guest / items (mix GST + MRP if possible)  
- Apply discount  
- Save  
> “Notice whole-rupee grand total and round-off — how cashiers actually settle cash.”

**C. Print**  
- Click **Print**  
> “Thermal-style invoice PDF opens. Ready for kitchen/counter printer workflow.”

**D. WhatsApp**  
- Click **WhatsApp**  
> “Shares the **invoice PDF** via WhatsApp — customer gets the bill, not a messy text dump.”  
*(On phone APK if available: even stronger demo.)*

**E. Pending (F7)**  
- Show unpaid bill → collect / payment flow  
> “Pending dues are visible; payment status updates — Paid / Partly Paid / Pending.”

**F. KOT (F4)** *(if time)*  
> “Kitchen order first, then bill — how real F&B floors work.”

**G. Offline / ownership story** *(say even if you don’t open Android)*  
> “On Android, billing runs **locally on the phone**. Data stays with us. We sync to **our** Google Sheet when we want — not forced into a vendor cloud. PC and phone stay in sync.”

**H. Settings / roles** *(optional, 20 sec)*  
> “Menu and Guests for admin; kitchen user sees KOT — simple permissions.”

---

## 5. Conclusion — speak this

> To close:

> **Problem:** Market paid software put client data on someone else’s cloud, charged recurring fees, was hard for staff, and forced us into *their* workflow instead of ours.

> **Prompt:** We captured the full product in a precise AI prompt — billing rules, offline sync, print, WhatsApp, roles — so the system could be built and rebuilt with clarity.

> **Application:** Samlaun is live today — PC + Android direction, invoices, KOT, pending, thermal print, WhatsApp PDF, data we own.

> **Takeaway:**  
> AI is most powerful when the **problem is sharp** and the **prompt is complete**.  
> Then you don’t just get a demo — you get software that fits **your business**, under **your control**.

> Thank you. I’m happy to take questions.

---

## Backup Q&A (if asked)

| Question | Short answer |
|----------|----------------|
| Is data completely offline? | Phone/PC can work offline; sync to *your* Sheet is optional and controlled by you. |
| GST compliant? | CGST/SGST, taxable value, invoice fields designed for F&B GST/MRP mix; CA can review. |
| Cost vs paid software? | No per-seat SaaS fee; you own the code and the prompt. |
| Can we change the UI later? | Yes — it’s our app; we change the prompt/code, not wait for a vendor roadmap. |
| Security? | Local-first + your Sheet; JWT login; roles for staff vs kitchen vs owner. |

---

## Presenter checklist (before you start)

- [ ] `start.bat` works; browser opens http://localhost:5173  
- [ ] Sample invoice ready to print  
- [ ] WhatsApp installed on demo phone **or** show PC PDF download path  
- [ ] `RECREATE-PROMPT.md` open for the Prompt section  
- [ ] One pending invoice available for F7 demo  
- [ ] Keep demo under 4 minutes — don’t dig into every setting
