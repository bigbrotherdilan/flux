; Script created by Bigbrother  for FluxDown — Universal Video Downloader
; This script will create a professional Windows Installer (Setup.exe)
; Supports YouTube, TikTok, Instagram, Twitter/X, Facebook, Vimeo, Reddit & 1800+ sites

[Setup]
AppId={{C8E6D3A1-7B2F-4F8A-9E2E-B6AB566DE7CB}
AppName=FluxDown
AppVersion=3.0
AppVerName=FluxDown 3.0
AppPublisher=FluxDown Team
DefaultDirName={autopf}\FluxDown
DefaultGroupName=FluxDown
AllowNoIcons=yes
OutputDir=.
OutputBaseFilename=FluxDown_Setup
SetupIconFile=fluxdown.ico
Compression=lzma
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
; The main executable
Source: "c:\Users\BIG BROTHER\videodownload\dist\FluxDown.exe"; DestDir: "{app}"; Flags: ignoreversion
; Ensure ffmpeg and ffprobe are included
Source: "c:\Users\BIG BROTHER\videodownload\ffmpeg.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "c:\Users\BIG BROTHER\videodownload\ffprobe.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "c:\Users\BIG BROTHER\videodownload\fluxdown.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "c:\Users\BIG BROTHER\videodownload\README.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\FluxDown"; Filename: "{app}\FluxDown.exe"; IconFilename: "{app}\fluxdown.ico"
Name: "{autodesktop}\FluxDown"; Filename: "{app}\FluxDown.exe"; Tasks: desktopicon; IconFilename: "{app}\fluxdown.ico"

[Run]
Filename: "{app}\FluxDown.exe"; Description: "{cm:LaunchProgram,FluxDown}"; Flags: nowait postinstall skipifsilent
