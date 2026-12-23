# W134 rev5 · installer.iss 按格式勾选静默冒烟（隔离 AppId + 假 Classes 根，不碰真实关联）
# 用法：pwsh -File review\w134_smoke\smoke_tasks.ps1
$ErrorActionPreference = 'Stop'
$root = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool'
$smoke = Join-Path $root 'review\w134_smoke'
$exe = Join-Path $smoke 'NkartSetup_smoke.exe'
$smokeReg = 'HKCU:\Software\ClassesSmokeW134'
$realReg = 'HKCU:\Software\Classes'
$smokeAppId = '{5A0B1C2D-3E4F-4A5B-8C9D-0E1F2A3B4C5D}_is1'
$realAppId = '{7C2E9A64-5B1F-4E33-9A0D-NkartImageEditor01}_is1'
$uninstKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall'
$exts = @('png', 'jpg', 'jpeg', 'webp', 'gif', 'bmp', 'avif', 'tif', 'tiff', 'jxl', 'jp2', 'j2k', 'ppm', 'pgm', 'pbm', 'dib', 'ico')
$lines = New-Object System.Collections.Generic.List[string]
function Say([string]$s) { $lines.Add($s); Write-Output $s }

function Get-State {
    param([string]$RegRoot)
    $prog = @(); $owp = @(); $st = @(); $app = $false
    foreach ($e in $exts) {
        if (Test-Path "$RegRoot\NkartImageEditor.$e") { $prog += $e }
        $k = "$RegRoot\.$e\OpenWithProgids"
        if (Test-Path $k) {
            $p = Get-ItemProperty -Path $k -ErrorAction SilentlyContinue
            if ($p -and ($p.PSObject.Properties | Where-Object { $_.Name -eq "NkartImageEditor.$e" })) { $owp += $e }
        }
    }
    $appKey = "$RegRoot\Applications\NkartImageEditor.exe"
    if (Test-Path $appKey) {
        $app = $true
        if (Test-Path "$appKey\SupportedTypes") {
            $sp = Get-ItemProperty -Path "$appKey\SupportedTypes" -ErrorAction SilentlyContinue
            foreach ($e in $exts) { if ($sp -and ($sp.PSObject.Properties | Where-Object { $_.Name -eq ".$e" })) { $st += $e } }
        }
    }
    return [pscustomobject]@{ ProgID = $prog; OWP = $owp; ST = $st; App = $app }
}

function Fmt($arr) { if ($arr.Count -eq 0) { return '(none)' }; return ($arr -join ',') }

# ---- 冒烟前：记录真实安装状态（结束后必须一模一样）----
$realBefore = Get-State -RegRoot $realReg
$realUninstBefore = Test-Path (Join-Path $uninstKey $realAppId)
Say "PRE  real ProgID=$($realBefore.ProgID.Count) OWP=$($realBefore.OWP.Count) ST=$($realBefore.ST.Count) App=$($realBefore.App) uninstallEntry=$realUninstBefore"
Say "PRE  smoke root exists=$(Test-Path $smokeReg) smoke uninstallEntry=$(Test-Path (Join-Path $uninstKey $smokeAppId))"

$combos = @(
    @{ Name = 'A_two_common'; Tasks = 'assoc_png,assoc_jpg'; Expect = @('png', 'jpg') },
    @{ Name = 'B_one_more';   Tasks = 'assoc_avif';          Expect = @('avif') },
    @{ Name = 'C_all_master'; Tasks = 'associmg';            Expect = $exts },
    @{ Name = 'D_none';       Tasks = '';                    Expect = @() }
)

