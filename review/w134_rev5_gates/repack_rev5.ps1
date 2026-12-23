# W134 rev5 repackage: PyInstaller build + ISCC compile.
# COMPILE ONLY. The produced NkartSetup.exe is never executed in this round.
$ErrorActionPreference = 'Continue'
$root = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool'
$log = Join-Path $root 'review\w134_rev5_gates'
New-Item -ItemType Directory -Force -Path $log | Out-Null
$env:PYTHONIOENCODING = 'utf-8'
Set-Location $root

$pyi = Join-Path $log 'rev5_pyi.log'
& python -m PyInstaller --noconfirm --clean --distpath dist_w124 --workpath build_w124 image_tool.spec *>&1 | Out-File -FilePath $pyi -Encoding utf8
$pyiCode = $LASTEXITCODE
Write-Output ("PYI_EXIT={0}" -f $pyiCode)
if ($pyiCode -ne 0) { Write-Output 'PYI_FAILED'; exit 1 }

$iscc = 'C:\Users\82389\AppData\Local\Programs\Inno Setup 6\ISCC.exe'
if (-not (Test-Path $iscc)) { Write-Output 'ISCC_MISSING'; exit 2 }
$isccLog = Join-Path $log 'rev5_iscc.log'
& $iscc "/DSourceDir=dist_w124\NkartImageEditor" "/Odist_w124" installer.iss *>&1 | Out-File -FilePath $isccLog -Encoding utf8
$isccCode = $LASTEXITCODE
Write-Output ("ISCC_EXIT={0}" -f $isccCode)

$exe = Join-Path $root 'dist_w124\NkartImageEditor\NkartImageEditor.exe'
$setup = Join-Path $root 'dist_w124\NkartSetup.exe'
foreach ($f in @($exe, $setup)) {
    if (Test-Path $f) {
        $h = (Get-FileHash -Algorithm SHA256 -LiteralPath $f).Hash.ToLower()
        $len = (Get-Item -LiteralPath $f).Length
        Write-Output ("ARTIFACT {0} bytes={1} sha256={2}" -f (Split-Path $f -Leaf), $len, $h)
    } else {
        Write-Output ("ARTIFACT_MISSING {0}" -f $f)
    }
}
Write-Output 'REPACK_DONE'
