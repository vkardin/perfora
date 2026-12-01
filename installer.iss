; Perfora installer (Inno Setup 6). Built by build_exe.bat:
;   ISCC.exe /DMyVersion=4.3.0 /DSourceDir=dist\Perfora-4.3.0-win64 installer.iss
#ifndef MyVersion
  #define MyVersion "4.3.0"
#endif
#ifndef SourceDir
  #define SourceDir "dist\Perfora-" + MyVersion + "-win64"
#endif

[Setup]
AppId={{6E1F4C2A-9B7D-4F3E-A1C8-5C2D8E7B1A90}
AppName=Perfora
AppVersion={#MyVersion}
AppPublisher=Perfora
DefaultDirName={localappdata}\Programs\Perfora
DefaultGroupName=Perfora
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=.
OutputBaseFilename=Perfora-{#MyVersion}-setup
SetupIconFile=perfora\assets\perfora.ico
UninstallDisplayIcon={app}\Perfora.exe
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Perfora"; Filename: "{app}\Perfora.exe"
Name: "{group}\{cm:UninstallProgram,Perfora}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Perfora"; Filename: "{app}\Perfora.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Perfora.exe"; Description: "{cm:LaunchProgram,Perfora}"; Flags: nowait postinstall skipifsilent
; An update from inside the app runs quietly: start Perfora again afterwards.
Filename: "{app}\Perfora.exe"; Flags: nowait; Check: WizardSilent
