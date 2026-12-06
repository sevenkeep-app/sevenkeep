; Instalador do SevenKeep (Inno Setup 6)
; Gerado pelo 4_gerar_instalador.bat — usa a pasta dist\SevenKeep

#define AppName "SevenKeep"
#define AppVersion "1.4.0"
#define AppExe "SevenKeep.exe"

[Setup]
AppId={{8F3C2A51-7B1E-4C2D-9A55-5E7A1D2C7B90}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Projeto SevenKeep
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=instalador
OutputBaseFilename=SevenKeep-Instalador-{#AppVersion}
SetupIconFile=assets\icone.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
LicenseFile=legal\LICENSE.txt
AppCopyright=Copyright (c) 2026 Projeto SevenKeep
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
CloseApplications=yes

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\SevenKeep\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "legal\LICENSE.txt"; DestDir: "{app}\Documentos legais"; Flags: ignoreversion
Source: "legal\THIRD_PARTY_LICENSES.txt"; DestDir: "{app}\Documentos legais"; Flags: ignoreversion
Source: "legal\TERMS_OF_USE.txt"; DestDir: "{app}\Documentos legais"; Flags: ignoreversion
Source: "legal\PRIVACY_POLICY.txt"; DestDir: "{app}\Documentos legais"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
