; Inno Setup script (optional). build_exe.bat calls ISCC.exe with /DAppVersion /DSourceDir /DOutDir when Inno Setup 6 is installed.
; The installer is per-user (no administrator rights needed) and is NOT code-signed.
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "dist\MedCompare"
#endif
#ifndef OutDir
  #define OutDir "dist"
#endif

[Setup]
AppId={{6B0B8F1E-4C52-4B8E-9F6B-3D2A6C9E7A41}
AppName=MedCompare
AppVersion={#AppVersion}
AppPublisher=MedCompare (open project)
DefaultDirName={autopf}\MedCompare
DefaultGroupName=MedCompare
PrivilegesRequired=lowest
OutputDir={#OutDir}
OutputBaseFilename=MedCompare-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\MedCompare.exe
DisableProgramGroupPage=yes
InfoBeforeFile=installer_notice.txt

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\MedCompare"; Filename: "{app}\MedCompare.exe"
Name: "{autodesktop}\MedCompare"; Filename: "{app}\MedCompare.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Run]
Filename: "{app}\MedCompare.exe"; Description: "Start MedCompare"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{userappdata}\MedCompare"
