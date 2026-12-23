# W227 后（HEAD c1f2ccc 快照）：test.py + test_gui 3 连
# 任一红：只留证据，不自行改码/重打包
Set-Location 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool'
$env:PYTHONIOENCODING = 'utf-8'
$head = (git rev-parse --short HEAD).Trim()
Write-Output "HEAD=$head"
$t = Get-Date
cmd /c "C:\Python314\python.exe -X utf8 test.py > review\w227_test.log 2>&1"
Write-Output ("TEST EXIT={0}" -f $LASTEXITCODE)
$okCount = 0
for ($i = 1; $i -le 3; $i++) {
    $log = "review\w227_gui_run$i.log"
    $t0 = Get-Date
    cmd /c "C:\Python314\python.exe -X utf8 test_gui.py > $log 2>&1"
    $code = $LASTEXITCODE
    $t1 = Get-Date
    $secs = [math]::Round(($t1 - $t0).TotalSeconds, 1)
    $text = [System.IO.File]::ReadAllText((Join-Path (Get-Location) $log), [System.Text.Encoding]::UTF8)
    $marks = ([regex]::Matches($text, [char]0x2714)).Count
    $failwords = ([regex]::Matches($text, 'Traceback|AssertionError')).Count
    Write-Output ("RUN={0} EXIT={1} PASSMARKS={2} FAILWORDS={3} SECS={4} LOG={5}" -f $i, $code, $marks, $failwords, $secs, $log)
    if ($code -eq 0 -and $failwords -eq 0) { $okCount++ }
}
$elapsed = [math]::Round(((Get-Date) - $t).TotalSeconds, 1)
Write-Output "GUI3_DONE OK=$okCount/3 TOTAL_SECS=$elapsed"
