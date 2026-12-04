; Inno-Setup-Skript für Kleiderkammer.
; Wird von build.ps1 aufgerufen: ISCC.exe /DAppVersion=x.y.z installer.iss

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{B7C2E4A1-5D3F-4E8A-9C61-2F0A7D4B8E15}
AppName=Kleiderkammer
AppVersion={#AppVersion}
AppPublisher=Kleiderkammer
DefaultDirName={autopf}\Kleiderkammer
DefaultGroupName=Kleiderkammer
DisableProgramGroupPage=yes
SetupIconFile=icon.ico
OutputDir=dist_installer
OutputBaseFilename=Kleiderkammer_Setup_{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequiredOverridesAllowed=dialog
UninstallDisplayName=Kleiderkammer
UninstallDisplayIcon={app}\Kleiderkammer.exe

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "Verknüpfung auf dem Desktop erstellen"; GroupDescription: "Zusätzliche Verknüpfungen:"

[Files]
Source: "dist\Kleiderkammer\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Kleiderkammer"; Filename: "{app}\Kleiderkammer.exe"
Name: "{group}\Kleiderkammer deinstallieren"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Kleiderkammer"; Filename: "{app}\Kleiderkammer.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Kleiderkammer.exe"; Description: "Kleiderkammer jetzt starten"; Flags: nowait postinstall skipifsilent

; Hinweis: Die Datenbank liegt in %USERPROFILE%\Kleiderkammer und wird beim
; Deinstallieren bewusst NICHT gelöscht.
