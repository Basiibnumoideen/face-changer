; Face Changer installer. Build it with build.ps1.
; It carries the code only; setup.ps1 downloads Python, the packages and the models while installing.

[Setup]
AppId={{B7D1F3A4-52C8-4E0B-9C6A-1E8F4D2A7B35}
AppName=Face Changer
AppVersion=1.0
DefaultDirName={localappdata}\Programs\FaceChanger
; per user, no admin: the app saves characters into its own folder
PrivilegesRequired=lowest
; Inno 6.7 passes this protection on to setup.ps1, where it stops uv using its own folder links.
; It guards elevated installs against path redirection; this one never runs elevated.
RedirectionGuard=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; one click: no pages to click through, it installs as soon as it is opened
DisableWelcomePage=yes
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
DisableFinishedPage=yes
ExtraDiskSpaceRequired=9000000000
SetupIconFile=..\app\icon.ico
UninstallDisplayIcon={app}\app\icon.ico
OutputDir=build\out
OutputBaseFilename=FaceChanger-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Add a desktop icon"

[Files]
Source: "..\app\*.py"; DestDir: "{app}\app"; Flags: ignoreversion
Source: "..\app\icon.ico"; DestDir: "{app}\app"; Flags: ignoreversion
Source: "..\requirements.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "constraints.txt"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "build\uv.exe"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "build\wheels\*.whl"; DestDir: "{app}\installer\wheels"; Flags: ignoreversion
; last, so everything setup.ps1 needs is already in place
Source: "setup.ps1"; DestDir: "{app}\installer"; Flags: ignoreversion; AfterInstall: RunSetup

[Icons]
Name: "{autoprograms}\Face Changer"; Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\app\main.py"""; WorkingDir: "{app}"; IconFilename: "{app}\app\icon.ico"; Check: SetupWorked
Name: "{autodesktop}\Face Changer"; Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\app\main.py"""; WorkingDir: "{app}"; IconFilename: "{app}\app\icon.ico"; Tasks: desktopicon; Check: SetupWorked

[Run]
Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\app\main.py"""; WorkingDir: "{app}"; Flags: nowait skipifsilent; Check: SetupWorked

[UninstallDelete]
; not app\characters: those are the user's photos
Type: filesandordirs; Name: "{app}\.venv"
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\cache"
Type: filesandordirs; Name: "{app}\models"
Type: filesandordirs; Name: "{app}\app\__pycache__"
Type: files; Name: "{app}\install.log"

[Code]
var
  Worked: Boolean;

function SetupWorked: Boolean;
begin
  Result := Worked;
end;

// the desktop icon stays on by default; its page would be the one remaining click
function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := PageID = wpSelectTasks;
end;

// Inno still shows its Ready page when no other page is left, so press Install there ourselves
procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpReady then
    WizardForm.NextButton.OnClick(WizardForm.NextButton);
end;

procedure RunSetup;
var
  Code: Integer;
  Params: String;
begin
  WizardForm.StatusLabel.Caption := 'Downloading Python, packages and face models (about 4 GB). See the other window.';
  Params := '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\installer\setup.ps1') + '"';
  if WizardSilent then
    Params := Params + ' -NoPause';
  Worked := Exec('powershell.exe', Params, '', SW_SHOW, ewWaitUntilTerminated, Code) and (Code = 0);
  if not Worked then
    SuppressibleMsgBox('Setup could not finish. Check your internet connection and run the installer again.' + #13#10 +
      'Details: ' + ExpandConstant('{app}\install.log'), mbCriticalError, MB_OK, IDOK);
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
