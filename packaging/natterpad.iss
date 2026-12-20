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
; What an interrupted update may have left.
Type: filesandordirs; Name: "{app}\previous"
Type: files; Name: "{app}\update-unfinished"
; The speech model, NVIDIA libraries and logs. The user's settings, names and stats in {userappdata}\Natterpad are kept.
Type: filesandordirs; Name: "{localappdata}\Natterpad"

[Code]
var
  AppFolder: String;  { empty until the old version is stopped }
  Installed: Boolean;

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

{ Deletes a file or folder. It tries for 10 seconds, as Windows may need a moment to let go of the files of a program
  that has just ended, and a natterpad command may still be running. }
function DeleteAll(Path: String): Boolean;
var
  Attempt: Integer;
begin
  Result := False;
  for Attempt := 1 to 100 do begin
    if FileExists(Path) then
      DeleteFile(Path)
    else
      DelTree(Path, True, True, True);  { only for folders }
    Result := not (FileExists(Path) or DirExists(Path));
    if Result then
      Exit;
    Sleep(100);
  end;
end;

{ Moves one part of the app. True as well if it isn't there. It tries for 10 seconds too. }
function MovePart(Source, Target, Name: String): Boolean;
var
  Attempt: Integer;
begin
  Result := not (FileExists(Source + '\' + Name) or DirExists(Source + '\' + Name));
  for Attempt := 1 to 100 do begin
    if not Result then
      Result := RenameFile(Source + '\' + Name, Target + '\' + Name);
    if Result then
      Exit;
    Sleep(100);
  end;
end;

{ Exists only while the folder "previous" holds the version to put back. }
function Marker: String;
begin
  Result := AppFolder + '\update-unfinished';
end;

{ The old version waits in the folder "previous" until every new file is there. Anything already in it is old waste. }
function MoveAside: Boolean;
var
  Previous: String;
begin
  Previous := AppFolder + '\previous';
  Result := True;
  if not DirExists(AppFolder) then
    Exit;
  Result := DeleteAll(Previous)
    and CreateDir(Previous)
    and SaveStringToFile(Marker, '', False)
    and MovePart(AppFolder, Previous, '_internal')
    and MovePart(AppFolder, Previous, 'NatterpadCommand.exe')
    and MovePart(AppFolder, Previous, 'Natterpad.exe');
end;

{ True if this part of the old version is in the folder "previous". }
function Waits(Name: String): Boolean;
begin
  Result := FileExists(AppFolder + '\previous\' + Name) or DirExists(AppFolder + '\previous\' + Name);
end;

{ Each part that waits there replaces the new one. The others were never moved. }
procedure PutBackPart(Name: String);
begin
  if not Waits(Name) then
    Exit;
  if DeleteAll(AppFolder + '\' + Name) then
    MovePart(AppFolder + '\previous', AppFolder, Name);
  if Waits(Name) then
    Log('Could not put back ' + Name);
end;

procedure PutBack;
begin
  if not FileExists(Marker) then
    Exit;
  PutBackPart('_internal');
  PutBackPart('NatterpadCommand.exe');
  PutBackPart('Natterpad.exe');
  if Waits('_internal') or Waits('NatterpadCommand.exe') or Waits('Natterpad.exe') then
    Exit;
  DeleteFile(Marker);
  RemoveDir(AppFolder + '\previous');  { only if it is empty; anything else in it is waste }
end;

{ The marker goes first, so that old files that can't be deleted yet are never put back. }
procedure ForgetPrevious;
begin
  if DeleteAll(Marker) then
    DelTree(AppFolder + '\previous', True, True, True);
end;

procedure DeinitializeSetup;
var
  ExitCode: Integer;
begin
  if Installed or (AppFolder = '') then
    Exit;
  PutBack;
  if StartAgain then
    Exec(AppFolder + '\Natterpad.exe', '--restarted', '', SW_SHOWNORMAL, ewNoWait, ExitCode);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then begin
    Installed := True;
    ForgetPrevious;
  end;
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
  ExitCode, Attempt: Integer;
begin
  Result := '';
  App := ExpandConstant('{app}\Natterpad.exe');
  { Only if it is running, as one without its other files would show an error and wait for an answer. }
  if CheckForMutexes('Local\NatterpadRunning') and FileExists(App) then
    Exec(App, '--stop', '', SW_HIDE, ewWaitUntilTerminated, ExitCode);
  { The app itself may be damaged, so ask Windows whether it is still running. It may need a moment to end. }
  for Attempt := 1 to 50 do
    if CheckForMutexes('Local\NatterpadRunning') then
      Sleep(100);
  if CheckForMutexes('Local\NatterpadRunning') then begin
    Result := 'Natterpad is still running. Quit it from its icon near the clock, then try again.';
    Exit;
  end;
  AppFolder := ExpandConstant('{app}');
  PutBack;  { if the last update was cut short }
  if not FileExists(Marker) then begin  { or else the folder "previous" still holds the only good copy }
    if MoveAside then
      Exit;
    PutBack;
  end;
  Result := 'A file of Natterpad is in use by another program. Close that program, then try again.';
end;
