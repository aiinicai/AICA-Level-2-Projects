# RiskPulse: playbook for the capstone

Capstone rules (course guide Ver 7.0, Module C): individual project, a video showing **your face and the technical content** (YouTube unlisted or Google Drive, openable by anyone), the project on GitHub (Annexure D), the link submitted through the Google Form. Capstone is 30 marks, 15 to pass. Submit within 10 days of finishing the course.

---

## Part 1 · Two-day plan

### Day 1: run it, understand it, rehearse

| Time | Task | Done when |
|---|---|---|
| 30 min | **Install and run.** Unzip. In a terminal inside the folder: `pip install -r requirements.txt`, then `streamlit run app.py`. Use Python 3.14.6 as in Annexure F; if `pip` complains, install 3.12 or 3.13. | Browser opens on page ① |
| 15 min | **Self-checks.** `python tests_answer_key.py` ends with `ALL CHECKS PASSED`; `python check_offline.py` ends with `no network access was needed or attempted`. | Both printed |
| 60 min | **Understand it.** Open `riskpulse/engine.py` and read `plan_tests`, `propose_register` and `propose_audit`; open `riskpulse/tests.py` and read two tests (`b2` and `d1`) and the `KIND` list at the bottom (control signal or forensic indicator). You must be able to explain the loop in your own words. | You can explain "why did R02 go from 12 to 16?" without notes |
| 45 min | **Walk the demo three times** (Part 2) with a stopwatch, with `docs/ANSWER_KEY.md` beside you. | A clean run under 13 minutes |
| 30 min | **Make it yours.** Put your name, membership number and batch in `README.md`. Optionally change fictional company and person names in `make_demo_data.py` (names only, never numbers), then run `python make_demo_data.py` and `python tests_answer_key.py` again. | Tests still pass |
| 25 min | **Run the pocket app (Day 4).** `python serve_pwa.py`, open `http://localhost:8000`, click through all six tabs, install it from the browser, then switch Wi-Fi off and reload to check it still works. | The installed app opens offline |
| 30 min | **Optional: publish it on GitHub Pages** (steps in `docs/POCKET_APP.md`; a separate personal repo, fictional data only). Open the link on your phone. | A link that works on your phone |
| 45 min | **Stretch (adds Day 2 on screen).** Page ⑦ → download the CSV and build a 3-chart dashboard in The Bricks (findings by risk, exposure by test depth, flagged by month). Show it for 20 seconds. | A dashboard you can open |
| 30 min | **Dry-run recording** of the whole script. Watch it once; note three stumbles. | A list of fixes |

### Day 2: record, upload, submit

| Time | Task |
|---|---|
| 30 min | Fix the stumbles; one silent run-through |
| 60 min | **Record** (see "Recording"). Aim for **12 to 13 minutes**; allow 2 or 3 takes |
| 20 min | Upload to YouTube **Unlisted**; test the link in a private window |
| 45 min | **GitHub** (Annexure D): fork the capstone repository your batch was told to use. The guide names both `The-Institute-of-CA-of-India/Capstone-Project---AICA-Level-2` and `aiinicai/AICA-Level-2-Projects`, so follow the one on your batch's instructions or Google Form. Add the folder, named like the others, e.g. `AICA-L2-Batch-<no>-<Your-Name>-RiskPulse`; commit; open a **Pull Request**. Delete `__pycache__` folders first; upload in batches if a single upload exceeds 100 files |
| 10 min | Fill the **Google Form** with the video link and your GitHub link |
| 60 min | Buffer |

### Recording
Switching Wi-Fi off on camera is your privacy proof, but Zoom drops without internet. Use **OBS Studio** or **Clipchamp** (built into Windows 11), which record screen and webcam offline. If you skip the Wi-Fi moment, Zoom works (camera on, share screen, record to this computer). Keep your face visible throughout. Run the demo once before recording so everything is warm. Keep `sample_output/RiskPulse_dashboard_cycle2.html` open in a tab as a backup.

---

## Part 2 · The demo, click by click (about 12 to 13 minutes)

