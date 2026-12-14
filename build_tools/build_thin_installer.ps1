param([string]$Version="1.0.0")
$ErrorActionPreference="Stop"
$root=Split-Path -Parent $PSScriptRoot
$temp=Join-Path $env:TEMP "NexusAI-Thin-Installer-$Version"
$output=Join-Path $root "dist\Nexus-AI-v$Version.exe"
$iexpress=Join-Path $temp "Nexus-AI-v$Version.exe"
Remove-Item $temp -Recurse -Force -ErrorAction SilentlyContinue;New-Item -ItemType Directory $temp|Out-Null
$src=[IO.File]::ReadAllText((Join-Path $PSScriptRoot "thin_installer\install.ps1"),[Text.Encoding]::UTF8);[IO.File]::WriteAllText((Join-Path $temp "install.ps1"),$src,[Text.Encoding]::Unicode)
Copy-Item (Join-Path $PSScriptRoot "thin_installer\install.cmd") $temp
$payload=Join-Path $temp "payload";New-Item -ItemType Directory $payload|Out-Null;Copy-Item (Join-Path $root "dist\thin\Nexus AI.exe") $payload;Copy-Item (Join-Path $root "config\requirements-runtime.txt") $payload;Compress-Archive -Path "$payload\*" -DestinationPath (Join-Path $temp "Nexus-AI-thin.zip") -CompressionLevel Optimal
$sed=@"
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
TargetName=$iexpress
FriendlyName=Nexus AI v$Version
AppLaunched=install.cmd
PostInstallCmd=<None>
AdminQuietInstCmd=install.cmd
UserQuietInstCmd=install.cmd
SourceFiles=SourceFiles
[Strings]
FILE0="install.ps1"
FILE1="install.cmd"
FILE2="Nexus-AI-thin.zip"
[SourceFiles]
SourceFiles0=$temp\
[SourceFiles0]
%FILE0%=
%FILE1%=
%FILE2%=
"@
$sedPath=Join-Path $temp "installer.sed";Set-Content $sedPath $sed -Encoding Unicode;$p=Start-Process "$env:WINDIR\System32\iexpress.exe" -ArgumentList @("/N",$sedPath) -Wait -PassThru;if($p.ExitCode-ne 0-or-not(Test-Path $iexpress)){throw "Không tạo được installer."};Copy-Item $iexpress $output -Force;Get-Item $output
