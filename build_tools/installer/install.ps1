param(
    [string]$InstallRoot = "",
    [switch]$Silent,
    [switch]$NoLaunch
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.IO.Compression.FileSystem

if (-not $InstallRoot) {
    $InstallRoot = Join-Path $env:LOCALAPPDATA "Programs\Nexus AI"
}

$payload = Join-Path $PSScriptRoot "Nexus-AI-files.zip"
$desktop = [Environment]::GetFolderPath("Desktop")
$shortcutPath = Join-Path $desktop "Nexus AI.lnk"
$uninstallKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\NexusAI"
$appExe = Join-Path $InstallRoot "Nexus AI.exe"

function Set-Shortcut {
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = $appExe
    $shortcut.WorkingDirectory = $InstallRoot
    $shortcut.IconLocation = "$appExe,0"
    $shortcut.Description = "Nexus AI"
    $shortcut.Save()
}

function Register-Uninstaller {
    $uninstallScript = Join-Path $InstallRoot "Uninstall Nexus AI.ps1"
    $uninstallContent = @'
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
$answer = [System.Windows.Forms.MessageBox]::Show("Bạn có muốn gỡ cài đặt Nexus AI không? Dữ liệu trò chuyện trong AppData sẽ được giữ lại.", "Gỡ cài đặt Nexus AI", "YesNo", "Question")
if ($answer -ne "Yes") { exit 0 }
$appDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$desktopLink = Join-Path ([Environment]::GetFolderPath("Desktop")) "Nexus AI.lnk"
Remove-Item -LiteralPath $desktopLink -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\NexusAI" -Recurse -Force -ErrorAction SilentlyContinue
$cleanup = Join-Path $env:TEMP ("nexus-ai-uninstall-" + [guid]::NewGuid().ToString("N") + ".cmd")
@("@echo off", "timeout /t 2 /nobreak >nul", "rmdir /s /q `"$appDir`"", "del /q `"%~f0`"") | Set-Content -LiteralPath $cleanup -Encoding ASCII
Start-Process -FilePath $cleanup -WindowStyle Hidden
'@
    Set-Content -LiteralPath $uninstallScript -Value $uninstallContent -Encoding UTF8

    New-Item -Path $uninstallKey -Force | Out-Null
    Set-ItemProperty -Path $uninstallKey -Name DisplayName -Value "Nexus AI"
    Set-ItemProperty -Path $uninstallKey -Name DisplayVersion -Value "1.0.0"
    Set-ItemProperty -Path $uninstallKey -Name Publisher -Value "Phạm Hữu Tiến"
    Set-ItemProperty -Path $uninstallKey -Name DisplayIcon -Value $appExe
    Set-ItemProperty -Path $uninstallKey -Name InstallLocation -Value $InstallRoot
    Set-ItemProperty -Path $uninstallKey -Name UninstallString -Value "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$uninstallScript`""
    Set-ItemProperty -Path $uninstallKey -Name NoModify -Value 1 -Type DWord
    Set-ItemProperty -Path $uninstallKey -Name NoRepair -Value 1 -Type DWord
}

function Install-NexusAI([scriptblock]$OnProgress) {
    if (-not (Test-Path -LiteralPath $payload)) {
        throw "Không tìm thấy gói dữ liệu cài đặt."
    }

    Get-Process -Name "Nexus AI" -ErrorAction SilentlyContinue | Stop-Process -Force
    if (Test-Path -LiteralPath $InstallRoot) {
        Remove-Item -LiteralPath $InstallRoot -Recurse -Force
    }
    New-Item -ItemType Directory -Path $InstallRoot -Force | Out-Null

    $archive = [IO.Compression.ZipFile]::OpenRead($payload)
    try {
        $files = @($archive.Entries | Where-Object { $_.Name })
        $total = [Math]::Max(1, $files.Count)
        $index = 0
        foreach ($entry in $archive.Entries) {
            $relative = $entry.FullName.Replace("/", "\").TrimStart("\")
            $target = Join-Path $InstallRoot $relative
            if (-not $entry.Name) {
                New-Item -ItemType Directory -Path $target -Force | Out-Null
                continue
            }
            $parent = Split-Path -Parent $target
            if ($parent) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
            [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $target, $true)
            $index++
            & $OnProgress ([int](($index / $total) * 100)) $entry.FullName
        }
    } finally {
        $archive.Dispose()
    }

    $required = @(
        $appExe,
        (Join-Path $InstallRoot "_internal\frontend\dist\index.html"),
        (Join-Path $InstallRoot "_internal\PySide6\Qt6WebEngineCore.dll")
    )
    foreach ($path in $required) {
        if (-not (Test-Path -LiteralPath $path)) {
            throw "Cài đặt chưa đầy đủ: $path"
        }
    }

    Set-Shortcut
    Register-Uninstaller
}

if ($Silent) {
    Install-NexusAI { param($percent, $file) Write-Progress -Activity "Đang cài Nexus AI" -Status $file -PercentComplete $percent }
    if (-not $NoLaunch) { Start-Process -FilePath $appExe -WorkingDirectory $InstallRoot }
    exit 0
}

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$form = New-Object System.Windows.Forms.Form
$form.Text = "Cài đặt Nexus AI v1.0.0"
$form.StartPosition = "CenterScreen"
$form.ClientSize = New-Object Drawing.Size(560, 330)
$form.FormBorderStyle = "FixedDialog"
$form.MaximizeBox = $false
$form.BackColor = [Drawing.Color]::FromArgb(248, 239, 226)

$title = New-Object System.Windows.Forms.Label
$title.Text = "Nexus AI"
$title.Font = New-Object Drawing.Font("Segoe UI", 24, [Drawing.FontStyle]::Bold)
$title.Location = New-Object Drawing.Point(30, 24)
$title.AutoSize = $true
$form.Controls.Add($title)

$subtitle = New-Object System.Windows.Forms.Label
$subtitle.Text = "Trợ lý AI desktop cho Windows"
$subtitle.Font = New-Object Drawing.Font("Segoe UI", 10)
$subtitle.Location = New-Object Drawing.Point(34, 70)
$subtitle.AutoSize = $true
$form.Controls.Add($subtitle)

$pathLabel = New-Object System.Windows.Forms.Label
$pathLabel.Text = "Vị trí cài đặt: $InstallRoot"
$pathLabel.Location = New-Object Drawing.Point(34, 112)
$pathLabel.Size = New-Object Drawing.Size(490, 36)
$form.Controls.Add($pathLabel)

$status = New-Object System.Windows.Forms.Label
$status.Text = "Sẵn sàng cài đặt. Tất cả thư viện đã được đóng gói sẵn."
$status.Location = New-Object Drawing.Point(34, 158)
$status.Size = New-Object Drawing.Size(490, 40)
$form.Controls.Add($status)

$progress = New-Object System.Windows.Forms.ProgressBar
$progress.Location = New-Object Drawing.Point(34, 204)
$progress.Size = New-Object Drawing.Size(490, 20)
$progress.Minimum = 0
$progress.Maximum = 100
$form.Controls.Add($progress)

$installButton = New-Object System.Windows.Forms.Button
$installButton.Text = "CÀI ĐẶT"
$installButton.Font = New-Object Drawing.Font("Segoe UI", 10, [Drawing.FontStyle]::Bold)
$installButton.Location = New-Object Drawing.Point(370, 260)
$installButton.Size = New-Object Drawing.Size(154, 42)
$form.Controls.Add($installButton)
$script:installed = $false

$cancelButton = New-Object System.Windows.Forms.Button
$cancelButton.Text = "HỦY"
$cancelButton.Location = New-Object Drawing.Point(264, 260)
$cancelButton.Size = New-Object Drawing.Size(96, 42)
$cancelButton.Add_Click({ $form.Close() })
$form.Controls.Add($cancelButton)

$installButton.Add_Click({
    if ($script:installed) {
        Start-Process -FilePath $appExe -WorkingDirectory $InstallRoot
        $form.Close()
        return
    }
    $installButton.Enabled = $false
    $cancelButton.Enabled = $false
    try {
        Install-NexusAI {
            param($percent, $file)
            $progress.Value = [Math]::Min(100, [Math]::Max(0, $percent))
            $status.Text = "Đang cài đặt: $file"
            [System.Windows.Forms.Application]::DoEvents()
        }
        $progress.Value = 100
        $status.Text = "Cài đặt hoàn tất. Nexus AI đã sẵn sàng."
        $script:installed = $true
        $installButton.Text = "MỞ NEXUS AI"
        $installButton.Enabled = $true
        $cancelButton.Text = "ĐÓNG"
        $cancelButton.Enabled = $true
    } catch {
        $status.Text = "Cài đặt thất bại: $($_.Exception.Message)"
        [System.Windows.Forms.MessageBox]::Show($status.Text, "Nexus AI", "OK", "Error") | Out-Null
        $installButton.Enabled = $true
        $cancelButton.Enabled = $true
    }
})

[void]$form.ShowDialog()
