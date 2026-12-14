param(
    [string]$InstallRoot = "",
    [string]$SourceArchive = "",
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

$repoArchive = "https://github.com/huutienpham35-commits/Nexus-AI/archive/refs/tags/v1.0.0.zip"
$logFile = Join-Path $env:TEMP "Nexus-AI-Installer.log"
$desktopLink = Join-Path ([Environment]::GetFolderPath("Desktop")) "Nexus AI.lnk"
$uninstallKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\NexusAI"
$script:installed = $false

function Write-InstallLog([string]$Message) {
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $Message"
    Add-Content -LiteralPath $logFile -Value $line -Encoding UTF8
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

function Install-WingetPackage([string]$Id, [string]$Label) {
    $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
    if (-not $winget) {
        throw "Không tìm thấy winget để tự động cài $Label. Hãy cập nhật App Installer từ Microsoft Store rồi chạy lại."
    }
    Write-InstallLog "Đang cài $Label qua winget ($Id)"
    & $winget.Source install --id $Id --exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity
    if ($LASTEXITCODE -ne 0) { throw "Không cài được $Label (mã $LASTEXITCODE)." }
    Refresh-Path
}

function New-DesktopShortcut([string]$Pythonw, [string]$AppRoot) {
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($desktopLink)
    $shortcut.TargetPath = $Pythonw
    $shortcut.Arguments = "`"$(Join-Path $AppRoot 'app\main.py')`""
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
$answer = [System.Windows.Forms.MessageBox]::Show("Bạn có muốn gỡ Nexus AI và môi trường thư viện không? Dữ liệu trò chuyện trong AppData sẽ được giữ lại.", "Gỡ cài đặt Nexus AI", "YesNo", "Question")
if ($answer -ne "Yes") { exit 0 }
$appDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Remove-Item -LiteralPath (Join-Path ([Environment]::GetFolderPath("Desktop")) "Nexus AI.lnk") -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\NexusAI" -Recurse -Force -ErrorAction SilentlyContinue
$cleanup = Join-Path $env:TEMP ("nexus-ai-source-uninstall-" + [guid]::NewGuid().ToString("N") + ".cmd")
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
    Set-Content -LiteralPath $logFile -Value "Nexus AI Online Installer v1.0.0" -Encoding UTF8
    & $OnStep 5 "Đang kiểm tra kết nối Internet..."
    if (-not $SourceArchive) {
        try { Invoke-WebRequest -Uri "https://github.com" -Method Head -UseBasicParsing -TimeoutSec 20 | Out-Null }
        catch { throw "Không kết nối được Internet hoặc GitHub." }
    }

    & $OnStep 12 "Đang kiểm tra Python 3.11 trở lên..."
    $python = Find-Python
    if (-not $python) {
        & $OnStep 16 "Đang cài Python 3.12..."
        Install-WingetPackage "Python.Python.3.12" "Python 3.12"
        $python = Find-Python
        if (-not $python) { throw "Đã cài Python nhưng không tìm thấy lệnh Python 3.11 trở lên." }
    }

    & $OnStep 22 "Đang kiểm tra Node.js..."
    $node = Get-Command node.exe -ErrorAction SilentlyContinue
    if (-not $node) {
        & $OnStep 26 "Đang cài Node.js LTS..."
        Install-WingetPackage "OpenJS.NodeJS.LTS" "Node.js LTS"
        $node = Get-Command node.exe -ErrorAction SilentlyContinue
        if (-not $node) { throw "Đã cài Node.js nhưng chưa tìm thấy node.exe." }
    }

    $download = Join-Path $env:TEMP "Nexus-AI-v1.0.0-source.zip"
    & $OnStep 32 "Đang tải mã nguồn Nexus AI..."
    if ($SourceArchive) {
        Copy-Item -LiteralPath $SourceArchive -Destination $download -Force
    } else {
        Invoke-WebRequest -Uri $repoArchive -OutFile $download -UseBasicParsing
    }

    & $OnStep 42 "Đang chuẩn bị mã nguồn..."
    $extract = Join-Path $env:TEMP ("Nexus-AI-source-" + [guid]::NewGuid().ToString("N"))
    Expand-Archive -LiteralPath $download -DestinationPath $extract -Force
    if ((Test-Path -LiteralPath (Join-Path $extract "app\main.py")) -and (Test-Path -LiteralPath (Join-Path $extract "config"))) {
        $sourcePath = $extract
    } else {
        $wrapper = Get-ChildItem -LiteralPath $extract -Directory | Where-Object {
            (Test-Path -LiteralPath (Join-Path $_.FullName "app\main.py")) -and
            (Test-Path -LiteralPath (Join-Path $_.FullName "config"))
        } | Select-Object -First 1
        if (-not $wrapper) { throw "Gói mã nguồn không hợp lệ hoặc thiếu app/config." }
        $sourcePath = $wrapper.FullName
    }
    $workRoot = "$InstallRoot.installing"
    $backupRoot = "$InstallRoot.previous"
    Remove-Item -LiteralPath $workRoot -Recurse -Force -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Path $workRoot -Force | Out-Null
    Copy-Item -Path (Join-Path $sourcePath "*") -Destination $workRoot -Recurse -Force
    Remove-Item -LiteralPath $extract -Recurse -Force -ErrorAction SilentlyContinue

    & $OnStep 50 "Đang tạo môi trường Python riêng..."
    $venv = Join-Path $workRoot ".venv"
    $resolvedPython = (Get-Command $python.File -ErrorAction Stop).Source
    & $resolvedPython @($python.Args) -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw "Không tạo được môi trường Python." }
    $venvPython = Join-Path $venv "Scripts\python.exe"
    $venvPythonw = Join-Path $venv "Scripts\pythonw.exe"

    & $OnStep 58 "Đang cập nhật trình cài thư viện Python..."
    & $venvPython -m pip install --disable-pip-version-check --upgrade pip wheel
    if ($LASTEXITCODE -ne 0) { throw "Không cập nhật được pip." }

    & $OnStep 65 "Đang cài các thư viện AI và giao diện..."
    & $venvPython -m pip install --disable-pip-version-check -r (Join-Path $workRoot "config\requirements-runtime.txt")
    if ($LASTEXITCODE -ne 0) { throw "Không cài được thư viện Python. Xem log tại $logFile" }

    & $OnStep 86 "Đang biên dịch giao diện Nexus AI..."
    Push-Location $workRoot
    try { & $node.Source (Join-Path $workRoot "build_tools\compile_frontend.js") }
    finally { Pop-Location }
    if ($LASTEXITCODE -ne 0) { throw "Không biên dịch được giao diện frontend." }

    & $OnStep 94 "Đang kiểm tra và tạo shortcut..."
    $required = @(
        (Join-Path $workRoot "app\main.py"),
        (Join-Path $workRoot "frontend\dist\index.html"),
        (Join-Path $venv "Lib\site-packages\PySide6\QtWebEngineCore.pyd"),
        $venvPythonw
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
    $venvPythonw = Join-Path $InstallRoot ".venv\Scripts\pythonw.exe"
    New-DesktopShortcut $venvPythonw $InstallRoot
    Register-Uninstaller $InstallRoot
    & $OnStep 100 "Cài đặt hoàn tất."

    if (-not $NoLaunch) {
        Start-Process -FilePath $venvPythonw -ArgumentList "`"$(Join-Path $InstallRoot 'app\main.py')`"" -WorkingDirectory $InstallRoot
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
$status.Text = "Sẵn sàng cài đặt thư viện. Cần kết nối Internet."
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
        $pythonw = Join-Path $InstallRoot ".venv\Scripts\pythonw.exe"
        Start-Process -FilePath $pythonw -ArgumentList "`"$(Join-Path $InstallRoot 'app\main.py')`"" -WorkingDirectory $InstallRoot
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
    $sourceArgument = if ($SourceArchive) { " -SourceArchive `"$SourceArchive`"" } else { "" }
    $arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -InstallRoot `"$InstallRoot`"$sourceArgument -Silent -NoLaunch"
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
