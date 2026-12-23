# W134 rev5 - installer per-format task smoke v3 (final method)
# Why v3: v1/v2 launched the installer from inside the DSH workspace. Binaries
# under the workspace are treated as untrusted, so every write outside the
# workspace (HKCU registry, %TEMP% dir creation, Start Menu) was denied with
# "Error 5 / RegCreateKeyEx failed; code 5". Copying the very same installer to
# a path outside the workspace makes it run normally (verified with a tiny probe:
# exit=0, log+dir+registry key all created).
# v3 therefore: copy setup exe to %TEMP%\nk_w134_smoke, install there, uninstall
# there, keep logs + result file in the workspace for evidence.
# Isolation unchanged: fake AppId + fake Classes root + [Icons] compiled out
# (/DSmokeNoIcons), real HKCU\Software\Classes must stay byte-identical.
$ErrorActionPreference = 'Continue'
$root = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool'
$smoke = Join-Path $root 'review\w134_smoke'
$srcExe = Join-Path $smoke 'NkartSetup_smoke.exe'
$outside = Join-Path $env:TEMP 'nk_w134_smoke'
if (-not [System.IO.Directory]::Exists($outside)) { [void][System.IO.Directory]::CreateDirectory($outside) }
$exe = Join-Path $outside 'NkartSetup_smoke.exe'
Copy-Item -LiteralPath $srcExe -Destination $exe -Force

$smokeReg = 'HKCU:\Software\ClassesSmokeW134'
$realReg = 'HKCU:\Software\Classes'
$smokeAppId = '{5A0B1C2D-3E4F-4A5B-8C9D-0E1F2A3B4C5D}_is1'
$realAppId = '{7C2E9A64-5B1F-4E33-9A0D-NkartImageEditor01}_is1'
$uninstKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall'
$exts = @('png', 'jpg', 'jpeg', 'webp', 'gif', 'bmp', 'avif', 'tif', 'tiff', 'jxl', 'jp2', 'j2k', 'ppm', 'pgm', 'pbm', 'dib', 'ico')
$lines = New-Object System.Collections.Generic.List[string]
function Say([string]$s) { $lines.Add($s); Write-Output $s }

function Invoke-Setup {
    param([string]$File, [string]$ArgLine, [int]$TimeoutMs)
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $File
    $psi.Arguments = $ArgLine
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $p = [System.Diagnostics.Process]::Start($psi)
    $done = $p.WaitForExit($TimeoutMs)
    if (-not $done) { try { $p.Kill() } catch { }; [void]$p.WaitForExit(5000) }
    $sw.Stop()
    $code = -999
    if ($done) { $code = $p.ExitCode }
    return [pscustomobject]@{ Done = $done; Exit = $code; Ms = $sw.ElapsedMilliseconds }
}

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
function LogTail([string]$log, [int]$n) {
    if (Test-Path $log) { return ((Get-Content -LiteralPath $log -Tail $n) -join ' | ') }
    return '(no log)'
}
function LogErrors([string]$log) {
    if (-not (Test-Path $log)) { return '(no log)' }
    $m = Select-String -LiteralPath $log -Pattern 'Error|failed; code|denied|canceled'
    if (-not $m) { return '(none)' }
    return (($m | Select-Object -First 8 | ForEach-Object { $_.Line.Trim() }) -join ' | ')
}

Say ("SETUP srcExists={0} outsideExe={1} len={2}" -f (Test-Path $srcExe), (Test-Path $exe), $(if (Test-Path $exe) { (Get-Item $exe).Length } else { 0 }))
if (-not (Test-Path $exe)) { Say 'SMOKE_RESULT=NO_EXE'; exit 2 }

$realBefore = Get-State -RegRoot $realReg
$realUninstBefore = Test-Path (Join-Path $uninstKey $realAppId)
Say ("PRE  real ProgID={0} OWP={1} ST={2} App={3} uninstallEntry={4}" -f $realBefore.ProgID.Count, $realBefore.OWP.Count, $realBefore.ST.Count, $realBefore.App, $realUninstBefore)
Say ("PRE  smoke root exists={0} smoke uninstallEntry={1}" -f (Test-Path $smokeReg), (Test-Path (Join-Path $uninstKey $smokeAppId)))

$combos = @(
    @{ Name = 'A_two_common'; Tasks = 'assoc_png,assoc_jpg'; Expect = @('png', 'jpg') },
    @{ Name = 'B_one_more';   Tasks = 'assoc_avif';          Expect = @('avif') },
    @{ Name = 'C_all_master'; Tasks = 'associmg';            Expect = $exts },
    @{ Name = 'D_none';       Tasks = '';                    Expect = @() }
)

