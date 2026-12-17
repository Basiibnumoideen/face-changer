@echo off
rem opens the app from this folder, using the Python that the installer made
set "PY=%~dp0.venv\Scripts\pythonw.exe"
if not exist "%PY%" set "PY=%LOCALAPPDATA%\Programs\FaceChanger\.venv\Scripts\pythonw.exe"
start "" "%PY%" "%~dp0app\main.py"
