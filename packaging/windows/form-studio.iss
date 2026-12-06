; Form Studio for Windows: the installer (Inno Setup 6).
;
; Installs the PyInstaller onedir build (dist\FORM: FORM.exe and _internal) per user, without admin rights, into
; %LOCALAPPDATA%\Programs\Form Studio. Built in CI by .github/workflows/app-build.yml:
;
;   ISCC.exe /DAppVersion=1.0.1 /DAppVersionNum=1.0.1 /DBundleDir=<repo>\dist\FORM /DOutputDir=<repo>\dist\setup ^
;            packaging\windows\form-studio.iss
;
; Output: FormStudio-<version>-windows-x64-setup.exe.
;
; What the user made never lives in the install folder, so neither an upgrade nor the uninstaller touches it:
;   projects and data   %USERPROFILE%\FORM (or FORM_DATA, or [data].dir in studio.toml; form/config.py)
;   settings file       %USERPROFILE%\.config\form-studio\studio.toml
;   window state        HKCU\Software\FORM\FORM (QSettings; form/app/main.py)
;   modules             under the data folder
; The installer only deletes {app}\_internal (before an upgrade copies the new one, and on uninstall) and the files
; it installed itself. On uninstall (not on an upgrade) FORM.exe first takes Form Studio's tools out of every agent app
; that starts this copy (`cli setup --remove-all`, form/setup.py remove_all), and, if the person says yes, deletes the
; modules it downloaded (`--modules`). The last page says where the data folder is.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
; the numeric version Windows shows in file properties (X.Y.Z; a "-dev" suffix is not allowed there)
#ifndef AppVersionNum
  #define AppVersionNum AppVersion
#endif
#ifndef BundleDir
  #define BundleDir "..\..\dist\FORM"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\dist\setup"
#endif

#define AppName "Form Studio"
#define AppExe "FORM.exe"
; the same ID the app sets for its process (form/app/launch.py APP_ID): taskbar pins and the shortcut group together
#define AppUserModelID "FormStudio.FormStudio"

