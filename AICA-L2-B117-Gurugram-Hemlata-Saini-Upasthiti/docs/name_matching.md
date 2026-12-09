# How Upasthiti decides who a chat name refers to

Chat files (stand-up, daily update) name people without an Employee ID:
"Deepak", "Rishabh Garg Vinod", "Md Mohsin", "Gunashree BV Follow". Two or three
employees can share the same name and surname. Upasthiti uses everything it knows
about the post to decide, and asks a person only when it cannot be sure.

## 1. Find candidates
For the name as written (after removing chat noise such as "Follow", numbering,
"(WFO)", "(WFH)"), collect every employee of the company where:
- the full name matches exactly, or
- a saved alias matches, or
- the first name alone matches ("Deepak"), or first name + surname matches
  ("Rishabh Garg" for "Rishabh Garg Vinod"), or
- a fuzzy match is close (spelling slips), with its similarity score.

## 2. Score each candidate with the post's context
| Clue | Why it helps |
|---|---|
| The poster is the candidate's **Team Leader** or **Reporting Manager** | team leads post for their own team |
| The poster *is* the candidate (self-post) | "Aman Singh" posting his own bullets |
| The post's **project / team line** matches the candidate's project or team | "PEP Connect – Profiling Team 3" |
| Other people named in the same post share the candidate's team / leader | teams are listed together |
| Earlier confirmed choice for **this poster + this name** | learnt from the operator |
| Candidate is **active** on the post date (joined, not left) | people who left can't attend |

## 3. Decide
- One candidate clearly ahead → matched automatically, confidence shown.
- Two or more close → **"Needs choice"**: the review grid shows the candidates side by side
  (ID, project, team, team leader); the operator picks one.
- No candidate → **"Unmatched"**: the operator picks from all employees or marks the line
  "not a person" (e.g. "Current Hiring Positions: 6").

Nothing is saved until the operator confirms the import.

## 4. Learn
The operator's pick is saved as an alias **for that poster (and project line)**, so
"Deepak" in Gunashree BV's Profiling Team 1 post resolves to the right Deepak next time,
without affecting a different Deepak reported by another team lead. A plain alias
(any poster) is saved only when the name is unique in the company.
