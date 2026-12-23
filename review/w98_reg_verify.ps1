# W98 注册表受控验证（只碰 HKCU\Software\Classes，不动真实安装）
# 流程：解析 installer.iss [Registry] associmg 条目 → 备份既有键 → 写入
# （{app} 展开为假目录 C:\W98VerifyApp）→ reg query 留证 + 读回断言
# → 清理（删本脚本建的键）→ reg import 还原备份 → 复核还原。
# 退出码 0=全部通过。
$ErrorActionPreference = 'Continue'
$issPath  = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\installer.iss'
$logPath  = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\review\w98_reg_verify.log'
$backupDir = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\review\_w98_reg_backup'
$appDir   = 'C:\W98VerifyApp'
$fail = 0
function Log([string]$m) { Add-Content -Path $script:logPath -Value $m -Encoding UTF8; Write-Host $m }
function Chk([string]$name, [bool]$cond, [string]$detail = '') {
    if ($cond) { Log "  OK   $name" }
    else { Log "  FAIL $name  $detail"; $script:fail++ }
}

Set-Content -Path $logPath -Value "W98 注册表受控验证  $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" -Encoding UTF8
if (Test-Path $backupDir) { Remove-Item $backupDir -Recurse -Force }
New-Item -ItemType Directory -Path $backupDir | Out-Null

# ---------- 1. 解析 installer.iss ----------
$entries = @()
$inReg = $false
# 必须显式按 UTF-8 读：installer.iss 是无 BOM UTF-8，PS5.1 默认按 ANSI(GBK) 读会
# ① 把中文行尾的换行吞掉导致注释行与下一行合并（FriendlyAppName 行被当注释丢掉）
# ② 中文乱码、ValueData 收尾引号被吞（写进注册表的值带前导引号）
foreach ($l in (Get-Content $issPath -Encoding UTF8)) {
    if ($l -match '^\[Registry\]') { $inReg = $true; continue }
    if ($inReg -and $l -match '^\[') { break }
    if (-not $inReg -or $l -match '^\s*;' -or $l -notmatch 'Root:\s*HKCU') { continue }
    if ($l -notmatch 'Tasks:\s*([^\s;]+)' -or $Matches[1] -ne 'associmg') { continue }
    if ($l -notmatch 'Subkey:\s*"([^"]*)"') { continue }
    $subkey = $Matches[1]
    $vname = ''
    if ($l -match 'ValueName:\s*"([^"]*)"') { $vname = $Matches[1] }
    if ($l -notmatch 'ValueData:\s*(.*?);\s*Flags:\s*([^;]+)') { continue }
    $vdataRaw = $Matches[1].Trim(); $flags = $Matches[2].Trim()
    $vdata = $vdataRaw
    if ($vdata.Length -ge 2 -and $vdata.StartsWith('"') -and $vdata.EndsWith('"')) {
        $vdata = $vdata.Substring(1, $vdata.Length - 2) -replace '""', '"'
    }
    $vdata = $vdata -replace '\{app\}', $appDir
    $entries += [pscustomobject]@{ Subkey = $subkey; VName = $vname; VData = $vdata; Flags = $flags }
}
Log "解析 associmg 条目 $($entries.Count) 条"
if ($entries.Count -lt 60) { Log "FAIL 条目数异常（应 ≥60：17×4+Applications 若干）"; exit 1 }

# 静态检查：每条都有卸载清理 flag
foreach ($e in $entries) {
    if ($e.Flags -notmatch 'uninsdelete(value|key)') {
        Log "  FAIL 缺卸载清理 flag: $($e.Subkey) v='$($e.VName)' flags='$($e.Flags)'"; $fail++
    }
}
Log "静态：全部条目带 uninsdelete* 清理 flag（见上，无 FAIL 行即通过）"

$uniqueKeys = $entries | ForEach-Object { $_.Subkey } | Sort-Object -Unique
Log "涉及唯一键 $($uniqueKeys.Count) 个"
# 关键行必须被解析到（曾因编码问题 FriendlyAppName 行被吞）
if ($uniqueKeys -notcontains 'Software\Classes\Applications\NkartImageEditor.exe') {
    Log "FAIL FriendlyAppName 行未被解析（Applications 父键不在条目中）"; $fail++
}

# ---------- 2. 备份既有键 ----------
$existed = @{}
$i = 0
foreach ($k in $uniqueKeys) {
    $i++
    $rp = 'HKCU:\' + $k
    if (Test-Path $rp) {
        $bak = Join-Path $backupDir ("bak_$i.reg")
        & reg export ("HKCU\$k") $bak /y *> $null
        if ($LASTEXITCODE -eq 0) { $existed[$k] = $bak } else { Log "FAIL 备份失败 HKCU\$k"; $fail++; $existed[$k] = $null }
    } else { $existed[$k] = 'NONE' }
}
Log "备份完成：既有键 $(($existed.Values | Where-Object { $_ -ne 'NONE' }).Count) 个，原本不存在 $(($existed.Values | Where-Object { $_ -eq 'NONE' }).Count) 个"

