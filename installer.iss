[Setup]
AppName=Jemper
AppVersion=0.3.0-beta
DefaultDirName={autopf}\Jemper
DefaultGroupName=Jemper
OutputBaseFilename=Jemper-Setup
SetupIconFile=icon.ico
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\jemper.exe

[Files]
Source: "dist\jemper\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\Jemper"; Filename: "{app}\jemper.exe"
Name: "{autodesktop}\Jemper"; Filename: "{app}\jemper.exe"
