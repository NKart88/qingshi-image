# W134 rev5 - diag3: control experiment (minimal Inno installer) + policy/integrity/event-log facts
# ASCII only on purpose (Windows PowerShell 5.1 reads BOM-less files as ANSI).
$ErrorActionPreference = 'Continue'
$smoke = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\review\w134_smoke'
$prog  = "$smoke\diag3_progress.txt"
if (Test-Path $prog) { Remove-Item $prog -Force }
function Log($s) {
    $line = "{0} {1}" -f (Get-Date -Format 'HH:mm:ss.fff'), $s
    try { [System.IO.File]::AppendAllText($prog, "$line`r`n") } catch {}
    try { [Console]::WriteLine($line) } catch {}
}

Log 'A start'

# ---- A1: Smart App Control / SmartScreen / Defender policy state
foreach ($k in @(
    'HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy',
    'HKLM:\SOFTWARE\Microsoft\Windows Defender\SmartScreen',
    'HKLM:\SOFTWARE\Policies\Microsoft\Windows Defender\SmartScreen',
    'HKLM:\SOFTWARE\Microsoft\Windows Defender\Windows Defender Exploit Guard\NetworkProtection',
    'HKLM:\SOFTWARE\Microsoft\Windows Defender\Real-Time Protection'
)) {
    if (Test-Path $k) {
        $p = Get-ItemProperty $k
        $names = $p.PSObject.Properties | Where-Object { $_.Name -notmatch '^PS' } | ForEach-Object { "$($_.Name)=$($_.Value)" }
        Log "KEY $k :: $($names -join '; ')"
    } else {
        Log "KEY $k :: absent"
    }
}

# ---- A2: CI / code integrity config
try {
    $ci = Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\CI\Config' -ErrorAction SilentlyContinue
    if ($ci) {
        $names = $ci.PSObject.Properties | Where-Object { $_.Name -notmatch '^PS' } | ForEach-Object { "$($_.Name)=$($_.Value)" }
        Log "KEY CI\Config :: $($names -join '; ')"
    } else { Log 'KEY CI\Config :: absent' }
} catch { Log "CI\Config read failed: $($_.Exception.Message)" }

# ---- B: installer integrity (Inno signature near EOF)
$smokeExe = "$smoke\NkartSetup_smoke.exe"
$probeExe = "$smoke\tasks_expr_test_V.exe"
foreach ($f in @($smokeExe, $probeExe)) {
    try {
        $len = (Get-Item $f).Length
        $tail = [Math]::Min(2097152, $len)
        $fs = [System.IO.File]::OpenRead($f)
        [void]$fs.Seek($len - $tail, [System.IO.SeekOrigin]::Begin)
        $buf = New-Object byte[] $tail
        $read = $fs.Read($buf, 0, $tail)
        $fs.Close()
        $s = [System.Text.Encoding]::ASCII.GetString($buf, 0, $read)
        $m = [regex]::Match($s, 'Inno Setup Setup Data \([0-9.]+\)')
        $m2 = [regex]::Match($s, 'Inno Setup Messages \([0-9.]+\)')
        Log ("SIG $(Split-Path $f -Leaf) len=$len tail=$tail setupData='$($m.Value)' messages='$($m2.Value)'")
    } catch { Log "SIG scan failed for $f : $($_.Exception.Message)" }
}

# ---- helpers
$cs = @'
using System;
using System.Text;
using System.Collections.Generic;
using System.Runtime.InteropServices;

public class WinEnum3 {
    public delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc lpEnumFunc, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr hWndParent, EnumProc lpEnumFunc, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder sb, int max);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetClassName(IntPtr hWnd, StringBuilder sb, int max);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);

    public static List<string> Dump() {
        var res = new List<string>();
        EnumWindows(delegate(IntPtr h, IntPtr l) {
            if (!IsWindowVisible(h)) return true;
            var sb = new StringBuilder(512); GetWindowText(h, sb, 512);
            uint pid; GetWindowThreadProcessId(h, out pid);
            var cls = new StringBuilder(128); GetClassName(h, cls, 128);
            var texts = new List<string>();
            EnumChildWindows(h, delegate(IntPtr ch, IntPtr l2) {
                var s2 = new StringBuilder(512); GetWindowText(ch, s2, 512);
                if (s2.Length > 0) texts.Add(s2.ToString());
                return true;
            }, IntPtr.Zero);
            res.Add(string.Format("PID={0} CLASS={1} TITLE='{2}' CHILD=[{3}]", pid, cls, sb, string.Join(" || ", texts.ToArray())));
            return true;
        }, IntPtr.Zero);
        return res;
    }
}
'@
try { Add-Type -TypeDefinition $cs -ErrorAction Stop; Log 'B2 WinEnum3 loaded' } catch { Log "B2 Add-Type failed: $($_.Exception.Message)" }

