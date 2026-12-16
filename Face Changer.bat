@echo off
rem a .venv made by the install guide, else the runtime this was first built with
set "PY=%~dp0.venv\Scripts\pythonw.exe"
if not exist "%PY%" set "PY=%~dp0engine\FasterLivePortrait-windows\venv\pythonw.exe"
start "" "%PY%" "%~dp0app\main.py"
