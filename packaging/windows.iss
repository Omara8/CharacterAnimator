; Inno Setup recipe for CharacterAnimator-Windows.exe. Needs Inno Setup 6.3 or newer.
; First make dist\CharacterAnimator with characteranimator.spec, then run in the project folder:
;   ISCC.exe /DAppVersion=0.1.0 packaging\windows.iss

#ifndef AppVersion
  #error Give the version: /DAppVersion=0.1.0
#endif

[Setup]
AppId=CharacterAnimator
AppName=CharacterAnimator
AppVersion={#AppVersion}
VersionInfoVersion={#AppVersion}
AppPublisher=Omara
; Only for this user, so Windows does not ask for an administrator.
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
DefaultDirName={autopf}\CharacterAnimator
DisableProgramGroupPage=yes
DisableDirPage=auto
SourceDir=..
OutputDir=dist\release
OutputBaseFilename=CharacterAnimator-Windows
SetupIconFile=installer\characteranimator.ico
UninstallDisplayIcon={app}\CharacterAnimator.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Libraries of an older version that the new one no longer has.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\CharacterAnimator\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\CharacterAnimator"; Filename: "{app}\CharacterAnimator.exe"
Name: "{autodesktop}\CharacterAnimator"; Filename: "{app}\CharacterAnimator.exe"; Tasks: desktopicon

[Registry]
; Written by the app when the live character or the hotkeys may start together with Windows.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "CharacterAnimator Live"; Flags: dontcreatekey uninsdeletevalue
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "CharacterAnimator Hotkeys"; Flags: dontcreatekey uninsdeletevalue

[Run]
Filename: "{app}\CharacterAnimator.exe"; Description: "{cm:LaunchProgram,CharacterAnimator}"; Flags: nowait postinstall skipifsilent

[Messages]
; Settings, characters, videos and AI models are in other folders, which are never touched.
ConfirmUninstall=Remove %1 from this PC?%n%nYour videos, characters, settings and downloaded AI models stay.

[Code]
{ The live character and the hotkeys have no window that Windows could close, so they are told
  to end. }
procedure StopLiveCharacter;
var
  Command: String;
  ExitCode: Integer;
begin
  Command := ExpandConstant('{app}\CharacterAnimator.exe');
  if FileExists(Command) then
  begin
    Exec(Command, 'live unfollow', '', SW_HIDE, ewWaitUntilTerminated, ExitCode);
    Exec(Command, 'live nokeys', '', SW_HIDE, ewWaitUntilTerminated, ExitCode);
    Exec(Command, 'live quit', '', SW_HIDE, ewWaitUntilTerminated, ExitCode);
    Sleep(2000);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  StopLiveCharacter;
  Result := '';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    StopLiveCharacter;
end;
