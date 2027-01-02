#ifndef HasDesktop
  #define HasDesktop 0
#endif

#if AppArch == "arm64"
  #define AllowedArch "arm64"
#else
  #define AllowedArch "x64os"
#endif

[Setup]
AppId=CircuitGen.Standalone.{#AppArch}
AppName=CircuitGen ({#AppArch})
AppVersion={#AppVersion}
AppPublisher=CircuitGen
VersionInfoVersion={#AppVersion}
VersionInfoProductName=CircuitGen
DefaultDirName={localappdata}\Programs\CircuitGen
DisableWelcomePage=no
DisableDirPage=no
DisableProgramGroupPage=yes
LicenseFile={#BundleDir}\_internal\circuitgen\LICENSE
PrivilegesRequired=lowest
ArchitecturesAllowed={#AllowedArch}
MinVersion=10.0
#if HasDesktop
OutputBaseFilename=circuitgen-{#AppVersion}-windows-{#AppArch}-desktop-setup
#else
OutputBaseFilename=circuitgen-{#AppVersion}-windows-{#AppArch}-setup
#endif
Compression=lzma2
SolidCompression=yes
ChangesEnvironment=yes
#if HasDesktop
UninstallDisplayIcon={app}\desktop\circuitgen-desktop.exe
#else
UninstallDisplayIcon={app}\circuit.exe
#endif
SetupIconFile={#BundleDir}\_internal\circuitgen\assets\circuit.ico

[Tasks]
Name: "startmenu"; Description: "Create a Start menu shortcut"
Name: "userpath"; Description: "Add CircuitGen to my PATH"
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
#if HasDesktop
Name: "{userprograms}\CircuitGen"; Filename: "{app}\desktop\circuitgen-desktop.exe"; WorkingDir: "{userdocs}"; Tasks: startmenu
Name: "{userprograms}\CircuitGen CLI"; Filename: "{app}\circuit.exe"; WorkingDir: "{userdocs}"; Tasks: startmenu
Name: "{userdesktop}\CircuitGen"; Filename: "{app}\desktop\circuitgen-desktop.exe"; WorkingDir: "{userdocs}"; Tasks: desktopicon
#else
Name: "{userprograms}\CircuitGen"; Filename: "{app}\circuit.exe"; WorkingDir: "{userdocs}"; Tasks: startmenu
Name: "{userdesktop}\CircuitGen"; Filename: "{app}\circuit.exe"; WorkingDir: "{userdocs}"; Tasks: desktopicon
#endif

[Code]
const
  OwnerKey = 'Software\CircuitGen\Installer\{#AppArch}';

function ReadUserPath(var Value: String): Boolean;
begin
  Value := '';
  Result := not RegValueExists(HKCU, 'Environment', 'Path') or
    RegQueryStringValue(HKCU, 'Environment', 'Path', Value);
end;

function PathContains(Value, Target: String): Boolean;
var
  Entry: String;
  Separator: Integer;
begin
  while Value <> '' do begin
    Separator := Pos(';', Value);
    if Separator = 0 then Separator := Length(Value) + 1;
    Entry := Trim(Copy(Value, 1, Separator - 1));
    if Length(Entry) >= 2 then
      if (Entry[1] = '"') and (Entry[Length(Entry)] = '"') then
        Entry := Copy(Entry, 2, Length(Entry) - 2);
    if CompareText(RemoveBackslashUnlessRoot(Entry),
      RemoveBackslashUnlessRoot(Target)) = 0 then begin
      Result := True;
      Exit;
    end;
    Delete(Value, 1, Separator);
  end;
  Result := False;
end;

procedure RemoveOwnedPath;
var
  Value, Target, Entry: String;
  Separator, Start: Integer;
begin
  if not RegQueryStringValue(HKCU, OwnerKey, 'PathEntry', Target) then Exit;
  if not ReadUserPath(Value) then Exit;
  Start := 1;
  while Start <= Length(Value) do begin
    Separator := Start;
    while Separator <= Length(Value) do begin
      if Value[Separator] = ';' then Break;
      Separator := Separator + 1;
    end;
    Entry := Copy(Value, Start, Separator - Start);
    if CompareText(Entry, Target) = 0 then begin
      if Start > 1 then
        Delete(Value, Start - 1, Separator - Start + 1)
      else
        Delete(Value, Start, Separator - Start + 1);
      if not RegWriteExpandStringValue(HKCU, 'Environment', 'Path', Value) then
        Exit;
      Break;
    end;
    Start := Separator + 1;
  end;
  RegDeleteValue(HKCU, OwnerKey, 'PathEntry');
  RegDeleteKeyIfEmpty(HKCU, OwnerKey);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Value, Target, Previous: String;
begin
  if CurStep <> ssPostInstall then Exit;
  Target := ExpandConstant('{app}');
  if not WizardIsTaskSelected('userpath') then begin
    RemoveOwnedPath;
    Exit;
  end;
  if Pos(';', Target) > 0 then begin
    Log('CircuitGen install folder contains a PATH separator; PATH was not changed.');
    Exit;
  end;
  if RegQueryStringValue(HKCU, OwnerKey, 'PathEntry', Previous) and
    (CompareText(Previous, Target) <> 0) then begin
    RemoveOwnedPath;
    if RegValueExists(HKCU, OwnerKey, 'PathEntry') then begin
      Log('Could not remove the old CircuitGen PATH entry; PATH was not changed.');
      Exit;
    end;
  end;
  if not ReadUserPath(Value) or PathContains(Value, Target) then Exit;
  if Value <> '' then Value := Value + ';';
  if RegWriteStringValue(HKCU, OwnerKey, 'PathEntry', Target) then begin
    if not RegWriteExpandStringValue(HKCU, 'Environment', 'Path', Value + Target) then begin
      RegDeleteValue(HKCU, OwnerKey, 'PathEntry');
      Log('Could not update the user PATH.');
    end;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then RemoveOwnedPath;
end;
