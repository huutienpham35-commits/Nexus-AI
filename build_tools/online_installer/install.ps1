param(
    [string]$InstallRoot = "",
    [string]$SourcePayload = "",
    [switch]$Silent,
    [switch]$NoLaunch
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class NexusDpi {
    [DllImport("user32.dll")]
    public static extern bool SetProcessDpiAwarenessContext(IntPtr value);
}
'@
try { [NexusDpi]::SetProcessDpiAwarenessContext([IntPtr](-4)) | Out-Null } catch {}

if (-not $InstallRoot) { $InstallRoot = Join-Path $env:LOCALAPPDATA "Programs\Nexus AI" }
$payload = if ($SourcePayload) { $SourcePayload } else { Join-Path $PSScriptRoot "Nexus-AI-source.zip" }
$logFile = Join-Path $env:TEMP "Nexus-AI-Installer.log"
$desktopLink = Join-Path ([Environment]::GetFolderPath("Desktop")) "Nexus AI.lnk"
$uninstallKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\NexusAI"
$script:installed = $false

function Write-InstallLog([string]$Message) {
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $Message"
    for ($attempt = 0; $attempt -lt 5; $attempt++) {
        try { Add-Content -LiteralPath $logFile -Value $line -Encoding UTF8; return }
        catch { Start-Sleep -Milliseconds 40 }
    }
}

function Find-Python {
    $commands = @(
        @{ File = "py.exe"; Args = @("-3.12") },
        @{ File = "py.exe"; Args = @("-3") },
        @{ File = "python.exe"; Args = @() }
    )
    foreach ($command in $commands) {
        try {
            $resolved = Get-Command $command.File -ErrorAction Stop
            & $resolved.Source @($command.Args) -c "import sys; assert sys.version_info >= (3, 11)" 2>$null
            if ($LASTEXITCODE -eq 0) { return $command }
        } catch {}
    }
    return $null
}

function Refresh-Path {
    $machine = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $user = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = "$machine;$user"
}

function Install-Python {
    $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
    if (-not $winget) { throw "Máy chưa có Python 3.11+ và không tìm thấy winget. Hãy cài Python 3.12 rồi thử lại." }
    & $winget.Source install --id Python.Python.3.12 --exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity
    if ($LASTEXITCODE -ne 0) { throw "Không cài được Python 3.12 (mã $LASTEXITCODE)." }
    Refresh-Path
}

function New-AppLauncher([string]$Pythonw, [string]$AppRoot) {
    $launcher = Join-Path $AppRoot "Launch Nexus AI.vbs"
    $dataDir = Join-Path $env:LOCALAPPDATA "NexusAI\InstalledData"
    $mainScript = Join-Path $AppRoot "app\main.py"
    $vbs = @"
Set shell = CreateObject("WScript.Shell")
shell.Environment("PROCESS")("NEXUS_DATA_DIR") = "$dataDir"
shell.CurrentDirectory = "$AppRoot"
shell.Run Chr(34) & "$Pythonw" & Chr(34) & " " & Chr(34) & "$mainScript" & Chr(34), 0, False
"@
    [IO.File]::WriteAllText($launcher, $vbs, [Text.Encoding]::Unicode)
    return $launcher
}

function New-DesktopShortcut([string]$Launcher, [string]$AppRoot) {
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($desktopLink)
    $shortcut.TargetPath = "$env:WINDIR\System32\wscript.exe"
    $shortcut.Arguments = "`"$Launcher`""
    $shortcut.WorkingDirectory = $AppRoot
    $shortcut.IconLocation = "$(Join-Path $AppRoot 'assets\icon.ico'),0"
    $shortcut.Description = "Nexus AI"
    $shortcut.Save()
}

function Register-Uninstaller([string]$AppRoot) {
    $uninstallScript = Join-Path $AppRoot "Uninstall Nexus AI.ps1"
    $content = @'
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
$answer = [System.Windows.Forms.MessageBox]::Show("Bạn có muốn gỡ cài đặt Nexus AI không? Dữ liệu trò chuyện trong AppData sẽ được giữ lại.", "Gỡ cài đặt Nexus AI", "YesNo", "Question")
if ($answer -ne "Yes") { exit 0 }
$appDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Remove-Item -LiteralPath (Join-Path ([Environment]::GetFolderPath("Desktop")) "Nexus AI.lnk") -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\NexusAI" -Recurse -Force -ErrorAction SilentlyContinue
$cleanup = Join-Path $env:TEMP ("nexus-ai-uninstall-" + [guid]::NewGuid().ToString("N") + ".cmd")
@("@echo off", "timeout /t 2 /nobreak >nul", "rmdir /s /q `"$appDir`"", "del /q `"%~f0`"") | Set-Content -LiteralPath $cleanup -Encoding ASCII
Start-Process -FilePath $cleanup -WindowStyle Hidden
'@
    Set-Content -LiteralPath $uninstallScript -Value $content -Encoding UTF8
    New-Item -Path $uninstallKey -Force | Out-Null
    Set-ItemProperty -Path $uninstallKey -Name DisplayName -Value "Nexus AI"
    Set-ItemProperty -Path $uninstallKey -Name DisplayVersion -Value "1.0.0"
    Set-ItemProperty -Path $uninstallKey -Name Publisher -Value "Phạm Hữu Tiến"
    Set-ItemProperty -Path $uninstallKey -Name DisplayIcon -Value (Join-Path $AppRoot "assets\icon.ico")
    Set-ItemProperty -Path $uninstallKey -Name InstallLocation -Value $AppRoot
    Set-ItemProperty -Path $uninstallKey -Name UninstallString -Value "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$uninstallScript`""
}