function Dump-Windows($tag) {
    try {
        $all = [WinEnum3]::Dump()
        Log "$tag visible windows total=$($all.Count)"
        foreach ($w in $all) { Log "$tag WIN $w" }
    } catch { Log "$tag window dump failed: $($_.Exception.Message)" }
}

function Proc-Tree($rootPid) {
    $all = @(Get-CimInstance Win32_Process | Select-Object ProcessId, ParentProcessId, Name, ExecutablePath, CommandLine)
    $ids = New-Object System.Collections.Generic.HashSet[int]
    [void]$ids.Add([int]$rootPid)
    $changed = $true
    while ($changed) {
        $changed = $false
        foreach ($p in $all) {
            if ($ids.Contains([int]$p.ParentProcessId) -and -not $ids.Contains([int]$p.ProcessId)) { [void]$ids.Add([int]$p.ProcessId); $changed = $true }
        }
    }
    return @($all | Where-Object { $ids.Contains([int]$_.ProcessId) })
}

function Run-Exe($exe, $argStr, $waitMs, $tag) {
    Log "$tag launching: $exe $argStr"
    try {
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = $exe
        $psi.Arguments = $argStr
        $psi.UseShellExecute = $false
        $psi.RedirectStandardOutput = $true
        $psi.RedirectStandardError = $true
        $psi.CreateNoWindow = $true
        $p = [System.Diagnostics.Process]::Start($psi)
        $done = $p.WaitForExit($waitMs)
        $out = ''
        $err = ''
        try { $out = $p.StandardOutput.ReadToEnd() } catch {}
        try { $err = $p.StandardError.ReadToEnd() } catch {}
        Log ("$tag done=$done exit=$(if ($done) { $p.ExitCode } else { 'n/a' }) stdout='$($out -replace '\s+', ' ')' stderr='$($err -replace '\s+', ' ')'")
        if (-not $done) {
            foreach ($q in (Proc-Tree $p.Id)) { Log ("$tag TREE pid=$($q.ProcessId) name=$($q.Name) path=$($q.ExecutablePath)"); try { Stop-Process -Id $q.ProcessId -Force -ErrorAction SilentlyContinue } catch {} }
        }
    } catch {
        Log "$tag START FAILED: $($_.Exception.GetType().Name) :: $($_.Exception.Message)"
    }
}

# ---- C: minimal Inno installer, silent
$dirC = "$smoke\diag3_probe_dir"
$logC = "$smoke\diag3_probe.log"
foreach ($x in @($dirC, $logC)) { if (Test-Path $x) { Remove-Item $x -Recurse -Force } }
Run-Exe $probeExe ('/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /NOICONS /DIR="' + $dirC + '" /LOG="' + $logC + '"') 25000 'C_PROBE_SILENT'
Log ("C after: log=$(Test-Path $logC) dir=$(Test-Path $dirC) reg=$(Test-Path 'HKCU:\Software\TasksExprTest')")
if (Test-Path $logC) { Log ("C LOGTAIL: " + ((Get-Content $logC -Tail 12) -join ' | ')) }
Log ("C temp is-*.tmp: " + ((@(Get-ChildItem $env:TEMP -Directory -Filter 'is-*.tmp' -ErrorAction SilentlyContinue) | Sort-Object LastWriteTime -Descending | Select-Object -First 3 | ForEach-Object { "$($_.Name)@$($_.LastWriteTime.ToString('HH:mm:ss'))" }) -join ', '))

