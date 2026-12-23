# W185 1.4.1 发布打包：PyInstaller → ISCC → sha256
# 产物：dist_141\QingshiImage\QingshiImage.exe + dist_141\QingshiSetup-1.4.1.exe
# 改动面（1.4.1 攒批）：W174 调色/文字/画笔/形状面板 + W186 看图细节优化（分段/字体/
# 缩略图/标签）+ W187 关于页优化 + W185 看图空态方案A（lockup/拖放卡/最近打开/快捷键）。
# dist_qingshi（1.4.0 终包）与 dist_140 保持原样不动。
$ErrorActionPreference = 'Continue'
$env:PYTHONIOENCODING = 'utf-8'
$root = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool'
Set-Location $root
$out = 'dist_141'
$iscc = 'C:\Users\82389\AppData\Local\Programs\Inno Setup 6\ISCC.exe'

if (Test-Path $out) { Remove-Item $out -Recurse -Force }

# 1) PyInstaller（exe 名 QingshiImage 来自 image_tool.spec EXE name）
& C:\Python314\python.exe -m PyInstaller image_tool.spec --distpath $out --noconfirm 2>&1 |
    Select-Object -Last 8
$pyi = $LASTEXITCODE
Write-Output "PYI_EXIT=$pyi"
if ($pyi -ne 0) { Write-Output 'BUILD_FAIL_PYI'; exit 1 }

# 2) Inno Setup 编译（/O 必须紧贴；/DSourceDir 覆盖 iss 默认 dist\QingshiImage）
$src = Join-Path $out 'QingshiImage'
& $iscc "/DSourceDir=$src" "/O$out" installer.iss 2>&1 | Select-Object -Last 6
$isccCode = $LASTEXITCODE
Write-Output "ISCC_EXIT=$isccCode"
if ($isccCode -ne 0) { Write-Output 'BUILD_FAIL_ISCC'; exit 2 }

# 3) sha256 + 体积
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
