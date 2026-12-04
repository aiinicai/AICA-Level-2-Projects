; Samlaun Windows installer — appears in Add or Remove Programs
; Built with Inno Setup 6. Compile via build-installer.ps1

#define MyAppName "Samlaun Food & Beverages"
#define MyAppShort "Samlaun"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Samlaun Hospitality"
#define MyAppURL "https://docs.google.com/spreadsheets"
#define MyAppExeName "Samlaun.exe"
#define PortableDir "C:\Users\Prateek\Desktop\Samlaun-Portable"

[Setup]
AppId={{A8F3C2E1-9B47-4D6A-8E21-7C4B91E5A002}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppShort}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=C:\Users\Prateek\Desktop
OutputBaseFilename=Samlaun-Setup
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName={#MyAppName}
UninstallDisplayIcon={app}\{#MyAppExeName}
VersionInfoVersion=1.0.0.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} Setup
VersionInfoProductName={#MyAppName}
CloseApplications=yes
RestartApplications=no
; Show in Settings → Apps
UsePreviousAppDir=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"; Flags: checkedonce

[Files]
; Program files (exclude .env + data so first-install copies them separately)
Source: "{#PortableDir}\*"; DestDir: "{app}"; Excludes: ".env,data\*"; Flags: ignoreversion recursesubdirs createallsubdirs
; Config + billing data: install once, keep on upgrade/uninstall of program files
Source: "{#PortableDir}\.env"; DestDir: "{app}"; Flags: onlyifdoesntexist uninsneveruninstall
Source: "{#PortableDir}\data\*"; DestDir: "{app}\data"; Flags: onlyifdoesntexist recursesubdirs createallsubdirs uninsneveruninstall

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{app}\*.log"
