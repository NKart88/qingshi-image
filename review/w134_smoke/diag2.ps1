# W134 rev5 - 诊断 2：定位 Inno 安装器在本会话 exit=1 / 挂起的真正原因
# 规则：每一步先写进度文件再执行；禁用 Get-WinEvent / Get-Mp*；用 .NET Process（CreateProcess）而非 Start-Process
$ErrorActionPreference = 'Continue'
$smoke = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\review\w134_smoke'
$prog  = "$smoke\diag2_progress.txt"
if (Test-Path $prog) { Remove-Item $prog -Force }
function Log($s) {
    $line = "{0} {1}" -f (Get-Date -Format 'HH:mm:ss.fff'), $s
    try { [System.IO.File]::AppendAllText($prog, "$line`r`n") } catch {}
    Write-Output $line
}

Log 'A start'

# ---- 环境事实
Log ("ARCH=$env:PROCESSOR_ARCHITECTURE ARCH64=$env:PROCESSOR_ARCHITEW6432 Is64BitOS=$([Environment]::Is64BitOperatingSystem) Is64BitProc=$([Environment]::Is64BitProcess)")
try {
    $os = Get-CimInstance Win32_OperatingSystem
    Log ("OS=$($os.Caption) ver=$($os.Version) build=$($os.BuildNumber) arch=$($os.OSArchitecture)")
} catch { Log "OS query failed: $($_.Exception.Message)" }
try {
    $drv = Get-PSDrive C
    Log ("C_FREE_GB=$([math]::Round($drv.Free / 1GB, 2)) C_USED_GB=$([math]::Round($drv.Used / 1GB, 2))")
} catch { Log "drive query failed: $($_.Exception.Message)" }
Log ("TEMP=$env:TEMP")

# ---- 安装器清单（requestedExecutionLevel）
$smokeExe = "$smoke\NkartSetup_smoke.exe"
$probeExe = "$smoke\tasks_expr_test_V.exe"
foreach ($f in @($smokeExe, $probeExe)) {
    try {
        $fs = [System.IO.File]::OpenRead($f)
        $buf = New-Object byte[] 1048576
        $prev = ''
        $found = ''
        while (($n = $fs.Read($buf, 0, $buf.Length)) -gt 0) {
            $s = $prev + [System.Text.Encoding]::ASCII.GetString($buf, 0, $n)
            $m = [regex]::Match($s, '<requestedExecutionLevel[^>]*>')
            if ($m.Success) { $found = $m.Value; break }
            $prev = $s.Substring([Math]::Max(0, $s.Length - 128))
        }
        $fs.Close()
        Log ("MANIFEST $(Split-Path $f -Leaf) :: $found")
    } catch { Log "manifest scan failed for $f : $($_.Exception.Message)" }
}
Log 'B after manifest'

