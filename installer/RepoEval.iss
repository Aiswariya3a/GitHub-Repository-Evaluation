; Inno Setup script: turns the built app folder into one RepoEval-Setup-<version>.exe.
; Built by installer/build.py, which passes AppVersion, SourceDir and OutputDir.

#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{79354AF7-277B-4074-A267-79C0C3B9B87A}
AppName=Repository Evaluation
AppVersion={#AppVersion}
AppPublisher=Repository Evaluation
DefaultDirName={localappdata}\Programs\Repository Evaluation
DefaultGroupName=Repository Evaluation
; Installs for the current user only, so no administrator password is needed.
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename=RepoEval-Setup-{#AppVersion}
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\RepoEval.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Put an icon on the desktop"; Flags: unchecked
Name: "git"; Description: "Install Git (needed to download students' repositories)"; Check: NeedsGit
Name: "ollama"; Description: "Install Ollama (runs the AI that marks the work; the models, about 5 GB, download when the app first opens)"; Check: NeedsOllama

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\Repository Evaluation"; Filename: "{app}\RepoEval.exe"
Name: "{group}\Uninstall Repository Evaluation"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Repository Evaluation"; Filename: "{app}\RepoEval.exe"; Tasks: desktopicon

[Run]
Filename: "{code:Winget}"; Parameters: "install -e --id Git.Git --silent --accept-package-agreements --accept-source-agreements"; StatusMsg: "Installing Git…"; Tasks: git; Flags: runhidden waituntilterminated
Filename: "{code:Winget}"; Parameters: "install -e --id Ollama.Ollama --silent --accept-package-agreements --accept-source-agreements"; StatusMsg: "Installing Ollama…"; Tasks: ollama; Flags: runhidden waituntilterminated
Filename: "{app}\RepoEval.exe"; Description: "Open Repository Evaluation now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; Stop the app's private database if it was left running.
Filename: "{app}\pgsql\bin\pg_ctl.exe"; Parameters: "stop -D ""{localappdata}\RepoEval\pgdata"" -m fast"; Flags: runhidden; RunOnceId: "StopDb"

[Code]
function Winget(Param: String): String;
begin
  Result := ExpandConstant('{localappdata}\Microsoft\WindowsApps\winget.exe');
end;

function HasWinget: Boolean;
begin
  Result := FileExists(Winget(''));
end;

function GitInstalled: Boolean;
begin
  Result := (FileSearch('git.exe', GetEnv('PATH')) <> '')
    or FileExists(ExpandConstant('{commonpf64}\Git\cmd\git.exe'))
    or FileExists(ExpandConstant('{localappdata}\Programs\Git\cmd\git.exe'));
end;

function OllamaInstalled: Boolean;
begin
  Result := (FileSearch('ollama.exe', GetEnv('PATH')) <> '')
    or FileExists(ExpandConstant('{localappdata}\Programs\Ollama\ollama.exe'));
end;

function NeedsGit: Boolean;
begin
  Result := HasWinget and not GitInstalled;
end;

function NeedsOllama: Boolean;
begin
  Result := HasWinget and not OllamaInstalled;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Missing: String;
begin
  if CurStep <> ssDone then exit;
  Missing := '';
  if not GitInstalled then Missing := Missing + #13#10 + '  • Git: https://git-scm.com/download/win';
  if not OllamaInstalled then Missing := Missing + #13#10 + '  • Ollama: https://ollama.com/download';
  if Missing <> '' then
    MsgBox('Repository Evaluation is installed. It still needs:' + Missing + #13#10#13#10 +
           'Install them, then open the app.', mbInformation, MB_OK);
end;
