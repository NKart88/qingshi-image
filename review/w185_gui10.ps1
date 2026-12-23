# W190 ②/③：1.4.1 出包后启动 test_gui 十连后台（每跑看 exit code + 断言计数）
# 任一红：只留证据，不自动回炉改码/重打包（Chief 裁定）
Set-Location 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool'
$env:PYTHONIOENCODING = 'utf-8'
$okCount = 0
for ($i = 1; $i -le 10; $i++) {
    $log = "review\w185_gui_141_r10_run$i.log"
    $t0 = Get-Date
    cmd /c "C:\Python314\python.exe -X utf8 test_gui.py > $log 2>&1"
    $code = $LASTEXITCODE
    $t1 = Get-Date
    $secs = [math]::Round(($t1 - $t0).TotalSeconds, 1)
    $text = [System.IO.File]::ReadAllText((Join-Path (Get-Location) $log), [System.Text.Encoding]::UTF8)
    $marks = ([regex]::Matches($text, [char]0x2714)).Count
    $failwords = ([regex]::Matches($text, 'Traceback|AssertionError')).Count
    Write-Output ("R10 RUN={0} EXIT={1} PASSMARKS={2} FAILWORDS={3} SECS={4} LOG={5}" -f $i, $code, $marks, $failwords, $secs, $log)
    if ($code -eq 0 -and $failwords -eq 0) { $okCount++ }
}
Write-Output "GUI10_DONE OK=$okCount/10"
