# Version control guide (Git) - for non-programmers

Git keeps every saved version of the project. You can always go back.

**One-time:** install *Git for Windows* from https://git-scm.com (accept the defaults), then open
**PowerShell** inside the project folder (File Explorer -> click the address bar, type `powershell`, Enter) and run:

```
git config --global user.name  "Your Name"
git config --global user.email "you@example.com"
```

## Daily commands

| What you want | Command |
|---|---|
| See what changed since the last save | `git status` |
| See the history | `git log --oneline` |
| Save the current state (a "commit") | `git add -A` then `git commit -m "short description"` |
| Mark a tested, good version | `git tag v0.1.1` |
| List all marked versions | `git tag` |

## Going back

| Situation | Safe command |
|---|---|
| I edited files and want to throw the edits away (not yet committed) | `git restore .` |
| A saved change turned out to be bad - undo it but keep the history | `git log --oneline` (copy the id), then `git revert <id>` |
| I just want to look at an older version | `git switch --detach v0.1.0` ... look around ... then `git switch main` to come back |
| Make an older version the new starting point | `git switch --detach v0.1.0`, then `git switch -c fix-from-v0.1.0` |

Avoid `git reset --hard` and `git push --force`; they can destroy history.

## Recommended workflow for each phase

1. `git switch -c phase2` - work on a separate branch.
2. Build and test the phase. Commit as you go.
3. When all tests pass: `git switch main`, `git merge phase2`, `git tag v0.2.0`.
4. If the phase goes badly, just `git switch main` - the old version is untouched.

## Important: code versions vs. your data

* Customer data lives **outside** the project folder (`%LOCALAPPDATA%\InnovativeCreditAssessmentTool`)
  and is never stored in Git. Switching code versions does not delete or change it.
* Newer versions may add tables to the database. The program makes an automatic copy in the
  `backups` folder before it does so. If you go back to an *older* version of the code after running a
  newer one, it will stop with "created by a newer version" to protect your data. In that case either
  return to the newer code, or restore the matching backup from the `backups` folder.
* Before starting a new phase, copy the whole `InnovativeCreditAssessmentTool` data folder somewhere safe.
