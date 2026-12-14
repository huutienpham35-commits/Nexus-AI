param(
    [string]$InstallRoot = "",
    [string]$PackageArchive = "",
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

if (-not $InstallRoot) {
    $InstallRoot = Join-Path $env:LOCALAPPDATA "Programs\Nexus AI"
}

$packageUrl = "https://github.com/huutienpham35-commits/Nexus-AI/releases/download/v1.0.0/Nexus-AI-v1.0.0-Windows-x64.zip"
$packageSha256 = "D10E10EA8C92A9771E95F7FA71D0C927F41F529A389E1E70337E4C4AE58B8EBC"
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

function Download-Package([string]$Url, [string]$Destination, [scriptblock]$OnStep) {
    Remove-Item -LiteralPath $Destination -Force -ErrorAction SilentlyContinue
    $bits = Get-Command Start-BitsTransfer -ErrorAction SilentlyContinue
    if ($bits) {
        $displayName = "Nexus AI v1.0.0 " + [guid]::NewGuid().ToString("N")
        Start-BitsTransfer -Source $Url -Destination $Destination -DisplayName $displayName -Description "Đang tải ứng dụng" -Asynchronous
        $job = Get-BitsTransfer -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -eq $displayName } | Select-Object -First 1
        if (-not $job) { throw "Không tạo được tác vụ tải nền BITS." }
        try {
            $lastPercent = -1
            while ($true) {
                $job = Get-BitsTransfer -Id $job.JobId -ErrorAction Stop
                if ($job.JobState -eq "Transferred") {
                    Complete-BitsTransfer -BitsJob $job
                    break
                }
                if ($job.JobState -eq "TransientError") {
                    Resume-BitsTransfer -BitsJob $job -Asynchronous | Out-Null
                } elseif ($job.JobState -in @("Error", "Cancelled", "Acknowledged")) {
                    throw "BITS tải thất bại: $($job.ErrorDescription)"
                }
                $received = [double]$job.BytesTransferred
                $totalRaw = [double]$job.BytesTotal
                if ($totalRaw -ge 18446744073709500000 -or $totalRaw -le 0) {
                    if ($lastPercent -ne 0) {
                        $lastPercent = 0
                        $doneMb = [Math]::Round($received / 1MB, 1)
                        & $OnStep 5 "Đang kết nối máy chủ tải... $doneMb MB"
                    }
                } else {
                    $downloadPercent = [Math]::Min(100, [int](($received / $totalRaw) * 100))
                    if ($downloadPercent -ne $lastPercent) {
                        $lastPercent = $downloadPercent
                        $progressPercent = 5 + [int]($downloadPercent * 0.40)
                        $doneMb = [Math]::Round($received / 1MB, 1)
                        $totalMb = [Math]::Round($totalRaw / 1MB, 1)
                        & $OnStep $progressPercent "Đang tải ứng dụng... $doneMb MB / $totalMb MB"
                    }
                }
                Start-Sleep -Milliseconds 300
            }
        } catch {
            if ($job) { Remove-BitsTransfer -BitsJob $job -ErrorAction SilentlyContinue }
            throw
        }
        return
    }

    $lastError = $null
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        try {
            & $OnStep 5 "Đang tải ứng dụng... lần $attempt/3"
            Invoke-WebRequest -Uri $Url -OutFile $Destination -UseBasicParsing -TimeoutSec 1800
            return
        } catch {
            $lastError = $_
            Remove-Item -LiteralPath $Destination -Force -ErrorAction SilentlyContinue
            if ($attempt -lt 3) { Start-Sleep -Seconds (2 * $attempt) }
        }
    }
    throw $lastError
}

