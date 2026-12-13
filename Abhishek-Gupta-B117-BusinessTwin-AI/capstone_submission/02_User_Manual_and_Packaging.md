# User manual and packaging

## Running the application

Extract the ZIP on Windows with Python 3.11 or above. Open the extracted project folder and run `install.bat` once. It installs the dependencies and creates the **BusinessTwin AI** shortcut for that folder. Double-click the shortcut to launch the app in your default browser, or use `launch.bat` for console diagnostics. Access [the local application](http://127.0.0.1:8502).

On **Home**, choose **Try the guided sample** for 24 months of fictional history or **Use my business data** to create a profile and upload a monthly ledger. Confirm assumptions, compare a decision, then review and export the director brief. The remaining modules are under **Analysis tools**.

| Module | Task |
| --- | --- |
| Executive Dashboard | Review historical performance, base and collections-stress cash and priority actions. |
| Business Profiles | Create, edit, archive, export or delete profiles. Choose the active profile in the sidebar. |
| Financial Data Import | Download templates, map columns or enter records, declare units and provenance, then validate. |
| Financial Health Check | Review ratio definitions and the historical source ledger. |
| Digital Twin | Confirm assumptions, choose 12, 24 or 36 months and inspect projected statements. |
| Industry & Competitor Benchmarks | Search public sources with optional Gemini, record independently verified benchmarks and compare a reviewed scenario against the base case. |
| Scenario Simulator | Edit a preset, save it, compare with base or approve assumptions from decision text. |
| Monte Carlo Simulation | Configure risk inputs and sample count. Review distributions, percentiles and fan chart. |
| Reverse Stress Testing | Choose a failure condition and vary one or more adverse drivers. |
| Decision Optimiser | Set practical bounds, minimum cash and DSCR. Review feasible actions. |
| AI Virtual CFO | Ask a management question and inspect evidence and alternative actions. |
| Reports | Choose one decision scenario and forecast period. Review the suggested actions and export PDF, Word or Excel. |
| Settings and Help | Find data, deployment and model conventions. |

## Submission packaging

The project ZIP includes the source, dependencies list, configuration, install and launch scripts, sample ledgers, tests, fonts, icons and submission documents. The Windows shortcut is generated locally during installation. The archive excludes the virtual environment, .env, SQLite files, caches, logs and client data. It includes .env.example for optional provider setup.

The sample director brief uses fictional figures. See [the evidence folder](evidence) for the rendered brief and verification of the guided workflow.
