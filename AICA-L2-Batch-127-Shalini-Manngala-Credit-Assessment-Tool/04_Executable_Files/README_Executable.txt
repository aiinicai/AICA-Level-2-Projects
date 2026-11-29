EXECUTABLE FILES
================
InnovativeCreditAssessmentTool.exe   The application. Single file, no installation, works offline. Built from the source code in this folder
                                     with build_exe.bat (it tests itself at the end).
ICAT_Source_Code_v0.5.5.zip          The complete source code, tests and documents (Python 3.10-3.13, PyQt6, SQLite).

Start_Review_Mode.bat                Opens the EXE in REVIEW MODE for a reviewer: separate data folder, fresh every time, demonstration data
                                     loaded, account shown on the Sign in screen (username: reviewer  password: Review2026).

HOW TO RUN
1. Double-click InnovativeCreditAssessmentTool.exe. If Windows shows 'Windows protected your PC', click More info, then Run anyway
   (the program is not digitally signed).
2. First start: create the administrator account (password: at least 8 characters with letters and numbers); a recovery key is then shown -
   keep it (it is used by 'Forgot password?' on the Sign in screen).
   REVIEWERS: skip steps 2-3 and double-click Start_Review_Mode.bat instead - the account and data are ready.
3. To see everything with sample data: Settings > Demonstration data > Load demonstration data.
4. The User guide button (top right) opens the user guide.
To try it without touching any other data, open Command Prompt in this folder and run:  set ICAT_DATA_DIR=%TEMP%\icat_review  then  InnovativeCreditAssessmentTool.exe
