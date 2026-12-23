# W134 rev5 - installer per-format task smoke v4.
# v3 proved the method (copy installer outside the DSH workspace, fake AppId +
# fake Classes root, [Icons] compiled out) but its state reader used
# Get-ItemProperty and it never checked VALUE DATA. Two real defects were found
# that way and are now gated here:
#   1. [Registry] rows without "ValueType:" only create the key - Inno 6.7.3
#      writes no value at all (proven with review\w134_smoke\regprobe.iss).
#      installer.iss now carries ValueType: string on all 87 rows.
#   2. Reading values must go through .NET RegistryKey (GetValueNames), which
#      sees REG_SZ/REG_NONE/empty values; PowerShell path parsing of ".png"
#      components plus Get-ItemProperty hid them.
# This script recompiles the smoke installer from the patched installer.iss and
# re-runs the four /TASKS combos, verifying keys AND value data.
$ErrorActionPreference = 'Continue'
$root = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool'
$smoke = Join-Path $root 'review\w134_smoke'
$iss = Join-Path $root 'installer.iss'
$iscc = 'C:\Users\82389\AppData\Local\Programs\Inno Setup 6\ISCC.exe'
$srcDir = Join-Path $root 'dist_w124\NkartImageEditor'
$smokeNetRoot = 'Software\ClassesSmokeW134'
$realNetRoot = 'Software\Classes'
$smokeRegPs = 'HKCU:\Software\ClassesSmokeW134'
$smokeAppId = '{5A0B1C2D-3E4F-4A5B-8C9D-0E1F2A3B4C5D}_is1'
$realAppId = '{7C2E9A64-5B1F-4E33-9A0D-NkartImageEditor01}_is1'
$uninstKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall'
$realDir = 'C:\Users\82389\AppData\Local\Programs\NkartImageEditor'
$exts = @('png', 'jpg', 'jpeg', 'webp', 'gif', 'bmp', 'avif', 'tif', 'tiff', 'jxl', 'jp2', 'j2k', 'ppm', 'pgm', 'pbm', 'dib', 'ico')

$lines = New-Object System.Collections.Generic.List[string]
function Say([string]$s) { $lines.Add($s); Write-Output $s }

# expected friendly name comes from installer.iss (read as UTF-8) so a mis-decoded
# script would show up as a mismatch instead of silently agreeing with itself
$issText = [System.IO.File]::ReadAllText($iss, [System.Text.Encoding]::UTF8)
$nm = [regex]::Match($issText, 'Subkey: "\{#ClassesRoot\}\\NkartImageEditor\.png";\s*ValueName: "";\s*ValueData: "([^"]*)"')
$expectName = if ($nm.Success) { $nm.Groups[1].Value } else { '' }
Say ("EXPECT_NAME_FROM_ISS len={0} empty={1}" -f $expectName.Length, ($expectName.Length -eq 0))
if ($expectName.Length -eq 0) {
    Say 'SMOKE_RESULT=EXPECT_NAME_PARSE_FAIL'
    [System.IO.File]::WriteAllLines((Join-Path $smoke 'smoke_result4.txt'), $lines, (New-Object System.Text.UTF8Encoding($false)))
    exit 3
}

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

