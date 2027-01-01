# Offline Smart File Organizer (Modular Python Edition)

A fully offline, zero-dependency modular tool for Windows that organizes **any folder(s)**—not just `Downloads`—into one clean structure:

1. **Reads & Classifies Documents Offline** (`.txt`, `.md`, `.csv`, `.json`, `.html`, `.xml`, `.docx` via stdlib; `.pdf` via optional `pypdf`) into categories like **Blog & Articles**, **Tax & GST**, **Invoices & Bills**, **Audit & Accounts**, **Bank Statements**, **Legal & Agreements**, **Study & Notes**, etc.
2. **Detects Financial Year Data** from document text (`FY 2025-26`, `AY 2026-27`, `2025-26`) or falls back to file timestamp (Indian Financial Year: April 1 – March 31). Non-financial categories (like `Blog & Articles`) skip FY folders unless FY data is detected.
3. **Detects Version Upgrades vs Duplicates**:
   - Identical SHA-256 content → **exact duplicate** → held in `_Quarantine/` for **explicit human review** (nothing is deleted until you confirm!).
   - Same normalized filename (`report.pdf` → `report_v2.pdf`, `report_final.pdf`) with **different content** → **version upgrade** → compares timestamps and safely archives older versions in `_Versions_Archive/`.
4. **Works on Any Directory / Multiple Scattered Folders** via `--source` (repeatable) and `--target`, plus `--interactive` mode to name folders on the fly and save custom rules.

## Desktop GUI (Recommended)
Double-click **`launch_gui.bat`** (no console window) or run:
```powershell
python main.py gui
```
Tabs included:
- **Organize & Preview** — pick any source folder(s) and target folder, preview dry-run table, organize now, start/stop auto-watch, undo last batch
- **Quarantine Review** — inspect exact duplicates side-by-side, open files directly, and explicitly approve *Keep Original & Delete Duplicate*, *Make Duplicate the Original*, or *Keep Both*
- **Categories & Settings** — manage custom keyword → folder rules, FY start month, date depth, version archiving, and index rebuilds
- **Activity & Stats** — SQLite dashboard & audit trail

## CLI Quick Start

```powershell
# 1. Preview organizing ANY folder(s) into ANY target location (zero changes made)
python main.py organize --source "D:\Scattered Docs" --source "C:\Users\Raj\Desktop" --target "D:\Organized Hub" --dry-run

# 2. Organize into one OR multiple target folders (create named folders from Excel/list & fuzzy smart-route!)
python main.py organize --source "D:\Scattered Docs" --target "D:\Organized Hub" --create-folders-file "D:\folders.xlsx" --recursive
python main.py organize --source "D:\Scattered Docs" --target "D:\Organized Hub" --create-folders "Dholka,GST,Audit" --recursive
python main.py organize --source "D:\Scattered Docs" --target "D:\Organized Hub" --target "E:\Backup Hub" --mirror-all-targets --recursive

# 3. Organize interactively (confirm/name category folders & save keyword rules)
python main.py organize --source "D:\Scattered Docs" --interactive

# 4. Review quarantined duplicates (delete, promote as original, or keep both)
python main.py review

# 5. Continuously auto-watch Downloads (or any folder)
python main.py watch --source "C:\Users\Raj\Downloads" --target "D:\Organized Hub"

# 6. Undo the latest batch completely
python main.py undo

# 7. Search 1,000+ files (exact + fuzzy, filename + content) & snatch into one custom folder
python main.py search "Dholka" --source "C:\Users\Raj\Downloads" --recursive --collect-to "D:\Clients" --by-fy --by-category --date-format month_day --prefix-ts --dry-run

# 8. View configured categories or index stats
python main.py categories
python main.py status
```

## Folder Layouts (`folder_layout` in `config.json`)
| Layout | Financial Document | Non-Financial Document (e.g., Blog) |
| :--- | :--- | :--- |
| `fy_category_date` *(default)* | `FY 2025-26/Tax & GST/2026-04 (Apr)/2026-04-01/file` | `Blog & Articles/2026-12 (Dec)/2026-12-19/file` |
| `category_fy_date` | `Tax & GST/FY 2025-26/2026-04 (Apr)/2026-04-01/file` | `Blog & Articles/2026-12 (Dec)/2026-12-19/file` |
| `fy_date` | `FY 2025-26/2026-04 (Apr)/2026-04-01/file` | `FY 2026-27/2026-12 (Dec)/2026-12-19/file` |

## Quarantine Review Workflow
When exact duplicates are detected, they are moved safely to `_Quarantine/` and logged as `pending`. Run:
```powershell
python main.py review
```
For each pair, you choose:
- **`[1]` Keep original & DELETE duplicate**
- **`[2]` Promote duplicate as the ORIGINAL** (deletes old original and moves quarantined copy to destination)
- **`[3]` Keep BOTH** (releases quarantined copy into target folder with safe `_1` rename)
- **`[s]` Skip** (keeps waiting in quarantine)

## Folder Structure
```text
core/
  contracts.py          # Data models, enums & AppConfig
  event_bus.py          # Thread-safe pub/sub event bus
  engine.py             # Orchestrator + quarantine review gate
modules/
  classifier/           # Offline text reader, category & FY detector
  scanner/              # Duplicate (size->SHA-256) & version/upgrade detector
  organizer/            # FY, category & date path rules
  executor/             # Collision-free moves & optional Recycle Bin
  watcher/              # Auto-watcher (watchdog or stdlib polling fallback)
storage/
  config.py             # JSON config loader/validator/saver
  db.py                 # SQLite WAL index, version tracking, review queue & undo log
ui/cli.py               # CLI entrypoint (swappable with GUI / tray app)
tests/test_organizer.py # Automated unit & integration tests
```
