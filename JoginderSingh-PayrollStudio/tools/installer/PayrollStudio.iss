; Inno Setup 6 script for Payroll Studio - builds PayrollStudio-<version>-setup.exe
; from the portable folder. Normally run by tools\build_portable.py, which passes:
;   /DAppVersion=1.1.0 /DSourceDir=...\dist\PayrollStudio-1.1.0-portable
;   /DOutputDir=...\dist /DIconFile=...\build\app.ico
;
; Installs for the current user only (no admin rights) into
; %LOCALAPPDATA%\Programs\PayrollStudio, with Start-menu and optional desktop
; shortcuts and a normal "Uninstall" entry. User data in
; %LOCALAPPDATA%\PayrollStudio is kept on uninstall unless the user agrees to remove it.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #error SourceDir must point to the portable folder
#endif
#ifndef OutputDir
  #define OutputDir "."
#endif

#define AppName "Payroll Studio"
#define AppExe "Payroll Studio.exe"

[Setup]
AppId={{6F1E2B7C-4D1A-4C55-9E77-5B0C2A9D1F31}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Payroll Consolidation & Analytics Studio
DefaultDirName={localappdata}\Programs\PayrollStudio
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir={#OutputDir}
OutputBaseFilename=PayrollStudio-{#AppVersion}-setup
Compression=lzma2/ultra64
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
UninstallDisplayIcon={app}\{#AppExe}
CloseApplications=yes
#ifdef IconFile
SetupIconFile={#IconFile}
#endif

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Replace the program files cleanly on upgrade (user data lives elsewhere).
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\python"

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Read me first"; Filename: "{app}\READ ME FIRST.txt"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Start {#AppName} now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM ""{#AppExe}"""; Flags: runhidden; RunOnceId: "StopLauncher"

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{localappdata}\PayrollStudio');
    if DirExists(DataDir) then
      if MsgBox('Also delete your Payroll Studio data, settings and logs?' + #13#10 + DataDir,
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(DataDir, True, True, True);
  end;
end;