# ---------- 3. 写入（两遍：先建全部键、再写全部值） ----------
# 实测 PS5.1 下 `New-Item -Force` 对已存在的注册表键会清空其已有值：
# 单遍循环里 SupportedTypes 每轮先建键（清空）再写一条，结果只剩最后一条 .ico。
# 先建后写保证任何键都不会在值写入后再被 New-Item 触碰。
$writeFail = 0
foreach ($k in $uniqueKeys) {
    try { New-Item -Path ('HKCU:\' + $k) -Force -ErrorAction Stop | Out-Null }
    catch { Log "  FAIL 建键 ${k}: $_"; $writeFail++ }
}
foreach ($e in $entries) {
    $rp = 'HKCU:\' + $e.Subkey
    try {
        if ($e.VName -eq '') { Set-Item -Path $rp -Value $e.VData -ErrorAction Stop }
        else { New-ItemProperty -Path $rp -Name $e.VName -Value $e.VData -PropertyType String -Force -ErrorAction Stop | Out-Null }
    } catch { Log "  FAIL 写入 $($e.Subkey) v='$($e.VName)': $_"; $writeFail++ }
}
$fail += $writeFail
Log "写入完成，失败 $writeFail 条"

# ---------- 4. reg query 留证 ----------
Log "---- reg query 原始输出（留证）----"
foreach ($k in $uniqueKeys) {
    $out = & reg query ("HKCU\$k") 2>&1 | Out-String
    Log ("reg query HKCU\" + $k)
    Log ($out.TrimEnd())
}
Log "---- 留证结束 ----"

# ---------- 5. 读回断言 ----------
Log "读回断言："
foreach ($ext in ('png','jpg','jpeg','webp','avif','bmp','tif','tiff','gif','jxl','jp2','j2k','ppm','pgm','pbm','dib','ico')) {
    $pidKey = "HKCU:\Software\Classes\NkartImageEditor.$ext"
    $owp    = "HKCU:\Software\Classes\.$ext\OpenWithProgids"
    $icon   = "$pidKey\DefaultIcon"
    $cmd    = "$pidKey\shell\open\command"
    $d = (Get-Item $pidKey -ErrorAction SilentlyContinue)
    $defVal = if ($d) { $d.GetValue('') } else { $null }
    Chk "$ext ProgID 默认显示名" ($defVal -eq 'Nkart 图片批量处理器') "实际='$defVal'"
    $ow = Get-ItemProperty -Path $owp -Name "NkartImageEditor.$ext" -ErrorAction SilentlyContinue
    Chk "$ext OpenWithProgids 有本程序 ProgID" ($null -ne $ow)
    $iv = (Get-Item $icon -ErrorAction SilentlyContinue)
    $iconVal = if ($iv) { $iv.GetValue('') } else { $null }
    Chk "$ext DefaultIcon" ($iconVal -eq "`"$appDir\NkartImageEditor.exe`",0") "实际='$iconVal'"
    $cv = (Get-Item $cmd -ErrorAction SilentlyContinue)
    $cmdVal = if ($cv) { $cv.GetValue('') } else { $null }
    Chk "$ext 打开命令" ($cmdVal -eq "`"$appDir\NkartImageEditor.exe`" `"%1`"") "实际='$cmdVal'"
}
$appKey = 'HKCU:\Software\Classes\Applications\NkartImageEditor.exe'
$fa = Get-ItemProperty -Path $appKey -Name FriendlyAppName -ErrorAction SilentlyContinue
Chk 'Applications FriendlyAppName' ($fa -and $fa.FriendlyAppName -eq 'Nkart 图片批量处理器') "实际=$(if($fa){$fa.FriendlyAppName}else{$null})"
$ac = (Get-Item "$appKey\shell\open\command" -ErrorAction SilentlyContinue)
$acVal = if ($ac) { $ac.GetValue('') } else { $null }
Chk 'Applications 打开命令' ($acVal -eq "`"$appDir\NkartImageEditor.exe`" `"%1`"") "实际='$acVal'"
$st = Get-Item "$appKey\SupportedTypes" -ErrorAction SilentlyContinue
$stNames = if ($st) { $st.GetValueNames() } else { @() }
Chk 'SupportedTypes 17 个扩展' ($stNames.Count -eq 17) "实际 $($stNames.Count): $($stNames -join ' ')"
# 命令串语义：可执行文件被引号包住 + %1 参数被引号包住（含空格路径安全）
$cmdSample = (Get-Item "$pidKey\shell\open\command" -ErrorAction SilentlyContinue)
$semOk = $cmdVal -match '^".+\\NkartImageEditor\.exe" "%1"$'
Chk '命令串语义（引号包 exe + 引号包 %1）' $semOk "实际='$cmdVal'"

# ---------- 6. 清理还原 ----------
Log "清理：删除本脚本触碰的键…"
foreach ($k in $uniqueKeys) {
    $rp = 'HKCU:\' + $k
    if (Test-Path $rp) { Remove-Item -Path $rp -Recurse -Force -ErrorAction SilentlyContinue }
}
Log "还原备份…"
$impFail = 0
foreach ($k in $uniqueKeys) {
    $bak = $existed[$k]
    if ($bak -and $bak -ne 'NONE') {
        & reg import $bak *> $null
        if ($LASTEXITCODE -ne 0) { Log "  FAIL 还原失败 HKCU\$k"; $impFail++ }
    }
}
$fail += $impFail

# ---------- 7. 还原复核 ----------
Log "还原复核："
foreach ($k in $uniqueKeys) {
    $rp = 'HKCU:\' + $k
    $now = Test-Path $rp
    $before = ($existed[$k] -ne 'NONE')
    if ($before -and -not $now) { Log "  FAIL 还原后缺失 HKCU\$k"; $fail++ }
    if (-not $before -and $now) { Log "  FAIL 残留本脚本新建键 HKCU\$k"; $fail++ }
}
# 既有 .png ProgID 的内容完整性：与备份导出逐字比对（备份里没有 @= 行即期望空默认值，
# 不能硬编码期望 'Nkart 图像编辑器'——本机该键验证前本就是空默认值）
if ($existed['Software\Classes\NkartImageEditor.png'] -and $existed['Software\Classes\NkartImageEditor.png'] -ne 'NONE') {
    $expectDef = ''
    foreach ($bl in (Get-Content $existed['Software\Classes\NkartImageEditor.png'] -Encoding Unicode)) {
        if ($bl -match '^@="(.*)"$') { $expectDef = $Matches[1] -replace '""', '"'; break }
    }
    $nowDef = (Get-Item 'HKCU:\Software\Classes\NkartImageEditor.png' -ErrorAction SilentlyContinue)
    $nowVal = if ($nowDef) { $nowDef.GetValue('') } else { $null }
    if ($null -eq $nowVal) { $nowVal = '' }
    Log "  既有 NkartImageEditor.png 默认值还原后='$nowVal'（备份期望='$expectDef'）"
    if ($nowVal -ne $expectDef) { Log "  FAIL .png ProgID 默认值未还原"; $fail++ }
}

# 值级还原核对：每个既有键，当前值名集合必须与备份一致，
# 备份里是 REG_SZ 字符串的还要逐值相等（hex(0) 等非字符串只比值名）
foreach ($k in $uniqueKeys) {
    $bak = $existed[$k]
    if (-not $bak -or $bak -eq 'NONE') { continue }
    $exp = @{}
    foreach ($bl in (Get-Content $bak -Encoding Unicode)) {
        if ($bl -match '^"([^"]*)"=(.*)$') { $exp[$Matches[1]] = $Matches[2] }
        elseif ($bl -match '^@=(.*)$') { $exp[''] = $Matches[1] }
    }
    $ci = Get-Item ('HKCU:\' + $k) -ErrorAction SilentlyContinue
    $curNames = if ($ci) { @($ci.GetValueNames()) } else { @() }
    $expNames = @($exp.Keys)
    $missing = @($expNames | Where-Object { $curNames -notcontains $_ })
    $extra = @($curNames | Where-Object { $expNames -notcontains $_ })
    if ($missing.Count -gt 0 -or $extra.Count -gt 0) {
        Log "  FAIL 值名集合未还原 HKCU\$k 缺:[$($missing -join ',')] 多:[$($extra -join ',')]"; $fail++
        continue
    }
    foreach ($n in $expNames) {
        $bd = $exp[$n]
        if ($bd -match '^"(.*)"$') {
            $expectStr = $Matches[1] -replace '""', '"'
            $curStr = $ci.GetValue($n)
            if ($curStr -ne $expectStr) { Log "  FAIL 值未还原 HKCU\$k '$n' 期望='$expectStr' 实际='$curStr'"; $fail++ }
        }
    }
}

if ($fail -eq 0) { Log "W98 reg 验证全部通过 ✔"; exit 0 }
else { Log "W98 reg 验证失败 $fail 项 ✘"; exit 1 }
