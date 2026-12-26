#ifndef AppVersion
  #error AppVersion must be supplied at build time
#endif

#ifndef WheelPath
  #error WheelPath must be supplied at build time
#endif

[Setup]
AppId=EschatiaLabs.LocalDive
AppName=localdive
AppVersion={#AppVersion}
AppPublisher=EschatiaLabs
AppPublisherURL=https://localdive.info
DefaultDirName={localappdata}\Programs\localdive
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=output
OutputBaseFilename=localdive-{#AppVersion}-setup
Compression=lzma2
SolidCompression=yes
ChangesEnvironment=yes

[Files]
Source: "{#WheelPath}"; DestDir: "{app}"; Flags: ignoreversion
Source: "localdive.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "localdive.cmd"; DestDir: "{app}"; Flags: ignoreversion

[InstallDelete]
Type: files; Name: "{app}\localdive-*-py3-none-any.whl"


[Code]
const
  EnvironmentKey = 'Environment';
  OwnershipKey = 'Software\EschatiaLabs\LocalDive';

procedure CurStepChanged(CurStep: TSetupStep);
var
  PathValue: string;
  AppDir: string;
begin
  if CurStep = ssPostInstall then
  begin
    AppDir := ExpandConstant('{app}');

    if not RegQueryStringValue(HKCU, EnvironmentKey, 'Path', PathValue) then
      PathValue := '';

    if Pos(';' + Uppercase(AppDir) + ';',
           ';' + Uppercase(PathValue) + ';') = 0 then
    begin
      if (PathValue <> '') and
         (PathValue[Length(PathValue)] <> ';') then
        PathValue := PathValue + ';';

      if not RegWriteExpandStringValue(
        HKCU, EnvironmentKey, 'Path', PathValue + AppDir) then
        RaiseException('Failed to register LocalDive in PATH');

      if not RegWriteStringValue(
        HKCU, OwnershipKey, 'AddedPath', AppDir) then
        RaiseException('Failed to record PATH ownership');
    end;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  PathValue: string;
  AppDir: string;
  Entry: string;
  OwnedPath: string;
  Index: Integer;
begin
  if CurUninstallStep = usUninstall then
  begin
    AppDir := ExpandConstant('{app}');

    if not RegQueryStringValue(
      HKCU, OwnershipKey, 'AddedPath', OwnedPath) then
      Exit;

    if Uppercase(OwnedPath) <> Uppercase(AppDir) then
      Exit;

    if RegQueryStringValue(HKCU, EnvironmentKey, 'Path', PathValue) then
    begin
      PathValue := ';' + PathValue + ';';
      Entry := ';' + AppDir + ';';

      Index := Pos(Uppercase(Entry), Uppercase(PathValue));

      while Index > 0 do
      begin
        Delete(PathValue, Index, Length(Entry) - 1);
        Index := Pos(Uppercase(Entry), Uppercase(PathValue));
      end;

      PathValue := Copy(PathValue, 2, Length(PathValue) - 2);

      if RegWriteExpandStringValue(
        HKCU, EnvironmentKey, 'Path', PathValue) then
        RegDeleteValue(HKCU, OwnershipKey, 'AddedPath')
      else
        Log('Failed to remove LocalDive from PATH');
    end;
  end;
end;
