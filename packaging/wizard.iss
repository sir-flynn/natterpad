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
  MaxWait = 128;  { gives up connecting to a Windows that does not answer, after 2 minutes at most }
  Unseen = 700;  { milliseconds; a click sooner than this was meant for the page before }

type
  TGraphics = (gUnknown, gNone, gNoDriver, gReady);

var
  Graphics: TGraphics;
  GraphicsName: String;
  GraphicsShown: Boolean;
  ShownAt: DWORD;

function GetTickCount: DWORD;
  external 'GetTickCount@kernel32.dll stdcall';

{ Looks for NVIDIA's number, as Windows gives a card without its driver another name. }
procedure FindGraphics;
var
  Locator, Service, Cards: Variant;
begin
  Graphics := gUnknown;
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Service := Locator.ConnectServer('.', 'root\cimv2', '', '', '', '', MaxWait);
    Cards := Service.ExecQuery('SELECT Name FROM Win32_VideoController WHERE PNPDeviceID LIKE "%VEN_10DE%"');
    if Cards.Count = 0 then
      Graphics := gNone
    else if FileExists(ExpandConstant('{sys}\nvcuda.dll')) then begin
      GraphicsName := Cards.ItemIndex(0).Name;
      Graphics := gReady;
    end else
      Graphics := gNoDriver;
  except
    Log('Could not list the graphics cards: ' + GetExceptionMessage);
  end;
end;

function GraphicsTitle: String;
begin
  case Graphics of
    gReady: Result := 'Graphics: ' + GraphicsName;
    gNoDriver: Result := 'Graphics: an NVIDIA GPU without its driver';
    gNone: Result := 'Graphics: no NVIDIA GPU found';
  else
    Result := 'Graphics: could not be checked';
  end;
end;

{ The sizes are those in README.md. }
function DownloadSize: String;
begin
  case Graphics of
    gReady: Result := 'about 2.9 GB';
    gUnknown: Result := 'about 0.5 GB (2.9 GB with an NVIDIA GPU)';
  else
    Result := 'about 0.5 GB';
  end;
end;

{ Not when the speech model is there from before. }
function WillDownload: Boolean;
begin
  Result := not DirExists(ExpandConstant('{localappdata}\Natterpad\models'));
end;

function GraphicsText: String;
begin
  case Graphics of
    gReady: Result := 'Natterpad will try to use it, for the most accurate words.';
    gNoDriver: Result := 'Natterpad will use your processor for now. For more accurate words, install the driver '
      + 'from nvidia.com, then restart Natterpad.';
    gNone: Result := 'Natterpad will use your processor instead. It works the same way, but words take a little '
      + 'longer to appear and can be less accurate.';
  else
    Result := 'Natterpad will look for an NVIDIA GPU itself, and use your processor if there is none.';
  end;
  if WillDownload then
    Result := Result + #13#10#13#10 + 'The first time it starts, Natterpad downloads ' + DownloadSize
      + ' of speech recognition. After that it works offline.'
  else
    Result := Result + #13#10#13#10
      + 'Some speech recognition files are already here. Natterpad downloads anything that is missing.';
end;

{ A fixed distance, as one worked out with AdjustHeight came out too wide on real Windows. }
procedure GiveTitleRoom(Title, Text: TNewStaticText);
begin
  Title.Font.Size := 18;
  Title.Height := ScaleY(36);
  Text.Top := Title.Top + ScaleY(46);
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
procedure ShowGraphics;
var
  Title: TNewStaticText;
begin
  if GraphicsShown then
    Exit;
  GraphicsShown := True;
  FindGraphics;
  WizardForm.TasksList.Height := ScaleY(64);
  Title := AddText(WizardForm.SelectTasksPage, GraphicsTitle,
    WizardForm.TasksList.Top + WizardForm.TasksList.Height + ScaleY(16));
  Title.Font.Style := [fsBold];
  Title.AdjustHeight;
  AddText(WizardForm.SelectTasksPage, GraphicsText, Title.Top + Title.Height + ScaleY(6));
end;

procedure OpenKeypadHelp(Sender: TObject);
var
  ExitCode: Integer;
begin
  ShellExecAsOriginalUser('open', KeypadHelp, '', '', SW_SHOWNORMAL, ewNoWait, ExitCode);
end;

{ What happens next, as Natterpad itself has no window. }
procedure ShowWhatIsNext;
var
  Text: String;
  Help: TNewButton;
begin
  Text := 'Look for the toad near the clock.';
  if WillDownload then
    Text := Text + ' It sleeps while ' + DownloadSize + ' is downloaded, which happens only once.';
  Text := Text + #13#10#13#10 + 'When it turns green and opens its eyes, click where you want to type, hold '
    + 'the mic key and talk.';
  WizardForm.FinishedLabel.Caption := Text;
  GiveTitleRoom(WizardForm.FinishedHeadingLabel, WizardForm.FinishedLabel);
  WizardForm.FinishedLabel.AdjustHeight;
  Help := TNewButton.Create(WizardForm);
  Help.Parent := WizardForm.FinishedPage;
  Help.Left := WizardForm.FinishedLabel.Left;
  Help.Top := WizardForm.FinishedLabel.Top + WizardForm.FinishedLabel.Height + ScaleY(16);
  Help.Width := ScaleX(220);
  Help.Height := WizardForm.NextButton.Height;
  Help.Caption := 'New keypad? Set up its keys first';
  Help.OnClick := @OpenKeypadHelp;
  WizardForm.RunList.Top := Help.Top + Help.Height + ScaleY(16);
end;

procedure InitializeWizard;
begin
  GiveTitleRoom(WizardForm.WelcomeLabel1, WizardForm.WelcomeLabel2);
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if WizardSilent then
    Exit;
  if CurPageID = wpSelectTasks then begin
    WizardForm.NextButton.Caption := SetupMessage(msgButtonInstall);
    ShowGraphics;
    ShownAt := GetTickCount;
  end else if CurPageID = wpFinished then
    ShowWhatIsNext;
end;

{ Looking for the graphics card can hold up the page, and a second click on Next would then land on Install. }
function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := WizardSilent or (CurPageID <> wpSelectTasks) or (GetTickCount - ShownAt > Unseen);
end;
