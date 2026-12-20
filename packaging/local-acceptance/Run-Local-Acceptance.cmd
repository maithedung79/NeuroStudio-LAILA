@echo off
setlocal DisableDelayedExpansion
set "PSModulePath="
chcp 65001 >nul 2>nul
set "LAILA_PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if exist "%SystemRoot%\Sysnative\WindowsPowerShell\v1.0\powershell.exe" set "LAILA_PS=%SystemRoot%\Sysnative\WindowsPowerShell\v1.0\powershell.exe"
"%LAILA_PS%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0..\Run-Local-Acceptance.ps1" %*
exit /b %ERRORLEVEL%
