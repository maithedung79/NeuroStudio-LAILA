@echo off
setlocal DisableDelayedExpansion
if not exist "%~dp0Reports" mkdir "%~dp0Reports"
copy /y "%~dp0Run-Local-Acceptance.cmd" "%~dp0Reports\launcher.cmd" >nul
if errorlevel 1 exit /b 1
rem Transfer control WITHOUT CALL. The current CMD source now lives in Reports.
"%~dp0Reports\launcher.cmd" %*