[Setup]
; Never change AppId: Windows and the next installer find the installed copy by it (upgrade in place, one entry in
; Apps & features).
AppId={{DC1E2C6B-7FE1-4E89-8F82-CBADFA4ED546}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Form Studio
AppPublisherURL=https://github.com/kaizensx/form-studio
AppSupportURL=https://github.com/kaizensx/form-studio/issues
AppUpdatesURL=https://github.com/kaizensx/form-studio/releases
AppCopyright=Form Studio contributors, AGPL-3.0
VersionInfoVersion={#AppVersionNum}
VersionInfoProductName={#AppName}
VersionInfoDescription={#AppName} installer
; per user, no admin prompt
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\{#AppName}
UsePreviousAppDir=yes
DisableProgramGroupPage=yes
DefaultGroupName={#AppName}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
SetupIconFile=..\..\form\app\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
OutputDir={#OutputDir}
OutputBaseFilename=FormStudio-{#AppVersion}-windows-x64-setup
Compression=lzma2
SolidCompression=yes
LZMAUseSeparateProcess=yes
WizardStyle=modern
; a running Form Studio is asked to close before its files are replaced
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; an upgrade replaces the bundle cleanly: the old _internal goes first, so no file of the previous version lingers
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; AppUserModelID: "{#AppUserModelID}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; AppUserModelID: "{#AppUserModelID}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; only the program folder's own bundle; never the data or settings listed at the top
Type: filesandordirs; Name: "{app}\_internal"
; left only by a Setup that was killed during an update (see MarkUpdating)
Type: files; Name: "{app}\.updating"
Type: dirifempty; Name: "{app}"

[Code]
// Agents' tool servers. FORM.exe is also the MCP server every agent app starts for Form Studio's tools
// (`FORM.exe -m form.mcp_server`, form/setup.py), and Antigravity, Claude, Gemini CLI or an IDE keeps it running while
// Form Studio itself is closed. It holds the app folder like the app does, so the files-in-use check said "Form
// Studio is open" with no window open. Before that check, the tool servers running from this folder are ended (the
// command line tells them from the app, which never carries form.mcp_server; form/toolservers.py does the same for
// the in-app update) and each is written to the setup log with the program that started it. The agent starts its
// tool server again the next time it uses Form Studio. A Form Studio window that is open is still asked to close.
function StopToolServers(): Integer;
var
  Locator, Service, Procs, P, Parents, Par: Variant;
  I, Code: Integer;
  AppDir, Cmd, ExePath, Pid, ParentPid, Who: String;
begin
  Result := 0;
  AppDir := AddBackslash(ExpandConstant('{app}'));
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Service := Locator.ConnectServer('.', 'root\CIMV2');
    Procs := Service.ExecQuery('SELECT ProcessId, ParentProcessId, CommandLine, ExecutablePath FROM Win32_Process ' +
      'WHERE Name = ''FORM.exe''');
    for I := 0 to Procs.Count - 1 do
    begin
      P := Procs.ItemIndex(I);
      if VarIsNull(P.CommandLine) or VarIsNull(P.ExecutablePath) then
        Continue;
      Cmd := P.CommandLine;
      ExePath := P.ExecutablePath;
      if Pos('form.mcp_server', Lowercase(Cmd)) = 0 then
        Continue;
      if Pos(Lowercase(AppDir), Lowercase(ExePath)) <> 1 then
        Continue;
      Pid := P.ProcessId;
      ParentPid := P.ParentProcessId;
      Who := 'a program that has ended';
      Parents := Service.ExecQuery('SELECT Name, ProcessId FROM Win32_Process WHERE ProcessId = ' + ParentPid);
      if Parents.Count > 0 then
      begin
        Par := Parents.ItemIndex(0);
        Who := Par.Name;
        Who := Who + ', process ' + ParentPid;
      end;
      Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /T /PID ' + Pid, '', SW_HIDE, ewWaitUntilTerminated, Code);
      Log('Ended Form Studio tool server process ' + Pid + ' (started by ' + Who + '); the agent starts it again ' +
        'the next time it uses Form Studio.');
      Result := Result + 1;
    end;
  except
    Log('Could not look for agents'' tool servers: ' + GetExceptionMessage);
  end;
end;

// Runs before Setup checks for files in use (CloseApplications), on every install and upgrade.
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  StopToolServers();
  Result := '';
end;

// The watcher. Ending the tool servers once is not enough: an agent app (Claude Desktop and others) starts its tool
// server again within a second when it dies, and a FORM.exe started while the files are being replaced locks FORM.exe
// (Setup gave up after 4 s with code 5 and rolled back) or starts on half a bundle ("Failed to start embedded python
// interpreter!"). So from ssInstall (before [InstallDelete] and the file copy) until the install has finished, a hidden
// PowerShell ends every FORM.exe that runs from {app} about every 300 ms. It stops when its marker file goes (at
// ssPostInstall, or in DeinitializeSetup when Setup was cancelled or rolled back) and after 5 minutes at most; what it
// ended goes to the setup log.
//
// Someone who starts Form Studio meanwhile (the desktop icon, the Start menu) is told why nothing opens: the first
// FORM.exe the watcher ends that is not a tool server (its command line has no form.mcp_server) brings up one notice,
// "Form Studio is being updated and opens by itself when it has finished.", shown by a separate PowerShell, so
// ending FORM.exe never takes the notice with it and the watcher does not wait for it. The watcher still ends that
// FORM.exe at once: a grace period would let it lock FORM.exe or load half a bundle again, the failure 1.2.1 fixed.
//
// The marker {app}\.updating (this Setup's process id) says the same to FORM.exe itself (packaging/entry.py): a
// FORM.exe that gets as far as Python while the watcher is not running (PowerShell blocked, or the moments around the
// watcher's start) shows the notice and exits, and a tool server exits with a line on stderr. It is removed at
// ssPostInstall and in DeinitializeSetup; one left by a Setup that was killed is ignored by FORM.exe once that process
// has gone or after 10 minutes.
var
  WatchMarker, WatchLog, UpdatingMarker: String;

function GetCurrentProcessId: Cardinal; external 'GetCurrentProcessId@kernel32.dll stdcall';

procedure MarkUpdating();
begin
  UpdatingMarker := ExpandConstant('{app}\.updating');
  ForceDirectories(ExpandConstant('{app}'));
  if SaveStringToFile(UpdatingMarker, IntToStr(GetCurrentProcessId), False) then
    Log('Marked the app folder as being updated: ' + UpdatingMarker)
  else
    Log('Could not write ' + UpdatingMarker);
end;

procedure UnmarkUpdating();
begin
  if UpdatingMarker = '' then
    Exit;
  DeleteFile(UpdatingMarker);
  UpdatingMarker := '';
end;

procedure StartWatcher();
var
  Script, Notice: String;
  Code: Integer;
begin
  WatchMarker := ExpandConstant('{tmp}\form-watch.on');
  WatchLog := ExpandConstant('{tmp}\form-watch.log');
  Script := ExpandConstant('{tmp}\form-watch.ps1');
  Notice := ExpandConstant('{tmp}\form-notice.ps1');
  SaveStringToFile(WatchMarker, 'installing', False);
  // 4160 = information icon (64) + always on top (4096); the notice closes itself after 2 minutes
  SaveStringToFile(Notice,
    '$null = (New-Object -ComObject WScript.Shell).Popup(''Form Studio is being updated and opens by itself when it ' +
    'has finished.'', 120, ''Form Studio'', 4160)' + #13#10, False);
  SaveStringToFile(Script,
    'param([string]$App, [string]$Marker, [string]$Log, [string]$Notice)' + #13#10 +
    '$dir = $App.TrimEnd([char]92) + [char]92' + #13#10 +
    '$end = (Get-Date).AddMinutes(5)' + #13#10 +
    '$told = $false' + #13#10 +
    '$null = Get-CimInstance -ClassName Win32_OperatingSystem -ErrorAction SilentlyContinue' + #13#10 +
    'while ((Test-Path -LiteralPath $Marker) -and ((Get-Date) -lt $end)) {' + #13#10 +
    '  Get-Process -Name FORM -ErrorAction SilentlyContinue | Where-Object {' + #13#10 +
    '    try { $_.Path -and $_.Path.StartsWith($dir, [StringComparison]::OrdinalIgnoreCase) } catch { $false }' + #13#10 +
    '  } | ForEach-Object {' + #13#10 +
    '    $id = $_.Id' + #13#10 +
    '    $cmd = ''''' + #13#10 +
    '    try { $cmd = [string](Get-CimInstance -ClassName Win32_Process -Filter (''ProcessId='' + $id) -ErrorAction Stop).CommandLine } catch { }' + #13#10 +
    '    Stop-Process -Id $id -Force -ErrorAction SilentlyContinue' + #13#10 +
    '    Add-Content -LiteralPath $Log -Value ((Get-Date -Format ''HH:mm:ss.fff'') + '' ended FORM.exe process '' + $id + '' that started during the install'')' + #13#10 +
    '    if ((-not $told) -and ($cmd.ToLower().IndexOf(''form.mcp_server'') -lt 0)) {' + #13#10 +
    '      $told = $true' + #13#10 +
    '      Start-Process -FilePath (Join-Path $PSHOME ''powershell.exe'') -WindowStyle Hidden -ArgumentList (''-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "'' + $Notice + ''"'')' + #13#10 +
    '      Add-Content -LiteralPath $Log -Value ((Get-Date -Format ''HH:mm:ss.fff'') + '' Form Studio was started during the install; told the person it opens by itself when the update has finished'')' + #13#10 +
    '    }' + #13#10 +
    '  }' + #13#10 +
    '  Start-Sleep -Milliseconds 300' + #13#10 +
    '}' + #13#10, False);
  if Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
      '-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + Script + '" -App "' +
      ExpandConstant('{app}') + '" -Marker "' + WatchMarker + '" -Log "' + WatchLog + '" -Notice "' + Notice + '"',
      '', SW_HIDE, ewNoWait, Code) then
    Log('Watching for FORM.exe started from the app folder during the install.')
  else
    Log('Could not start the watcher for FORM.exe during the install: ' + SysErrorMessage(Code));
end;

procedure StopWatcher();
var
  Lines: TArrayOfString;
  I: Integer;
begin
  if WatchMarker = '' then
    Exit;
  DeleteFile(WatchMarker);
  WatchMarker := '';
  Sleep(400);                                  // its last round finishes and writes its log
  if LoadStringsFromFile(WatchLog, Lines) then
    for I := 0 to GetArrayLength(Lines) - 1 do
      Log('Watcher: ' + Lines[I]);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then
  begin
    MarkUpdating();                            // first: a FORM.exe that starts from here on is told, not left blank
    StopToolServers();                         // any started since PrepareToInstall
    StartWatcher();
  end;
  if CurStep = ssPostInstall then
  begin
    StopWatcher();
    UnmarkUpdating();
  end;
end;

// Always called as Setup ends: after a cancel or a rollback the watcher is stopped and the marker removed here.
procedure DeinitializeSetup();
begin
  StopWatcher();
  UnmarkUpdating();
end;

// Uninstall only (an upgrade never comes here). Agents keep no "form" server that points at the deleted FORM.exe;
// the modules (several GB) go only on a yes; designs and settings are never deleted.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Code: Integer;
  Params: String;
begin
  if CurUninstallStep = usUninstall then
  begin
    StopToolServers();                         // they hold the folder the uninstaller removes
    Params := 'cli setup --remove-all';
    if SuppressibleMsgBox('Also delete the modules Form Studio downloaded (engines, models, example sets and its own ' +
        'copies of programs)? They can take several GB in your data folder. Your designs and settings are kept either way.',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
      Params := Params + ' --modules';
    Exec(ExpandConstant('{app}\{#AppExe}'), Params, '', SW_HIDE, ewWaitUntilTerminated, Code);
  end;
  if CurUninstallStep = usPostUninstall then
    SuppressibleMsgBox('Form Studio was removed. Your designs and settings are in your data folder (by default ' +
      ExpandConstant('{%USERPROFILE}') + '\FORM). Delete that folder yourself if you no longer need them.',
      mbInformation, MB_OK, IDOK);
end;
