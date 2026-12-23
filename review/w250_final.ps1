# W250 final: test.py + test_gui full run on worktree HEAD 12f3845 (icons)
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
cmd /c "C:\Python314\python.exe -X utf8 `"$wt\test.py`" > `"$outDir\w250_final_test.log`" 2>&1"
Write-Output ("TEST EXIT={0}" -f $LASTEXITCODE)
$log = Join-Path $outDir 'w250_final_gui.log'
$t0 = Get-Date
cmd /c "C:\Python314\python.exe -X utf8 `"$wt\test_gui.py`" > `"$log`" 2>&1"
$code = $LASTEXITCODE
$secs = [math]::Round(((Get-Date) - $t0).TotalSeconds, 1)
$text = [System.IO.File]::ReadAllText($log, [System.Text.Encoding]::UTF8)
$marks = ([regex]::Matches($text, [char]0x2714)).Count
$failwords = ([regex]::Matches($text, 'Traceback|AssertionError')).Count
Write-Output ("RUN=1 EXIT={0} PASSMARKS={1} FAILWORDS={2} SECS={3}" -f $code, $marks, $failwords, $secs)
$elapsed = [math]::Round(((Get-Date) - $t).TotalSeconds, 1)
Write-Output "W250_FINAL_DONE TOTAL_SECS=$elapsed"
