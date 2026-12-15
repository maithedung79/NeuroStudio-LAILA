@echo off
setlocal
set PYTHONUTF8=1
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\bootstrap-uv.ps1 --local %*
if errorlevel 1 (
 echo Khong the khoi dong LAILA Local. Xem docs\LOCAL.md
 pause
 exit /b 1
)
