# W142 six gates runner (mirrors w134_rev5_gates\run_gates.ps1, logs to review\w142_gates).
$ErrorActionPreference = 'Continue'
$root = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool'
$log = Join-Path $root 'review\w142_gates'
New-Item -ItemType Directory -Force -Path $log | Out-Null
$env:PYTHONIOENCODING = 'utf-8'
$env:NKART_NO_SETTINGS = '1'
$env:QT_QPA_PLATFORM = 'offscreen'
Set-Location $root

$summary = @()

function Invoke-Gate {
    param([string]$Name, [string[]]$ArgList)
    $out = Join-Path $log ($Name + '.log')
    & python @ArgList *>&1 | Out-File -FilePath $out -Encoding utf8
    $code = $LASTEXITCODE
    $tail = ''
    try { $tail = ((Get-Content -LiteralPath $out -Tail 2) -join ' | ') } catch { }
    $script:summary += ('{0} EXIT={1} :: {2}' -f $Name, $code, $tail)
    Write-Output ('GATE {0} EXIT={1}' -f $Name, $code)
}

Invoke-Gate 'g1_test_py'        @('test.py')
Invoke-Gate 'g2_tokens'         @('design\test_tokens.py')
Invoke-Gate 'g3_build_theme'    @('design\build_theme.py')
Invoke-Gate 'g4_test_gui'       @('test_gui.py')
Invoke-Gate 'g5_w2_check'       @('C:\Users\82389\.dsh\bot\workspace\review\w115_src\3dd4924\_w2_check.py')
Invoke-Gate 'g6_w14_check'      @('C:\Users\82389\.dsh\bot\workspace\review\w115_src\3dd4924\_w14_check.py')

$summary | Out-File -FilePath (Join-Path $log 'SUMMARY.txt') -Encoding utf8
Write-Output 'ALL_GATES_DONE'