| Time | Page and action | What to say |
|---|---|---|
| 0:00 | Face to camera | "The risk register says vendor master-data risk is *medium*, so it gets light testing. But what if the evidence says otherwise? RiskPulse lets the register decide how deep the forensic tests go, and lets the findings rewrite the register, all on this laptop with no data leaving it." |
| 0:45 | Slide or README | "Forensic tests usually look at one source for known red flags. Real patterns span HR, finance, IT, operations and data protection, and the register is a static document. Nothing connects them. I test two things: **control signals**, where a control is missing or did not operate, and **forensic indicators**, what the data shows happened. Controls show where the door is unlocked; forensics shows whether anyone walked through." |
| 1:30 | **Switch Wi-Fi off**, open ① | "Fictional manufacturer, 24 data sheets, one Excel workbook, all on this computer. Amounts are in USD; I can show them in OMR for a Muscat audience, it is only a label." Click **Load** |
| 2:00 | ① register, heat map, test plan | "The register decides the depth: Low is baseline, Medium standard, High deep. 24 of 32 tests will run; the deep, cross-source tests are held back for medium risks." Click **Run forensic cycle 1**, narrate the six agents |
| 3:15 | ② Forensic run | "31 findings flagged, 4 cleared at the baseline with reasons: a compensating control, an MFA exception, a documented extension, a legal hold." |
| 3:45 | ③ CASE-01 | "Nine findings across six risks become one story, USD 88,400, tagged *control gap with evidence of misuse*: four control signals and five forensic indicators. Look at the network: one bank account links a vendor, a buyer and a ghost-looking salary. And notice the cyber evidence: the IT admin account that changed the vendor's bank details has no MFA and logged in from a new place at 02:14." |
| 4:45 | ③ CASE-04 (contractor VPN) | "A different story: a contractor's VPN account, no MFA, 14 failed logins at 3 a.m., then a success from a new place, then 18,400 customer records exported with no ticket. The breach was reported 12 days later, and to the regulator 171 hours after detection against a 72-hour limit." |
| 5:45 | ④ Alerts | "Alerts go to a local log file, not email." |
| 6:00 | ⑤ Register update | "Now the loop. RiskPulse proposes changes with reasons and evidence; look at the arrows on the heat map, including the two new risks, cybersecurity and data protection. It proposes, it never rewrites: the risk owner and I decide, and it is logged." Type approver, click **Approve all** |
| 7:00 | ⑥ Audit programme | "The programme follows the approved ratings: payments, inventory and data protection move to Q1, low-risk expenses move later but are not dropped, and special reviews are added." Click **Approve all**, then **Apply approved changes and run cycle 2** |
| 8:00 | ② then ③ cycle 2 | "Higher ratings unlocked the deep tests. 32 of 32 ran. The fraud case now has 13 tests: the timeline shows the POs and the bank change fell exactly while the approvers were on leave, and the vendor's account is an employee's. A new case shows an account used at 1:50 a.m. while its owner was on leave, exporting 2,100 records." |
| 9:30 | ② cleared | "Two false alarms disappeared, each with a recorded reason: a written delegation, and approved sick leave. Money exposure fell from 250,700 to 215,400." |
| 10:00 | ⑦ Reports | Click **Prepare reports** "Excel workpaper with live formulas, Word memo for the Audit Committee, an HTML dashboard that opens on a phone, and a change log of who approved what." |
| 10:45 | **Pocket app (Day 4)**: terminal `python serve_pwa.py`, then the browser | "Day 4 was building web apps, so here is the same loop as an installable app. The Python engine is the back end; this is a plain HTML front end that works offline: I install it, Wi-Fi is still off, and it still opens. On the Register tab I approve a proposal and the risk moves on the heat map; the Programme tab shows the hours change. Decisions are saved on this device, not in a cloud database." *Show the Cases tab and one timeline for 20 seconds, then Export.* |
| 12:00 | README mapping table | "Built with AI assistance, as this course teaches, using fictional data. No AI runs in the tool, so nothing is sent anywhere, and every finding is a rule I can re-perform in Excel." *Optional: run `python check_offline.py` on screen.* |
| 12:30 | Face to camera | "It finds only the patterns it is written to look for; it shows what needs explaining, not proof. Next: scheduled monthly runs and a Tally feed. A risk register that listens to the evidence." |

