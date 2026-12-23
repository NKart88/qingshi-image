# W134 rev5: 诊断 PowerShell Remove-Item -Recurse 为何清不掉冒烟根键里的裸 .ext 键。
# 只操作假根 Software\ClassesSmokeDiag，绝不碰真实 Software\Classes。
$ErrorActionPreference = 'Continue'
$net = 'Software\ClassesSmokeDiag'
$ps = 'HKCU:\Software\ClassesSmokeDiag'
$cu = [Microsoft.Win32.Registry]::CurrentUser

function List-Root([string]$tag) {
    $k = $cu.OpenSubKey($net, $false)
    if ($null -eq $k) { Write-Output "$tag ROOT_GONE"; return }
    $subs = @($k.GetSubKeyNames())
    Write-Output ("$tag subkeys={0} [{1}]" -f $subs.Count, ($subs -join ','))
    foreach ($s in $subs) {
        $sk = $k.OpenSubKey($s, $false)
        if ($null -eq $sk) { continue }
        $vals = @($sk.GetValueNames())
        $kids = @($sk.GetSubKeyNames())
        Write-Output ("$tag   {0} values={1} [{2}] subkeys={3} [{4}]" -f $s, $vals.Count, ($vals -join ','), $kids.Count, ($kids -join ','))
        foreach ($c in $kids) {
            $ck = $sk.OpenSubKey($c, $false)
            if ($null -eq $ck) { continue }
            Write-Output ("$tag     {0}\{1} values={2} [{3}]" -f $s, $c, @($ck.GetValueNames()).Count, (@($ck.GetValueNames()) -join ','))
            $ck.Close()
        }
        $sk.Close()
    }
    $k.Close()
}

if ($cu.OpenSubKey($net, $false)) { $cu.DeleteSubKeyTree($net) }

# 复刻「卸载后」残留形状：裸 .ext 键 + 空的 OpenWithProgids 子键
$root = $cu.CreateSubKey($net)
$root.CreateSubKey('.jpg\OpenWithProgids').Close()
$root.CreateSubKey('.png\OpenWithProgids').SetValue('NkartImageEditor.png', '')
$root.CreateSubKey('NkartImageEditor.jpg').Close()
$root.CreateSubKey('NkartImageEditor.jpg\DefaultIcon').SetValue('', 'x.exe,0')
$root.CreateSubKey('NkartImageEditor.jpg\shell\open\command').SetValue('', '"x.exe" "%1"')
$root.CreateSubKey('Applications\NkartImageEditor.exe\SupportedTypes').SetValue('.jpg', '')
$root.Close()
List-Root 'BEFORE'

$err = $null
try { Remove-Item $ps -Recurse -Force -ErrorAction Stop } catch { $err = $_.Exception.Message }
Write-Output ("PS_REMOVE_ERR={0}" -f $(if ($err) { $err } else { '(none)' }))
Write-Output ("PS_TESTPATH_AFTER={0}" -f (Test-Path $ps))
List-Root 'AFTER_PS'

try { $cu.DeleteSubKeyTree($net) } catch { Write-Output ("NET_DELETE_ERR={0}" -f $_.Exception.Message) }
Write-Output ("NET_TESTPATH_AFTER={0}" -f (Test-Path $ps))
List-Root 'AFTER_NET'
if (Test-Path $ps) { Remove-Item $ps -Recurse -Force -ErrorAction SilentlyContinue }
Write-Output ("FINAL_EXISTS={0}" -f (Test-Path $ps))
