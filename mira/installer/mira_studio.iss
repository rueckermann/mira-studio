; SPDX-FileCopyrightText: 2026 Mira Studio contributors
; SPDX-License-Identifier: GPL-3.0-or-later
;
; Inno Setup script for the Mira Studio installer.
; package_windows.ps1 passes AppVersion, AppSource (the built program) and RepoRoot.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6F2B4C1E-8A3D-4E7B-9C55-1D0A7E3F2B91}
AppName=Mira Studio
AppVersion={#AppVersion}
AppVerName=Mira Studio {#AppVersion}
AppPublisher=Mira Studio project
DefaultDirName={autopf}\Mira Studio
DefaultGroupName=Mira Studio
DisableProgramGroupPage=yes
OutputBaseFilename=Mira-Studio-{#AppVersion}-Setup
SetupIconFile={#RepoRoot}\mira\brand\mira-studio.ico
UninstallDisplayIcon={app}\mira-studio.ico
LicenseFile={#RepoRoot}\COPYING
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
PrivilegesRequiredOverridesAllowed=dialog

[Tasks]
Name: "desktopicon"; Description: "Put a Mira Studio shortcut on the desktop"; GroupDescription: "Shortcuts:"

[Files]
Source: "{#AppSource}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Mira Studio"; Filename: "{app}\Mira Studio.exe"; IconFilename: "{app}\mira-studio.ico"
Name: "{autodesktop}\Mira Studio"; Filename: "{app}\Mira Studio.exe"; IconFilename: "{app}\mira-studio.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\Mira Studio.exe"; Description: "Open Mira Studio"; Flags: nowait postinstall skipifsilent
