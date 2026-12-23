# W134 rev5 · 命令行参数二分（安全版：全部隔离 /DIR、每步超时、进度即时落盘、装完清场）
$ErrorActionPreference = 'Continue'
$root = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool'
$smoke = Join-Path $root 'review\w134_smoke'
$exe = Join-Path $smoke 'NkartSetup_smoke.exe'
$smokeReg = 'HKCU:\Software\ClassesSmokeW134'
$progress = Join-Path $smoke 'bisect_progress.txt'
$exts = @('png', 'jpg', 'jpeg', 'webp', 'gif', 'bmp', 'avif', 'tif', 'tiff', 'jxl', 'jp2', 'j2k', 'ppm', 'pgm', 'pbm', 'dib', 'ico')
$lines = New-Object System.Collections.Generic.List[string]
function Say([string]$s) {
    $lines.Add($s)
    [System.IO.File]::WriteAllLines($progress, $lines, (New-Object System.Text.UTF8Encoding($false)))
}
function Get-ProgIds {
    $res = @()
    foreach ($e in $exts) { if (Test-Path "$smokeReg\NkartImageEditor.$e") { $res += $e } }
    return $res
}
function Kill-SmokeApps {
    Get-Process -Name 'NkartImageEditor' -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -like "$smoke\*" } | Stop-Process -Force -ErrorAction SilentlyContinue
}

Say ("START {0}" -f (Get-Date -Format 'HH:mm:ss'))
$variants = @(
    @{ N = 'v1_base_dir';     A = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="{DIR}"' },
    @{ N = 'v2_tasks_comma';  A = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="{DIR}" /TASKS="assoc_png,assoc_jpg"' },
    @{ N = 'v3_tasks_or';     A = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="{DIR}" /TASKS="assoc_png or assoc_jpg"' },
    @{ N = 'v4_tasks_single'; A = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="{DIR}" /TASKS="assoc_png"' },
    @{ N = 'v5_currentuser';  A = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="{DIR}" /CURRENTUSER' },
    @{ N = 'v6_sp_dash';      A = '/SP- /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="{DIR}"' }
)

foreach ($v in $variants) {
    $n = $v.N
    $dir = Join-Path $smoke ("bis_" + $n)
    $log = Join-Path $smoke ("bis_" + $n + ".log")
    try {
        if (Test-Path $dir) { Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue }
        if (Test-Path $log) { Remove-Item $log -Force -ErrorAction SilentlyContinue }
        $argStr = $v.A.Replace('{DIR}', $dir) + ' /LOG="' + $log + '"'
        $t0 = Get-Date
        $p = Start-Process -FilePath $exe -ArgumentList $argStr -PassThru
        $done = $p.WaitForExit(150000)
        if (-not $done) {
            Say ("[{0}] TIMEOUT after 150s -> killing" -f $n)
            try { $p.Kill() } catch { }
            Start-Sleep -Seconds 2
        }
        $exit = if ($done) { $p.ExitCode } else { -999 }
        Kill-SmokeApps
        $hasLog = Test-Path $log
        $ids = Get-ProgIds
        $appExe = Test-Path (Join-Path $dir 'NkartImageEditor.exe')
        $sec = [int]((Get-Date) - $t0).TotalSeconds
        Say ("[{0}] exit={1} sec={2} log={3} appExe={4} ProgIDs={5}" -f $n, $exit, $sec, $hasLog, $appExe, $(if ($ids.Count) { $ids -join ',' } else { '(none)' }))
        if ($hasLog) {
            $tail = (Get-Content $log -Tail 5) -join ' | '
            Say ("[{0}]   logTail: {1}" -f $n, $tail)
        }
        $unins = Join-Path $dir 'unins000.exe'
        if (Test-Path $unins) {
            $u = Start-Process -FilePath $unins -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -PassThru
            $uDone = $u.WaitForExit(120000)
            if (-not $uDone) { try { $u.Kill() } catch { } }
            Kill-SmokeApps
            $left = Get-ProgIds
            Say ("[{0}]   uninstall done={1} exit={2} ProgIDsAfter={3}" -f $n, $uDone, $(if ($uDone) { $u.ExitCode } else { -999 }), $(if ($left.Count) { $left -join ',' } else { '(none)' }))
        }
    } catch {
        Say ("[{0}] EXCEPTION {1}" -f $n, $_.Exception.Message)
    }
    if (Test-Path $smokeReg) { Remove-Item $smokeReg -Recurse -Force -ErrorAction SilentlyContinue }
    if (Test-Path $dir) { Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue }
}
Say ("REAL_TOUCHED png={0} realDirExe={1}" -f (Test-Path 'HKCU:\Software\Classes\NkartImageEditor.png'), (Test-Path 'C:\Users\82389\AppData\Local\Programs\NkartImageEditor\NkartImageEditor.exe'))
Say ("END {0}" -f (Get-Date -Format 'HH:mm:ss'))
[System.IO.File]::WriteAllLines((Join-Path $smoke 'bisect_result.txt'), $lines, (New-Object System.Text.UTF8Encoding($false)))
