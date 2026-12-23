; CRK Wraith, per-user install. No administrator prompt and no user data in {app}.
;
; Build with scripts/build_installer.py after scripts/build_exe.py. The
; generated include carries the version number.
#include "..\build\installer_version.iss"

[Setup]
AppId={{8F3C2A61-1D4E-4B7A-9C2E-5A6B7C8D9E10}
AppName=CRK Wraith
AppVersion={#MyAppVersion}
AppVerName=CRK Wraith {#MyAppVersion}
AppPublisher=ezur
AppPublisherURL=https://github.com/ezurinho/crk-wraith
AppSupportURL=https://github.com/ezurinho/crk-wraith
AppUpdatesURL=https://github.com/ezurinho/crk-wraith/releases
DefaultDirName={localappdata}\Programs\CRK Wraith
DefaultGroupName=CRK Wraith
UsePreviousAppDir=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=CRK-Wraith-Setup-{#MyAppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\CRK Wraith.exe
UninstallDisplayName=CRK Wraith
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
CloseApplicationsFilter=CRK Wraith.exe
RestartApplications=no
VersionInfoVersion={#MyAppVersion4}
VersionInfoCompany=ezur
VersionInfoDescription=CRK Wraith installer
VersionInfoProductName=CRK Wraith
VersionInfoProductVersion={#MyAppVersion}

[Languages]
; English only: every wizard page, button and message ships in English.
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\CRK-Wraith\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\CRK Wraith"; Filename: "{app}\CRK Wraith.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\CRK Wraith"; Filename: "{app}\CRK Wraith.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\CRK Wraith.exe"; Description: "{cm:LaunchProgram,CRK Wraith}"; Flags: nowait postinstall skipifsilent

; Settings, templates, reports and history live in %LOCALAPPDATA%\crk-wraith,
; outside {app}. No uninstall delete section points at it, so an upgrade or a
; reinstall keeps them and even an uninstall leaves them in place.
