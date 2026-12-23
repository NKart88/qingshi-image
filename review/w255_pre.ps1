$root='C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool'
Set-Location $root
$env:PYTHONIOENCODING='utf-8'; $env:NKART_NO_SETTINGS='1'; $env:NKART_THEME='dark'; $env:QT_QPA_PLATFORM='offscreen'
cmd /c "C:\Python314\python.exe -X utf8 review\w254_sel.py > review\w254_sel.log 2>&1"
Write-Output ("SEL_EXIT={0}" -f $LASTEXITCODE)
cmd /c "C:\Python314\python.exe -X utf8 test.py > review\w255_test.log 2>&1"
Write-Output ("TEST_EXIT={0}" -f $LASTEXITCODE)
