# W107 冒烟 C v2：看图窗点「批量处理…」→ 批量主窗出现。
# - 只管理本脚本启动的实例（按 PID 枚举窗口/清理），不碰用户安装目录进程。
# - 不用 Root.FindAll（曾挂起）：窗口按 PID EnumWindows 定位，UIA 只 FromHandle 本窗查询。
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
public static class WEnum {
    public delegate bool EnumProc(IntPtr h, IntPtr l);
    [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb, IntPtr l);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowTextW(IntPtr h, StringBuilder s, int n);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    public static List<KeyValuePair<IntPtr, string>> Visible(uint targetPid) {
        var res = new List<KeyValuePair<IntPtr, string>>();
        EnumWindows((h, l) => {
            uint pid; GetWindowThreadProcessId(h, out pid);
            if (pid == targetPid && IsWindowVisible(h)) {
                var sb = new StringBuilder(512); GetWindowTextW(h, sb, 512);
                res.Add(new KeyValuePair<IntPtr, string>(h, sb.ToString()));
            }
            return true;
        }, IntPtr.Zero);
        return res;
    }
}
'@

function Log($m) { [Console]::Out.WriteLine($m); [Console]::Out.Flush() }

$exe = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\dist\NkartImageEditor\NkartImageEditor.exe'
$mainName = 'Nkart 图片批量处理器'
$failed = $true
$p = $null
try {
    $p = Start-Process $exe -PassThru
    Log "launched pid=$($p.Id)"

    # 1) 等看图窗
    $viewerHwnd = [IntPtr]::Zero
    $deadline = (Get-Date).AddSeconds(90)
    while ((Get-Date) -lt $deadline) {
        foreach ($kv in [WEnum]::Visible([uint32]$p.Id)) {
            if ($kv.Value -like '*看图*') { $viewerHwnd = $kv.Key; break }
        }
        if ($viewerHwnd -ne [IntPtr]::Zero) { break }
        Start-Sleep -Milliseconds 500
    }
    if ($viewerHwnd -eq [IntPtr]::Zero) { Log 'C_FAIL: 看图窗未出现(90s)'; exit 1 }
    Log "viewer hwnd=$($viewerHwnd)"

    # 2) UIA 局部查「批量处理…」按钮
    $el = [System.Windows.Automation.AutomationElement]::FromHandle($viewerHwnd)
    Log "el = $($el.Current.Name)"
    $nc = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::NameProperty, '批量处理…')
    $btn = $null
    try { $btn = $el.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $nc) }
    catch { Log "FindFirst error: $($_.Exception.Message)" }
    if (-not $btn) {
        $bc = New-Object System.Windows.Automation.PropertyCondition(
            [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
            [System.Windows.Automation.ControlType]::Button)
        $btns = $el.FindAll([System.Windows.Automation.TreeScope]::Descendants, $bc)
        Log 'viewer buttons:'
        foreach ($b in $btns) { Log "  - [$($b.Current.Name)]" }
        Log 'C_FAIL: 未找到批量处理按钮'
        exit 1
    }
    Log "button = [$($btn.Current.Name)]"

    # 3) Invoke
    $pat = $btn.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
    $pat.Invoke()
    Log 'invoked'

    # 4) 等批量主窗（同 PID、非看图窗、标题含产品名）
    $mainHwnd = [IntPtr]::Zero
    $deadline = (Get-Date).AddSeconds(20)
    while ((Get-Date) -lt $deadline) {
        foreach ($kv in [WEnum]::Visible([uint32]$p.Id)) {
            if ($kv.Key -ne $viewerHwnd -and $kv.Value -like "*$mainName*" -and $kv.Value -notlike '*看图*') {
                $mainHwnd = $kv.Key; break
            }
        }
        if ($mainHwnd -ne [IntPtr]::Zero) { break }
        Start-Sleep -Milliseconds 500
    }
    if ($mainHwnd -ne [IntPtr]::Zero) {
        Log "main hwnd=$($mainHwnd)"
        Log 'W107_SMOKE_C PASS'
        $failed = $false
        exit 0
    }
    Log 'C_FAIL: 批量主窗未出现(20s)'
    foreach ($kv in [WEnum]::Visible([uint32]$p.Id)) { Log "  win: [$($kv.Value)]" }
    exit 1
}
finally {
    if ($p) {
        try {
            foreach ($kv in [WEnum]::Visible([uint32]$p.Id)) {
                $ae = [System.Windows.Automation.AutomationElement]::FromHandle($kv.Key)
                $cp = $ae.GetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern)
                $cp.Close()
            }
        } catch { Log "close pattern: $($_.Exception.Message)" }
        Start-Sleep -Seconds 2
        if (-not $p.HasExited) { try { $p.CloseMainWindow() | Out-Null } catch {} ; Start-Sleep -Seconds 2 }
        if (-not $p.HasExited) { taskkill /PID $p.Id /F 2>$null | Out-Null }
        Log "cleanup pid=$($p.Id) exited=$($p.HasExited)"
    }
}
