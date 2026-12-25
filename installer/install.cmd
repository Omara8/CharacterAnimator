@echo off
rem Double-click to set up CharacterAnimator. No administrator rights are needed.
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
set result=%errorlevel%
echo.
pause
exit /b %result%
