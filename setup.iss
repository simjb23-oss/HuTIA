; 휴티아 설치 마법사 (Inno Setup 6) — ISCC setup.iss  (먼저 build.sh 로 dist\HuTIA 를 만든다)
#define Ver "0.6.1"

[Setup]
AppId={{B7A4E2C9-3D51-4F6A-9E8B-HUTIA0000001}
AppName=휴티아
AppVersion={#Ver}
AppVerName=휴티아 {#Ver}
AppPublisher=휴롬
VersionInfoVersion={#Ver}
VersionInfoCompany=휴롬
VersionInfoDescription=HuTIA Setup
DefaultDirName={localappdata}\Programs\HuTIA
DefaultGroupName=휴티아
PrivilegesRequired=lowest
OutputDir=out
OutputBaseFilename=HuTIA_Setup_{#Ver}
SetupIconFile=src\hutia.ico
UninstallDisplayIcon={app}\HuTIA.exe
UninstallDisplayName=휴티아
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
DisableProgramGroupPage=yes
ChangesAssociations=yes

[Languages]
Name: "ko"; MessagesFile: "compiler:Languages\Korean.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\HuTIA\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "LICENSES.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "engine\ffmpeg.exe"; DestDir: "{app}\engine"; Flags: ignoreversion
Source: "engine\FFmpeg_LICENSE.txt"; DestDir: "{app}\engine"; Flags: ignoreversion
Source: "examples\*.hutia"; DestDir: "{app}\examples"; Flags: ignoreversion

[Icons]
Name: "{group}\휴티아"; Filename: "{app}\HuTIA.exe"
Name: "{autodesktop}\휴티아"; Filename: "{app}\HuTIA.exe"; Tasks: desktopicon

[Registry]
; .hutia 파일을 두 번 누르면 휴티아로 열림(사용자 범위)
Root: HKCU; Subkey: "Software\Classes\.hutia"; ValueType: string; ValueName: ""; ValueData: "HuTIA.Document"; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\HuTIA.Document"; ValueType: string; ValueName: ""; ValueData: "휴티아 설계 파일"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\HuTIA.Document\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\HuTIA.exe,0"
Root: HKCU; Subkey: "Software\Classes\HuTIA.Document\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\HuTIA.exe"" ""%1"""

[Run]
Filename: "{app}\HuTIA.exe"; Description: "{cm:LaunchProgram,휴티아}"; Flags: nowait postinstall skipifsilent
