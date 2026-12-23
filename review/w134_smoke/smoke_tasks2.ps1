# W134 rev5 - installer per-format task smoke v2
# v1 (smoke_tasks.ps1) failed with exit=1 and no log: Inno could not create its
# is-*.tmp dir under %TEMP% when launched from this session. v2 launches through
# .NET Process with TMP/TEMP redirected into the workspace, adds /NOICONS
# (the [Icons] section is unconditional), and never hangs (WaitForExit + kill).
# Isolation: fake AppId + fake Classes root, real HKCU\Software\Classes untouched.
$ErrorActionPreference = 'Continue'
$root = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool'
$smoke = Join-Path $root 'review\w134_smoke'
$exe = Join-Path $smoke 'NkartSetup_smoke.exe'
$alt = Join-Path $smoke 'alt_temp'
if (-not [System.IO.Directory]::Exists($alt)) { [void][System.IO.Directory]::CreateDirectory($alt) }
$smokeReg = 'HKCU:\Software\ClassesSmokeW134'
$realReg = 'HKCU:\Software\Classes'
$smokeAppId = '{5A0B1C2D-3E4F-4A5B-8C9D-0E1F2A3B4C5D}_is1'
$realAppId = '{7C2E9A64-5B1F-4E33-9A0D-NkartImageEditor01}_is1'
$uninstKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall'
$exts = @('png', 'jpg', 'jpeg', 'webp', 'gif', 'bmp', 'avif', 'tif', 'tiff', 'jxl', 'jp2', 'j2k', 'ppm', 'pgm', 'pbm', 'dib', 'ico')
$lines = New-Object System.Collections.Generic.List[string]
function Say([string]$s) { $lines.Add($s); Write-Output $s }

function Invoke-WithAltTemp {
    param([string]$File, [string]$ArgLine, [int]$TimeoutMs)
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $File
    $psi.Arguments = $ArgLine
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.EnvironmentVariables['TMP'] = $alt
    $psi.EnvironmentVariables['TEMP'] = $alt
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

Say ("SETUP exeExists={0} altTemp={1}" -f (Test-Path $exe), $alt)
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
    $dir = Join-Path $smoke ("inst_" + $name)
    $log = Join-Path $smoke ("install_" + $name + ".log")
    if (Test-Path $dir) { Remove-Item $dir -Recurse -Force }
    if (Test-Path $log) { Remove-Item $log -Force }
    $argStr = '/SP- /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /NOICONS /DIR="{0}" /TASKS="{1}" /LOG="{2}"' -f $dir, $c.Tasks, $log
    $r = Invoke-WithAltTemp -File $exe -ArgLine $argStr -TimeoutMs 180000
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
    if (-not $ok) { Say ("[{0}]   LOGTAIL: {1}" -f $name, (LogTail $log 15)) }
    $unins = Join-Path $dir 'unins000.exe'
    $unExit = -1
    $unDone = $false
    if (Test-Path $unins) {
        $u = Invoke-WithAltTemp -File $unins -ArgLine '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -TimeoutMs 180000
        $unExit = $u.Exit
        $unDone = $u.Done
    }
    $after = Get-State -RegRoot $smokeReg
    $clean = ($after.ProgID.Count -eq 0 -and $after.OWP.Count -eq 0 -and $after.ST.Count -eq 0 -and -not $after.App)
    $uninstEntryGone = -not (Test-Path (Join-Path $uninstKey $smokeAppId))
    if (-not ($clean -and $uninstEntryGone)) { $allOk = $false }
    Say ("[{0}]   uninstallExit={1} done={2} smokeKeysClean={3} smokeUninstallEntryGone={4} dirLeft={5} -> {6}" -f $name, $unExit, $unDone, $clean, $uninstEntryGone, (Test-Path $dir), $(if ($clean -and $uninstEntryGone) { 'PASS' } else { 'FAIL' }))
    if (-not ($clean -and $uninstEntryGone)) { Say ("[{0}]   AFTER ProgID={1} OWP={2} ST={3} App={4}" -f $name, (Fmt $after.ProgID), (Fmt $after.OWP), (Fmt $after.ST), $after.App) }
    if (Test-Path $dir) { Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue }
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
Say ("SMOKE_RESULT={0}" -f $(if ($allOk) { 'ALL_PASS' } else { 'HAS_FAIL' }))
$out = Join-Path $smoke 'smoke_result2.txt'
[System.IO.File]::WriteAllLines($out, $lines, (New-Object System.Text.UTF8Encoding($false)))
