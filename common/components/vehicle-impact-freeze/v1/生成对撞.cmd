@echo off
setlocal
if "%~1"=="" goto pick
if "%~2"=="" goto config
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" -Left "%~1" -Right "%~2" -Render
goto end
:config
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" -Config "%~1" -Render
goto end
:pick
powershell.exe -STA -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" -Render
:end
if not errorlevel 1 exit /b 0
echo Generation failed. Check the message above.
pause
exit /b 1

