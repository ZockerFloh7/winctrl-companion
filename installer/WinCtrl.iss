; Installationsprogramm für WinCtrl (Inno Setup 6)
;
; Bauen:  powershell -ExecutionPolicy Bypass -File .\build-installer.ps1   (Version aus version.py)
; oder:   ISCC.exe /DMyAppVersion=1.0.0 installer\WinCtrl.iss   (dist\WinCtrl.exe muss existieren)
;
; Das Setup fragt beim Start, ob für alle Benutzer (Adminrechte, Programme-Ordner,
; Firewall-Regel) oder nur für den aktuellen Benutzer (ohne Adminrechte) installiert wird.
; Einstellungen und Aktionen liegen unabhängig davon pro Benutzer in %LOCALAPPDATA%\WinCtrl.

#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif
#define MyAppName "WinCtrl"
#define MyAppExeName "WinCtrl.exe"
#define MyAppPublisher "ZockerFloh7"
#define MyAppURL "https://github.com/GermanBluefox/winctrl-companion"
#define MyAppId "96344B7F-30E9-4BBA-94DA-68A1A9AE93FF"
#define FirewallRule "WinCtrl"

[Setup]
AppId={{{#MyAppId}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; Standard: für alle Benutzer. Der Dialog erlaubt "Nur für mich" ohne Adminrechte.
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog
UsedUserAreasWarning=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist
OutputBaseFilename=WinCtrl-Setup-{#MyAppVersion}
SetupIconFile=..\assets\tray.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ShowLanguageDialog=auto
; Laufendes WinCtrl wird im [Code]-Teil per taskkill beendet (Tray-App ohne Fenster).
CloseApplications=no
VersionInfoVersion={#MyAppVersion}
VersionInfoDescription={#MyAppName} Setup

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
de.GroupStart=Start:
en.GroupStart=Startup:
de.TaskAutostart=WinCtrl bei der Windows-Anmeldung automatisch starten
de.GroupExtras=Zusatzfunktionen:
en.GroupExtras=Extras:
de.TaskTesseract=Tesseract OCR nachladen (Texterkennung, Internet und Adminrechte erforderlich)
en.TaskTesseract=Download Tesseract OCR (text recognition, needs internet and admin rights)
de.StatusTesseract=Tesseract OCR wird installiert ...
en.StatusTesseract=Installing Tesseract OCR ...
en.TaskAutostart=Start WinCtrl automatically when signing in to Windows
de.GroupNetwork=Netzwerk:
en.GroupNetwork=Network:
de.TaskFirewall=Windows-Firewall für WinCtrl freigeben (private, Domänen- und öffentliche Netzwerke), damit ioBroker diesen PC erreicht
en.TaskFirewall=Allow WinCtrl through Windows Firewall (private, domain and public networks) so ioBroker can reach this PC
de.StatusFirewall=Firewall-Regel wird angelegt ...
en.StatusFirewall=Creating firewall rule ...
de.AskDeleteData=Sollen auch die Einstellungen, Aktionen, Logs und das Zugriffstoken von WinCtrl gelöscht werden?%n%n%1%n%nWählen Sie "Nein", um sie für eine spätere Neuinstallation zu behalten.
en.AskDeleteData=Also delete the WinCtrl settings, actions, logs and access token?%n%n%1%n%nChoose "No" to keep them for a later reinstall.

[Tasks]
Name: "autostart"; Description: "{cm:TaskAutostart}"; GroupDescription: "{cm:GroupStart}"
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "firewall"; Description: "{cm:TaskFirewall}"; GroupDescription: "{cm:GroupNetwork}"; Check: IsAdminInstallMode
Name: "tesseract"; Description: "{cm:TaskTesseract}"; GroupDescription: "{cm:GroupExtras}"; Check: IsAdminInstallMode

[Files]
Source: "..\dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\BUILDING.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD_PARTY_OVERVIEW.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\third-party-licenses.json"; DestDir: "{app}\licenses"; Flags: ignoreversion
Source: "..\release-licenses\*"; DestDir: "{app}\licenses"; Flags: ignoreversion recursesubdirs createallsubdirs
; Quellarchive (z. B. pystray für die LGPL), nur wenn beim Bauen vorhanden
Source: "..\release-sources\*"; DestDir: "{app}\sources"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon
; Gleicher Name wie in autostart.py, damit der Schalter in den WinCtrl-Einstellungen passt.
Name: "{userstartup}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--autostart"; WorkingDir: "{app}"; Tasks: autostart

[Run]
; Alte Regel immer entfernen, damit Neuinstallationen keine Duplikate erzeugen
; und ein abgewähltes Häkchen die Freigabe wirklich zurücknimmt.
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""{#FirewallRule}"""; Flags: runhidden waituntilterminated; Check: IsAdminInstallMode
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""{#FirewallRule}"" dir=in action=allow program=""{app}\{#MyAppExeName}"" enable=yes profile=any"; Flags: runhidden waituntilterminated; Tasks: firewall; StatusMsg: "{cm:StatusFirewall}"
; Tesseract OCR für die Text-Erkennung über winget nachladen, nur wenn noch nicht vorhanden.
Filename: "{cmd}"; Parameters: "/c winget install --id UB-Mannheim.TesseractOCR -e --silent --accept-package-agreements --accept-source-agreements"; StatusMsg: "{cm:StatusTesseract}"; Tasks: tesseract; Flags: runhidden waituntilterminated; Check: NeedTesseractDownload
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""{#FirewallRule}"""; Flags: runhidden waituntilterminated; Check: IsAdminInstallMode; RunOnceId: "DeleteFirewallRule"

[UninstallDelete]
; Auch eine Verknüpfung entfernen, die WinCtrl selbst über die Einstellungen angelegt hat
Type: files; Name: "{userstartup}\{#MyAppName}.lnk"

[Code]
var
  AutostartTaskInitialized: Boolean;

function IsTesseractInstalled: Boolean;
begin
  Result := FileExists(ExpandConstant('{commonpf}\Tesseract-OCR\tesseract.exe')) or
    FileExists(ExpandConstant('{localappdata}\Programs\Tesseract-OCR\tesseract.exe'));
end;

function NeedTesseractDownload: Boolean;
begin
  Result := not IsTesseractInstalled and FileExists(ExpandConstant('{localappdata}\Microsoft\WindowsApps\winget.exe'));
end;

function IsUpgrade: Boolean;
begin
  Result := RegKeyExists(HKA, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{' + '{#MyAppId}' + '}_is1');
end;

function AutostartShortcut: String;
begin
  Result := ExpandConstant('{userstartup}\{#MyAppName}.lnk');
end;

procedure StopWinCtrl;
var
  ResultCode: Integer;
begin
  { Tray-App und PyInstaller-Elternprozess beenden, damit die EXE ersetzt werden kann }
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /T /IM {#MyAppExeName}', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  if ResultCode = 0 then
    Sleep(1000);
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  { Häkchen "Autostart" am tatsächlichen Zustand ausrichten, auch wenn er in WinCtrl geändert wurde.
    Im Silent-Modus gelten /TASKS bzw. /MERGETASKS von der Kommandozeile. }
  if (CurPageID = wpSelectTasks) and not AutostartTaskInitialized and not WizardSilent then
  begin
    AutostartTaskInitialized := True;
    if FileExists(AutostartShortcut) then
      WizardSelectTasks('autostart')
    else if IsUpgrade then
      WizardSelectTasks('!autostart');
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  StopWinCtrl;
  Result := '';
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and not WizardIsTaskSelected('autostart') then
    DeleteFile(AutostartShortcut);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usUninstall then
    StopWinCtrl;
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent then
  begin
    DataDir := ExpandConstant('{localappdata}\{#MyAppName}');
    if DirExists(DataDir) then
      if MsgBox(FmtMessage(CustomMessage('AskDeleteData'), [DataDir]), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(DataDir, True, True, True);
  end;
end;