$allOk = $true
foreach ($c in $combos) {
    $name = $c.Name
    $dir = Join-Path $smoke ("inst_" + $name)
    $log = Join-Path $smoke ("install_" + $name + ".log")
    if (Test-Path $dir) { Remove-Item $dir -Recurse -Force }
    $argStr = '/SP- /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER /DIR="{0}" /TASKS="{1}" /LOG="{2}"' -f $dir, $c.Tasks, $log
    $p = Start-Process -FilePath $exe -ArgumentList $argStr -Wait -PassThru
    $instExit = $p.ExitCode
    $st = Get-State -RegRoot $smokeReg
    $exp = @($c.Expect | Sort-Object)
    $okProg = (@($st.ProgID | Sort-Object) -join ',') -eq ($exp -join ',')
    $okOwp = (@($st.OWP | Sort-Object) -join ',') -eq ($exp -join ',')
    $okSt = (@($st.ST | Sort-Object) -join ',') -eq ($exp -join ',')
    $okApp = if ($exp.Count -eq 0) { -not $st.App } else { $st.App }
    $ok = $instExit -eq 0 -and $okProg -and $okOwp -and $okSt -and $okApp
    if (-not $ok) { $allOk = $false }
    Say ("[{0}] tasks='{1}' installExit={2} expect={3}" -f $name, $c.Tasks, $instExit, (Fmt $exp))
    Say ("[{0}]   ProgID={1} OWP={2} SupportedTypes={3} App={4} -> {5}" -f $name, (Fmt $st.ProgID), (Fmt $st.OWP), (Fmt $st.ST), $st.App, $(if ($ok) { 'PASS' } else { 'FAIL' }))
    # 卸载
    $unins = Join-Path $dir 'unins000.exe'
    $unExit = -1
    if (Test-Path $unins) {
        $u = Start-Process -FilePath $unins -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -Wait -PassThru
        $unExit = $u.ExitCode
    }
    $after = Get-State -RegRoot $smokeReg
    $clean = ($after.ProgID.Count -eq 0 -and $after.OWP.Count -eq 0 -and $after.ST.Count -eq 0 -and -not $after.App)
    $uninstEntryGone = -not (Test-Path (Join-Path $uninstKey $smokeAppId))
    if (-not ($clean -and $uninstEntryGone)) { $allOk = $false }
    Say ("[{0}]   uninstallExit={1} smokeKeysClean={2} smokeUninstallEntryGone={3} -> {4}" -f $name, $unExit, $clean, $uninstEntryGone, $(if ($clean -and $uninstEntryGone) { 'PASS' } else { 'FAIL' }))
}

# ---- 冒烟后：真实安装状态必须不变 ----
$realAfter = Get-State -RegRoot $realReg
$realUninstAfter = Test-Path (Join-Path $uninstKey $realAppId)
$realSame = ((Fmt ($realBefore.ProgID | Sort-Object)) -eq (Fmt ($realAfter.ProgID | Sort-Object))) -and
            ((Fmt ($realBefore.OWP | Sort-Object)) -eq (Fmt ($realAfter.OWP | Sort-Object))) -and
            ((Fmt ($realBefore.ST | Sort-Object)) -eq (Fmt ($realAfter.ST | Sort-Object))) -and
            ($realBefore.App -eq $realAfter.App) -and ($realUninstBefore -eq $realUninstAfter)
if (-not $realSame) { $allOk = $false }
Say ("POST real ProgID={0} OWP={1} ST={2} App={3} uninstallEntry={4} unchanged={5}" -f $realAfter.ProgID.Count, $realAfter.OWP.Count, $realAfter.ST.Count, $realAfter.App, $realUninstAfter, $realSame)

# ---- 清理冒烟假根（只删我们自己的假根）----
if (Test-Path $smokeReg) {
    Remove-Item $smokeReg -Recurse -Force
    Say "CLEANUP removed $smokeReg (exists now=$(Test-Path $smokeReg))"
}
Say ("SMOKE_RESULT={0}" -f $(if ($allOk) { 'ALL_PASS' } else { 'HAS_FAIL' }))
$out = Join-Path $smoke 'smoke_result.txt'
[System.IO.File]::WriteAllLines($out, $lines, (New-Object System.Text.UTF8Encoding($false)))
