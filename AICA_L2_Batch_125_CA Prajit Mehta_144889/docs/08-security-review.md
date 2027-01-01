# Paper 08: Security review

Done on 25-12-2026 by the builder, with automatic tests and made-up data. **It is not an independent test.** Have an outside tester check the program before it is reachable by more than a few people, and before real data is loaded.

## 1. What was checked

| Check | How | Result |
|---|---|---|
| Opening a page without login | Every address the program has | Refused |
| Client B's Admin opens client A's records | Every address, also with A's records under B's address | Refused, nothing shown |
| An employee opens office pages or another person | Every address | Refused |
| Full PAN, Aadhaar, UAN, ESI or bank number for a non-Admin | Every page for each role; every Excel and PDF report, payslip and pay register for four office roles, including file properties | None found |
| A non-Admin asks for full details by changing the form | Full reports, final files, reveal | Refused |
| Forms sent from another website | Every form address, three false origins | Refused |
| Script text typed as a name | Seven pages | Shown as text |
| Database commands typed in search | Four texts | No effect |
| Wrong, empty and hostile addresses and forms | Every address, four sets | A plain refusal, no crash |
| Password guessing | 12 tries | Locked for 15 minutes, same words for an unknown login |
| Stolen login after logout | Old cookie used again | Refused |
| False file types and oversized files | Upload | Refused |
| HTTPS | Real start with a made-up certificate | Works. Plain HTTP, another host name and another origin are refused |
| Backup | Searched for names, numbers and keys. Damaged file. Other keys | Nothing readable. Refused |
| Changing or deleting log, breach and review records | Through the application's database login | Refused by the database |
| Known faults in the libraries | `pip-audit` on `requirements.txt` | One, see section 3 |

## 2. Found and corrected in Phase 6

| Fault | Effect | Correction |
|---|---|---|
| Two forms for many items (bulk upload, ID approval) looked at the form before the right | A user without the right got a message instead of a refusal. No data was shown | Right is checked first |
| Some short addresses forwarded a user without checking the client, and a false ID could break the page | No data was shown | Checked first |
| The PDF library was missing from the list of parts the finished program needs | A fresh installation could not lock PDF files | Added |
| Long payroll records were read again and again for lists | Slow with 2,000 employees | Up to five times faster |

## 3. What is left

| Point | Risk | What to do |
|---|---|---|
| Pillow 13.0.0, CVE-2026-137940: a special TIFF picture can crash a certain calculation. No corrected version exists yet | Not reachable here: the program never uses that calculation and refuses TIFF files | Update Pillow when a new version appears |
| Names, salaries and attendance are not encrypted one by one in the database | Someone with the computer's disk can read them | Turn on BitLocker |
| The keys are on the same computer as the database, in a folder closed to other users | A Windows administrator can reach both | Limit who is an administrator. Keep backups and keys apart |
| No program can stop an administrator from noting a number shown to them | Misuse | Monthly access review, unusual-number alert |
| Malware check uses Windows Defender where present, and simple checks otherwise | A new virus may pass | Keep Defender on |
| The client program is not signed with a code-signing certificate | Windows warns, and a changed copy is harder to notice | Buy a certificate |
| Licence checks can be removed by a skilled programmer | Loss of licence income, not of data | Accept, or add a contract term |
| The six-digit code is no longer compulsory for administrators (owner's decision, 26-12-2026) | A stolen administrator password is enough to log in | Long passwords, lock after five failures, password again before a full number is shown. Switch the rule back on in Settings |
| Someone at the program's own computer, logged in as its Windows user, can reset a firm administrator's password from the icon | They could take over the account | Lock the computer when away. It is written in the log. It can be switched off in Settings |
| Sign-up is open to anyone who can reach the login page | Unwanted requests; a person can learn that a login name is taken | Accounts have no access until accepted, at most 50 wait, the network address is off at first |
| The network certificate is made by the program itself | A person who clicks through the warning on a hostile network could be deceived | Compare the fingerprint, use a trusted network, or install a proper certificate |
| Login by code alone is one factor | Someone holding the unlocked phone can log in | The user must choose it; never for administrators |
| Docker files, a real Windows Server and a second computer | Not tried | Try with made-up data first |

## 4. Speed

| Work | Result on this computer |
|---|---|
| Work out, submit and approve 2,000 payslips | 12 seconds in all. The limit is 60 |
| 20 people, each opening a page every 8 seconds, client with 2,000 employees | Half within 0.3 seconds, 95 of 100 within 5, slowest between 3 and 8 (four runs) |

In that test 19 people did daily work and one opened the pages that go through all 2,000 employees. If all 20 open those heavy pages at the same moment, they wait in a queue and it takes much longer.

## 5. Repeat before each release
1. `scripts\run_tests.py`
2. In a separate environment: `pip-audit -r requirements.txt`
3. The client program trial in paper 04.
