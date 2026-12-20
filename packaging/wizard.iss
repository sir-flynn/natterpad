; What the installer looks like and says. Included by natterpad.iss.
[Setup]
WizardStyle=modern dynamic
WizardImageFile=build\wizard\side-light-*.png
WizardImageFileDynamicDark=build\wizard\side-dark-*.png
WizardSmallImageFile=build\wizard\corner-*.png
WizardSmallImageFileDynamicDark=build\wizard\corner-*.png
WizardSmallImageBackColor=none
WizardSmallImageBackColorDynamicDark=none
DisableWelcomePage=no
DisableReadyPage=yes

[Messages]
SetupWindowTitle=%1 Setup
ClickNext=
WelcomeLabel1=Talk instead of typing
WelcomeLabel2=Hold the mic key on your keypad and speak. [name] types your words into whatever window you are using.%n%nYour voice never leaves this computer. [name] is free and open source.%n%nInstalling takes about a minute and needs no administrator password.
WizardSelectTasks=A few choices
SelectTasksDesc=You can change these later.
SelectTasksLabel2=When you are ready, click Install.
WizardInstalling=Installing Natterpad
InstallingLabel=This takes about a minute.
FinishedHeadingLabel=Natterpad is installed

[Tasks]
Name: startup; Description: "Start Natterpad when I sign in"
Name: commandline; Description: "Let me use the natterpad command in a terminal"

[Run]
Filename: "{app}\Natterpad.exe"; Description: "Start Natterpad now"; Flags: postinstall nowait skipifsilent

[Code]
const
  KeypadHelp = 'https://github.com/sir-flynn/natterpad#set-up-the-ulanzi-vibe-key';

var
  Graphics: String;  { the name of the NVIDIA GPU, or empty }
  GraphicsWork: Boolean;  { its driver is there }

{ The graphics card that Natterpad can use. Windows lists only those that are in the computer now. }
procedure FindGraphics;
var
  Locator, Service, Cards: Variant;
begin
  Graphics := '';
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Service := Locator.ConnectServer('.', 'root\cimv2');
    Cards := Service.ExecQuery('SELECT Name FROM Win32_VideoController WHERE Name LIKE ''%NVIDIA%''');
    if Cards.Count > 0 then
      Graphics := Cards.ItemIndex(0).Name;
  except
    Log('Could not list the graphics cards: ' + GetExceptionMessage);
  end;
  GraphicsWork := (Graphics <> '') and FileExists(ExpandConstant('{sys}\nvcuda.dll'));
  Log('NVIDIA GPU: "' + Graphics + '"');
end;

{ The sizes are those in README.md. }
function DownloadSize: String;
begin
  if GraphicsWork then
    Result := '2.9 GB'
  else
    Result := '0.5 GB';
end;

function GraphicsText: String;
begin
  if GraphicsWork then
    Result := 'Natterpad will use it for the most accurate words.'
  else if Graphics <> '' then
    Result := 'Its driver is missing, so Natterpad will use your processor for now. For more accurate words, '
      + 'install the driver from nvidia.com, then restart Natterpad.'
  else
    Result := 'Natterpad will use your processor instead. It works the same way, but words take a little longer '
      + 'to appear and can be less accurate.';
  Result := Result + #13#10#13#10 + 'The first time it starts, Natterpad downloads ' + DownloadSize
    + ' of speech recognition. After that it works offline.';
end;

procedure GiveTitleRoom(Title, Text: TNewStaticText);
begin
  Title.Font.Size := 18;
  Title.AdjustHeight;
  Text.Top := Title.Top + Title.Height + ScaleY(14);
end;

function AddText(Page: TNewNotebookPage; Text: String; Top: Integer): TNewStaticText;
begin
  Result := TNewStaticText.Create(WizardForm);
  Result.Parent := Page;
  Result.AutoSize := False;
  Result.WordWrap := True;
  Result.Top := Top;
  Result.Width := Page.ClientWidth;
  Result.Caption := Text;
  Result.AdjustHeight;
end;

{ Below the choices, what was found in this computer. }
procedure AddGraphics;
var
  Title: TNewStaticText;
  Text: String;
begin
  WizardForm.TasksList.Height := ScaleY(64);
  if Graphics <> '' then
    Text := 'Graphics: ' + Graphics
  else
    Text := 'Graphics: no NVIDIA GPU found';
  Title := AddText(WizardForm.SelectTasksPage, Text, WizardForm.TasksList.Top + WizardForm.TasksList.Height + ScaleY(16));
  Title.Font.Style := [fsBold];
  Title.AdjustHeight;
  AddText(WizardForm.SelectTasksPage, GraphicsText, Title.Top + Title.Height + ScaleY(6));
end;

procedure OpenKeypadHelp(Sender: TObject; const Link: String; LinkType: TSysLinkType);
var
  ExitCode: Integer;
begin
  ShellExecAsOriginalUser('open', KeypadHelp, '', '', SW_SHOWNORMAL, ewNoWait, ExitCode);
end;

procedure InitializeWizard;
begin
  GiveTitleRoom(WizardForm.WelcomeLabel1, WizardForm.WelcomeLabel2);
  if WizardSilent then
    Exit;
  FindGraphics;
  AddGraphics;
end;

{ What happens next, as Natterpad itself has no window. }
procedure ShowWhatIsNext;
var
  Text: String;
  Link: TNewLinkLabel;
begin
  Text := 'Look for the toad near the clock.';
  if not DirExists(ExpandConstant('{localappdata}\Natterpad\models')) then
    Text := Text + ' It sleeps while ' + DownloadSize + ' is downloaded, which happens only once.';
  Text := Text + #13#10#13#10 + 'When it turns green and opens its eyes, click where you want to type, hold the mic key and talk.';
  WizardForm.FinishedLabel.Caption := Text;
  GiveTitleRoom(WizardForm.FinishedHeadingLabel, WizardForm.FinishedLabel);
  WizardForm.FinishedLabel.AdjustHeight;
  Link := TNewLinkLabel.Create(WizardForm);
  Link.Parent := WizardForm.FinishedPage;
  Link.Left := WizardForm.FinishedLabel.Left;
  Link.Top := WizardForm.FinishedLabel.Top + WizardForm.FinishedLabel.Height + ScaleY(12);
  Link.AutoSize := False;
  Link.Width := WizardForm.FinishedLabel.Width;
  Link.Height := ScaleY(18);
  Link.Caption := '<a>New keypad? Set up its keys first</a>';
  Link.OnLinkClick := @OpenKeypadHelp;
  WizardForm.RunList.Top := Link.Top + Link.Height + ScaleY(16);
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpSelectTasks then
    WizardForm.NextButton.Caption := SetupMessage(msgButtonInstall)
  else if (CurPageID = wpFinished) and not WizardSilent then
    ShowWhatIsNext;
end;
