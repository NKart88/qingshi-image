# W134 rev5 - compile + run regprobe.iss from outside the workspace, then dump the key.
$ErrorActionPreference = 'Continue'
$root = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool'
$smoke = Join-Path $root 'review\w134_smoke'
$iscc = 'C:\Users\82389\AppData\Local\Programs\Inno Setup 6\ISCC.exe'
$iss = Join-Path $smoke 'regprobe.iss'
$out = Join-Path $smoke 'probe_out'
if (-not (Test-Path $out)) { [void][System.IO.Directory]::CreateDirectory($out) }

& $iscc "/O$out" "/Fregprobe" $iss | Out-Null
"ISCC_EXIT=$LASTEXITCODE"
$built = Join-Path $out 'regprobe.exe'
if (-not (Test-Path $built)) { "NO_EXE"; exit 1 }
"BUILT_BYTES=$((Get-Item $built).Length)"

$outside = Join-Path $env:TEMP 'nk_w134_regprobe'
if (-not [System.IO.Directory]::Exists($outside)) { [void][System.IO.Directory]::CreateDirectory($outside) }
$exe = Join-Path $outside 'regprobe.exe'
Copy-Item -LiteralPath $built -Destination $exe -Force
$log = Join-Path $outside 'probe.log'
if (Test-Path $log) { Remove-Item $log -Force }

$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = $exe
$psi.Arguments = '/SP- /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG="{0}"' -f $log
$psi.UseShellExecute = $false
$psi.CreateNoWindow = $true
$p = [System.Diagnostics.Process]::Start($psi)
$done = $p.WaitForExit(180000)
if (-not $done) { try { $p.Kill() } catch { } }
"INSTALL done=$done exit=$(if ($done) { $p.ExitCode } else { -999 })"

"=== .NET dump HKCU\Software\W134RegProbe ==="
$k = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Software\W134RegProbe', $false)
if ($null -eq $k) { "KEY_MISSING" } else {
    $names = $k.GetValueNames()
    "valueCount=$($names.Length)"
    foreach ($n in $names) {
        "  VALUE name='{0}' kind={1} data='{2}'" -f $n, $k.GetValueKind($n), $k.GetValue($n, $null)
    }
    $k.Close()
}
"=== reg.exe dump ==="
(& reg.exe query 'HKCU\Software\W134RegProbe' 2>&1 | Out-String).Trim()

"=== log registry lines ==="
if (Test-Path $log) {
    $txt = [System.IO.File]::ReadAllText($log)
    $lines = $txt -split "`r`n"
    $start = ($lines | Select-String -Pattern 'Registry entry' | Select-Object -First 1).LineNumber
    if ($null -ne $start) {
        ($lines[($start - 1)..([Math]::Min($start + 40, $lines.Length - 1))] -join "`r`n")
    } else { "NO_REGISTRY_ENTRY_IN_LOG" }
} else { "NO_LOG" }

# cleanup
$del = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Software\W134RegProbe', $false)
if ($null -ne $del) { $del.Close(); [Microsoft.Win32.Registry]::CurrentUser.DeleteSubKeyTree('Software\W134RegProbe', $false) }
$inst = Join-Path $env:TEMP 'w134_regprobe'
if (Test-Path $inst) { Remove-Item $inst -Recurse -Force -ErrorAction SilentlyContinue }
if (Test-Path $outside) { Remove-Item $outside -Recurse -Force -ErrorAction SilentlyContinue }
"CLEANUP_DONE rootExists=$($null -ne [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Software\W134RegProbe', $false))"