function New-DesktopShortcut([string]$Executable, [string]$AppRoot) {
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($desktopLink)
    $shortcut.TargetPath = $Executable
    $shortcut.WorkingDirectory = $AppRoot
    $icon = Join-Path $AppRoot "assets\icon.ico"
    $shortcut.IconLocation = "$icon,0"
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
    Set-Content -LiteralPath $logFile -Value "Nexus AI Binary Installer v1.0.0" -Encoding UTF8
    & $OnStep 3 "Đang kết nối..."
    if (-not $PackageArchive) {
        try { Invoke-WebRequest -Uri "https://github.com" -Method Head -UseBasicParsing -TimeoutSec 20 | Out-Null }
        catch { throw "Không kết nối được Internet hoặc GitHub." }
    }

    $download = Join-Path $env:TEMP "Nexus-AI-v1.0.0-Windows-x64.zip"
    if ($PackageArchive) {
        & $OnStep 45 "Đang đọc gói ứng dụng..."
        $sourceFull = [IO.Path]::GetFullPath($PackageArchive)
        $downloadFull = [IO.Path]::GetFullPath($download)
        if ($sourceFull -ne $downloadFull) {
            Copy-Item -LiteralPath $PackageArchive -Destination $download -Force
        }
    } else {
        & $OnStep 5 "Đang tải Nexus AI..."
        Download-Package $packageUrl $download $OnStep
    }

    & $OnStep 46 "Đang xác minh gói ứng dụng..."
    $actualHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $download).Hash
    if ($actualHash -ne $packageSha256) {
        Remove-Item -LiteralPath $download -Force -ErrorAction SilentlyContinue
        throw "Gói tải về không hợp lệ hoặc chưa hoàn tất. Hãy thử lại."
    }

    & $OnStep 48 "Đang chuẩn bị..."
    $extract = Join-Path $env:TEMP ("Nexus-AI-package-" + [guid]::NewGuid().ToString("N"))
    Expand-Archive -LiteralPath $download -DestinationPath $extract -Force
    $binary = Get-ChildItem -LiteralPath $extract -Filter "Nexus AI.exe" -File -Recurse | Select-Object -First 1
    if (-not $binary) { throw "Gói ứng dụng không hợp lệ hoặc thiếu Nexus AI.exe." }
    $packagePath = $binary.Directory.FullName
    $workRoot = "$InstallRoot.installing"
    $backupRoot = "$InstallRoot.previous"
    Remove-Item -LiteralPath $workRoot -Recurse -Force -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Path $workRoot -Force | Out-Null
    Copy-Item -Path (Join-Path $packagePath "*") -Destination $workRoot -Recurse -Force
    Remove-Item -LiteralPath $extract -Recurse -Force -ErrorAction SilentlyContinue

    & $OnStep 88 "Đang kiểm tra ứng dụng..."
    $required = @(
        (Join-Path $workRoot "Nexus AI.exe"),
        (Join-Path $workRoot "_internal\frontend\dist\index.html"),
        (Join-Path $workRoot "_internal\PySide6\Qt6WebEngineCore.dll")
    )
    foreach ($path in $required) {
        if (-not (Test-Path -LiteralPath $path)) { throw "Cài đặt thiếu tệp: $path" }
    }

    & $OnStep 97 "Đang hoàn tất cài đặt..."
    Get-Process -Name "Nexus AI" -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Milliseconds 500
    Remove-Item -LiteralPath $backupRoot -Recurse -Force -ErrorAction SilentlyContinue
    if (Test-Path -LiteralPath $InstallRoot) {
        Move-Item -LiteralPath $InstallRoot -Destination $backupRoot -Force
    }
    try {
        Move-Item -LiteralPath $workRoot -Destination $InstallRoot -Force
    } catch {
        if ((Test-Path -LiteralPath $backupRoot) -and -not (Test-Path -LiteralPath $InstallRoot)) {
            Move-Item -LiteralPath $backupRoot -Destination $InstallRoot -Force
        }
        throw
    }
    Remove-Item -LiteralPath $backupRoot -Recurse -Force -ErrorAction SilentlyContinue
    $appExe = Join-Path $InstallRoot "Nexus AI.exe"
    New-DesktopShortcut $appExe $InstallRoot
    Register-Uninstaller $InstallRoot
    & $OnStep 100 "Cài đặt hoàn tất."

    if (-not $NoLaunch) {
        Start-Process -FilePath $appExe -WorkingDirectory $InstallRoot
    }
}

if ($Silent) {
    try {
        Install-NexusAI { param($percent, $message) Write-InstallLog "$percent% $message"; Write-Progress -Activity "Cài đặt Nexus AI" -Status $message -PercentComplete $percent }
        exit 0
    } catch {
        Write-InstallLog "LỖI: $($_.Exception.ToString())"
        exit 1
    }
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
    $dialog.ShowNewFolderButton = $true
    if ($dialog.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
        $pathBox.Text = Join-Path $dialog.SelectedPath "Nexus AI"
    }
})
$form.Controls.Add($browse)

