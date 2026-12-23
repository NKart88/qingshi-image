# W270 任务1 收尾：dll 改名态下跑 test.py + 冻结 exe 启动冒烟，finally 保证还原
$dll = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\dist_142\QingshiImage\_internal\cv2\opencv_videoio_ffmpeg510_64.dll'
$bak = "$dll.w270off"
$repo = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool'
$log = Join-Path $repo 'review\w270_noffmpeg_smoke.log'
$exe = Join-Path $repo 'dist_142\QingshiImage\QingshiImage.exe'
"===== W270 no-ffmpeg smoke $(Get-Date -Format s) =====" | Out-File $log -Encoding utf8

if (Test-Path $dll) { Move-Item $dll $bak -Force }
try {
  "dll_renamed = $(Test-Path $bak)  dll_gone = $(-not (Test-Path $dll))" | Out-File $log -Append -Encoding utf8

  "--- test.py (full core suite, dll missing) ---" | Out-File $log -Append -Encoding utf8
  Push-Location $repo
  python -X utf8 test.py 2>&1 | Select-Object -Last 15 | Tee-Object -Append -FilePath $log
  "TESTPY_EXIT=$LASTEXITCODE" | Out-File $log -Append -Encoding utf8
  Pop-Location

  "--- frozen exe startup smoke (offscreen, dll missing) ---" | Out-File $log -Append -Encoding utf8
  $env:QT_QPA_PLATFORM = 'offscreen'
  $env:NKART_NO_SETTINGS = '1'
  $p = Start-Process $exe -PassThru
  Start-Sleep -Seconds 15
  if ($p.HasExited) {
    "EXE_EXITED_EARLY code=$($p.ExitCode)" | Out-File $log -Append -Encoding utf8
    $exeOk = $false
  } else {
    "EXE_ALIVE_AFTER_15S pid=$($p.Id)" | Out-File $log -Append -Encoding utf8
    $exeOk = $true
    Stop-Process -Id $p.Id -Force
    "EXE_STOPPED (own process)" | Out-File $log -Append -Encoding utf8
  }
  "EXE_SMOKE_OK=$exeOk" | Out-File $log -Append -Encoding utf8
} finally {
  if (Test-Path $bak) { Move-Item $bak $dll -Force }
  "DLL_RESTORED=$(Test-Path $dll)" | Out-File $log -Append -Encoding utf8
}
Get-Content $log
