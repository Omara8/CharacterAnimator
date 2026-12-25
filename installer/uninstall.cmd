@echo off
rem Double-click to remove CharacterAnimator. Your videos, characters and settings stay.
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0uninstall.ps1" %*
set result=%errorlevel%
echo.
pause
exit /b %result%
