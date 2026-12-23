$issPath = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\installer.iss'
# 0. 文件 BOM 检查
$bytes = [IO.File]::ReadAllBytes($issPath)[0..2]
"FIRST3BYTES: $($bytes -join ',')  (239,187,191=UTF8 BOM)"
# 1. 两种读法首行长度对比
$ansi = Get-Content $issPath
$utf8 = Get-Content $issPath -Encoding UTF8
"ANSI_LINES=$($ansi.Count)  UTF8_LINES=$($utf8.Count)"
$utf8L = $utf8 | Where-Object { $_ -match 'FriendlyAppName' } | Select-Object -First 1
$ansiL = $ansi | Where-Object { $_ -match 'FriendlyAppName' } | Select-Object -First 1
"UTF8_SAMPLE=$utf8L"
"ANSI_SAMPLE=$ansiL"
# 2. 用与正本相同的解析循环（默认编码读）
$entries = @(); $dropped = @(); $inReg = $false; $ln = 0
foreach ($l in $ansi) {
    $ln++
    if ($l -match '^\[Registry\]') { $inReg = $true; continue }
    if ($inReg -and $l -match '^\[') { break }
    if (-not $inReg -or $l -match '^\s*;' -or $l -notmatch 'Root:\s*HKCU') { continue }
    if ($l -notmatch 'Tasks:\s*([^\s;]+)' -or $Matches[1] -ne 'associmg') { continue }
    # 这一行是 associmg 候选，若后面解析失败则记为 dropped
    if ($l -notmatch 'Subkey:\s*"([^"]*)"') { $dropped += "L$ln no-subkey"; continue }
    $subkey = $Matches[1]
    if ($l -notmatch 'ValueData:\s*(.*?);\s*Flags:\s*([^;]+)') { $dropped += "L$ln no-valuedata: $l"; continue }
    $entries += $subkey
}
"ENTRIES=$($entries.Count)"
"DROPPED=$($dropped -join ' || ')"
# 3. 单行解析细节：FriendlyAppName 行 + .png ProgID 行
foreach ($pat in ('FriendlyAppName','NkartImageEditor\.png"; ValueName: ""')) {
    $line = $ansi | Where-Object { $_ -match $pat -and $_ -match 'ValueData' } | Select-Object -First 1
    if (-not $line) { "PAT[$pat] -> LINE NOT FOUND"; continue }
    if ($line -match 'ValueData:\s*(.*?);\s*Flags:\s*([^;]+)') {
        $raw = $Matches[1].Trim(); $flags = $Matches[2].Trim()
        $v = $raw
        if ($v.Length -ge 2 -and $v.StartsWith('"') -and $v.EndsWith('"')) { $v = $v.Substring(1,$v.Length-2) -replace '""','"' }
        "PAT[$pat] raw=[$raw] flags=[$flags] stripped=[$v]"
    } else { "PAT[$pat] VALUEDATA-REGEX-FAIL line=[$line]" }
}
# 4. UTF8 读法下同两行
foreach ($pat in ('FriendlyAppName','NkartImageEditor\.png"; ValueName: ""')) {
    $line = $utf8 | Where-Object { $_ -match $pat -and $_ -match 'ValueData' } | Select-Object -First 1
    if (-not $line) { "UTF8 PAT[$pat] -> NOT FOUND"; continue }
    if ($line -match 'ValueData:\s*(.*?);\s*Flags:\s*([^;]+)') {
        $raw = $Matches[1].Trim()
        $v = $raw
        if ($v.Length -ge 2 -and $v.StartsWith('"') -and $v.EndsWith('"')) { $v = $v.Substring(1,$v.Length-2) -replace '""','"' }
        "UTF8 PAT[$pat] stripped=[$v]"
    } else { "UTF8 PAT[$pat] VALUEDATA-REGEX-FAIL" }
}