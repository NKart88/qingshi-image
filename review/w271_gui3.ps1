# W271: test.py + test_gui 3 runs on worktree HEAD 5acf8ef (slim spec + ratio fix)
$wt = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool-w205run'
Set-Location -LiteralPath $wt
$env:PYTHONIOENCODING = 'utf-8'
$env:QT_QPA_PLATFORM = 'offscreen'
$env:NKART_NO_SETTINGS = '1'
$env:NKART_THEME = 'dark'
$head = (git -C $wt rev-parse --short HEAD).Trim()
Write-Output "HEAD=$head CWD=$(Get-Location)"
$outDir = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\review'
$t = Get-Date
cmd /c "C:\Python314\python.exe -X utf8 `"$wt\test.py`" > `"$outDir\w271_test3.log`" 2>&1"
Write-Output ("TEST EXIT={0}" -f $LASTEXITCODE)
$okCount = 0
for ($i = 1; $i -le 3; $i++) {
    $name = "w271_gui3_run$i.log"
    $log = Join-Path $outDir $name
    $t0 = Get-Date
    cmd /c "C:\Python314\python.exe -X utf8 `"$wt\test_gui.py`" > `"$log`" 2>&1"
    $code = $LASTEXITCODE
    $secs = [math]::Round(((Get-Date) - $t0).TotalSeconds, 1)
    $text = [System.IO.File]::ReadAllText($log, [System.Text.Encoding]::UTF8)
    $marks = ([regex]::Matches($text, [char]0x2714)).Count
    $failwords = ([regex]::Matches($text, 'Traceback|AssertionError')).Count
    Write-Output ("RUN={0} EXIT={1} PASSMARKS={2} FAILWORDS={3} SECS={4} LOG={5}" -f $i, $code, $marks, $failwords, $secs, $name)
    if ($code -eq 0 -and $failwords -eq 0) { $okCount++ }
}
$elapsed = [math]::Round(((Get-Date) - $t).TotalSeconds, 1)
Write-Output "GUI3_DONE OK=$okCount/3 TOTAL_SECS=$elapsed"
