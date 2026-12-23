# W185 1.4.1 门禁：test_gui 3 连（每跑记录 exit code + ✔ 断言计数）
$ErrorActionPreference = 'Continue'
$env:PYTHONIOENCODING = 'utf-8'
$env:QT_QPA_PLATFORM = 'offscreen'
$env:QT_QPA_FONTDIR = 'C:\Windows\Fonts'
$root = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool'
Set-Location $root
$py = 'C:\Python314\python.exe'
for ($i = 1; $i -le 3; $i++) {
    $log = "review\w185_gui_141_run$i.log"
    cmd /c "`"$py`" -X utf8 test_gui.py > $log 2>&1"
    $code = $LASTEXITCODE
    $txt = Get-Content $log -Raw -Encoding UTF8
    $marks = ([regex]::Matches($txt, [char]0x2714)).Count
    $fails = ([regex]::Matches($txt, 'Traceback|AssertionError')).Count
    Write-Output "RUN=$i EXIT=$code PASSMARKS=$marks FAILWORDS=$fails LOG=$log"
}
Write-Output 'GUI3_DONE'
