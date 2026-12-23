; Windows installer for Zaf Inventory (Inno Setup 6).
; Built by CI:  ISCC /DAppVersion=1.8.0 installer\ZafInventory.iss
; Installs per user (no admin needed) into %LOCALAPPDATA%\Programs\ZafInventory.
; Your data stays in %APPDATA%\ZafInventory and is never touched by installing,
; updating or uninstalling.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{8E0B6C3A-5F7D-4D1E-9C55-2A7B1F3E9D10}
AppName=Zaf Inventory
AppVersion={#AppVersion}
AppVerName=Zaf Inventory {#AppVersion}
AppPublisher=Zaf Inventory
AppPublisherURL=https://github.com/cooltings/Inventory-tracking
AppUpdatesURL=https://github.com/cooltings/Inventory-tracking/releases
DefaultDirName={localappdata}\Programs\ZafInventory
DefaultGroupName=Zaf Inventory
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=ZafInventory-Windows-Setup
SetupIconFile=..\app.ico
UninstallDisplayIcon={app}\ZafInventory.exe
UninstallDisplayName=Zaf Inventory
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; clear out the previous version's libraries so nothing stale is left behind
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\ZafInventory\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Zaf Inventory"; Filename: "{app}\ZafInventory.exe"
Name: "{autodesktop}\Zaf Inventory"; Filename: "{app}\ZafInventory.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ZafInventory.exe"; Description: "{cm:LaunchProgram,Zaf Inventory}"; Flags: nowait postinstall skipifsilent
; in-app updates run the installer silently: start the new version when it's done
Filename: "{app}\ZafInventory.exe"; Flags: nowait; Check: WizardSilent
