; Face Changer installer. Build it with build.ps1.
; It carries the code only; setup.ps1 downloads Python, the packages and the models while installing.

[Setup]
AppId={{B7D1F3A4-52C8-4E0B-9C6A-1E8F4D2A7B35}
AppName=Face Changer
AppVersion=1.1
DefaultDirName={localappdata}\Programs\FaceChanger
; per user, no admin: the app saves characters into its own folder
PrivilegesRequired=lowest
; Inno 6.7 passes this protection on to setup.ps1, where it stops uv using its own folder links.
; It guards elevated installs against path redirection; this one never runs elevated.
RedirectionGuard=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; the usual pages: welcome, agreement, folder, shortcuts, ready, progress, finish
DisableWelcomePage=no
DisableDirPage=no
DisableProgramGroupPage=yes
LicenseFile=license.txt
WizardImageFile=wizard.bmp
WizardSmallImageFile=wizard-small.bmp
ExtraDiskSpaceRequired=9000000000
SetupIconFile=..\app\icon.ico
UninstallDisplayIcon={app}\app\icon.ico
OutputDir=build\out
OutputBaseFilename=FaceChanger-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Messages]
WelcomeLabel2=This puts [name] on your PC. It lets you change your face to a character's face on your webcam.%n%nYou need an NVIDIA graphics card, about 9 GB of free space and an internet connection. Setup downloads about 4 GB, so it takes a while. Just keep clicking Next.

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "startmenuicon"; Description: "Add to the Start menu"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\app\*.py"; DestDir: "{app}\app"; Flags: ignoreversion
Source: "..\app\icon.ico"; DestDir: "{app}\app"; Flags: ignoreversion
Source: "..\requirements.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "license.txt"; DestDir: "{app}"; Flags: ignoreversion
; the starter characters, only on a first install and never removed again: they are the user's now
Source: "..\characters\*"; DestDir: "{app}\characters"; Flags: onlyifdoesntexist recursesubdirs createallsubdirs uninsneveruninstall skipifsourcedoesntexist; Check: FirstInstall
Source: "constraints.txt"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "build\uv.exe"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "build\wheels\*.whl"; DestDir: "{app}\installer\wheels"; Flags: ignoreversion
; last, so everything setup.ps1 needs is already in place
Source: "setup.ps1"; DestDir: "{app}\installer"; Flags: ignoreversion; AfterInstall: RunSetup

[Icons]
Name: "{autoprograms}\Face Changer"; Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\app\main.py"""; WorkingDir: "{app}"; IconFilename: "{app}\app\icon.ico"; Tasks: startmenuicon; Check: SetupWorked
Name: "{autodesktop}\Face Changer"; Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\app\main.py"""; WorkingDir: "{app}"; IconFilename: "{app}\app\icon.ico"; Tasks: desktopicon; Check: SetupWorked

[Run]
Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\app\main.py"""; WorkingDir: "{app}"; Description: "Open Face Changer"; Flags: postinstall nowait skipifsilent; Check: SetupWorked

[UninstallDelete]
; not app\characters: those are the user's photos
Type: filesandordirs; Name: "{app}\.venv"
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\cache"
Type: filesandordirs; Name: "{app}\download"
Type: filesandordirs; Name: "{app}\models"
Type: filesandordirs; Name: "{app}\app\__pycache__"
Type: files; Name: "{app}\install.log"
Type: files; Name: "{app}\curl.err"

[Code]
var
  Worked: Boolean;
  Seen, Permille: Integer;
  Step, Detail, Reason: String;

function SetupWorked: Boolean;
begin
  Result := Worked;
end;

// asked once per install: is this the first time? (the first file copied would otherwise answer "no" for the rest)
function FirstInstall: Boolean;
begin
  if Seen = 0 then
  begin
    if DirExists(ExpandConstant('{app}\characters')) then
      Seen := 2
    else
      Seen := 1;
  end;
  Result := Seen = 1;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then
    Seen := 0;
end;

function EnableWindow(Window: HWND; Enable: BOOL): BOOL;
  external 'EnableWindow@user32.dll stdcall';

procedure ShowProgress;
begin
  WizardForm.StatusLabel.Caption := Step + '   ' + IntToStr(Permille div 10) + '%';
  WizardForm.FilenameLabel.Caption := Detail;
end;

// setup.ps1 reports in lines: "== step", "@@ progress from 0 to 1000", "## detail"
procedure OnSetupLine(const S: String; const Error, FirstLine: Boolean);
begin
  // Inno switches the window off while it waits; on again, so Cancel can be pressed
  EnableWindow(WizardForm.Handle, True);
  if Copy(S, 1, 3) = '== ' then
    Step := Trim(Copy(S, 4, Length(S))) + '...'
  else if Copy(S, 1, 3) = '@@ ' then
  begin
    Permille := StrToIntDef(Trim(Copy(S, 4, Length(S))), Permille);
    WizardForm.ProgressGauge.Position := Permille;
  end
  else if Copy(S, 1, 3) = '## ' then
    Detail := Trim(Copy(S, 4, Length(S)))
  else if Copy(S, 1, 14) = 'Setup failed: ' then
  begin
    Reason := Trim(Copy(S, 15, 300));
    Exit;
  end
  else
    Exit;
  ShowProgress;
end;

procedure RunSetup;
var
  Code: Integer;
  Params: String;
begin
  Step := 'Preparing...';
  Detail := 'About 4 GB is downloaded. This can take a while, so please keep this window open.';
  Permille := 0;
  WizardForm.ProgressGauge.Max := 1000;
  WizardForm.ProgressGauge.Position := 0;
  ShowProgress;
  Params := '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\installer\setup.ps1') + '"';
  Worked := ExecAndLogOutput('powershell.exe', Params, '', SW_HIDE, ewWaitUntilTerminated, Code, @OnSetupLine) and (Code = 0);
  if Worked then
    WizardForm.ProgressGauge.Position := 1000;
  DeleteFile(ExpandConstant('{app}\setup.pid'));
end;

// Cancel while downloading: stop setup.ps1 and everything it started
procedure CancelButtonClick(CurPageID: Integer; var Cancel, Confirm: Boolean);
var
  Id: AnsiString;
  Code: Integer;
begin
  if (CurPageID = wpInstalling) and LoadStringFromFile(ExpandConstant('{app}\setup.pid'), Id) then
  begin
    Cancel := False;
    if MsgBox('Stop the downloads? You can run setup again later; it keeps what has finished downloading.',
      mbConfirmation, MB_YESNO) = IDYES then
      Exec('taskkill.exe', '/F /T /PID ' + Trim(String(Id)), '', SW_HIDE, ewWaitUntilTerminated, Code);
  end;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID <> wpFinished then
    Exit;
  if Worked then
    WizardForm.FinishedLabel.Caption := 'Face Changer is ready.' + #13#10#13#10 +
      'Click Finish to open it. The first time, a short guide shows how to add a character.'
  else
  begin
    WizardForm.FinishedHeadingLabel.Caption := 'Face Changer is not ready yet';
    if Reason = '' then
      Reason := 'The downloads did not finish.';
    WizardForm.FinishedLabel.Caption := Reason + #13#10#13#10 +
      'Run this installer again to try again: it keeps what has finished downloading.';
  end;
end;

function GetCustomSetupExitCode: Integer;
begin
  if Worked then
    Result := 0
  else
    Result := 1;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and DirExists(ExpandConstant('{app}\characters')) then
    SuppressibleMsgBox('Your characters and their photos were kept in ' + ExpandConstant('{app}\characters'),
      mbInformation, MB_OK, IDOK);
end;
