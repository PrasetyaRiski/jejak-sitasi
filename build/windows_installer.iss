; Inno Setup script for Jejak Sitasi (Windows)
; Build:  "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" build\windows_installer.iss
; Requires the PyInstaller bundle in dist\jejak-sitasi\ first.

#define AppName        "Jejak Sitasi"
#define AppVersion     "1.1.0"
#define AppPublisher   "Prasetya Riski Wa'afan"
#define AppURL         "https://prasetyarizki.my.id"
#define AppExeName     "jejak-sitasi.exe"
#define AddinGuid      "b493c4e0-948f-4d92-91f1-7cb45d4a1389"
#define OfficeKeys     "16.0"

[Setup]
AppId={{7B1F2C6A-9D34-4E1B-9A55-2C8F5E0D4A17}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}
AppUpdatesURL={#AppURL}
DefaultDirName={localappdata}\Programs\JejakSitasi
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=JejakSitasi-Setup
SetupIconFile=..\desktop_app\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "autostart"; Description: "Jalankan server otomatis saat Windows login"; GroupDescription: "Startup:"
Name: "desktopicon"; Description: "Buat shortcut di Desktop"; GroupDescription: "Shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\jejak-sitasi\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\word-addin\manifest.xml"; DestDir: "{app}\addin"; Flags: ignoreversion
Source: "..\libreoffice-ext\jejak-sitasi.oxt"; DestDir: "{app}\lo"; Flags: ignoreversion skipifsourcedoesntexist

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Registry]
; --- Autostart (server-only mode) -----------------------------------------
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; \
    ValueType: string; ValueName: "JejakSitasi"; \
    ValueData: """{app}\{#AppExeName}"" --server-only"; \
    Flags: uninsdeletevalue; Tasks: autostart

; --- Register the Word add-in (developer sideload key) ---------------------
Root: HKCU; Subkey: "Software\Microsoft\Office\{#OfficeKeys}\WEF\Developer"; \
    ValueType: string; ValueName: "{#AddinGuid}"; \
    ValueData: "{app}\addin\manifest.xml"; \
    Flags: uninsdeletevalue uninsdeletekeyifempty

[Run]
; Install the LibreOffice extension if LibreOffice is present
Filename: "unopkg.com"; Parameters: "add -f ""{app}\lo\jejak-sitasi.oxt"""; \
    Flags: runhidden skipifdoesntexist; StatusMsg: "Memasang ekstensi LibreOffice…"
; Offer to launch the app
Filename: "{app}\{#AppExeName}"; Description: "Buka {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "unopkg.com"; Parameters: "remove org.jejaksitasi.writer"; \
    Flags: runhidden skipifdoesntexist

[Code]
function InitializeSetup(): Boolean;
var
  OfficePath: String;
begin
  Result := True;
  if not RegQueryStringValue(HKCU, 'Software\Microsoft\Office\ClickToRun\Configuration', 'InstallationPath', OfficePath) then
  begin
    if not DirExists(ExpandConstant('{localappdata}\Microsoft\Office')) then
      MsgBox('Microsoft Office tidak terdeteksi. Aplikasi tetap bisa dipakai, ' +
             'tetapi menu "Rujukan Bukti" di Word hanya muncul setelah Office terpasang.',
             mbInformation, MB_OK);
  end;
end;
