; Builds dist\VibeKey-Setup-<version>.exe from dist\VibeKey.
; Run from the repository root: iscc /DAppVersion=0.1.0 packaging\vibekey.iss
#ifndef AppVersion
  #error Pass the version with /DAppVersion=
#endif

[Setup]
AppId={{313BAA31-1E11-4529-9415-FF05D559CB24}
AppName=VibeKey
AppVersion={#AppVersion}
AppVerName=VibeKey {#AppVersion}
AppPublisher=VibeKey contributors
AppPublisherURL=https://github.com/sir-flynn/vibekey-linux-dictation
SourceDir=..
OutputDir=dist
OutputBaseFilename=VibeKey-Setup-{#AppVersion}
SetupIconFile=build\vibekey.ico
UninstallDisplayIcon={app}\VibeKey.exe
LicenseFile=LICENSE
DefaultDirName={autopf}\VibeKey
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
CloseApplications=no
ChangesEnvironment=yes
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Messages]
UninstalledAll=%1 was removed. Your settings, names and stats are kept in %%APPDATA%%\VibeKey. Delete that folder to remove them too.

[Tasks]
Name: startup; Description: "Start VibeKey when I sign in"
Name: commandline; Description: "Add the vibekey command to new terminals"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\VibeKey\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "packaging\vibekey.cmd"; DestDir: "{app}\bin"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\VibeKey"; Filename: "{app}\VibeKey.exe"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "VibeKey"; \
  ValueData: """{app}\VibeKey.exe"""; Tasks: startup; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Environment"; ValueType: expandsz; ValueName: "Path"; ValueData: "{code:PathWithCommand}"; \
  Tasks: commandline; Check: CanReadPath
; A crash report could hold dictated words.
Root: HKCU; Subkey: "Software\Microsoft\Windows\Windows Error Reporting\ExcludedApplications"; ValueType: dword; \
  ValueName: "VibeKey.exe"; ValueData: 1; Flags: uninsdeletevalue

[Run]
Filename: "{app}\VibeKey.exe"; Description: "Start VibeKey now"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "{app}\VibeKey.exe"; Parameters: "--stop"; RunOnceId: "StopVibeKey"

[UninstallDelete]
; The speech model, NVIDIA libraries and logs. The user's settings, names and stats in {userappdata}\VibeKey are kept.
Type: filesandordirs; Name: "{localappdata}\VibeKey"

[Code]
function UserPath: String;
begin
  if not RegQueryStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', Result) then
    Result := '';
end;

{ False if there is a PATH that can't be read, which must then be left alone. }
function CanReadPath: Boolean;
var
  Value: String;
begin
  Result := RegQueryStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', Value)
    or not RegValueExists(HKEY_CURRENT_USER, 'Environment', 'Path');
end;

{ The user's PATH without our folder. Every other entry is left exactly as it is. }
function PathWithoutCommand: String;
var
  Folder: String;
  Start: Integer;
begin
  Folder := ';' + ExpandConstant('{app}\bin') + ';';
  Result := ';' + UserPath + ';';
  Start := Pos(Lowercase(Folder), Lowercase(Result));
  if Start = 0 then
    Result := UserPath
  else begin
    Delete(Result, Start, Length(Folder) - 1);
    Result := Copy(Result, 2, Length(Result) - 2);
  end;
end;

{ Added at the front, so taking it out again restores the old PATH exactly, even one ending in a semicolon. }
function PathWithCommand(Param: String): String;
begin
  Result := ExpandConstant('{app}\bin') + ';' + PathWithoutCommand;
end;

procedure RemoveCommandFromPath;
begin
  if PathWithoutCommand <> UserPath then
    RegWriteExpandStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', PathWithoutCommand);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and not WizardIsTaskSelected('commandline') then
    RemoveCommandFromPath;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    RemoveCommandFromPath;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  App: String;
  ExitCode: Integer;
begin
  Result := '';
  App := ExpandConstant('{app}\VibeKey.exe');
  if FileExists(App) then
    Exec(App, '--stop', '', SW_HIDE, ewWaitUntilTerminated, ExitCode);
    { The app itself may be damaged, so ask Windows whether it is still running. }
    if CheckForMutexes('Local\VibeKeyRunning') then
      Result := 'VibeKey is still running. Quit it from its icon near the clock, then try again.';
end;
