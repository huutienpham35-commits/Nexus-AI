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

$payloadRoot = Join-Path $temp "payload"
New-Item -ItemType Directory -Path $payloadRoot -Force | Out-Null
$include = @("app", "assets", "core", "database", "providers", "widgets", "ui", "config")
foreach ($name in $include) {
    $sourceDir = Join-Path $root $name
    $destination = Join-Path $payloadRoot $name
    New-Item -ItemType Directory -Path $destination -Force | Out-Null
    Get-ChildItem -LiteralPath $sourceDir -Force | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination $destination -Recurse -Force
    }
}
Get-ChildItem -LiteralPath $payloadRoot -Directory -Filter "__pycache__" -Recurse -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force
Get-ChildItem -LiteralPath $payloadRoot -File -Recurse -ErrorAction SilentlyContinue |
    Where-Object { $_.Extension -in @(".pyc", ".pyo") } |
    Remove-Item -Force
New-Item -ItemType Directory -Path (Join-Path $payloadRoot "frontend\dist") -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $root "frontend\dist\index.html") -Destination (Join-Path $payloadRoot "frontend\dist\index.html")
Copy-Item -LiteralPath (Join-Path $root "frontend\dist\vendor") -Destination (Join-Path $payloadRoot "frontend\dist\vendor") -Recurse -Force
Get-ChildItem -LiteralPath (Join-Path $root "frontend\dist") -File -Filter "app-icon*.png" | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $payloadRoot "frontend\dist") -Force
}
$requiredPayload = @(
    (Join-Path $payloadRoot "app\main.py"),
    (Join-Path $payloadRoot "core\config.py"),
    (Join-Path $payloadRoot "config\requirements-runtime.txt"),
    (Join-Path $payloadRoot "frontend\dist\index.html"),
    (Join-Path $payloadRoot "frontend\dist\app-icon-32.png"),
    (Join-Path $payloadRoot "frontend\dist\app-icon-60.png")
)
foreach ($required in $requiredPayload) {
    if (-not (Test-Path -LiteralPath $required)) { throw "Source payload thiếu tệp bắt buộc: $required" }
}
Compress-Archive -Path "$payloadRoot\*" -DestinationPath (Join-Path $temp "Nexus-AI-source.zip") -CompressionLevel Optimal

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
FILE2="Nexus-AI-source.zip"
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
if ($process.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $iexpressOutput)) {
    throw "Không tạo được online installer."
}
Copy-Item -LiteralPath $iexpressOutput -Destination $output -Force
Get-Item -LiteralPath $output
