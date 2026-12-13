# Creates the "Nexus AI" desktop shortcut with the app icon.
# Paths come from environment variables so Unicode folder names are safe.
$ErrorActionPreference = 'Stop'
$root = $env:NEXUS_ROOT.TrimEnd('\')
$name = 'Nexus AI'

$exe = Join-Path $root 'dist\Nexus AI\Nexus AI.exe'
$pyw = Join-Path $root '.venv\Scripts\pythonw.exe'
$main = Join-Path $root 'app\main.py'
$iconSrc = Join-Path $root 'assets\icon.ico'

# The WScript.Shell COM object only understands ANSI paths, so expose the
# project through an ASCII-only junction (%LOCALAPPDATA%\NexusAI\Root).
$store = Join-Path $env:LOCALAPPDATA 'NexusAI'
New-Item -ItemType Directory -Force -Path $store | Out-Null
$junction = Join-Path $store 'Root'
if (Test-Path -LiteralPath $junction) { cmd /d /c rmdir "$junction" | Out-Null }
cmd /d /c mklink /J "$junction" "$root" | Out-Null
if (-not (Test-Path -LiteralPath $junction)) { Write-Host 'ERROR: cannot create junction'; exit 1 }
$aexe = Join-Path $junction 'dist\Nexus AI\Nexus AI.exe'
$apyw = Join-Path $junction '.venv\Scripts\pythonw.exe'
$amain = Join-Path $junction 'app\main.py'

if (Test-Path -LiteralPath $exe) {
    $target = $aexe; $arguments = ''; $workdir = Split-Path -Parent $aexe
    Write-Host "Mode: built application"
} elseif ((Test-Path -LiteralPath $pyw) -and (Test-Path -LiteralPath $main)) {
    $target = $apyw; $arguments = '"' + $amain + '"'; $workdir = $junction
    Write-Host "Mode: run from source"
} else {
    Write-Host 'ERROR: Cannot find dist\Nexus AI\Nexus AI.exe or .venv\Scripts\pythonw.exe'
    exit 1
}

# Keep a copy of the icon in an ASCII-only path so Explorer always finds it.
$icon = Join-Path $store 'nexus.ico'
if (Test-Path -LiteralPath $iconSrc) { Copy-Item -LiteralPath $iconSrc -Destination $icon -Force }
else { $icon = $target }

$desktop = [Environment]::GetFolderPath('Desktop')
$link = Join-Path $desktop ($name + '.lnk')
if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link -Force }

$sh = New-Object -ComObject WScript.Shell
$sc = $sh.CreateShortcut($link)
$sc.TargetPath = $target
$sc.Arguments = $arguments
$sc.WorkingDirectory = $workdir
$sc.IconLocation = $icon + ',0'
$sc.Description = 'Nexus AI'
$sc.WindowStyle = 1
$sc.Save()

# Ask Explorer to refresh icons right away.
Add-Type -Namespace Nx -Name Shell -MemberDefinition '[System.Runtime.InteropServices.DllImport("shell32.dll")] public static extern void SHChangeNotify(int e, int f, System.IntPtr a, System.IntPtr b);'
[Nx.Shell]::SHChangeNotify(0x08000000, 0, [IntPtr]::Zero, [IntPtr]::Zero)
try { & "$env:windir\System32\ie4uinit.exe" -show } catch {}

$check = $sh.CreateShortcut($link)
Write-Host "Shortcut : $link"
Write-Host "Target   : $($check.TargetPath) $($check.Arguments)"
Write-Host "Icon     : $($check.IconLocation)"
Write-Host 'Done.'

