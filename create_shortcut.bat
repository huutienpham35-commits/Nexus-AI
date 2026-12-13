@echo off
setlocal
cd /d "%~dp0"
set "NEXUS_ROOT=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build_tools\create_shortcut.ps1"
if errorlevel 1 (
  echo.
  echo Tao shortcut that bai.
  pause
  exit /b 1
)
echo.
echo Da tao shortcut Nexus AI tren man hinh chinh.
ping -n 3 127.0.0.1 >nul

