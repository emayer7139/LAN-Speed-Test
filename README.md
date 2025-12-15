# On-Prem Speedtest (SMB Share)

A lightweight on-prem network speed test with a GUI inspired by Ookla. It measures download and upload throughput to a target SMB share path (UNC) and optionally runs a ping test (avg, loss, jitter) against a specified host.

This is intended for internal line testing on your LAN without using an external Internet speedtest server.

## Features
- GUI with GO button and speed gauge
- Target path configurable as a UNC share path (example: \\FS1\Public)
- Download test then upload test
- Optional ping test (avg ms, loss %, jitter ms)
- Temporary files are created in the target share and removed after the test
- Stop button to cancel an in-progress run (requires the current code version that supports stop checks)

## Requirements
- Windows 11 recommended (works best on Windows because of the Win32 I/O path)
- Python 3.11+ (tested on Python 3.13)
- Read/write access to the target share using your currently logged-in account

## Folder layout
The repo root should contain the package folder:
 - onprem_speedtest/
 - init.py
 - main.py
 - app.py
 - net/
 - ui/
 - utils/

## Run
Open a terminal in the repo root (the folder that contains the `onprem_speedtest` folder) and run:

python -m onprem_speedtest.main

Do not run `onprem_speedtest/main.py` directly. The app uses package-relative imports.

## Notes and limitations
- SMB, antivirus, and server-side caching can affect results.
- Ping can show N/A if ICMP is blocked.
- Tkinter Canvas is not anti-aliased, so the gauge will not match GPU-rendered apps perfectly.
