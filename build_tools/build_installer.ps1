param([string]$Version = "1.0.0")

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$dist = Join-Path $root "dist\Nexus AI"
$temp = Join-Path $env:TEMP "NexusAI-Installer-$Version"
$output = Join-Path $root "dist\Nexus-AI-v$Version-Setup.exe"
$iexpressOutput = Join-Path $temp "Nexus-AI-v$Version-Setup.exe"

if (-not (Test-Path -LiteralPath (Join-Path $dist "Nexus AI.exe"))) {
    throw "Hãy chạy run_build.bat trước khi tạo installer."
}

Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $output -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Path $temp -Force | Out-Null
$installerSource = Join-Path $PSScriptRoot "installer\install.ps1"
$installerText = [IO.File]::ReadAllText($installerSource, [Text.Encoding]::UTF8)
[IO.File]::WriteAllText((Join-Path $temp "install.ps1"), $installerText, [Text.Encoding]::Unicode)
Copy-Item -LiteralPath (Join-Path $PSScriptRoot "installer\install.cmd") -Destination $temp
Compress-Archive -Path "$dist\*" -DestinationPath (Join-Path $temp "Nexus-AI-files.zip") -CompressionLevel Optimal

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
FriendlyName=Nexus AI v$Version
AppLaunched=install.cmd
PostInstallCmd=<None>
AdminQuietInstCmd=install.cmd
UserQuietInstCmd=install.cmd
SourceFiles=SourceFiles
[Strings]
FILE0="Nexus-AI-files.zip"
FILE1="install.ps1"
FILE2="install.cmd"
[SourceFiles]
SourceFiles0=$temp\
[SourceFiles0]
%FILE0%=
%FILE1%=
%FILE2%=
"@
$sedPath = Join-Path $temp "installer.sed"
Set-Content -LiteralPath $sedPath -Value $sed -Encoding Unicode
$process = Start-Process -FilePath "$env:WINDIR\System32\iexpress.exe" -ArgumentList @("/N", $sedPath) -PassThru -Wait
if ($process.ExitCode -ne 0) { throw "IExpress kết thúc với mã $($process.ExitCode)." }
if (-not (Test-Path -LiteralPath $iexpressOutput)) { throw "Không tạo được installer." }
Copy-Item -LiteralPath $iexpressOutput -Destination $output -Force
Get-Item -LiteralPath $output
