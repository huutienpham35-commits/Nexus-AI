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

if (-not $InstallRoot) {
    $InstallRoot = Join-Path $env:LOCALAPPDATA "Programs\Nexus AI Source"
}

$repoArchive = "https://github.com/huutienpham35-commits/Nexus-AI/archive/refs/tags/v1.0.0.zip"
$logFile = Join-Path $env:TEMP "Nexus-AI-Installer.log"
$desktopLink = Join-Path ([Environment]::GetFolderPath("Desktop")) "Nexus AI.lnk"
$uninstallKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\NexusAISource"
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
Remove-Item -LiteralPath "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\NexusAISource" -Recurse -Force -ErrorAction SilentlyContinue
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

    & $OnStep 42 "Đang giải nén mã nguồn..."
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
    if (Test-Path -LiteralPath $InstallRoot) { Remove-Item -LiteralPath $InstallRoot -Recurse -Force }
    New-Item -ItemType Directory -Path $InstallRoot -Force | Out-Null
    Copy-Item -Path (Join-Path $sourcePath "*") -Destination $InstallRoot -Recurse -Force
    Remove-Item -LiteralPath $extract -Recurse -Force -ErrorAction SilentlyContinue

    & $OnStep 50 "Đang tạo môi trường Python riêng..."
    $venv = Join-Path $InstallRoot ".venv"
    $resolvedPython = (Get-Command $python.File -ErrorAction Stop).Source
    & $resolvedPython @($python.Args) -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw "Không tạo được môi trường Python." }
    $venvPython = Join-Path $venv "Scripts\python.exe"
    $venvPythonw = Join-Path $venv "Scripts\pythonw.exe"

    & $OnStep 58 "Đang cập nhật trình cài thư viện Python..."
    & $venvPython -m pip install --disable-pip-version-check --upgrade pip wheel
    if ($LASTEXITCODE -ne 0) { throw "Không cập nhật được pip." }

    & $OnStep 65 "Đang cài các thư viện AI và giao diện..."
    & $venvPython -m pip install --disable-pip-version-check -r (Join-Path $InstallRoot "config\requirements-runtime.txt")
    if ($LASTEXITCODE -ne 0) { throw "Không cài được thư viện Python. Xem log tại $logFile" }

    & $OnStep 86 "Đang biên dịch giao diện Nexus AI..."
    Push-Location $InstallRoot
    try { & $node.Source (Join-Path $InstallRoot "build_tools\compile_frontend.js") }
    finally { Pop-Location }
    if ($LASTEXITCODE -ne 0) { throw "Không biên dịch được giao diện frontend." }

    & $OnStep 94 "Đang kiểm tra và tạo shortcut..."
    $required = @(
        (Join-Path $InstallRoot "app\main.py"),
        (Join-Path $InstallRoot "frontend\dist\index.html"),
        (Join-Path $venv "Lib\site-packages\PySide6\QtWebEngineCore.pyd"),
        $venvPythonw
    )
    foreach ($path in $required) {
        if (-not (Test-Path -LiteralPath $path)) { throw "Cài đặt thiếu tệp: $path" }
    }
    New-DesktopShortcut $venvPythonw $InstallRoot
    Register-Uninstaller $InstallRoot
    & $OnStep 100 "Cài đặt hoàn tất."

    if (-not $NoLaunch) {
        Start-Process -FilePath $venvPythonw -ArgumentList "`"$(Join-Path $InstallRoot 'app\main.py')`"" -WorkingDirectory $InstallRoot
    }
}

if ($Silent) {
    Install-NexusAI { param($percent, $message) Write-InstallLog "$percent% $message"; Write-Progress -Activity "Cài đặt Nexus AI" -Status $message -PercentComplete $percent }
    exit 0
}

[System.Windows.Forms.Application]::EnableVisualStyles()
$form = New-Object System.Windows.Forms.Form
$form.Text = "Cài đặt Nexus AI v1.0.0"
$form.StartPosition = "CenterScreen"
$form.ClientSize = New-Object Drawing.Size(590, 360)
$form.FormBorderStyle = "FixedDialog"
$form.MaximizeBox = $false
$form.BackColor = [Drawing.Color]::FromArgb(248, 239, 226)

$title = New-Object System.Windows.Forms.Label
$title.Text = "Nexus AI"
$title.Font = New-Object Drawing.Font("Segoe UI", 24, [Drawing.FontStyle]::Bold)
$title.Location = New-Object Drawing.Point(32, 24)
$title.AutoSize = $true
$form.Controls.Add($title)

$info = New-Object System.Windows.Forms.Label
$info.Text = "Bộ cài online sẽ kiểm tra Python, Node.js và tự cài toàn bộ thư viện cần thiết. Cần kết nối Internet trong lần cài đầu tiên."
$info.Location = New-Object Drawing.Point(36, 78)
$info.Size = New-Object Drawing.Size(520, 54)
$form.Controls.Add($info)

$pathLabel = New-Object System.Windows.Forms.Label
$pathLabel.Text = "Vị trí cài đặt: $InstallRoot"
$pathLabel.Location = New-Object Drawing.Point(36, 137)
$pathLabel.Size = New-Object Drawing.Size(520, 36)
$form.Controls.Add($pathLabel)

$status = New-Object System.Windows.Forms.Label
$status.Text = "Sẵn sàng kiểm tra và cài đặt thư viện."
$status.Location = New-Object Drawing.Point(36, 184)
$status.Size = New-Object Drawing.Size(520, 42)
$form.Controls.Add($status)

$progress = New-Object System.Windows.Forms.ProgressBar
$progress.Location = New-Object Drawing.Point(36, 234)
$progress.Size = New-Object Drawing.Size(520, 22)
$form.Controls.Add($progress)

$cancel = New-Object System.Windows.Forms.Button
$cancel.Text = "HỦY"
$cancel.Location = New-Object Drawing.Point(292, 292)
$cancel.Size = New-Object Drawing.Size(104, 42)
$cancel.Add_Click({ $form.Close() })
$form.Controls.Add($cancel)

$install = New-Object System.Windows.Forms.Button
$install.Text = "KIỂM TRA VÀ CÀI ĐẶT"
$install.Font = New-Object Drawing.Font("Segoe UI", 9, [Drawing.FontStyle]::Bold)
$install.Location = New-Object Drawing.Point(406, 292)
$install.Size = New-Object Drawing.Size(150, 42)
$form.Controls.Add($install)

$install.Add_Click({
    if ($script:installed) {
        $pythonw = Join-Path $InstallRoot ".venv\Scripts\pythonw.exe"
        Start-Process -FilePath $pythonw -ArgumentList "`"$(Join-Path $InstallRoot 'app\main.py')`"" -WorkingDirectory $InstallRoot
        $form.Close()
        return
    }
    $install.Enabled = $false
    $cancel.Enabled = $false
    try {
        Install-NexusAI {
            param($percent, $message)
            Write-InstallLog "$percent% $message"
            $progress.Value = $percent
            $status.Text = $message
            [System.Windows.Forms.Application]::DoEvents()
        }
        $script:installed = $true
        $install.Text = "MỞ NEXUS AI"
        $install.Enabled = $true
        $cancel.Text = "ĐÓNG"
        $cancel.Enabled = $true
    } catch {
        Write-InstallLog "LỖI: $($_.Exception.ToString())"
        $status.Text = "Cài đặt thất bại. Xem log: $logFile"
        [System.Windows.Forms.MessageBox]::Show("$($_.Exception.Message)`n`nLog: $logFile", "Nexus AI", "OK", "Error") | Out-Null
        $install.Enabled = $true
        $cancel.Enabled = $true
    }
})

[void]$form.ShowDialog()
