; Inno Setup: instalador por usuario (sem administrador)
#define AppVersion GetEnv("APP_VERSION")
[Setup]
AppName=MangueTLS
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\MangueTLS
DefaultGroupName=MangueTLS
PrivilegesRequired=lowest
OutputDir=..\dist_final
OutputBaseFilename=MangueTLS-Setup-Windows
Compression=lzma2
SolidCompression=yes
DisableProgramGroupPage=yes
SetupIconFile=icone\mangue.ico
UninstallDisplayIcon={app}\MangueTLS.exe
AppPublisher=NEMA/UERJ
AppPublisherURL=https://github.com/luq317/MangueTLS
WizardStyle=modern
[Files]
Source: "..\dist\MangueTLS\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{autoprograms}\MangueTLS"; Filename: "{app}\MangueTLS.exe"
Name: "{autodesktop}\MangueTLS"; Filename: "{app}\MangueTLS.exe"
[Run]
Filename: "{app}\MangueTLS.exe"; Description: "Abrir o MangueTLS"; Flags: postinstall nowait skipifsilent
