#define AppName "LifeTools"
#define AppVersion "0.5.0"
[Setup]
AppId={{5A28A93E-19A2-4A22-8894-A80AAE9B16F2}
AppName={#AppName}
AppVersion={#AppVersion}
SetupIconFile=assets\lifetools.ico
AppPublisher=LifeTools
DefaultDirName={localappdata}\Programs\LifeTools
DefaultGroupName=LifeTools
OutputDir=dist
OutputBaseFilename=LifeTools-Setup
PrivilegesRequired=lowest
UninstallDisplayIcon={app}\LifeTools.exe
ArchitecturesInstallIn64BitMode=x64
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"
[CustomMessages]
german.CreateDesktopIcon=Desktop-Verknüpfung erstellen
english.CreateDesktopIcon=Create a desktop shortcut
german.AdditionalIcons=Zusätzliche Symbole:
english.AdditionalIcons=Additional icons:
german.LaunchProgram=LifeTools starten
english.LaunchProgram=Launch LifeTools
[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
[Files]
Source: "dist\LifeTools.exe"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{userprograms}\LifeTools"; Filename: "{app}\LifeTools.exe"
Name: "{autodesktop}\LifeTools"; Filename: "{app}\LifeTools.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\LifeTools.exe"; Description: "{cm:LaunchProgram}"; Flags: nowait postinstall skipifsilent
