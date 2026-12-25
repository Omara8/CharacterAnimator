@echo off
rem Builds dist\CharacterAnimator-setup.exe. NSIS must be installed first (see README.md).
setlocal
set "maker=%ProgramFiles(x86)%\NSIS\makensis.exe"
if not exist "%maker%" set "maker=%ProgramFiles%\NSIS\makensis.exe"
if not exist "%maker%" (
    echo NSIS was not found. Get it from https://nsis.sourceforge.io, then run this again.
    exit /b 1
)
if not exist "%~dp0..\dist" mkdir "%~dp0..\dist"
"%maker%" "%~dp0setup.nsi"
