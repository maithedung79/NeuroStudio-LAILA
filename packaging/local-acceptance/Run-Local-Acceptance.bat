@echo off
setlocal DisableDelayedExpansion
set "PSModulePath="
chcp 65001 >nul 2>nul
set "LAILA_PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if exist "%SystemRoot%\Sysnative\WindowsPowerShell\v1.0\powershell.exe" set "LAILA_PS=%SystemRoot%\Sysnative\WindowsPowerShell\v1.0\powershell.exe"
rem Keep native invocation and exit on ONE physical line: cleanup removes this BAT.
"%LAILA_PS%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0Run-Local-Acceptance.ps1" %* & exit /b