---

## Part 3 · Questions your video should answer before anyone asks

You may get no jury comments or live questions, so put these answers **in the video, the README or on-screen text**. The three that matter most: *Isn't this just controls testing?*, *Where is the AI?* and *Is the data safe?*

| Question | Answer |
|---|---|
| Which Day 4 skills did you use? | A hand-coded HTML front end with a Python back end, packaged as a Progressive Web App (manifest, icons, service worker) that installs and works offline; local hosting with a one-line server; and a documented route to the web on GitHub Pages. I did not use Lovable or Google AI Studio, I did not use Supabase because a cloud database would send data off the laptop, and I did not build an Android APK. |
| Isn't this just ICOFR or controls testing? | Partly, and I say so: 11 of the 32 tests are control signals. The other 21 are forensic: whole populations, not samples; different sources joined (HR, finance, IT, data protection); people, accounts and vendors connected into one case; and flags cleared only with a recorded reason. Controls show where the door is unlocked; forensics shows whether anyone walked through. A case that has both is tagged "control gap with evidence of misuse", and that combination is what moves a risk rating. |
| Isn't this continuous monitoring? | Commercial tools monitor. The new piece here is the loop: the register sets the depth, findings propose changes back to the register with approvals and a log, and the programme refreshes, simple enough to run on a laptop. I am not claiming no similar tool exists anywhere. |
| Does it find unknown patterns? | No. It finds cross-source patterns written as rules. They look invisible only because no single-source test sees them. |
| Is the register not owned by management? | Yes, so RiskPulse only proposes. The risk owner and the Head of Internal Audit approve each change, with a reason, and it is logged. |
| Won't the loop reinforce itself? | Safeguards: every risk keeps baseline tests; evidence already counted is not counted again; ratings cool when tests find nothing; one step per cycle; likelihood is capped at 5. |
| False positives? | Cycle 1 produced two, and cycle 2 cleared both with recorded reasons. Thresholds are adjustable and nothing is cleared without a reason. |
| Where is the AI? | In how the tool was built (AI-assisted development, Day 3). I kept AI out of the running tool on purpose: client data must not go to an AI platform, and an auditor must re-perform every number. That is Day 1's confidentiality lesson applied to my own design. |
| Is the data safe? | It runs locally, I can prove it (the offline check blocks all network access and everything still works), usage statistics are off, files are fingerprinted, and only fictional data was used. |
| Why USD, and can it be OMR? | USD is a neutral label for a global audience. The sidebar offers OMR, AED, SAR, INR, GBP and EUR. It changes the label only; the demo amounts are dummy and not converted. |
| Why does data protection use records, not money? | A breach is measured in personal records and notification duties, not currency, so cases show both. The thresholds and the 72-hour notification window are parameters: set them to your regulator's rules. |
| Is it your employer's data? | No. Everything is fictional, in a manufacturing company unrelated to any real organisation. |
| Will it scale? | pandas handles hundreds of thousands of rows. The real work is getting clean exports in the same layout. |

---

## Part 4 · Using ICAI GPT (the ICAI AI Agent) until you submit

Safe, useful ways:
* **Explain the code in plain English**: paste one function from `riskpulse/` (code only, no real data) and ask "explain this to a non-programmer".
* **Rehearse**: ask it to play a sceptical Audit Committee member and question you on the Part 3 list.
* **Polish wording**: README, your video opening, the GitHub pull-request description.
* **Check timing**: paste your spoken script and ask it to trim to 10 minutes.
* **Ideas for the roadmap slide**: for example other cross-source tests.

Rules to keep:
* **Fictional data only.** Never paste real company, client or employee information. The course guide says not to enter confidential or personal data into any AI platform.
* **Do not let it change the tests** without re-running `python tests_answer_key.py` and `python check_offline.py`. Any new test must keep both passing.
* **Do not depend on it alone.** The guide says access is revoked after the final submission deadline. If you want it to keep helping, ask it to explain, and keep your own notes.
* **Be honest in the video** about which parts AI helped build.
