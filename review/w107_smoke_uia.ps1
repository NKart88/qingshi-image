# W107 冒烟 C：看图窗点「批量处理…」→ 批量主窗出现。
# 只管理本脚本启动的实例（按 PID），不碰用户安装目录进程。
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes

$exe = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\dist\NkartImageEditor\NkartImageEditor.exe'
$mainName = 'Nkart 图片批量处理器'

function Find-WinByPid($pid_, $nameContains, $timeoutS) {
    $root = [System.Windows.Automation.AutomationElement]::RootElement
    $pc = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::ProcessIdProperty, $pid_)
    $deadline = (Get-Date).AddSeconds($timeoutS)
    while ((Get-Date) -lt $deadline) {
        $wins = $root.FindAll([System.Windows.Automation.TreeScope]::Children, $pc)
        foreach ($w in $wins) {
            if (-not $nameContains -or $w.Current.Name -like "*$nameContains*") { return $w }
        }
        Start-Sleep -Milliseconds 500
    }
    return $null
}

$p = Start-Process $exe -PassThru
try {
    $viewer = Find-WinByPid $p.Id '看图' 90
    if (-not $viewer) { Write-Host 'C_FAIL: 看图窗未出现'; exit 1 }
    Write-Host "viewer = [$($viewer.Current.Name)]"

    # 找「批量处理…」按钮（名称包含匹配，容忍省略号字符差异）
    $nc = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::NameProperty, '批量处理',
        [System.Windows.Automation.PropertyConditionFlags]::Contains)
    $btn = $viewer.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $nc)
    if (-not $btn) {
        # 枚举按钮辅助定位
        $bc = New-Object System.Windows.Automation.PropertyCondition(
            [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
            [System.Windows.Automation.ControlType]::Button)
        $btns = $viewer.FindAll([System.Windows.Automation.TreeScope]::Descendants, $bc)
        Write-Host 'viewer buttons:'
        foreach ($b in $btns) { Write-Host "  - [$($b.Current.Name)]" }
        Write-Host 'C_FAIL: 未找到批量处理按钮'
        exit 1
    }
    Write-Host "button = [$($btn.Current.Name)] type=$($btn.Current.ControlType.ProgrammaticName)"
    $pat = $btn.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
    $pat.Invoke()
    Write-Host 'invoked'

    $main = Find-WinByPid $p.Id $mainName 20
    if ($main -and $main.Current.Name -like "*$mainName*") {
        Write-Host "main = [$($main.Current.Name)]"
        Write-Host 'W107_SMOKE_C PASS'
        exit 0
    }
    # 复查是否出现任何新窗口
    $root = [System.Windows.Automation.AutomationElement]::RootElement
    $pc = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::ProcessIdProperty, $p.Id)
    $wins = $root.FindAll([System.Windows.Automation.TreeScope]::Children, $pc)
    Write-Host 'windows after invoke:'
    foreach ($w in $wins) { Write-Host "  - [$($w.Current.Name)]" }
    Write-Host 'C_FAIL: 批量主窗未出现'
    exit 1
}
finally {
    # 只关本实例
    try {
        $root = [System.Windows.Automation.AutomationElement]::RootElement
        $pc = New-Object System.Windows.Automation.PropertyCondition(
            [System.Windows.Automation.AutomationElement]::ProcessIdProperty, $p.Id)
        $wins = $root.FindAll([System.Windows.Automation.TreeScope]::Children, $pc)
        foreach ($w in $wins) {
            $cp = $w.GetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern)
            $cp.Close()
        }
    } catch {}
    Start-Sleep -Seconds 2
    if (-not $p.HasExited) {
        try { $p.CloseMainWindow() | Out-Null } catch {}
        Start-Sleep -Seconds 2
    }
    if (-not $p.HasExited) { taskkill /PID $p.Id /F 2>$null | Out-Null }
    Write-Host "cleanup pid=$($p.Id) exited=$($p.HasExited)"
}
