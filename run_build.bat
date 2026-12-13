@echo off
setlocal
cd /d "%~dp0"
".venv\Scripts\python.exe" "build_tools\build_exe.py"
if errorlevel 1 pause
