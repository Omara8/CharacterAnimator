; Recipe for CharacterAnimator-setup.exe. Build it with build_setup.cmd (needs NSIS, see README.md).
; The .exe unpacks the program and then runs install.ps1, which asks before it downloads anything.
Unicode true
Name "CharacterAnimator"
Icon "characteranimator.ico"
UninstallIcon "characteranimator.ico"
OutFile "..\dist\CharacterAnimator-setup.exe"
RequestExecutionLevel user
; The folder is fixed: updating and removing delete the program's folders inside it.
InstallDir "$LOCALAPPDATA\Programs\CharacterAnimator"
SetCompressor /SOLID lzma

!define POWERSHELL "$SYSDIR\WindowsPowerShell\v1.0\powershell.exe"
!define RUN_SCRIPT '"${POWERSHELL}" -NoLogo -NoProfile -ExecutionPolicy Bypass -File'
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\CharacterAnimator"

Page instfiles
UninstPage uninstConfirm
UninstPage instfiles

; Windows lets nobody open a running program for writing. Checked before anything is touched.
!macro StopIfRunning
  IfFileExists "$INSTDIR\.venv\program\CharacterAnimator.exe" 0 +7
  ClearErrors
  FileOpen $0 "$INSTDIR\.venv\program\CharacterAnimator.exe" a
  IfErrors 0 +3
  MessageBox MB_OK "CharacterAnimator is open, its live character is, or its hotkeys are on. Close the app and the character, turn the hotkeys off, then try again."
  Abort
  FileClose $0
!macroend

; Only what this setup unpacks. Characters, videos, settings and bin are never named here.
!macro RemoveProgramFiles
  RMDir /r "$INSTDIR\src"
  RMDir /r "$INSTDIR\pipeline_defs"
  RMDir /r "$INSTDIR\docs"
  RMDir /r "$INSTDIR\installer"
  Delete "$INSTDIR\pyproject.toml"
  Delete "$INSTDIR\README.md"
  Delete "$INSTDIR\REQUIREMENTS.md"
  Delete "$INSTDIR\LICENSE"
!macroend

Section
  !insertmacro StopIfRunning
  !insertmacro RemoveProgramFiles
  SetOutPath "$INSTDIR"
  File "..\pyproject.toml" "..\README.md" "..\REQUIREMENTS.md" "..\LICENSE"
  File /r /x "__pycache__" "..\src"
  File /r "..\pipeline_defs"
  File /r "..\docs"
  SetOutPath "$INSTDIR\installer"
  File "*.ps1" "*.cmd" "*.ico" "README.md"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "CharacterAnimator"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\installer\characteranimator.ico"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
  ExecWait '${RUN_SCRIPT} "$INSTDIR\installer\install.ps1"' $0
  IntCmp $0 0 finished
  MessageBox MB_OK "The setup is not finished. To try again, open $INSTDIR\installer and run install.cmd."
  finished:
SectionEnd

Section "Uninstall"
  SetOutPath "$TEMP"
  ExecWait '${RUN_SCRIPT} "$INSTDIR\installer\uninstall.ps1" -Yes' $0
  IntCmp $0 0 removed
  MessageBox MB_OK "CharacterAnimator could not be removed. Close it if it is open, then try again."
  Abort
  removed:
  !insertmacro RemoveProgramFiles
  Delete "$INSTDIR\uninstall.exe"
  DeleteRegKey HKCU "${UNINSTALL_KEY}"
  ; Without /r this only removes an empty folder, so anything of the user's keeps it.
  RMDir "$INSTDIR"
SectionEnd
