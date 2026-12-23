# W134 rev5 - inspect what the installer really writes.
# Reason: smoke v3 reported OWP/SupportedTypes = (none) although the install log
# shows "Successfully created the key" for both. Get-ItemProperty does not expose
# REG_NONE values, and PowerShell path parsing of ".png" components is fragile, so
# this script reads the registry through .NET RegistryKey (GetValueNames/GetValueKind).
$ErrorActionPreference = 'Continue'
$root = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool'
$smoke = Join-Path $root 'review\w134_smoke'
$outside = Join-Path $env:TEMP 'nk_w134_inspect'
if (-not [System.IO.Directory]::Exists($outside)) { [void][System.IO.Directory]::CreateDirectory($outside) }
$exe = Join-Path $outside 'NkartSetup_smoke.exe'
Copy-Item -LiteralPath (Join-Path $smoke 'NkartSetup_smoke.exe') -Destination $exe -Force
$dir = Join-Path $outside 'inst'
$log = Join-Path $smoke 'inspect_A.log'
if (Test-Path $dir) { Remove-Item $dir -Recurse -Force }
if (Test-Path $log) { Remove-Item $log -Force }

$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = $exe
$psi.Arguments = '/SP- /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /NOICONS /DIR="{0}" /TASKS="assoc_png,assoc_jpg" /LOG="{1}"' -f $dir, $log
$psi.UseShellExecute = $false
$psi.CreateNoWindow = $true
$p = [System.Diagnostics.Process]::Start($psi)
$done = $p.WaitForExit(240000)
if (-not $done) { try { $p.Kill() } catch { } }
"INSTALL done=$done exit=$(if ($done) { $p.ExitCode } else { -999 })"

$basePath = 'Software\ClassesSmokeW134'
$base = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($basePath, $false)
"ROOT_OPENED=$($null -ne $base)"
$lines = @()
if ($null -ne $base) {
    $lines += ("ROOT SUBKEYS: " + (($base.GetSubKeyNames() | Sort-Object) -join ', '))
}
function Dump-Key([string]$sub) {
    $b = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($basePath, $false)
    if ($null -eq $b) { return "NO_ROOT for $sub" }
    $k = $b.OpenSubKey($sub, $false)
    if ($null -eq $k) { return "MISSING $sub" }
    $out = @("KEY $sub")
    foreach ($n in $k.GetValueNames()) {
        $kind = $k.GetValueKind($n)
        $v = $k.GetValue($n, $null)
        $out += ("  VALUE name='{0}' kind={1} data='{2}'" -f $n, $kind, $v)
    }
    foreach ($s in $k.GetSubKeyNames()) { $out += "  SUBKEY $s" }
    $k.Close()
    return ($out -join "`r`n")
}
$lines += Dump-Key '.png\OpenWithProgids'
$lines += Dump-Key '.jpg\OpenWithProgids'
$lines += Dump-Key '.jpeg\OpenWithProgids'
$lines += Dump-Key 'NkartImageEditor.png'
$lines += Dump-Key 'NkartImageEditor.png\DefaultIcon'
$lines += Dump-Key 'NkartImageEditor.png\shell\open\command'
$lines += Dump-Key 'Applications\NkartImageEditor.exe'
$lines += Dump-Key 'Applications\NkartImageEditor.exe\SupportedTypes'
$lines += Dump-Key 'Applications\NkartImageEditor.exe\shell\open\command'
$text = ($lines -join "`r`n")
$text
[System.IO.File]::WriteAllText((Join-Path $smoke 'inspect_reg.txt'), $text + "`r`n", (New-Object System.Text.UTF8Encoding($false)))

$unins = Join-Path $dir 'unins000.exe'
if (Test-Path $unins) {
    $psi2 = New-Object System.Diagnostics.ProcessStartInfo
    $psi2.FileName = $unins
    $psi2.Arguments = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
    $psi2.UseShellExecute = $false
    $psi2.CreateNoWindow = $true
    $u = [System.Diagnostics.Process]::Start($psi2)
    $ud = $u.WaitForExit(240000)
    if (-not $ud) { try { $u.Kill() } catch { } }
    "UNINSTALL done=$ud exit=$(if ($ud) { $u.ExitCode } else { -999 })"
}
$still = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($basePath, $false)
"AFTER rootExists=$($null -ne $still) dirExists=$(Test-Path $dir)"
if ($null -ne $still) {
    $still.Close()
    Remove-Item 'HKCU:\Software\ClassesSmokeW134' -Recurse -Force
}
if (Test-Path $outside) { Remove-Item $outside -Recurse -Force -ErrorAction SilentlyContinue }
"CLEANUP_DONE"
