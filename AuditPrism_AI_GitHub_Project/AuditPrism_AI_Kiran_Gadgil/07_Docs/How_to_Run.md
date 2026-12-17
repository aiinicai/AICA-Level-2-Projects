# How to run AuditPrism AI

Nothing needs to be installed. Client data never leaves the computer.

## Option 1: open the file (simplest)

1. Download `01_App/AuditPrism_AI.html`.
2. Double-click it. It opens in Chrome or Edge and works without internet.

## Option 2: install it as an app (PWA)

1. Download the folder `01_App/PWA` (all 8 files) to a permanent place, for example `Documents\AuditPrism`.
2. Double-click `Start_AuditPrism_Local.bat`. A black window opens and the app opens in the browser at `http://localhost:8765`. This uses Windows' built-in PowerShell as a tiny local web server that only this computer can reach.
3. In Chrome: menu **⋮ → Cast, save and share → Install page as app**. In Edge: menu **⋯ → Apps → Install this site as an app**.
4. AuditPrism now has its own window and icon, and opens offline, even after the black window is closed.

If company policy blocks PowerShell scripts, use Option 1. It works the same, just without the Install option.

## Try it with the demo data

1. Download and extract `05_Data/AuditPrism_Demo_Data_Small.zip`.
2. **Engagement page**: upload `Engagement_Letter/Engagement_Letter_IA-2025-26-07.pdf` as the engagement letter. The entity, period, reference and scope are filled in automatically. Enter *Prepared by* and *Reviewed by*, and confirm independence.
3. **Files received**: select the folder `Raw_Data_Set_A`.
4. **Data preparation**: review and confirm each mapping.
5. **Tests & reports**: the tests run automatically when the page opens. Open Reports A, B, C and D. On Report B, upload `Expert_Reports/Actuarial_Valuation_Gratuity_31-03-2026.pdf` in the expert report form.
6. **Prior reports & observations**: add the five files in `Prior_Audit_Reports`, keep the suggested points, and see the repeat observations marked in Report D. Add an observation of your own, and a note on any red flag.
7. Review the red flags (Agreed / Explained, each with a reason), record management responses, then complete **Review & sign-off** on the PDF reports page and issue the reports.
8. Compare the red flags with `AuditPrism_Stage0_Answer_Key.xlsx`.

Remember to click **Save session** before closing; the app warns you if there is unsaved work.

## Re-run the validation (optional, Python)

See `06_Validation/README.md`.
