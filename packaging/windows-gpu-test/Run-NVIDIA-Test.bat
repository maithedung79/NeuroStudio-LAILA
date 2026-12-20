@echo off
setlocal DisableDelayedExpansion
set "PSModulePath="
chcp 65001 >nul 2>nul
set "LAILA_PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if exist "%SystemRoot%\Sysnative\WindowsPowerShell\v1.0\powershell.exe" set "LAILA_PS=%SystemRoot%\Sysnative\WindowsPowerShell\v1.0\powershell.exe"
"%LAILA_PS%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0Run-NVIDIA-Test.ps1" %*
set "LAILA_EXIT=%ERRORLEVEL%"
if "%LAILA_EXIT%"=="0" goto finish
echo.
echo Test did not pass. Send the report ZIP in Reports, including failures.
echo If no report exists, send Reports\launcher-error.txt or this console text.
if not exist "%~dp0Reports" mkdir "%~dp0Reports" 2>nul
if not exist "%~dp0Reports\launcher-error.txt" echo Launcher exit code %LAILA_EXIT%. See console for details.>"%~dp0Reports\launcher-error.txt"
:finish
if not "%LAILA_GPU_TEST_NO_PAUSE%"=="1" pause
exit /b %LAILA_EXIT%
