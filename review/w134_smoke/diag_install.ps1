# W134 rev5 - 诊断：为什么 Inno 安装器在本会话里 exit=1 且不产生 log
# 只用快查询（Get-Process / Get-ItemProperty），禁用 Get-WinEvent / Get-Mp*（本环境会卡死）
$ErrorActionPreference = 'Continue'
$smoke = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\review\w134_smoke'
$prog  = "$smoke\diag_progress.txt"
if (Test-Path $prog) { Remove-Item $prog -Force }
function Say($s) {
    Write-Output $s
    try { [System.IO.File]::AppendAllText($prog, "$s`r`n") } catch {}
}

Say '=== 1. policy keys (SmartScreen / AppLocker / UAC)'
$keys = @(
    'HKLM:\SOFTWARE\Policies\Microsoft\Windows\System',
    'HKCU:\Software\Microsoft\Windows\CurrentVersion\AppHost',
    'HKLM:\SOFTWARE\Policies\Microsoft\Windows\SrpV2\Exe',
    'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System'
)
foreach ($k in $keys) {
    if (Test-Path $k) {
        $p = Get-ItemProperty $k
        $names = $p.PSObject.Properties |
            Where-Object { $_.Name -notmatch '^PS' -and $_.Name -match 'SmartScreen|EnableLUA|ConsentPrompt|EnforcementMode|AppInstallControl|PromptOnSecureDesktop' } |
            ForEach-Object { "$($_.Name)=$($_.Value)" }
        Say "$k :: $($names -join '; ')"
    } else {
        Say "$k :: absent"
    }
}

Say '=== 2. Mark-of-the-Web streams'
foreach ($f in @("$smoke\NkartSetup_smoke.exe", "$smoke\tasks_expr_test_V.exe")) {
    $st = Get-Item -Path $f -Stream * -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Stream
    Say "STREAMS $(Split-Path $f -Leaf) :: $($st -join ',')"
}

Say '=== 3. child process can write to TEMP?'
$tf = Join-Path $env:TEMP 'child_write_test.txt'
cmd /c "echo ok > `"$tf`"" 2>&1 | Out-Null
Say "CHILD_WRITE exists=$(Test-Path $tf)"
if (Test-Path $tf) { Remove-Item $tf -Force }

Say '=== 4. GUI-mode launch (no /VERYSILENT) of the tiny probe, killed after 6s'
$before = @(Get-ChildItem 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall' -ErrorAction SilentlyContinue | Select-Object -ExpandProperty PSChildName)
$exe = "$smoke\tasks_expr_test_V.exe"
$dir = "$smoke\probe_gui_dir"
$log = "$smoke\probe_gui.log"
if (Test-Path $dir) { Remove-Item $dir -Recurse -Force }
if (Test-Path $log) { Remove-Item $log -Force }
$p = Start-Process -FilePath $exe -ArgumentList ('/DIR="' + $dir + '" /LOG="' + $log + '" /NOICONS') -PassThru
Start-Sleep -Seconds 6
Say "PROBE_GUI alive=$(-not $p.HasExited) exit=$(if ($p.HasExited) { $p.ExitCode } else { 'n/a' }) log=$(Test-Path $log) dir=$(Test-Path $dir)"
Say '--- processes with a top-level window or under %TEMP%\is-*'
Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 -or ($_.Path -and $_.Path -like "$env:TEMP\is-*") } | ForEach-Object {
    Say "PROC $($_.Id) $($_.ProcessName) hwnd=$($_.MainWindowHandle) title='$($_.MainWindowTitle)' path=$($_.Path)"
}
if (-not $p.HasExited) { try { $p.Kill() } catch {} }
Start-Sleep -Seconds 2
Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path -like "$env:TEMP\is-*" } | ForEach-Object { Say "KILL leftover $($_.Id) $($_.ProcessName)"; try { $_.Kill() } catch {} }

Say '=== 5. temp is-*.tmp dirs'
Get-ChildItem $env:TEMP -Directory -Filter 'is-*.tmp' -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending | Select-Object -First 5 |
    ForEach-Object { Say "TMPDIR $($_.Name) $($_.LastWriteTime)" }

Say '=== 6. side effects + cleanup'
if (Test-Path $log) { Say "LOGTAIL: " + ((Get-Content $log -Tail 8) -join ' | ') }
$after = @(Get-ChildItem 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall' -ErrorAction SilentlyContinue | Select-Object -ExpandProperty PSChildName)
$new = $after | Where-Object { $before -notcontains $_ }
Say "NEW_UNINSTALL_KEYS: $($new -join ',')"
foreach ($n in $new) { if ($n -match 'TasksExprTest') { Remove-Item "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$n" -Recurse -Force -ErrorAction SilentlyContinue } }
if (Test-Path 'HKCU:\Software\TasksExprTest') { Say 'probe reg key exists -> removing'; Remove-Item 'HKCU:\Software\TasksExprTest' -Recurse -Force -ErrorAction SilentlyContinue }
if (Test-Path $dir) { Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue }
Say 'DIAG_DONE'
