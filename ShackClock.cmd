@echo off
rem Launch ShackClock full screen on the largest monitor, without a console window.
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" run.py %*
