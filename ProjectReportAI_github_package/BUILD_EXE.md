# Making a Windows .exe

The app is a Streamlit program, so the .exe is a launcher that starts the app and opens it in the browser. Build it on Windows, on the same kind of machine that will run it. An .exe built on Linux or Mac does not run on Windows.

## One-time setup
1. Install Python 3.11 or 3.12 (64-bit) from python.org. Tick "Add python.exe to PATH".
2. Open Command Prompt in the project folder (the one holding `ProjectReportAI.py` and `launcher.py`).
3. Create a clean environment so the .exe stays small:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt pyinstaller
   ```

## Build
Run `build_exe.bat`, or type this as one line:
```
pyinstaller --noconfirm --onefile --name ProjectReportAI --collect-all streamlit --copy-metadata streamlit --collect-all docx --hidden-import platformdirs --collect-submodules pkg_resources --add-data "ProjectReportAI.py;." launcher.py
```
The file appears at `dist\ProjectReportAI.exe`. It is large, about 180 MB, because it carries Python and Streamlit. The first build takes a few minutes.

## Run
Double-click `ProjectReportAI.exe`. A black console window opens and, after 10 to 30 seconds, the browser opens at http://localhost:8501. Keep the console window open while you use the app. Close it to stop the app.

## If something goes wrong
| Symptom | Fix |
|---|---|
| Console shows `No module named ...` | Add `--hidden-import <module>` to the command and rebuild. |
| Console shows `ImportError: The 'platformdirs' package is required` | Already handled by the options above. Keep `--hidden-import platformdirs`. |
| Windows SmartScreen or antivirus blocks the file | An unsigned .exe made by PyInstaller is often flagged. Choose "More info" then "Run anyway", or ask your antivirus to allow it. Do not send it to others as a trusted file without code signing. |
| Starts slowly | Normal for a one-file build. For faster starts use `--onedir` instead of `--onefile` and share the whole `dist\ProjectReportAI` folder. |
| Port 8501 is busy | Change `--server.port=8501` in `launcher.py` and rebuild. |
| Browser does not open | Open http://localhost:8501 yourself. |

## Notes
- The API key is typed into the app each time, or read from the `ANTHROPIC_API_KEY` environment variable. It is never stored in the .exe. Do not hard-code a key before building.
- The app runs on the user's own computer. Documents are processed there. Only when the Anthropic API route is chosen, and the consent box is ticked, is text sent to the API.
- This recipe was tested on Linux: the packaged program starts and serves the app. It could not be run on Windows here, so test the .exe once on your machine before the video.
