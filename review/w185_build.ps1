# W185 1.4.1 打包：PyInstaller → ISCC → sha（每步 cmd 重定向拿真实退出码）
$ErrorActionPreference = 'Continue'
$env:PYTHONIOENCODING = 'utf-8'
$root = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool'
Set-Location $root
$out = 'dist_141'
$iscc = 'C:\Users\82389\AppData\Local\Programs\Inno Setup 6\ISCC.exe'
if (Test-Path $out) { Remove-Item $out -Recurse -Force }

cmd /c "C:\Python314\python.exe -m PyInstaller image_tool.spec --distpath $out --noconfirm > review\w185_pyi.log 2>&1"
$pyi = $LASTEXITCODE
Write-Output "PYI_EXIT=$pyi"
if ($pyi -ne 0) { Get-Content review\w185_pyi.log -Tail 20; Write-Output 'BUILD_FAIL_PYI'; exit 1 }

$src = Join-Path $out 'QingshiImage'
cmd /c "`"$iscc`" /DSourceDir=$src /O$out installer.iss > review\w185_iscc.log 2>&1"
$ic = $LASTEXITCODE
Write-Output "ISCC_EXIT=$ic"
if ($ic -ne 0) { Get-Content review\w185_iscc.log -Tail 20; Write-Output 'BUILD_FAIL_ISCC'; exit 2 }

$exe = Join-Path $src 'QingshiImage.exe'
$setup = Join-Path $out 'QingshiSetup-1.4.1.exe'
foreach ($p in @($exe, $setup)) {
    if (Test-Path $p) {
        $f = Get-Item $p
        $h = (Get-FileHash $p -Algorithm SHA256).Hash
        Write-Output ("FILE={0}`nSIZE={1}`nSHA256={2}" -f $f.FullName, $f.Length, $h)
    } else { Write-Output "MISSING=$p" }
}
Write-Output 'BUILD_ALL_DONE'