function Install-NexusAI([scriptblock]$OnStep) {
    Set-Content -LiteralPath $logFile -Value "Nexus AI Source Installer v1.0.0" -Encoding UTF8
    if (-not (Test-Path -LiteralPath $payload)) { throw "Không tìm thấy gói ứng dụng trong installer." }

    & $OnStep 5 "Đang chuẩn bị..."
    $workRoot = "$InstallRoot.installing"
    $backupRoot = "$InstallRoot.previous"
    Remove-Item -LiteralPath $workRoot -Recurse -Force -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Path $workRoot -Force | Out-Null
    Expand-Archive -LiteralPath $payload -DestinationPath $workRoot -Force

    & $OnStep 18 "Đang kiểm tra Python..."
    $python = Find-Python
    if (-not $python) {
        & $OnStep 22 "Đang cài Python 3.12..."
        Install-Python
        $python = Find-Python
        if (-not $python) { throw "Đã cài Python nhưng chưa tìm thấy Python 3.11 trở lên." }
    }

    & $OnStep 32 "Đang tạo môi trường thư viện riêng..."
    $venv = Join-Path $workRoot ".venv"
    $resolvedPython = (Get-Command $python.File -ErrorAction Stop).Source
    & $resolvedPython @($python.Args) -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw "Không tạo được môi trường Python riêng." }
    $venvPython = Join-Path $venv "Scripts\python.exe"

    & $OnStep 42 "Đang cập nhật trình cài thư viện..."
    & $venvPython -m pip install --disable-pip-version-check --upgrade pip wheel
    if ($LASTEXITCODE -ne 0) { throw "Không cập nhật được pip." }

    & $OnStep 52 "Đang cài thư viện giao diện và AI..."
    & $venvPython -m pip install --disable-pip-version-check -r (Join-Path $workRoot "config\requirements-runtime.txt")
    if ($LASTEXITCODE -ne 0) { throw "Không cài được thư viện Python." }

    & $OnStep 90 "Đang kiểm tra ứng dụng..."
    $required = @(
        (Join-Path $workRoot "app\main.py"),
        (Join-Path $workRoot "frontend\dist\index.html"),
        (Join-Path $venv "Lib\site-packages\PySide6\QtWebEngineCore.pyd"),
        (Join-Path $venv "Scripts\pythonw.exe")
    )
    foreach ($path in $required) { if (-not (Test-Path -LiteralPath $path)) { throw "Cài đặt thiếu tệp: $path" } }

    & $OnStep 97 "Đang hoàn tất cài đặt..."
    Get-Process -Name "Nexus AI" -ErrorAction SilentlyContinue | Stop-Process -Force
    Remove-Item -LiteralPath $backupRoot -Recurse -Force -ErrorAction SilentlyContinue
    if (Test-Path -LiteralPath $InstallRoot) { Move-Item -LiteralPath $InstallRoot -Destination $backupRoot -Force }
    try { Move-Item -LiteralPath $workRoot -Destination $InstallRoot -Force }
    catch {
        if ((Test-Path -LiteralPath $backupRoot) -and -not (Test-Path -LiteralPath $InstallRoot)) { Move-Item -LiteralPath $backupRoot -Destination $InstallRoot -Force }
        throw
    }
    Remove-Item -LiteralPath $backupRoot -Recurse -Force -ErrorAction SilentlyContinue
    $pythonw = Join-Path $InstallRoot ".venv\Scripts\pythonw.exe"
    $launcher = New-AppLauncher $pythonw $InstallRoot
    New-DesktopShortcut $launcher $InstallRoot
    Register-Uninstaller $InstallRoot
    & $OnStep 100 "Cài đặt hoàn tất."
    if (-not $NoLaunch) { Start-Process -FilePath "$env:WINDIR\System32\wscript.exe" -ArgumentList "`"$launcher`"" -WorkingDirectory $InstallRoot }
}

if ($Silent) {
    try { Install-NexusAI { param($percent, $message) Write-InstallLog "$percent% $message" }; exit 0 }
    catch { Write-InstallLog "LỖI: $($_.Exception.ToString())"; exit 1 }
}

[System.Windows.Forms.Application]::EnableVisualStyles()
$form = New-Object System.Windows.Forms.Form
$form.Text = "Cài đặt Nexus AI v1.0.0"
$form.StartPosition = "CenterScreen"
$form.ClientSize = New-Object Drawing.Size(680, 390)
$form.FormBorderStyle = "FixedDialog"
$form.MaximizeBox = $false
$form.BackColor = [Drawing.Color]::FromArgb(250, 247, 242)
$form.Font = New-Object Drawing.Font("Segoe UI", 9)

$header = New-Object System.Windows.Forms.Panel
$header.Location = New-Object Drawing.Point(0, 0)
$header.Size = New-Object Drawing.Size(680, 96)
$header.BackColor = [Drawing.Color]::FromArgb(34, 27, 47)
$form.Controls.Add($header)

$title = New-Object System.Windows.Forms.Label
$title.Text = "Nexus AI"
$title.ForeColor = [Drawing.Color]::White
$title.Font = New-Object Drawing.Font("Segoe UI", 25, [Drawing.FontStyle]::Bold)
$title.Location = New-Object Drawing.Point(34, 18)
$title.AutoSize = $true
$header.Controls.Add($title)

$pathLabel = New-Object System.Windows.Forms.Label
$pathLabel.Text = "VỊ TRÍ CÀI ĐẶT"
$pathLabel.Font = New-Object Drawing.Font("Segoe UI", 9, [Drawing.FontStyle]::Bold)
$pathLabel.ForeColor = [Drawing.Color]::FromArgb(75, 63, 84)
$pathLabel.Location = New-Object Drawing.Point(36, 118)
$pathLabel.AutoSize = $true
$form.Controls.Add($pathLabel)

$pathBox = New-Object System.Windows.Forms.TextBox
$pathBox.Text = $InstallRoot
$pathBox.Location = New-Object Drawing.Point(38, 144)
$pathBox.Size = New-Object Drawing.Size(510, 28)
$pathBox.Font = New-Object Drawing.Font("Segoe UI", 10)
$form.Controls.Add($pathBox)

$browse = New-Object System.Windows.Forms.Button
$browse.Text = "CHỌN..."
$browse.Location = New-Object Drawing.Point(558, 142)
$browse.Size = New-Object Drawing.Size(86, 31)
$browse.Add_Click({
    $dialog = New-Object System.Windows.Forms.FolderBrowserDialog
    $dialog.Description = "Chọn thư mục cài đặt Nexus AI"
    $dialog.SelectedPath = $pathBox.Text
    if ($dialog.ShowDialog() -eq "OK") { $pathBox.Text = Join-Path $dialog.SelectedPath "Nexus AI" }
})
$form.Controls.Add($browse)

$status = New-Object System.Windows.Forms.Label
$status.Text = "Sẵn sàng cài đặt thư viện. Cần kết nối Internet."
$status.Location = New-Object Drawing.Point(38, 196)
$status.Size = New-Object Drawing.Size(606, 42)
$form.Controls.Add($status)

$progress = New-Object System.Windows.Forms.ProgressBar
$progress.Location = New-Object Drawing.Point(38, 242)
$progress.Size = New-Object Drawing.Size(606, 24)
$form.Controls.Add($progress)

$percentLabel = New-Object System.Windows.Forms.Label
$percentLabel.Text = "0%"
$percentLabel.Font = New-Object Drawing.Font("Segoe UI", 9, [Drawing.FontStyle]::Bold)
$percentLabel.Location = New-Object Drawing.Point(600, 272)
$percentLabel.Size = New-Object Drawing.Size(44, 24)
$percentLabel.TextAlign = "MiddleRight"
$form.Controls.Add($percentLabel)

$cancel = New-Object System.Windows.Forms.Button
$cancel.Text = "HỦY"
$cancel.Location = New-Object Drawing.Point(382, 320)
$cancel.Size = New-Object Drawing.Size(118, 42)
$form.Controls.Add($cancel)

$install = New-Object System.Windows.Forms.Button
$install.Text = "CÀI ĐẶT"
$install.Font = New-Object Drawing.Font("Segoe UI", 9, [Drawing.FontStyle]::Bold)
$install.Location = New-Object Drawing.Point(510, 320)
$install.Size = New-Object Drawing.Size(134, 42)
$install.BackColor = [Drawing.Color]::FromArgb(124, 77, 255)
$install.ForeColor = [Drawing.Color]::White
$install.FlatStyle = "Flat"
$form.Controls.Add($install)

$script:worker = $null
$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 250
$timer.Add_Tick({
    if (Test-Path $logFile) {
        $last = Get-Content $logFile -Tail 1 -ErrorAction SilentlyContinue
        if ($last -match '\s(\d{1,3})%\s(.+)$') { $progress.Value = [int]$matches[1]; $percentLabel.Text = "$($matches[1])%"; $status.Text = $matches[2] }
    }
    if ($script:worker -and $script:worker.HasExited) {
        $timer.Stop(); $pathBox.Enabled = $true; $browse.Enabled = $true; $cancel.Enabled = $true
        if ($script:worker.ExitCode -eq 0) { $script:installed = $true; $progress.Value = 100; $percentLabel.Text = "100%"; $status.Text = "Cài đặt hoàn tất."; $install.Text = "MỞ NEXUS AI"; $install.Enabled = $true; $cancel.Text = "ĐÓNG" }
        else { $status.Text = "Cài đặt thất bại. Xem log: $logFile"; $install.Text = "THỬ LẠI"; $install.Enabled = $true; [System.Windows.Forms.MessageBox]::Show("Quá trình cài đặt gặp lỗi.`n`nLog: $logFile", "Nexus AI", "OK", "Error") | Out-Null }
        $script:worker = $null
    }
})

$cancel.Add_Click({ if ($script:worker -and -not $script:worker.HasExited) { Stop-Process -Id $script:worker.Id -Force; $timer.Stop(); $status.Text = "Đã hủy cài đặt."; $install.Enabled = $true; $pathBox.Enabled = $true; $browse.Enabled = $true; $script:worker = $null } else { $form.Close() } })
$install.Add_Click({
    if ($script:installed) { $launcher = Join-Path $InstallRoot "Launch Nexus AI.vbs"; Start-Process "$env:WINDIR\System32\wscript.exe" -ArgumentList "`"$launcher`"" -WorkingDirectory $InstallRoot; $form.Close(); return }
    $selected = $pathBox.Text.Trim(); if (-not [IO.Path]::IsPathRooted($selected)) { [System.Windows.Forms.MessageBox]::Show("Hãy nhập đường dẫn đầy đủ.") | Out-Null; return }
    $InstallRoot = $selected; $install.Enabled = $false; $pathBox.Enabled = $false; $browse.Enabled = $false; Remove-Item $logFile -Force -ErrorAction SilentlyContinue
    $sourceArg = if ($SourcePayload) { " -SourcePayload `"$SourcePayload`"" } else { "" }
    $args = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -InstallRoot `"$InstallRoot`"$sourceArg -Silent -NoLaunch"
    $script:worker = Start-Process powershell.exe -ArgumentList $args -WindowStyle Hidden -PassThru; $timer.Start()
})

[void]$form.ShowDialog()
