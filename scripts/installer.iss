[Setup]
AppId={{8F3A6C2E-5B1D-4E8A-9C47-2D9E61B7A410}
AppName=VoicePolish Studio
AppVersion=0.1.0
DefaultDirName={autopf}\VoicePolish Studio
DefaultGroupName=VoicePolish Studio
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=VoicePolishStudio-Setup-0.1.0
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\VoicePolishStudio.exe
Compression=lzma2
SolidCompression=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"

[Files]
Source: "..\dist\VoicePolishStudio\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\VoicePolish Studio"; Filename: "{app}\VoicePolishStudio.exe"
Name: "{autodesktop}\VoicePolish Studio"; Filename: "{app}\VoicePolishStudio.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\VoicePolishStudio.exe"; Description: "Start VoicePolish Studio"; Flags: nowait postinstall skipifsilent
; User projects and models in %LOCALAPPDATA%\VoicePolishStudio are deliberately kept on uninstall.
