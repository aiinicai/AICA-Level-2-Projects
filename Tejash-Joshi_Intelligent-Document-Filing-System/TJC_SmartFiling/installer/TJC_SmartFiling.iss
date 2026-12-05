; Inno Setup 6 script -> installer\Output\TJC_SmartFiling_Setup.exe
; Build: "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer\TJC_SmartFiling.iss   (after the PyInstaller build)
#define AppName "TJC SmartFiling"
#define AppVersion "0.3.1"

[Setup]
AppId={{6C1E3F4B-7D52-4C8A-9E21-5B1F2E7A9D10}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Tejash Joshi & Co
DefaultDirName={localappdata}\Programs\TJC SmartFiling
DefaultGroupName={#AppName}
; per-user install: no administrator rights needed
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=Output
OutputBaseFilename=TJC_SmartFiling_Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName={#AppName}
DisableProgramGroupPage=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\TJC_SmartFiling\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\documentation\*"; DestDir: "{app}\documentation"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\TJC_SmartFiling.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\TJC_SmartFiling.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\TJC_SmartFiling.exe"; Description: "Start {#AppName}"; Flags: nowait postinstall skipifsilent

; The database, settings and logs live in %LOCALAPPDATA%\TJC SmartFiling and are KEPT on uninstall on purpose
; (audit trail and history must not be lost).