function Open-K([string]$netPath) { return [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($netPath, $false) }
function Has-Val($k, [string]$name) {
    if ($null -eq $k) { return $false }
    foreach ($n in $k.GetValueNames()) { if ($n -eq $name) { return $true } }
    return $false
}
function Def-Val($k) {
    if ($null -eq $k) { return $null }
    if (-not (Has-Val $k '')) { return $null }
    return [string]$k.GetValue('', $null)
}

function Get-State {
    param([string]$NetRoot, [string]$AppDir, [bool]$ScanAll)
    $prog = @(); $owp = @(); $st = @(); $bad = @()
    $app = $false; $friendly = $false
    $progAll = @(); $extKeys = @()
    $rootKey = Open-K $NetRoot
    if ($null -ne $rootKey) {
        if ($ScanAll) {
            foreach ($s in $rootKey.GetSubKeyNames()) {
                if ($s -match '^NkartImageEditor\.(.+)$') { $progAll += $Matches[1] }
                elseif ($s -match '^\.(.+)$') { $extKeys += $Matches[1] }
            }
        }
        $rootKey.Close()
    }
    foreach ($e in $exts) {
        $k = Open-K ("$NetRoot\NkartImageEditor.$e")
        if ($null -ne $k) {
            $prog += $e
            $name = Def-Val $k
            if ($null -eq $name) { $bad += "$e ProgID default value missing" }
            elseif ($name -ne $expectName) { $bad += "$e ProgID name mismatch len=$($name.Length)" }
            $k.Close()
            $ki = Open-K ("$NetRoot\NkartImageEditor.$e\DefaultIcon")
            $icon = Def-Val $ki
            if ($null -eq $icon) { $bad += "$e DefaultIcon value missing" }
            elseif ($icon -notlike '*NkartImageEditor.exe",0') { $bad += "$e DefaultIcon unexpected" }
            if ($null -ne $ki) { $ki.Close() }
            $kc = Open-K ("$NetRoot\NkartImageEditor.$e\shell\open\command")
            $cmd = Def-Val $kc
            $want = '"{0}\NkartImageEditor.exe" "%1"' -f $AppDir
            if ($null -eq $cmd) { $bad += "$e command value missing" }
            elseif ($cmd -ne $want) { $bad += "$e command mismatch got='$cmd'" }
            if ($null -ne $kc) { $kc.Close() }
        }
        $ko = Open-K ("$NetRoot\.$e\OpenWithProgids")
        if (Has-Val $ko ("NkartImageEditor.$e")) { $owp += $e }
        if ($null -ne $ko) { $ko.Close() }
    }
    $ka = Open-K ("$NetRoot\Applications\NkartImageEditor.exe")
    if ($null -ne $ka) {
        $app = $true
        if (Has-Val $ka 'FriendlyAppName') { $friendly = $true } else { $bad += 'Applications FriendlyAppName missing' }
        $ka.Close()
        $kac = Open-K ("$NetRoot\Applications\NkartImageEditor.exe\shell\open\command")
        $acmd = Def-Val $kac
        if ($null -eq $acmd) { $bad += 'Applications command value missing' }
        elseif ($acmd -notlike '*NkartImageEditor.exe*" "%1"') { $bad += "Applications command unexpected '$acmd'" }
        if ($null -ne $kac) { $kac.Close() }
        $ks = Open-K ("$NetRoot\Applications\NkartImageEditor.exe\SupportedTypes")
        foreach ($e in $exts) { if (Has-Val $ks ".$e") { $st += $e } }
        if ($null -ne $ks) { $ks.Close() }
    }
    return [pscustomobject]@{ ProgID = $prog; OWP = $owp; ST = $st; App = $app; Friendly = $friendly; Bad = $bad; ProgIDAll = $progAll; ExtKeys = $extKeys }
}

function Fmt($arr) { if ($arr.Count -eq 0) { return '(none)' }; return (($arr | Sort-Object) -join ',') }

# unins000.exe spawns an _iu*.tmp child that does the real registry cleanup, and the
# parent exits first. While that child is alive it holds write handles on the smoke
# root, so deleting the root is refused and the next combo reads leftover bare .ext
# keys (the real cause of the B/D failures in the v4 run). Wait only, never kill.
function Wait-UninstallerIdle([int]$TimeoutMs) {
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    while ($sw.ElapsedMilliseconds -lt $TimeoutMs) {
        $p = @(Get-Process -ErrorAction SilentlyContinue |
            Where-Object { $_.ProcessName -like 'unins*' -or $_.ProcessName -like '_iu*' -or $_.ProcessName -eq 'reg' })
        if ($p.Count -eq 0) { return [int]$sw.ElapsedMilliseconds }
        Start-Sleep -Milliseconds 400
    }
    return -1
}

# Delete the smoke root through .NET and verify it; a failure must be reported, never swallowed.
function Reset-SmokeRoot {
    param([string]$Tag)
    $cu = [Microsoft.Win32.Registry]::CurrentUser
    $probe = $cu.OpenSubKey($smokeNetRoot, $false)
    if ($null -eq $probe) { Say ("{0} smoke root already absent" -f $Tag); return $true }
    $probe.Close()
    $err = $null
    try { $cu.DeleteSubKeyTree($smokeNetRoot) } catch { $err = $_.Exception.Message }
    $probe2 = $cu.OpenSubKey($smokeNetRoot, $false)
    $gone = ($null -eq $probe2)
    if ($null -ne $probe2) { $probe2.Close() }
    if (-not $gone) { $gone = -not (Test-Path $smokeRegPs) }
    Say ("{0} smoke root reset gone={1} err={2}" -f $Tag, $gone, $(if ($err) { $err } else { '(none)' }))
    return $gone
}
function LogTail([string]$log, [int]$n) {
    if (Test-Path $log) { return ((Get-Content -LiteralPath $log -Tail $n) -join ' | ') }
    return '(no log)'
}
function LogErrors([string]$log) {
    if (-not (Test-Path $log)) { return '(no log)' }
    $m = Select-String -LiteralPath $log -Pattern 'Error \d|failed; code|denied|canceled|access is denied'
    if (-not $m) { return '(none)' }
    return (($m | Select-Object -First 8 | ForEach-Object { $_.Line.Trim() }) -join ' | ')
}

Say '--- compile smoke installer from patched installer.iss ---'
& $iscc "/DSourceDir=$srcDir" '/DAppId={{5A0B1C2D-3E4F-4A5B-8C9D-0E1F2A3B4C5D}' "/DClassesRoot=$smokeNetRoot" /DSmokeNoIcons "/O$smoke" /FNkartSetup_smoke $iss | Out-Null
$isccExit = $LASTEXITCODE
$srcExe = Join-Path $smoke 'NkartSetup_smoke.exe'
Say ("ISCC_EXIT={0} exeExists={1} bytes={2}" -f $isccExit, (Test-Path $srcExe), $(if (Test-Path $srcExe) { (Get-Item $srcExe).Length } else { 0 }))
if ($isccExit -ne 0 -or -not (Test-Path $srcExe)) { Say 'SMOKE_RESULT=COMPILE_FAIL'; [System.IO.File]::WriteAllLines((Join-Path $smoke 'smoke_result4.txt'), $lines, (New-Object System.Text.UTF8Encoding($false))); exit 2 }

$outside = Join-Path $env:TEMP 'nk_w134_smoke'
if (-not [System.IO.Directory]::Exists($outside)) { [void][System.IO.Directory]::CreateDirectory($outside) }
$exe = Join-Path $outside 'NkartSetup_smoke.exe'
Copy-Item -LiteralPath $srcExe -Destination $exe -Force

[void](Reset-SmokeRoot 'PRE ')

$realBefore = Get-State -NetRoot $realNetRoot -AppDir $realDir -ScanAll $false
$realUninstBefore = Test-Path (Join-Path $uninstKey $realAppId)
Say ("PRE  real ProgID={0} OWP={1} ST={2} App={3} uninstallEntry={4} dataProblems={5}" -f $realBefore.ProgID.Count, $realBefore.OWP.Count, $realBefore.ST.Count, $realBefore.App, $realUninstBefore, $realBefore.Bad.Count)
if ($realBefore.Bad.Count -gt 0) { Say ("PRE  real dataProblems sample: {0}" -f (($realBefore.Bad | Select-Object -First 3) -join ' | ')) }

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
    $log = Join-Path $smoke ("install4_" + $name + ".log")
    if (Test-Path $dir) { Remove-Item $dir -Recurse -Force }
    if (Test-Path $log) { Remove-Item $log -Force }
    # Reset the smoke root before every combo: the uninstaller leaves bare .ext keys
    # (shared shell keys, deliberately not deleted) which would pollute allExtKeys;
    # after the reset allExtKeys must equal the expected set exactly.
    $idle = Wait-UninstallerIdle 30000
    Say ("[{0}] pre-clean: uninstaller idle after {1} ms" -f $name, $idle)
    if (-not (Reset-SmokeRoot ("[{0}] pre-clean:" -f $name))) { $allOk = $false }
    $argStr = '/SP- /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /NOICONS /DIR="{0}" /TASKS="{1}" /LOG="{2}"' -f $dir, $c.Tasks, $log
    $r = Invoke-Setup -File $exe -ArgLine $argStr -TimeoutMs 240000
    $st = Get-State -NetRoot $smokeNetRoot -AppDir $dir -ScanAll $true
    $exp = @($c.Expect | Sort-Object)
    $okProg = ((Fmt $st.ProgID) -eq (Fmt $exp))
    $okOwp = ((Fmt $st.OWP) -eq (Fmt $exp))
    $okSt = ((Fmt $st.ST) -eq (Fmt $exp))
    $okApp = if ($exp.Count -eq 0) { -not $st.App } else { $st.App -and $st.Friendly }
    $okAll = ((Fmt $st.ProgIDAll) -eq (Fmt $exp)) -and ((Fmt $st.ExtKeys) -eq (Fmt $exp))
    $okData = ($st.Bad.Count -eq 0)
    $ok = ($r.Exit -eq 0) -and $okProg -and $okOwp -and $okSt -and $okApp -and $okAll -and $okData
    if (-not $ok) { $allOk = $false }
    Say ("[{0}] tasks='{1}' installExit={2} done={3} ms={4} expect={5}" -f $name, $c.Tasks, $r.Exit, $r.Done, $r.Ms, (Fmt $exp))
    Say ("[{0}]   ProgID={1} OWP={2} SupportedTypes={3} App={4} Friendly={5}" -f $name, (Fmt $st.ProgID), (Fmt $st.OWP), (Fmt $st.ST), $st.App, $st.Friendly)
    Say ("[{0}]   allProgIDKeys={1} allExtKeys={2} dataProblems={3} -> {4}" -f $name, (Fmt $st.ProgIDAll), (Fmt $st.ExtKeys), $st.Bad.Count, $(if ($ok) { 'PASS' } else { 'FAIL' }))
    if ($st.Bad.Count -gt 0) { Say ("[{0}]   DATA: {1}" -f $name, (($st.Bad | Select-Object -First 6) -join ' | ')) }
    if (-not $ok) { Say ("[{0}]   LOGERR: {1}" -f $name, (LogErrors $log)); Say ("[{0}]   LOGTAIL: {1}" -f $name, (LogTail $log 10)) }

    $unins = Join-Path $dir 'unins000.exe'
    $unExit = -1; $unDone = $false; $unMs = 0
    if (Test-Path $unins) {
        $u = Invoke-Setup -File $unins -ArgLine '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -TimeoutMs 240000
        $unExit = $u.Exit; $unDone = $u.Done; $unMs = $u.Ms
    }
    $afterIdle = Wait-UninstallerIdle 30000
    $after = Get-State -NetRoot $smokeNetRoot -AppDir $dir -ScanAll $true
    $clean = ($after.ProgIDAll.Count -eq 0 -and $after.OWP.Count -eq 0 -and $after.ST.Count -eq 0 -and -not $after.App -and $after.Bad.Count -eq 0)
    $uninstEntryGone = -not (Test-Path (Join-Path $uninstKey $smokeAppId))
    $dirLeft = Test-Path $dir
    if (-not ($clean -and $uninstEntryGone)) { $allOk = $false }
    Say ("[{0}]   uninstallExit={1} done={2} ms={3} idleWait={4} smokeKeysClean={5} uninstallEntryGone={6} dirLeft={7} -> {8}" -f $name, $unExit, $unDone, $unMs, $afterIdle, $clean, $uninstEntryGone, $dirLeft, $(if ($clean -and $uninstEntryGone) { 'PASS' } else { 'FAIL' }))
    if (-not ($clean -and $uninstEntryGone)) { Say ("[{0}]   AFTER allProgIDKeys={1} OWP={2} ST={3} App={4} bad={5}" -f $name, (Fmt $after.ProgIDAll), (Fmt $after.OWP), (Fmt $after.ST), $after.App, (Fmt $after.Bad)) }
    if ($dirLeft) { Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue }
}

