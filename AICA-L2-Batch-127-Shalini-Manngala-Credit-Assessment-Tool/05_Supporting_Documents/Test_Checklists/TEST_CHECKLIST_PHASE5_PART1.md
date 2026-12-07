# Phase 5 - part 1 (v0.5.0): Settings - credit policy

Sign in as the administrator. UPDATE.bat already ran the automatic checks; these are the things only your eyes can confirm.

1. **Open Settings** (last item in the left menu). The top line says "Credit policy: standard settings (never changed)".
   Six tabs: Score and grades, Financial scoring, Credit limits, Red flags and alerts, Analysis checks, Change history.
2. **Change something and save.** On "Score and grades" change Financial share from 60 to 50. The Non-financial line should
   show 50 by itself and the box turns amber. Click Save changes without a reason - you should be told a reason is needed.
   Type a reason (for example "Test") and save. Top line now says version 1 with your name.
3. **Mistakes are explained.** On "Financial scoring" change Liquidity weight from 20 to 30. The total shows 110 in red. Save
   (with a reason): a red message says the five weights add up to 110 and nothing is saved. Click "Discard unsaved edits".
4. **Check the effect.** Open a Draft assessment (or start a new one) and press Calculate: the overall score now uses 50/50.
   Open a Final assessment report: it still says 60% / 40% (Final assessments keep the policy they were scored under).
5. **Change history** tab shows your change with the reason and each old -> new value. Audit Trail shows POLICY_CHANGED.
6. **Restore standard settings** (type a reason, confirm). Everything returns to the standard values; history shows a second entry.
7. Sign in as an analyst: there is no Settings item.
