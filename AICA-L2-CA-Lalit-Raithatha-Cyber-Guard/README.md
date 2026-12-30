# Cyber Guard

**AICA Level 2 project by CA Lalit Raithatha**

Cyber Guard is a Windows 10/11 desktop app that warns about common cyber risks
and gives safety tips. It suits a CA office, where OTP fraud, fake emails,
changed bank details and unattended DSC tokens are everyday risks.

![Cyber Guard screen, shown with sample data](Screenshot.png)

## What it does

- **Status cards:** firewall, antivirus running, antivirus up to date, Windows
  updates (warns after 45 days), Remote Desktop and User Account Control.
- **Risk warnings:** a red pop-up with a siren for risky new files in Downloads
  or Desktop, USB drives, new auto-start programs and hosts file changes.
- **Safety tips:** a blue pop-up every hour, including OTP fraud, "digital
  arrest" calls (report to 1930), phishing and DSC safety.
- **Auto-protect (optional):** starts hidden at logon and reopens if closed.
  Turning it off removes everything it added.

The app only reads settings and warns. It does not change security settings or
send data anywhere.

## How to run

1. Install Python 3.8 or newer from python.org, with "Add python.exe to PATH" ticked.
2. Double-click `Test_Siren.bat` to check the sound.
3. Double-click `Start_Cyber_Guard.bat`.

For PCs without Python, run `Build_EXE.bat` once and copy the `CyberGuard.exe`
it makes. Full steps are in `Installation_Steps.txt`.

## Files

| File | Purpose |
|---|---|
| `cyber_guard.py` | The complete program |
| `PROMPT.md` | The prompt used to build it |
| `Start_Cyber_Guard.bat` | Starts the app |
| `Test_Siren.bat` | Checks the siren |
| `Build_EXE.bat` | Makes `CyberGuard.exe` |
| `Installation_Steps.txt` | Install, daily use and removal |

## Tools

Python standard library only (tkinter, winsound, winreg and others). The code
was written with Claude (Anthropic) from the prompt in `PROMPT.md`. PyInstaller
is used only to make the EXE.

## Testing status

Tested with Windows Python under Wine, a Windows emulator: screens, warnings,
4-hour repeats, single copy, hidden start, and the EXE build. The antivirus,
firewall and update cards were tested with sample data.

Not yet tested on a physical Windows PC: live security readings, audible siren,
a real USB drive, and Auto-protect across a real logon.
