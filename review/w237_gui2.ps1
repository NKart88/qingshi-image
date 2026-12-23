# W237: test.py + test_gui 2 consecutive runs on snapshot d7db4de (independent worktree)
Set-Location 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool-w205run'
$env:PYTHONIOENCODING = 'utf-8'
git checkout --detach d7db4de 2>&1 | Out-Null
$head = (git rev-parse --short HEAD).Trim()
Write-Output "HEAD=$head"
$outDir = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\review'
$t = Get-Date
cmd /c "C:\Python314\python.exe -X utf8 test.py > `"$outDir\w237_test.log`" 2>&1"
Write-Output ("TEST EXIT={0}" -f $LASTEXITCODE)
$okCount = 0
for ($i = 1; $i -le 2; $i++) {
    $name = "w237_gui2_run$i.log"
    $log = Join-Path $outDir $name
    $t0 = Get-Date
    cmd /c "C:\Python314\python.exe -X utf8 test_gui.py > `"$log`" 2>&1"
    $code = $LASTEXITCODE
    $t1 = Get-Date
    $secs = [math]::Round(($t1 - $t0).TotalSeconds, 1)
    $text = [System.IO.File]::ReadAllText($log, [System.Text.Encoding]::UTF8)
    $marks = ([regex]::Matches($text, [char]0x2714)).Count
    $failwords = ([regex]::Matches($text, 'Traceback|AssertionError')).Count
    Write-Output ("RUN={0} EXIT={1} PASSMARKS={2} FAILWORDS={3} SECS={4} LOG={5}" -f $i, $code, $marks, $failwords, $secs, $name)
    if ($code -eq 0 -and $failwords -eq 0) { $okCount++ }
}
$elapsed = [math]::Round(((Get-Date) - $t).TotalSeconds, 1)
Write-Output "GUI2_DONE OK=$okCount/2 TOTAL_SECS=$elapsed"
