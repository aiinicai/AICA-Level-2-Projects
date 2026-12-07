# Phase 5 - part 3 (v0.5.2): icon, user guide, demonstration data, EXE

1. After UPDATE.bat, the program window and taskbar show the new icon (blue square, white bars, red line).
2. Click **User guide** (top right): the Word guide opens.
3. Settings > **Demonstration data**: on a database that already has customers it says it cannot load (that is correct).
4. **Build the EXE:** double-click `build_exe.bat` in C:\ICAT (takes about 5-10 minutes, internet needed the first time).
   At the end the window shows the self-check. Every line should say PASS and the last line
   "RESULT: ALL CHECKS PASSED". A small message box also appears. Send me a screenshot of that window.
5. **Try the EXE on a clean, separate data folder** (your real data is not touched). Press the Windows key, type `cmd`, Enter, then:

       cd C:\ICAT\dist
       set ICAT_DATA_DIR=%TEMP%\icat_exe_test
       InnovativeCreditAssessmentTool.exe

   If Windows shows a blue notice, click More info > Run anyway.
6. In the EXE: create the administrator (a **recovery key** window then appears - tick the box and click Done), open Settings > Demonstration data > Load. Open the Dashboard, open an assessment and
   press Create report... (Word), then Management Reports and create the PowerPoint. Click User guide.
7. Close the EXE. (To start over, delete the folder `%TEMP%\icat_exe_test`.)
