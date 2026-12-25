# RMA MIS Activity Agent (prototype)

A small Windows program that tells RMA MIS, every minute, whether the PC is active or idle and which app or website is in front. It records **metadata only**: no screenshots, keystrokes, webcam, microphone, or email/chat content (per the firm's monitoring policy and the DPDP Act).

## What it sends
Every 15 seconds it samples; every 60 seconds it posts a batch to `POST /api/agent/ingest`:
```json
{"device_key":"...","events":[{"ts":"2026-12-07T05:31:15+00:00","app":"excel.exe","domain":null,"active":true,"seconds":15}]}
```
The app categorises each event (work / neutral / non-work / personal mail) using the Category rules page, and rebuilds the daily summary for the Monitoring screens. If the PC is offline, batches are saved to `queue.jsonl` and sent later.

## Set up on one office PC (about 5 minutes)
1. In RMA MIS, sign in as a partner, open **Monitoring > Devices**, register the PC against the staff member, and copy the device key (shown once) and the ingest URL.
2. Install Python 3.11+ for Windows (python.org, tick "Add to PATH").
3. Copy this folder to `C:\RMA-Agent\`, rename `config.example.json` to `config.json`, paste the URL and key.
4. Test: `python rma_agent.py --simulate --once` (sends one hour of sample activity), then check the Monitoring page.
5. Run for real: `pythonw rma_agent.py` (no window). To start at login, put a shortcut to it in `shell:startup`.

## Production version (later)
Package with PyInstaller into a single `.exe` and install as a Windows service under admin rights (or rebuild as a .NET 8 service, as the blueprint recommends), with a heartbeat alert when a PC goes silent.

## Before going live
Issue the written monitoring policy and collect each staff member's signed acknowledgement first.
