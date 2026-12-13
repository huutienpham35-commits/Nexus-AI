param([string]$Version = "1.0.0")

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$temp = Join-Path $env:TEMP "NexusAI-Online-Installer-$Version"
$output = Join-Path $root "dist\Nexus-AI-v$Version.exe"
$iexpressOutput = Join-Path $temp "Nexus-AI-v$Version.exe"

Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Path $temp -Force | Out-Null
$source = [IO.File]::ReadAllText((Join-Path $PSScriptRoot "online_installer\install.ps1"), [Text.Encoding]::UTF8)
[IO.File]::WriteAllText((Join-Path $temp "install.ps1"), $source, [Text.Encoding]::Unicode)
Copy-Item -LiteralPath (Join-Path $PSScriptRoot "online_installer\install.cmd") -Destination $temp

$sed = @"
[Version]
Class=IEXPRESS
SEDVersion=3
[Options]
PackagePurpose=InstallApp
ShowInstallProgramWindow=1
HideExtractAnimation=0
UseLongFileName=1
InsideCompressed=0
CAB_FixedSize=0
CAB_ResvCodeSigning=0
RebootMode=N
InstallPrompt=
DisplayLicense=
FinishMessage=
TargetName=$iexpressOutput
FriendlyName=Nexus AI Online Installer v$Version
AppLaunched=install.cmd
PostInstallCmd=<None>
AdminQuietInstCmd=install.cmd
UserQuietInstCmd=install.cmd
SourceFiles=SourceFiles
[Strings]
FILE0="install.ps1"
FILE1="install.cmd"
[SourceFiles]
SourceFiles0=$temp\
[SourceFiles0]
%FILE0%=
%FILE1%=
"@
$sedPath = Join-Path $temp "installer.sed"
Set-Content -LiteralPath $sedPath -Value $sed -Encoding Unicode
$process = Start-Process -FilePath "$env:WINDIR\System32\iexpress.exe" -ArgumentList @("/N", $sedPath) -PassThru -Wait
if ($process.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $iexpressOutput)) {
    throw "Không tạo được online installer."
}
Copy-Item -LiteralPath $iexpressOutput -Destination $output -Force
Get-Item -LiteralPath $output