$status = New-Object System.Windows.Forms.Label
$status.Text = "Sẵn sàng tải và cài đặt Nexus AI. Cần kết nối Internet."
$status.Location = New-Object Drawing.Point(38, 196)
$status.Size = New-Object Drawing.Size(606, 42)
$form.Controls.Add($status)

$progress = New-Object System.Windows.Forms.ProgressBar
$progress.Location = New-Object Drawing.Point(38, 242)
$progress.Size = New-Object Drawing.Size(606, 24)
$progress.Style = "Continuous"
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

$script:installProcess = $null
$script:closeRequested = $false

$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 250
$timer.Add_Tick({
    if (Test-Path -LiteralPath $logFile) {
        $last = Get-Content -LiteralPath $logFile -Tail 1 -ErrorAction SilentlyContinue
        if ($last -match '\s(\d{1,3})%\s(.+)$') {
            $value = [Math]::Min(100, [Math]::Max(0, [int]$matches[1]))
            $progress.Value = $value
            $percentLabel.Text = "$value%"
            $status.Text = $matches[2]
        }
    }
    if ($script:installProcess -and $script:installProcess.HasExited) {
        $timer.Stop()
        $pathBox.Enabled = $true
        $browse.Enabled = $true
        $cancel.Enabled = $true
        if ($script:installProcess.ExitCode -eq 0) {
            $script:installed = $true
            $progress.Value = 100
            $percentLabel.Text = "100%"
            $status.Text = "Cài đặt hoàn tất. Nexus AI đã sẵn sàng."
            $install.Text = "MỞ NEXUS AI"
            $install.Enabled = $true
            $cancel.Text = "ĐÓNG"
        } else {
            $status.Text = "Cài đặt thất bại. Xem log: $logFile"
            $install.Text = "THỬ LẠI"
            $install.Enabled = $true
            [System.Windows.Forms.MessageBox]::Show("Quá trình cài đặt gặp lỗi.`n`nLog: $logFile", "Nexus AI", "OK", "Error") | Out-Null
        }
        $script:installProcess = $null
    }
})

$cancel.Add_Click({
    if ($script:installProcess -and -not $script:installProcess.HasExited) {
        $answer = [System.Windows.Forms.MessageBox]::Show("Cài đặt đang chạy. Bạn có muốn hủy không?", "Nexus AI", "YesNo", "Warning")
        if ($answer -eq "Yes") {
            Stop-Process -Id $script:installProcess.Id -Force -ErrorAction SilentlyContinue
            $timer.Stop()
            $status.Text = "Đã hủy cài đặt."
            $install.Enabled = $true
            $pathBox.Enabled = $true
            $browse.Enabled = $true
            $cancel.Enabled = $true
            $script:installProcess = $null
        }
    } else { $form.Close() }
})

$install.Add_Click({
    if ($script:installed) {
        $appExe = Join-Path $InstallRoot "Nexus AI.exe"
        Start-Process -FilePath $appExe -WorkingDirectory $InstallRoot
        $form.Close()
        return
    }
    $selectedPath = $pathBox.Text.Trim()
    if (-not $selectedPath -or -not [IO.Path]::IsPathRooted($selectedPath)) {
        [System.Windows.Forms.MessageBox]::Show("Hãy nhập một đường dẫn cài đặt đầy đủ.", "Nexus AI", "OK", "Warning") | Out-Null
        return
    }
    $InstallRoot = $selectedPath
    $install.Enabled = $false
    $pathBox.Enabled = $false
    $browse.Enabled = $false
    $progress.Value = 0
    $percentLabel.Text = "0%"
    $status.Text = "Đang khởi động trình cài đặt nền..."
    Remove-Item -LiteralPath $logFile -Force -ErrorAction SilentlyContinue
    $packageArgument = if ($PackageArchive) { " -PackageArchive `"$PackageArchive`"" } else { "" }
    $arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -InstallRoot `"$InstallRoot`"$packageArgument -Silent -NoLaunch"
    $script:installProcess = Start-Process -FilePath "powershell.exe" -ArgumentList $arguments -WindowStyle Hidden -PassThru
    $timer.Start()
})

$form.Add_FormClosing({ param($sender, $eventArgs)
    if ($script:installProcess -and -not $script:installProcess.HasExited) {
        $eventArgs.Cancel = $true
        $cancel.PerformClick()
    }
})

[void]$form.ShowDialog()
