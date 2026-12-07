#ifndef MyVersion
  #error MyVersion is required (ISCC /DMyVersion=1.3.0 installer.iss)
#endif

[Setup]
AppId={{248AD355-84D0-4D14-9034-B46CDDD74555}
AppName=PDF-Werk
AppVersion={#MyVersion}
AppPublisher=RicF123
AppPublisherURL=https://github.com/RicF123/PDF-Werk
AppUpdatesURL=https://github.com/RicF123/PDF-Werk/releases
DefaultDirName={localappdata}\Programs\PDF-Werk
DefaultGroupName=PDF-Werk
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
AppMutex=PDFWerk.App
CloseApplications=no
RestartApplications=no
UninstallDisplayIcon={app}\PDF-Werk.exe
DisableProgramGroupPage=yes
OutputDir=release
OutputBaseFilename=PDF-Werk-Setup-{#MyVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=assets\app-icon.ico
LicenseFile=LICENSE.txt

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Files]
Source: "dist\PDF-Werk\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\PDF-Werk"; Filename: "{app}\PDF-Werk.exe"; AppUserModelID: "RicF123.PDFWerk"
Name: "{autodesktop}\PDF-Werk"; Filename: "{app}\PDF-Werk.exe"; AppUserModelID: "RicF123.PDFWerk"

[Run]
Filename: "{app}\PDF-Werk.exe"; Description: "PDF-Werk starten"; Flags: nowait postinstall skipifsilent; Check: NotUpdate
Filename: "{app}\PDF-Werk.exe"; Flags: nowait; Check: IsUpdate

[Code]
function IsUpdate: Boolean;
begin
  Result := ExpandConstant('{param:UPDATE|0}') = '1';
end;

function NotUpdate: Boolean;
begin
  Result := not IsUpdate;
end;
