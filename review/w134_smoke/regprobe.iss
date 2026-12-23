; W134 rev5 - probe: which [Registry] row syntax actually writes a VALUE?
; Symptom: current installer.iss rows (ValueName + ValueData, no ValueType) only
; created keys (log: "Creating or opening the key. Successfully created the key."
; and nothing else; .NET GetValueNames() == 0).
[Setup]
AppName=W134RegProbe
AppVersion=1.0
DefaultDirName={tmp}\w134_regprobe
OutputBaseFilename=regprobe
Uninstallable=no
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64
DisableProgramGroupPage=yes

[Registry]
Root: HKCU; Subkey: "Software\W134RegProbe"; ValueName: "v1_noType_data"; ValueData: "abc"
Root: HKCU; Subkey: "Software\W134RegProbe"; ValueName: "v2_string_data"; ValueType: string; ValueData: "abc"
Root: HKCU; Subkey: "Software\W134RegProbe"; ValueName: "v3_string_empty"; ValueType: string; ValueData: ""
Root: HKCU; Subkey: "Software\W134RegProbe"; ValueType: string; ValueData: "defaultval"
Root: HKCU; Subkey: "Software\W134RegProbe"; ValueName: "v5_none"; ValueType: none
Root: HKCU; Subkey: "Software\W134RegProbe"; ValueName: "v6_noType_empty"; ValueData: ""
Root: HKCU; Subkey: "Software\W134RegProbe"; ValueName: "v7_expand"; ValueType: expandsz; ValueData: "%TEMP%"
Root: HKCU; Subkey: "Software\W134RegProbe"; ValueName: "v8_dword"; ValueType: dword; ValueData: "42"