# ---- D: minimal Inno installer, GUI mode
$dirD = "$smoke\diag3_probe_gui_dir"
$logD = "$smoke\diag3_probe_gui.log"
foreach ($x in @($dirD, $logD)) { if (Test-Path $x) { Remove-Item $x -Recurse -Force } }
Log 'D launching probe GUI mode'
try {
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $probeExe
    $psi.Arguments = '/NOICONS /DIR="' + $dirD + '" /LOG="' + $logD + '"'
    $psi.UseShellExecute = $false
    $p = [System.Diagnostics.Process]::Start($psi)
    Log "D started pid=$($p.Id)"
    Start-Sleep -Seconds 6
    Log ("D alive=$(-not $p.HasExited) exit=$(if ($p.HasExited) { $p.ExitCode } else { 'n/a' }) log=$(Test-Path $logD) dir=$(Test-Path $dirD)")
    foreach ($q in (Proc-Tree $p.Id)) { Log ("D TREE pid=$($q.ProcessId) ppid=$($q.ParentProcessId) name=$($q.Name) path=$($q.ExecutablePath)") }
    Dump-Windows 'D'
    if (Test-Path $logD) { Log ("D LOGTAIL: " + ((Get-Content $logD -Tail 12) -join ' | ')) }
    foreach ($q in (Proc-Tree $p.Id)) { try { Stop-Process -Id $q.ProcessId -Force -ErrorAction SilentlyContinue } catch {} }
    Log 'D killed tree'
} catch { Log "D START FAILED: $($_.Exception.GetType().Name) :: $($_.Exception.Message)" }

# ---- E: event log via wevtutil (bounded)
function Run-Wevtutil($logName, $count, $tag) {
    $outFile = "$smoke\wevt_$tag.txt"
    try {
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = 'wevtutil.exe'
        $psi.Arguments = "qe `"$logName`" /c:$count /rd:true /f:text"
        $psi.UseShellExecute = $false
        $psi.RedirectStandardOutput = $true
        $psi.RedirectStandardError = $true
        $psi.CreateNoWindow = $true
        $p = [System.Diagnostics.Process]::Start($psi)
        $done = $p.WaitForExit(20000)
        if ($done) {
            $txt = $p.StandardOutput.ReadToEnd()
            $err = $p.StandardError.ReadToEnd()
            [System.IO.File]::WriteAllText($outFile, $txt)
            Log "$tag wevtutil done exit=$($p.ExitCode) chars=$($txt.Length) err='$($err -replace '\s+', ' ')'"
            $hits = @($txt -split "`r?`n" | Where-Object { $_ -match 'Nkart|Inno|tasks_expr|Setup|Application Error|Faulting|blocked|Blocked' })
            foreach ($h in ($hits | Select-Object -First 25)) { Log "$tag HIT $h" }
        } else {
            Log "$tag wevtutil TIMEOUT (killed)"
            try { $p.Kill() } catch {}
        }
    } catch { Log "$tag wevtutil failed: $($_.Exception.Message)" }
}
Run-Wevtutil 'Application' 40 'E_APP'
Run-Wevtutil 'Microsoft-Windows-Windows Defender/Operational' 20 'E_DEF'
Run-Wevtutil 'Microsoft-Windows-AppLocker/EXE and DLL' 20 'E_APPLOCKER'

# ---- F: cleanup
if (Test-Path 'HKCU:\Software\TasksExprTest') { Log 'F removing HKCU\Software\TasksExprTest'; Remove-Item 'HKCU:\Software\TasksExprTest' -Recurse -Force -ErrorAction SilentlyContinue }
$un = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{AAAAAAAA-0000-0000-0000-000000000001}_is1'
if (Test-Path $un) { Log 'F removing fake uninstall entry'; Remove-Item $un -Recurse -Force -ErrorAction SilentlyContinue }
foreach ($x in @($dirC, $dirD)) { if (Test-Path $x) { Remove-Item $x -Recurse -Force -ErrorAction SilentlyContinue } }
$realExe = 'C:\Users\82389\AppData\Local\Programs\NkartImageEditor\NkartImageEditor.exe'
if (Test-Path $realExe) { $ri = Get-Item $realExe; Log ("F REAL_EXE len=$($ri.Length) mtime=$($ri.LastWriteTime)") }
$realKeys = @(Get-ChildItem 'HKCU:\Software\Classes' -ErrorAction SilentlyContinue | Where-Object { $_.PSChildName -match '^NkartImageEditor\.' }).Count
Log "F real ProgID keys=$realKeys"
Log 'DIAG3_DONE'
