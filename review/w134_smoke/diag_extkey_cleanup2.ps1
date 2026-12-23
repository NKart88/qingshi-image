# W134 rev5: 复现「安装→卸载→PS Remove-Item 清根键」后 .ext 裸键是否残留。
# 只操作假根 Software\ClassesSmokeW134（与冒烟同根，结束后清干净），不碰真实 Classes。
$ErrorActionPreference = 'Continue'
$root = 'C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool'
$smoke = Join-Path $root 'review\w134_smoke'
$exe = Join-Path $smoke 'NkartSetup_smoke.exe'
$outside = Join-Path $env:TEMP 'nk_w134_diag2'
$net = 'Software\ClassesSmokeW134'
$ps = 'HKCU:\Software\ClassesSmokeW134'
$cu = [Microsoft.Win32.Registry]::CurrentUser

function List-Root([string]$tag) {
    $k = $cu.OpenSubKey($net, $false)
    if ($null -eq $k) { Write-Output "$tag ROOT_GONE"; return }
    $subs = @($k.GetSubKeyNames())
    Write-Output ("$tag subkeys={0} [{1}]" -f $subs.Count, ($subs -join ','))
    foreach ($s in $subs) {
        $sk = $k.OpenSubKey($s, $false)
        if ($null -eq $sk) { continue }
        $vals = @($sk.GetValueNames()); $kids = @($sk.GetSubKeyNames())
        Write-Output ("$tag   {0} values={1} [{2}] subkeys={3} [{4}]" -f $s, $vals.Count, ($vals -join ','), $kids.Count, ($kids -join ','))
        foreach ($c in $kids) {
            $ck = $sk.OpenSubKey($c, $false)
            if ($null -eq $ck) { continue }
            $cv = @($ck.GetValueNames())
            Write-Output ("$tag     {0}\{1} values={2} [{3}] subkeys=[{4}]" -f $s, $c, $cv.Count, ($cv -join ','), (@($ck.GetSubKeyNames()) -join ','))
            $ck.Close()
        }
        $sk.Close()
    }
    $k.Close()
}

function Invoke-Setup {
    param([string]$File, [string]$ArgLine, [int]$TimeoutMs)
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $File; $psi.Arguments = $ArgLine
    $psi.UseShellExecute = $false; $psi.CreateNoWindow = $true
    $p = [System.Diagnostics.Process]::Start($psi)
    $done = $p.WaitForExit($TimeoutMs)
    if (-not $done) { try { $p.Kill() } catch { } }
    return [pscustomobject]@{ Done = $done; Exit = $(if ($done) { $p.ExitCode } else { -999 }) }
}

if (-not (Test-Path $outside)) { [void][System.IO.Directory]::CreateDirectory($outside) }
if (Test-Path $exe) { Copy-Item -LiteralPath $exe -Destination (Join-Path $outside 'setup.exe') -Force }
else { Write-Output 'NO_SMOKE_EXE'; exit 2 }

if ($cu.OpenSubKey($net, $false)) { try { $cu.DeleteSubKeyTree($net) } catch { } }
Write-Output ("STEP0 root exists={0}" -f (Test-Path $ps))

$dir = Join-Path $outside 'inst'
$log = Join-Path $smoke 'diag2_install.log'
$r = Invoke-Setup -File (Join-Path $outside 'setup.exe') -ArgLine ('/SP- /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /NOICONS /DIR="{0}" /TASKS="assoc_png,assoc_jpg" /LOG="{1}"' -f $dir, $log) -TimeoutMs 240000
Write-Output ("STEP1 install exit={0} done={1}" -f $r.Exit, $r.Done)
List-Root 'STEP1'

$u = Invoke-Setup -File (Join-Path $dir 'unins000.exe') -ArgLine '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -TimeoutMs 240000
Write-Output ("STEP2 uninstall exit={0} done={1}" -f $u.Exit, $u.Done)
List-Root 'STEP2_IMMEDIATE'
Start-Sleep -Seconds 6
List-Root 'STEP2_AFTER6S'
$procs = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -like '_iu*' -or $_.ProcessName -like 'unins*' -or $_.ProcessName -eq 'reg' })
Write-Output ("STEP2 leftover procs={0} [{1}]" -f $procs.Count, (($procs | ForEach-Object { $_.ProcessName }) -join ','))

$err = $null
try { Remove-Item $ps -Recurse -Force -ErrorAction Stop } catch { $err = $_.Exception.Message }
Write-Output ("STEP3 PS_REMOVE err={0} testpath={1}" -f $(if ($err) { $err } else { '(none)' }), (Test-Path $ps))
List-Root 'STEP3_AFTER_PS'

if (Test-Path $ps) {
    $err2 = $null
    try { $cu.DeleteSubKeyTree($net) } catch { $err2 = $_.Exception.Message }
    Write-Output ("STEP4 NET_DELETE err={0} testpath={1}" -f $(if ($err2) { $err2 } else { '(none)' }), (Test-Path $ps))
    List-Root 'STEP4_AFTER_NET'
}
if (Test-Path $ps) { Remove-Item $ps -Recurse -Force -ErrorAction SilentlyContinue }
Write-Output ("FINAL root exists={0}" -f (Test-Path $ps))
if (Test-Path $outside) { Remove-Item $outside -Recurse -Force -ErrorAction SilentlyContinue }
Write-Output ("FINAL tmp exists={0}" -f (Test-Path $outside))