# ---- 卸载键枚举耗时
$sw = [System.Diagnostics.Stopwatch]::StartNew()
try {
    $before = @(Get-ChildItem 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall' -ErrorAction SilentlyContinue | Select-Object -ExpandProperty PSChildName)
    Log ("C uninstall-key enum ok count=$($before.Count) ms=$($sw.ElapsedMilliseconds)")
} catch { Log "C uninstall-key enum failed: $($_.Exception.Message)" }
Log 'C2 after uninstall enum'

# ---- 清掉残留进程（上一轮诊断可能留下 UAC consent / is-*.tmp）
try {
    $procs = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(consent|NkartSetup_smoke|tasks_expr_test.*)\.exe$' -or $_.ExecutablePath -like "$env:TEMP\is-*" })
    foreach ($p in $procs) {
        Log ("KILL leftover pid=$($p.ProcessId) name=$($p.Name) path=$($p.ExecutablePath)")
        try { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue } catch {}
    }
    Log ("D leftovers=$($procs.Count)")
} catch { Log "D process query failed: $($_.Exception.Message)" }
Log 'D2 after cleanup'

# ---- 窗口枚举器
$cs = @'
using System;
using System.Text;
using System.Collections.Generic;
using System.Runtime.InteropServices;

public class WinEnum2 {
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
try { Add-Type -TypeDefinition $cs -ErrorAction Stop; Log 'E WinEnum2 loaded' } catch { Log "E Add-Type failed: $($_.Exception.Message)" }

function Dump-Windows($tag) {
    try {
        $all = [WinEnum2]::Dump()
        Log "$tag visible windows total=$($all.Count)"
        foreach ($w in $all) {
            if ($w -match '#32770|安装|Setup|Inno|Nkart|错误|警告|Windows protected|程序|兼容') { Log "$tag WIN $w" }
        }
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

function Launch($exe, $argStr, $waitMs, $tag) {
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
        return $p
    } catch {
        Log "$tag START FAILED: $($_.Exception.GetType().Name) :: $($_.Exception.Message)"
        return $null
    }
}

# ---- F：静默（CreateProcess 路径），确认是否仍然 exit=1
$dirF = "$smoke\diag2_silent_dir"
$logF = "$smoke\diag2_silent.log"
foreach ($x in @($dirF, $logF)) { if (Test-Path $x) { Remove-Item $x -Recurse -Force } }
Log ("F temp is-*.tmp before: " + (@(Get-ChildItem $env:TEMP -Directory -Filter 'is-*.tmp' -ErrorAction SilentlyContinue).Count))
[void](Launch $smokeExe ('/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="' + $dirF + '" /LOG="' + $logF + '"') 25000 'F_SILENT')
Log ("F after silent: log=$(Test-Path $logF) dir=$(Test-Path $dirF) tempIsTmp=" + (@(Get-ChildItem $env:TEMP -Directory -Filter 'is-*.tmp' -ErrorAction SilentlyContinue).Count))
if (Test-Path $logF) { Log ("F LOGTAIL: " + ((Get-Content $logF -Tail 10) -join ' | ')) }
Log 'F2 done'

# ---- G：GUI 模式（不静默、不抑制消息框），抓窗口文字
$dirG = "$smoke\diag2_gui_dir"
$logG = "$smoke\diag2_gui.log"
foreach ($x in @($dirG, $logG)) { if (Test-Path $x) { Remove-Item $x -Recurse -Force } }
Log 'G launching GUI mode'
try {
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $smokeExe
    $psi.Arguments = '/DIR="' + $dirG + '" /LOG="' + $logG + '" /NOICONS'
    $psi.UseShellExecute = $false
    $p = [System.Diagnostics.Process]::Start($psi)
    Log "G started pid=$($p.Id)"
    Start-Sleep -Seconds 7
    Log ("G alive=$(-not $p.HasExited) exit=$(if ($p.HasExited) { $p.ExitCode } else { 'n/a' }) log=$(Test-Path $logG) dir=$(Test-Path $dirG)")
    foreach ($q in (Proc-Tree $p.Id)) { Log ("G TREE pid=$($q.ProcessId) ppid=$($q.ParentProcessId) name=$($q.Name) path=$($q.ExecutablePath)") }
    Dump-Windows 'G'
    Log ("G temp is-*.tmp: " + ((@(Get-ChildItem $env:TEMP -Directory -Filter 'is-*.tmp' -ErrorAction SilentlyContinue) | Sort-Object LastWriteTime -Descending | Select-Object -First 3 | ForEach-Object { "$($_.Name)@$($_.LastWriteTime.ToString('HH:mm:ss'))" }) -join ', '))
    if (Test-Path $logG) { Log ("G LOGTAIL: " + ((Get-Content $logG -Tail 10) -join ' | ')) }
    foreach ($q in (Proc-Tree $p.Id)) { try { Stop-Process -Id $q.ProcessId -Force -ErrorAction SilentlyContinue } catch {} }
    Log 'G killed tree'
} catch { Log "G START FAILED: $($_.Exception.GetType().Name) :: $($_.Exception.Message)" }

# ---- H：清理 + 真实安装未被碰
foreach ($x in @($dirF, $dirG)) { if (Test-Path $x) { Remove-Item $x -Recurse -Force -ErrorAction SilentlyContinue } }
if (Test-Path 'HKCU:\Software\ClassesSmokeW134') { Remove-Item 'HKCU:\Software\ClassesSmokeW134' -Recurse -Force -ErrorAction SilentlyContinue }
$realExe = 'C:\Users\82389\AppData\Local\Programs\NkartImageEditor\NkartImageEditor.exe'
if (Test-Path $realExe) { $ri = Get-Item $realExe; Log ("H REAL_EXE len=$($ri.Length) mtime=$($ri.LastWriteTime)") }
$realKeys = @(Get-ChildItem 'HKCU:\Software\Classes' -ErrorAction SilentlyContinue | Where-Object { $_.PSChildName -match '^NkartImageEditor\.' }).Count
Log "H real ProgID keys=$realKeys"
Log 'DIAG2_DONE'
