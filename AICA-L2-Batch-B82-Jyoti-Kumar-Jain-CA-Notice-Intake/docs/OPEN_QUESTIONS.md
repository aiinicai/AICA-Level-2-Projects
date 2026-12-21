# Open Questions

Version 0.1 · 15-12-2026

Please answer inline (write under each question). Phase 1 starts after these are answered or explicitly deferred. Questions marked **[blocks Phase 1]** are needed before coding starts; the rest can wait for the phase named.

## A. From the brief (Part D)

1. **Notice gate senders** [blocks Phase 2–3]: Which sender addresses or domains should be allowed? For example the e-filing portal sender domain, ITBA / e-proceeding senders, NFAC, and individual Assessing Officer addresses. Please list each, and say if any apply to only one Gmail ID.

2. **No-Read Zones** [blocks Phase 2]: Which folders (full paths) and which Gmail labels must never be read? For example `D:\Clients\...\Seized Material`, `Working Papers`. Should any zone allow file hashing (default: no)?

3. **AI choice** [blocks Phase 3]: Is Gemini (paid API) on masked notice text acceptable, and for which notice categories? Or Local only (Ollama)? If Ollama, which PC would run it (RAM, GPU)? Suggested default: search, reassessment and penalty = Local only; scrutiny, demand, rectification = Cloud allowed; unknown = Off.

4. **Gmail IDs** [blocks Phase 3]: How many IDs (2 or 3)? Are they personal Gmail or Google Workspace? If Workspace, is App Password allowed by the admin, and who is the admin?

5. **Server** [blocks Phase 1 setup]: Windows version (10/11 Pro, Server 2019/2022)? Is there a PC that stays on all day (and overnight for backups)? Which drive for the vault, which for backups (second disk, NAS, external)? Is BitLocker in use?

6. **Visibility** [blocks Phase 1]: Who sees which group or assessee? Who is the accountable partner for each group, and who substitutes for each partner? Should all partners see all groups by default?

## B. Additional questions raised while writing the design

7. **Case ID format** [blocks Phase 1]: Suggested `GRP-PAN4-AY-PROC-NN` (for example `SHA-1234-2023-24-148-01`) or a simple running number `C-2026-0001`. Preference?

8. **Admin role** [blocks Phase 1]: Will a partner also be the technical admin, or an outside IT person? If an outside person, they will not see notice content (see PERMISSIONS.md). Is that right?

9. **Verifiers** [blocks Phase 2]: Who may approve notices in the Verification Inbox: partners only, or also named seniors?

10. **Workflow states** [blocks Phase 1]: Is the default workflow in SRS.md TASK-3 correct? Should juniors be able to move a task to Draft Prepared, and seniors to Submitted?

11. **Task defaults per notice type** [Phase 2]: For each common notice (142(1), 143(2), 148, 148A(b), 153A/153C or block notices, 156 demand, 270A/274 penalty, 154, appeal orders), which tasks should be suggested and with what internal buffer before the stated deadline (e.g. 3 working days)?

12. **Act transition** [Phase 1]: For Section master, should both the 1961 Act and the 2025 Act be set up from day one? Who will enter the section list (the app ships an empty master and the Excel template only)?

13. **Retention** [Phase 2]: How long should staging copies, rejected proposals and "Not processed" metadata be kept? Suggested: staging 30 days after decision; metadata indefinitely.

14. **Daily email** [Phase 4]: Which Gmail ID sends the 08:30 email? Should Saturdays be working days? Do partners want the all-partner summary?

15. **Escalation** [Phase 4]: What triggers escalation? Suggested: statutory deadline within 2 working days and task not yet at Partner Review; overdue by any amount; hearing tomorrow with no executor.

16. **Existing data** [Phase 1]: Is there an existing Excel list of groups, assessees, cases and pending notices to bulk-load? Please share the column headings (not the data) so the templates can match.

17. **Languages for OCR** [Phase 2]: English only, or also Hindi notices?

18. **Read-only users** [Phase 1]: Will anyone use the Read-only role (articled assistants, auditors)? Can they download documents?

19. **Incoming Notices folder** [Phase 2]: Full path, and is it on the server or a shared drive? Do staff save notices there manually from the portal today?

20. **HTTPS** [Phase 6]: Caddy (simpler) or IIS (if already used)? Is there an office domain/DNS name, or will users type the server IP?

---

## Answers received 15-12-2026 and how the design uses them

| # | Answer | Design decision |
|---|---|---|
| 1 | E-filing portal domain, e-proceeding sender, and client email IDs | Sender allow-list holds portal and e-proceeding domains (Admin enters them at setup). Client emails come from the Assessee master's email IDs, so a mail from a registered client address passes the gate. Because clients can also send working papers, the not-a-notice stop (SECURITY.md 2.3) is the main protection for client mail; client-mail files never go to AI unless rules first classify them as a notice. |
| 2 | No | No No-Read Zones are configured at go-live. The feature stays built (CLAUDE.md rule) so the Admin can add a folder or label later. Hashing inside a zone stays off by default. |
| 3 | Gemini paid API | Default AI mode for every notice category = Cloud allowed (Gemini paid), masked. Ollama remains an option in settings. |
| 4 | 4 IDs (partners and office) | Email Account limit stays 5; 4 configured. Workspace vs personal not stated; App Password assumed, OAuth later if blocked. |
| 5 | Windows 11 | Target Windows 11 Pro. Vault, staging and backup paths are set in the setup screen (no fixed drive letters). Still open: which PC stays on, backup disk. |
| 6 | Yes, for now | All partners see all groups by default. Accountable partner per group is set in the Group master; substitutes in the Substitute screen. |
| 7 | Simple running number like "148IT 101" | Case ID = Proceeding Type prefix (set in Proceeding Type master, for example `148IT`) + space + running number per prefix starting at 101. Example: `148IT 101`, `148IT 102`, `143IT 101`. |
| 8 | Admin is a partner | Admin is a capability flag on a Partner account (not a separate role). That partner sees notice content as a partner. |
| 9 | Partners and named seniors | "Verifier" flag on Senior accounts; partners always verify. |
| 10 | Yes | Default workflow kept as in SRS TASK-3. |
| 11 | Let me add tasks; buffer 3 to 7 days | Task templates per notice/proceeding type are editable by partners. Internal buffer is a per-template setting, allowed range 3–7 days, default 3. |
| 12 | Yes | Section master supports Act 1961 and Act 2025 from day one; ships empty with an Excel template. |
| 13 | Yes | Staging kept 30 days after decision; gate metadata kept indefinitely. |
| 14 | Ask for ID at setup; all partners see all-partner summary | First-run setup asks for the sending Gmail ID. All-partner summary goes to every partner. |
| 15 | Deadline within 2 days | Escalation when statutory or stated deadline is within 2 days and the task is not Submitted or later. |
| 16 | Template: Group, Name, Father Name, PAN, Status | Assessee bulk-upload template uses exactly these columns; `father_name` added to Assessee. |
| 17 | English only | Tesseract `eng` only. |
| 18 | No read-only; all can download, or Admin grants powers per user | Read-only role dropped from defaults. Download allowed to every user within their visibility. Admin can switch individual permissions on or off per user when creating or editing the user. |
| 19 | Folder to be created; staff save manually or from mail | Setup creates the Incoming Notices folder at a path the Admin chooses. |
| 20 | Users type server IP | HTTPS certificate issued for the server IP (Caddy internal CA); the CA certificate is installed once on each office PC. |
