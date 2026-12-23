# W134 rev5 - registry reader self-test + real-install inspection.
# Goal: decide whether "OpenWithProgids / SupportedTypes / command have no values"
# is (a) a real installer defect or (b) my .NET reader missing values.
$ErrorActionPreference = 'Continue'

function Dump-DotNet([string]$path) {
    $k = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($path, $false)
    if ($null -eq $k) { return "MISSING $path" }
    $out = @("KEY $path")
    $names = $k.GetValueNames()
    $out += ("  valueCount=" + $names.Length)
    foreach ($n in $names) {
        $out += ("  VALUE name='{0}' kind={1} data='{2}'" -f $n, $k.GetValueKind($n), $k.GetValue($n, $null))
    }
    foreach ($s in $k.GetSubKeyNames()) { $out += "  SUBKEY $s" }
    $k.Close()
    return ($out -join "`r`n")
}

function Dump-RegExe([string]$path) {
    $full = 'HKCU\' + $path
    $o = & reg.exe query $full 2>&1
    return (($o | Out-String).Trim())
}

"=== A. reader self-test on a scratch key ==="
$scratch = 'Software\W134ReaderSelfTest'
$sk = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey($scratch)
$sk.SetValue('EmptyString', '', [Microsoft.Win32.RegistryValueKind]::String)
$sk.SetValue('NonEmpty', 'hello', [Microsoft.Win32.RegistryValueKind]::String)
$sk.SetValue('RegNone', [byte[]]@(), [Microsoft.Win32.RegistryValueKind]::None)
$sk.SetValue('', 'default-value', [Microsoft.Win32.RegistryValueKind]::String)
$sk.Close()
(Dump-DotNet $scratch)
(Dump-RegExe $scratch)

"=== B. real install (rev4) ==="
(Dump-DotNet 'Software\Classes\NkartImageEditor.png')
(Dump-DotNet 'Software\Classes\NkartImageEditor.png\shell\open\command')
(Dump-DotNet 'Software\Classes\.png\OpenWithProgids')
(Dump-RegExe 'Software\Classes\NkartImageEditor.png\shell\open\command')
(Dump-RegExe 'Software\Classes\.png\OpenWithProgids')
(Dump-RegExe 'Software\Classes\Applications\NkartImageEditor.exe\SupportedTypes')

"=== C. cleanup ==="
[Microsoft.Win32.Registry]::CurrentUser.DeleteSubKeyTree($scratch, $false)
"DONE"