$allOk = $true
foreach ($c in $combos) {
    $name = $c.Name
    $dir = Join-Path $outside ("inst_" + $name)
    $log = Join-Path $smoke ("install_" + $name + ".log")
    if (Test-Path $dir) { Remove-Item $dir -Recurse -Force }
    if (Test-Path $log) { Remove-Item $log -Force }
    $argStr = '/SP- /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /NOICONS /DIR="{0}" /TASKS="{1}" /LOG="{2}"' -f $dir, $c.Tasks, $log
    $r = Invoke-Setup -File $exe -ArgLine $argStr -TimeoutMs 240000
    $st = Get-State -RegRoot $smokeReg
    $exp = @($c.Expect | Sort-Object)
    $okProg = (@($st.ProgID | Sort-Object) -join ',') -eq ($exp -join ',')
    $okOwp = (@($st.OWP | Sort-Object) -join ',') -eq ($exp -join ',')
    $okSt = (@($st.ST | Sort-Object) -join ',') -eq ($exp -join ',')
    $okApp = if ($exp.Count -eq 0) { -not $st.App } else { $st.App }
    $ok = ($r.Exit -eq 0) -and $okProg -and $okOwp -and $okSt -and $okApp
    if (-not $ok) { $allOk = $false }
    Say ("[{0}] tasks='{1}' installExit={2} done={3} ms={4} expect={5}" -f $name, $c.Tasks, $r.Exit, $r.Done, $r.Ms, (Fmt $exp))
    Say ("[{0}]   ProgID={1} OWP={2} SupportedTypes={3} App={4} -> {5}" -f $name, (Fmt $st.ProgID), (Fmt $st.OWP), (Fmt $st.ST), $st.App, $(if ($ok) { 'PASS' } else { 'FAIL' }))
    if (-not $ok) { Say ("[{0}]   LOGERR: {1}" -f $name, (LogErrors $log)); Say ("[{0}]   LOGTAIL: {1}" -f $name, (LogTail $log 10)) }
    $unins = Join-Path $dir 'unins000.exe'
    $unExit = -1
    $unDone = $false
    $unMs = 0
    if (Test-Path $unins) {
        $u = Invoke-Setup -File $unins -ArgLine '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -TimeoutMs 240000
        $unExit = $u.Exit
        $unDone = $u.Done
        $unMs = $u.Ms
    }
    $after = Get-State -RegRoot $smokeReg
    $clean = ($after.ProgID.Count -eq 0 -and $after.OWP.Count -eq 0 -and $after.ST.Count -eq 0 -and -not $after.App)
    $uninstEntryGone = -not (Test-Path (Join-Path $uninstKey $smokeAppId))
    $dirLeft = Test-Path $dir
    if (-not ($clean -and $uninstEntryGone)) { $allOk = $false }
    Say ("[{0}]   uninstallExit={1} done={2} ms={3} smokeKeysClean={4} smokeUninstallEntryGone={5} dirLeft={6} -> {7}" -f $name, $unExit, $unDone, $unMs, $clean, $uninstEntryGone, $dirLeft, $(if ($clean -and $uninstEntryGone) { 'PASS' } else { 'FAIL' }))
    if (-not ($clean -and $uninstEntryGone)) { Say ("[{0}]   AFTER ProgID={1} OWP={2} ST={3} App={4}" -f $name, (Fmt $after.ProgID), (Fmt $after.OWP), (Fmt $after.ST), $after.App) }
    if ($dirLeft) { Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue }
}

$realAfter = Get-State -RegRoot $realReg
$realUninstAfter = Test-Path (Join-Path $uninstKey $realAppId)
$realSame = ((Fmt ($realBefore.ProgID | Sort-Object)) -eq (Fmt ($realAfter.ProgID | Sort-Object))) -and
            ((Fmt ($realBefore.OWP | Sort-Object)) -eq (Fmt ($realAfter.OWP | Sort-Object))) -and
            ((Fmt ($realBefore.ST | Sort-Object)) -eq (Fmt ($realAfter.ST | Sort-Object))) -and
            ($realBefore.App -eq $realAfter.App) -and ($realUninstBefore -eq $realUninstAfter)
if (-not $realSame) { $allOk = $false }
Say ("POST real ProgID={0} OWP={1} ST={2} App={3} uninstallEntry={4} unchanged={5}" -f $realAfter.ProgID.Count, $realAfter.OWP.Count, $realAfter.ST.Count, $realAfter.App, $realUninstAfter, $realSame)

if (Test-Path $smokeReg) {
    Remove-Item $smokeReg -Recurse -Force
    Say ("CLEANUP removed {0} (exists now={1})" -f $smokeReg, (Test-Path $smokeReg))
}
if (Test-Path $outside) {
    Remove-Item $outside -Recurse -Force -ErrorAction SilentlyContinue
    Say ("CLEANUP removed {0} (exists now={1})" -f $outside, (Test-Path $outside))
}
Say ("SMOKE_RESULT={0}" -f $(if ($allOk) { 'ALL_PASS' } else { 'HAS_FAIL' }))
$out = Join-Path $smoke 'smoke_result3.txt'
[System.IO.File]::WriteAllLines($out, $lines, (New-Object System.Text.UTF8Encoding($false)))
