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
; it installed itself.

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
