param(
    [string]$InstallRoot = "",
    [string]$Payload = "",
    [switch]$Silent,
    [switch]$NoLaunch
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
if (-not $InstallRoot) { $InstallRoot = Join-Path $env:LOCALAPPDATA "Programs\Nexus AI" }
if (-not $Payload) { $Payload = Join-Path $PSScriptRoot "Nexus-AI-thin.zip" }
$runtimeRoot = Join-Path $env:LOCALAPPDATA "NexusAI\Runtime"
$sitePackages = Join-Path $runtimeRoot "site-packages"
$dataRoot = Join-Path $env:LOCALAPPDATA "NexusAI\Data"
$logFile = Join-Path $env:TEMP "Nexus-AI-Installer.log"
$desktopLink = Join-Path ([Environment]::GetFolderPath("Desktop")) "Nexus AI.lnk"
$uninstallKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\NexusAI"
$script:installed = $false
function Log($text) { Add-Content -LiteralPath $logFile -Value "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $text" -Encoding UTF8 }
function Find-Python312 {
    foreach ($candidate in @(@{f="py.exe";a=@("-3.12")}, @{f="python.exe";a=@()})) {
        try { $cmd=Get-Command $candidate.f -ErrorAction Stop; & $cmd.Source @($candidate.a) -c "import sys; assert sys.version_info[:2] == (3,12)" 2>$null; if($LASTEXITCODE -eq 0){return @{f=$cmd.Source;a=$candidate.a}} } catch {}
    }
    return $null
}
function Install-Python312 {
    $winget=Get-Command winget.exe -ErrorAction SilentlyContinue
    if(-not $winget){throw "Máy thiếu Python 3.12 và winget. Hãy cài Python 3.12 rồi thử lại."}
    & $winget.Source install --id Python.Python.3.12 --exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity
    if($LASTEXITCODE -ne 0){throw "Không cài được Python 3.12."}
    $env:Path=[Environment]::GetEnvironmentVariable("Path","Machine")+";"+[Environment]::GetEnvironmentVariable("Path","User")
}
function Shortcut($exe) {
    $w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut($desktopLink); $s.TargetPath=$exe; $s.WorkingDirectory=$InstallRoot; $s.IconLocation="$exe,0"; $s.Description="Nexus AI"; $s.Save()
}
function Register-Uninstall($exe) {
    New-Item -Path $uninstallKey -Force|Out-Null
    Set-ItemProperty $uninstallKey DisplayName "Nexus AI"; Set-ItemProperty $uninstallKey DisplayVersion "1.0.0"; Set-ItemProperty $uninstallKey Publisher "Phạm Hữu Tiến"; Set-ItemProperty $uninstallKey DisplayIcon $exe; Set-ItemProperty $uninstallKey InstallLocation $InstallRoot
    $command="powershell.exe -NoProfile -ExecutionPolicy Bypass -Command `"Remove-Item -LiteralPath '$desktopLink' -Force -ErrorAction SilentlyContinue; Remove-Item -LiteralPath '$InstallRoot' -Recurse -Force; Remove-Item -LiteralPath '$uninstallKey' -Recurse -Force`""
    Set-ItemProperty $uninstallKey UninstallString $command
}
function Install-Nexus([scriptblock]$step) {
    Set-Content $logFile "Nexus AI Thin Installer v1.0.0" -Encoding UTF8
    if(-not(Test-Path $Payload)){throw "Thiếu payload ứng dụng."}
    & $step 5 "Đang chuẩn bị..."; $stage="$InstallRoot.installing"; Remove-Item $stage -Recurse -Force -ErrorAction SilentlyContinue; New-Item -ItemType Directory $stage -Force|Out-Null; Expand-Archive $Payload $stage -Force
    $thin=Join-Path $stage "Nexus AI.exe"; $req=Join-Path $stage "requirements-runtime.txt"; if(-not(Test-Path $thin) -or -not(Test-Path $req)){throw "Payload không hợp lệ."}
    & $step 15 "Đang kiểm tra Python 3.12..."; $py=Find-Python312; if(-not $py){& $step 20 "Đang cài Python 3.12...";Install-Python312;$py=Find-Python312};if(-not $py){throw "Không tìm thấy Python 3.12."}
    & $step 30 "Đang chuẩn bị Runtime..."; New-Item -ItemType Directory $sitePackages -Force|Out-Null
    & $step 40 "Đang cài thư viện giao diện và AI..."; & $py.f @($py.a) -m pip install --disable-pip-version-check --upgrade --target $sitePackages -r $req; if($LASTEXITCODE -ne 0){throw "Không cài được thư viện Runtime."}
    & $step 90 "Đang kiểm tra ứng dụng..."; if(-not(Test-Path (Join-Path $sitePackages "PySide6\QtWebEngineCore.pyd"))){throw "Runtime thiếu Qt WebEngine."}
    & $step 96 "Đang hoàn tất cài đặt..."; Get-Process -Name "Nexus AI" -ErrorAction SilentlyContinue|Stop-Process -Force; New-Item -ItemType Directory $InstallRoot -Force|Out-Null; Copy-Item $thin (Join-Path $InstallRoot "Nexus AI.exe") -Force; Remove-Item $stage -Recurse -Force; New-Item -ItemType Directory $dataRoot -Force|Out-Null
    $exe=Join-Path $InstallRoot "Nexus AI.exe"; Shortcut $exe; Register-Uninstall $exe; & $step 100 "Cài đặt hoàn tất."; if(-not $NoLaunch){Start-Process $exe -WorkingDirectory $InstallRoot}
}
if($Silent){try{Install-Nexus{param($p,$m) Log "$p% $m"};exit 0}catch{Log "LỖI: $($_.Exception.ToString())";exit 1}}
[System.Windows.Forms.Application]::EnableVisualStyles();$form=New-Object Windows.Forms.Form;$form.Text="Cài đặt Nexus AI v1.0.0";$form.StartPosition="CenterScreen";$form.ClientSize=New-Object Drawing.Size(680,390);$form.FormBorderStyle="FixedDialog";$form.MaximizeBox=$false;$form.BackColor=[Drawing.Color]::FromArgb(250,247,242)
$header=New-Object Windows.Forms.Panel;$header.Size=New-Object Drawing.Size(680,96);$header.BackColor=[Drawing.Color]::FromArgb(34,27,47);$form.Controls.Add($header);$title=New-Object Windows.Forms.Label;$title.Text="Nexus AI";$title.ForeColor=[Drawing.Color]::White;$title.Font=New-Object Drawing.Font("Segoe UI",25,[Drawing.FontStyle]::Bold);$title.Location=New-Object Drawing.Point(34,18);$title.AutoSize=$true;$header.Controls.Add($title)
$label=New-Object Windows.Forms.Label;$label.Text="VỊ TRÍ CÀI ĐẶT";$label.Location=New-Object Drawing.Point(36,118);$label.AutoSize=$true;$form.Controls.Add($label);$path=New-Object Windows.Forms.TextBox;$path.Text=$InstallRoot;$path.Location=New-Object Drawing.Point(38,144);$path.Size=New-Object Drawing.Size(510,28);$form.Controls.Add($path);$browse=New-Object Windows.Forms.Button;$browse.Text="CHỌN...";$browse.Location=New-Object Drawing.Point(558,142);$browse.Size=New-Object Drawing.Size(86,31);$browse.Add_Click({$d=New-Object Windows.Forms.FolderBrowserDialog;if($d.ShowDialog()-eq"OK"){$path.Text=Join-Path $d.SelectedPath "Nexus AI"}});$form.Controls.Add($browse)
$status=New-Object Windows.Forms.Label;$status.Text="Sẵn sàng cài đặt thư viện.";$status.Location=New-Object Drawing.Point(38,196);$status.Size=New-Object Drawing.Size(606,42);$form.Controls.Add($status);$bar=New-Object Windows.Forms.ProgressBar;$bar.Location=New-Object Drawing.Point(38,242);$bar.Size=New-Object Drawing.Size(606,24);$form.Controls.Add($bar);$pct=New-Object Windows.Forms.Label;$pct.Text="0%";$pct.Location=New-Object Drawing.Point(600,272);$pct.Size=New-Object Drawing.Size(44,24);$form.Controls.Add($pct)
$cancel=New-Object Windows.Forms.Button;$cancel.Text="HỦY";$cancel.Location=New-Object Drawing.Point(382,320);$cancel.Size=New-Object Drawing.Size(118,42);$cancel.Add_Click({$form.Close()});$form.Controls.Add($cancel);$install=New-Object Windows.Forms.Button;$install.Text="CÀI ĐẶT";$install.Location=New-Object Drawing.Point(510,320);$install.Size=New-Object Drawing.Size(134,42);$install.Add_Click({$InstallRoot=$path.Text.Trim();$install.Enabled=$false;$path.Enabled=$false;try{Install-Nexus{param($p,$m)$bar.Value=$p;$pct.Text="$p%";$status.Text=$m;[Windows.Forms.Application]::DoEvents()};$script:installed=$true;$status.Text="Cài đặt hoàn tất.";$install.Text="MỞ NEXUS AI";$install.Enabled=$true}catch{$status.Text="Cài đặt thất bại.";[Windows.Forms.MessageBox]::Show($_.Exception.Message)|Out-Null;$install.Enabled=$true}});$form.Controls.Add($install);[void]$form.ShowDialog()
