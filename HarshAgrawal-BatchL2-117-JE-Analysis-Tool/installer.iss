; Inno Setup script - builds JE_Analysis_Tool_Setup.exe (a normal Windows installer)
; Used by build_installer.bat. Inno Setup is free: https://jrsoftware.org/isinfo.php

#define AppName "JE Analysis Tool"
#define AppVersion "1.0.0"
#define AppExe "JE_Analysis_Tool.exe"

[Setup]
AppId={{6E2B6C0A-6A0B-4D4E-9C7E-3B1F0A9E5D21}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=JE Analysis Tool
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=installer_output
OutputBaseFilename=JE_Analysis_Tool_Setup
SetupIconFile=assets\app.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "templates\*"; DestDir: "{app}\Templates"; Flags: ignoreversion
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Input templates"; Filename: "{app}\Templates"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Start {#AppName} now"; Flags: nowait postinstall skipifsilent
