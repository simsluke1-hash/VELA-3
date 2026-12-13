#ifndef MyAppVersion
  #define MyAppVersion "3.2.0"
#endif
#define MyAppName "VELA - Intelligent Trading Systems"
#define MyAppPublisher "VELA Intelligent Trading Systems"
#define MyAppExeName "MT5AutoTrader.exe"

[Setup]
AppId={{B8B7A61E-4E68-4C55-94A7-72B7A86A1F31}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\MT5AutoTrader
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=VELA-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=yes
CloseApplicationsFilter=MT5AutoTrader.exe
UninstallDisplayIcon={app}\{#MyAppExeName}
SetupIconFile=assets\vela.ico
ArchitecturesInstallIn64BitMode=x64

[Files]
Source: "dist\MT5AutoTrader\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\VELA"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\VELA"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a VELA desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: checkedonce

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch VELA"; Flags: nowait postinstall skipifsilent
