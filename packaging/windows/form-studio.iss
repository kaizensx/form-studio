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
