# W134 rev5 - add "ValueType: string;" to every [Registry] value row of installer.iss.
# Proven by review\w134_smoke\regprobe.iss (Inno 6.7.3): a row with ValueName/ValueData but
# NO ValueType only creates the key - no value is written (log: "Creating or opening the
# key. Successfully created the key." with no "Creating or setting the value.").
# Rows that already carry ValueType, and key-only rows (no ValueName and no ValueData),
# are left untouched.
$ErrorActionPreference = 'Stop'
$path = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\installer.iss'

$bytes = [System.IO.File]::ReadAllBytes($path)
$hasBom = ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF)
"HAS_BOM=$hasBom  BYTES=$($bytes.Length)"

$text = [System.IO.File]::ReadAllText($path)
$crlf = ([regex]::Matches($text, "`r`n")).Count
$lf = ([regex]::Matches($text, "(?<!`r)`n")).Count
"CRLF=$crlf LF_ONLY=$lf"

$allRoot = ([regex]::Matches($text, '(?m)^Root:')).Count
$hkcu = ([regex]::Matches($text, '(?m)^Root:[ \t]*HKCU;')).Count
$other = ([regex]::Matches($text, '(?m)^Root:[ \t]*(?!HKCU;)\S+')).Count
"ROOT_LINES=$allRoot HKCU=$hkcu OTHER_ROOT=$other"
$withType = ([regex]::Matches($text, '(?m)^Root:[^\r\n]*ValueType:')).Count
"ALREADY_HAVE_VALUETYPE=$withType"

$rx = [regex]'(?m)^(Root:[ \t]*HKCU;)(?![^\r\n]*ValueType:)(?=[^\r\n]*(?:ValueName:|ValueData:))'
$matches = $rx.Matches($text)
"MATCHES_TO_PATCH=$($matches.Count)"

if ($matches.Count -eq 0) { "NOTHING_TO_DO"; exit 0 }

$new = $rx.Replace($text, '$1 ValueType: string;')
$delta = $new.Length - $text.Length
$expect = $matches.Count * ' ValueType: string;'.Length
"DELTA=$delta EXPECTED=$expect"
if ($delta -ne $expect) { "ABORT: unexpected delta"; exit 1 }

# show a few patched lines
$patched = [regex]::Matches($new, '(?m)^Root:[^\r\n]*ValueType: string;[^\r\n]*')
"--- sample patched rows ---"
$patched | Select-Object -First 3 | ForEach-Object { $_.Value }
$patched | Select-Object -Last 2 | ForEach-Object { $_.Value }

# safety: line count must be identical
$oldLines = ($text -split "`r`n").Count
$newLines = ($new -split "`r`n").Count
"LINES_OLD=$oldLines LINES_NEW=$newLines"
if ($oldLines -ne $newLines) { "ABORT: line count changed"; exit 1 }

[System.IO.File]::WriteAllText($path, $new, (New-Object System.Text.UTF8Encoding($hasBom)))
$after = [System.IO.File]::ReadAllBytes($path)
"WRITTEN_BYTES=$($after.Length)"
"PATCH_DONE"