$realAfter = Get-State -NetRoot $realNetRoot -AppDir $realDir -ScanAll $false
$realUninstAfter = Test-Path (Join-Path $uninstKey $realAppId)
$realSame = ((Fmt $realBefore.ProgID) -eq (Fmt $realAfter.ProgID)) -and
            ((Fmt $realBefore.OWP) -eq (Fmt $realAfter.OWP)) -and
            ((Fmt $realBefore.ST) -eq (Fmt $realAfter.ST)) -and
            ($realBefore.App -eq $realAfter.App) -and
            ($realUninstBefore -eq $realUninstAfter)
if (-not $realSame) { $allOk = $false }
Say ("POST real ProgID={0} OWP={1} ST={2} App={3} uninstallEntry={4} unchanged={5}" -f $realAfter.ProgID.Count, $realAfter.OWP.Count, $realAfter.ST.Count, $realAfter.App, $realUninstAfter, $realSame)

[void](Wait-UninstallerIdle 30000)
[void](Reset-SmokeRoot 'CLEANUP')
if (Test-Path $outside) { Remove-Item $outside -Recurse -Force -ErrorAction SilentlyContinue; Say ("CLEANUP removed {0} (exists now={1})" -f $outside, (Test-Path $outside)) }
Say ("SMOKE_RESULT={0}" -f $(if ($allOk) { 'ALL_PASS' } else { 'HAS_FAIL' }))
[System.IO.File]::WriteAllLines((Join-Path $smoke 'smoke_result4.txt'), $lines, (New-Object System.Text.UTF8Encoding($false)))
