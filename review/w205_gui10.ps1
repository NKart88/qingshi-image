# W205：A 组整改 commit fbcc48d 快照（独立 worktree）test_gui 十连，验证 W210 修复后稳定
# 任一红：只留证据，不自动回炉
Set-Location 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool-w205run'
$env:PYTHONIOENCODING = 'utf-8'
$outDir = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\review'
$okCount = 0
for ($i = 1; $i -le 10; $i++) {
    $log = "review\w205_gui_r10_run$i.log"
    $t0 = Get-Date
    cmd /c "C:\Python314\python.exe -X utf8 test_gui.py > $log 2>&1"
    $code = $LASTEXITCODE
    $t1 = Get-Date
    $secs = [math]::Round(($t1 - $t0).TotalSeconds, 1)
    $full = Join-Path (Get-Location) $log
    $text = [System.IO.File]::ReadAllText($full, [System.Text.Encoding]::UTF8)
    $marks = ([regex]::Matches($text, [char]0x2714)).Count
    $failwords = ([regex]::Matches($text, 'Traceback|AssertionError')).Count
    Write-Output ("R10 RUN={0} EXIT={1} PASSMARKS={2} FAILWORDS={3} SECS={4} LOG={5}" -f $i, $code, $marks, $failwords, $secs, $log)
    Copy-Item $full (Join-Path $outDir "w205_gui_r10_run$i.log") -Force
    if ($code -eq 0 -and $failwords -eq 0) { $okCount++ }
}
Write-Output "GUI10_DONE OK=$okCount/10"
