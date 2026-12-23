# W98 打包 exe 命令行打开冒烟（逐步落盘日志，便于定位卡点）
$ErrorActionPreference = 'Continue'
$ws = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool'
$log = Join-Path $ws 'review\w98_smoke_cli.log'
if (Test-Path $log) { Remove-Item $log -Force }
function W($m) { Add-Content -Path $log -Value ("{0} {1}" -f (Get-Date -Format 'HH:mm:ss'), $m) -Encoding UTF8 }

$dir = Join-Path $env:TEMP 'w98_smoke\带 空格目录'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$png = Join-Path $dir '测试 图.png'
if (-not (Test-Path $png)) {
  [IO.File]::WriteAllBytes($png, [Convert]::FromBase64String('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='))
}
W "PNG_READY path=$png"

$exe = Join-Path $ws 'dist\NkartImageEditor\NkartImageEditor.exe'
$p = Start-Process -FilePath $exe -ArgumentList ('"{0}"' -f $png) -PassThru
W "STARTED pid=$($p.Id)"
Start-Sleep -Seconds 9
$p.Refresh()
W "T9 alive=$(-not $p.HasExited) title='$($p.MainWindowTitle)'"
W "T9 logs_dir=$(Test-Path (Join-Path $ws 'dist\NkartImageEditor\logs'))"

if (-not $p.HasExited) {
  $null = $p.CloseMainWindow()
  W "CLOSE_POSTED"
  Start-Sleep -Seconds 3
  $p.Refresh()
}
if (-not $p.HasExited) {
  try { $p.Kill(); W "KILLED_OWN" } catch { W "KILL_ERR $($_.Exception.Message)" }
  Start-Sleep -Seconds 2
  $p.Refresh()
  W "FINAL alive=$(-not $p.HasExited)"
} else {
  W "EXITED_CLEAN rc=$($p.ExitCode)"
}
W "SMOKE_DONE"
