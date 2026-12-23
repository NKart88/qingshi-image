# W157: run test_gui.py 10x consecutively (shadow-removed final code), record exits.
$ErrorActionPreference = 'Continue'
$env:PYTHONIOENCODING = 'utf-8'
$env:QT_QPA_PLATFORM = 'offscreen'
$root = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool'
Set-Location $root
$res = @()
for ($i = 1; $i -le 10; $i++) {
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $out = & C:\Python314\python.exe test_gui.py 2>&1 | Select-Object -Last 5
    $code = $LASTEXITCODE
    $sw.Stop()
    $tail = (($out | Select-Object -Last 2) -join ' | ')
    $line = 'run{0} EXIT={1} {2}s :: {3}' -f $i, $code, [int]$sw.Elapsed.TotalSeconds, $tail
    $res += $line
    Write-Output $line
}
$res | Out-File -FilePath (Join-Path $root 'review\w157_gates10.txt') -Encoding utf8
$green = ($res | Where-Object { $_ -match 'EXIT=0' }).Count
Write-Output ("ALL_DONE green={0}/10" -f $green)
