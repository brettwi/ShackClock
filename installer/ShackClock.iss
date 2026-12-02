; ShackClock installer (Inno Setup 6). Built by build.ps1; output in dist\.
; Per-user install (no administrator password, no extra questions): installs to
; %LOCALAPPDATA%\Programs\ShackClock and adds Start menu entries for this Windows user.

#define AppName "ShackClock"
#ifndef AppVersion
  #define AppVersion "1.2.0"
#endif
#define AppExe "ShackClock.exe"

[Setup]
AppId={{8C2F4B7A-3E61-4D7B-9A55-5C1E0B6F2D41}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Brett Williams, WA6SXU
AppContact=WA6SXU@ARRL.NET
AppComments=Ham radio shack dashboard
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=ShackClock-Setup-{#AppVersion}
SetupIconFile=..\assets\shackclock.ico
WizardSmallImageFile=..\assets\wizard_small.bmp,..\assets\wizard_small_2x.bmp
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
WizardStyle=modern
WizardSizePercent=110
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes
RestartApplications=no
InfoBeforeFile=welcome.txt
VersionInfoVersion={#AppVersion}
VersionInfoDescription={#AppName} Setup

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "startup"; Description: "Start ShackClock automatically when I sign in to Windows"; GroupDescription: "Options:"; Flags: unchecked

[Files]
Source: "..\dist\ShackClock\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; Comment: "Ham radio shack dashboard"
Name: "{group}\{#AppName} Help"; Filename: "{app}\_internal\docs\manual\index.html"; Comment: "How to set up and use ShackClock"
Name: "{group}\{#AppName} Settings"; Filename: "{app}\{#AppExe}"; Parameters: "--settings"; Comment: "Change callsign, location, monitor and DX cluster"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon
Name: "{userstartup}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: startup

[Run]
Filename: "{app}\{#AppExe}"; Description: "Launch {#AppName} now"; Flags: nowait postinstall skipifsilent
Filename: "{app}\_internal\docs\manual\index.html"; Description: "Open the ShackClock Help (recommended the first time)"; Flags: postinstall shellexec skipifsilent unchecked

[UninstallRun]
Filename: "{cmd}"; Parameters: "/C taskkill /IM {#AppExe} /F"; Flags: runhidden; RunOnceId: "KillApp"

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  SettingsDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    SettingsDir := ExpandConstant('{userappdata}\ShackClock');
    { Ask only in an interactive uninstall; silent uninstalls (and upgrades) keep settings. }
    if DirExists(SettingsDir) and not UninstallSilent() then
      if SuppressibleMsgBox('Also delete your ShackClock settings (callsign, location, monitor choice)?'
                + #13#10#13#10 + 'Choose No to keep them for a future reinstall.',
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
        DelTree(SettingsDir, True, True, True);
  end;
end;
