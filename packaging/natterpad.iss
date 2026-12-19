; Builds dist\Natterpad-Setup-<version>.exe from dist\Natterpad.
; Run from the repository root: iscc /DAppVersion=0.1.0 packaging\natterpad.iss
#ifndef AppVersion
  #error Pass the version with /DAppVersion=
#endif

[Setup]
AppId={{313BAA31-1E11-4529-9415-FF05D559CB24}
AppName=Natterpad
AppVersion={#AppVersion}
AppVerName=Natterpad {#AppVersion}
AppPublisher=Natterpad contributors
AppPublisherURL=https://github.com/sir-flynn/natterpad
SourceDir=..
OutputDir=dist
OutputBaseFilename=Natterpad-Setup-{#AppVersion}
SetupIconFile=build\natterpad.ico
UninstallDisplayIcon={app}\Natterpad.exe
LicenseFile=LICENSE
DefaultDirName={autopf}\Natterpad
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
UninstalledAll=%1 was removed. Your settings, names and stats are kept in %%APPDATA%%\Natterpad. Delete that folder to remove them too.

[Tasks]
Name: startup; Description: "Start Natterpad when I sign in"
Name: commandline; Description: "Add the natterpad command to new terminals"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\Natterpad\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "packaging\natterpad.cmd"; DestDir: "{app}\bin"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Natterpad"; Filename: "{app}\Natterpad.exe"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Natterpad"; \
  ValueData: """{app}\Natterpad.exe"""; Tasks: startup; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Environment"; ValueType: expandsz; ValueName: "Path"; ValueData: "{code:PathWithCommand}"; \
  Tasks: commandline; Check: CanReadPath
; A crash report could hold dictated words.
Root: HKCU; Subkey: "Software\Microsoft\Windows\Windows Error Reporting\ExcludedApplications"; ValueType: dword; \
  ValueName: "Natterpad.exe"; ValueData: 1; Flags: uninsdeletevalue

[Run]
Filename: "{app}\Natterpad.exe"; Description: "Start Natterpad now"; Flags: postinstall nowait skipifsilent
Filename: "{app}\Natterpad.exe"; Parameters: "--restarted"; Flags: nowait; Check: StartAgain

[UninstallRun]
Filename: "{app}\Natterpad.exe"; Parameters: "--stop"; RunOnceId: "StopNatterpad"

[UninstallDelete]
; The speech model, NVIDIA libraries and logs. The user's settings, names and stats in {userappdata}\Natterpad are kept.
Type: filesandordirs; Name: "{localappdata}\Natterpad"

[Code]
{ True when Natterpad itself runs this installer, to update. }
function StartAgain: Boolean;
begin
  Result := ExpandConstant('{param:relaunch|no}') = 'yes';
end;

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
  App := ExpandConstant('{app}\Natterpad.exe');
  if FileExists(App) then
    Exec(App, '--stop', '', SW_HIDE, ewWaitUntilTerminated, ExitCode);
    { The app itself may be damaged, so ask Windows whether it is still running. }
    if CheckForMutexes('Local\NatterpadRunning') then
      Result := 'Natterpad is still running. Quit it from its icon near the clock, then try again.';
end;
