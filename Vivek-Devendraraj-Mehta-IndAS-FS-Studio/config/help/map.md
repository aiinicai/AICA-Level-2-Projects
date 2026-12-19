## What this screen is for

![map](/help-media/map.jpg)

Point every GL to **one row of the Universal FS Master** (57 notes, 324 rows covering Schedule III Division II). The note, face line, cash flow and schedules follow automatically.

### Fastest way
1. **Run auto-mapping** - fills every unmapped GL from the best source:
   - ✅ Saved - this company's own mapping (earlier years)
   - 📐 Rule - your custom rules (Settings & templates)
   - 💡 Suggested - keywords in the GL name
   - 🏷️ ERP group - the ERP / Tally group name
   - ≈ Similar name - spelling variants of typical GL names
2. Switch to **Suggested - check** and confirm the suggested ones.
3. Fix the rest: **double-click 'Map to'** to open the searchable list with guidance, or tick several GLs and use **Map ticked GLs** on the right.

### Reading a mapping row
`N01.03.D · Buildings › Acc. depreciation · Property, plant and equipment` = note N01, row 03, accumulated-depreciation part. The panel shows what goes there, typical GL names, normal balance, statement, face line, note, linked schedule and cash flow classification.

### No suitable row?
**Custom row** creates your own row under any line - for this company only or for all companies (Library).

### Excel and templates
- **Mapping workbook** - every GL with a dropdown and the full guide; fill it and upload it back.
- **Mapping templates** - save this mapping and apply it to another company.
- Every change is remembered for next year automatically.

### Custom rules
- **Make a rule from ticked GLs**: tick GLs that belong together - the app proposes a rule (common code prefix, code range or shared words) for you to check and save.
- **Re-apply rules…** runs your rules again over GLs that are already mapped and shows **before → after** for every GL that would change; untick any you want to keep.
- **Manage rules** (Settings & templates → Mapping rules): conditions on GL code, GL name, ERP group, balance side or amount (*is between, starts with, contains any of, has the whole word, does not contain, is a debit / credit …*), joined with AND / OR; a priority; for all companies or this company only. **Test all rules** shows what each rule catches and where two rules disagree.
- Code ranges: *from* is filled with 0s and *to* with 9s to the code's length - **1000 to 1999** also covers 1000000 to 1999999.
- The order of sources (saved → template → rules → keywords → ERP group → similar name) and how strict matching is are in **Settings → Mapping sources**.
