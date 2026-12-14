"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
import os
import sys
import subprocess
import base64
import zipfile
from pathlib import Path

os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
os.environ["NUMEXPR_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"

BASE_DIR = Path(__file__).resolve().parent.parent

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

def _close_running_app():
    """Close Nexus AI.exe instances started from dist, otherwise their files stay locked."""
    if os.name != "nt":
        return
    dist_dir = str(BASE_DIR / "dist" / "Nexus AI")
    ps = (
        "$d = $env:NX_DIST; "
        "$p = Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith($d, 'OrdinalIgnoreCase') }; "
        "if ($p) { $p | ForEach-Object { Write-Output ('Closing running app: ' + $_.ProcessName + ' (' + $_.Id + ')') }; "
        "$p | Stop-Process -Force; Start-Sleep -Seconds 2 }"
    )
    try:
        subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps],
                       env=dict(os.environ, NX_DIST=dist_dir), timeout=30)
    except Exception as e:
        print(f"Could not check running app: {e}")

def build():
    _close_running_app()
    frontend = subprocess.run(["node", str(BASE_DIR / "build_tools" / "compile_frontend.js")], cwd=str(BASE_DIR))
    if frontend.returncode != 0:
        print("Frontend build FAILED with exit code:", frontend.returncode)
        return frontend.returncode
    print("=" * 60)
    print("   Building Nexus AI Standalone Executable")
    print("=" * 60)

    frontend_dist = BASE_DIR / "frontend" / "dist"
    bundle_zip = BASE_DIR / "build" / "frontend_bundle.zip"
    bundle_module = BASE_DIR / "core" / "_frontend_bundle.py"
    bundle_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(bundle_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in frontend_dist.rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(frontend_dist).as_posix())
    encoded = base64.b85encode(bundle_zip.read_bytes()).decode("ascii")
    bundle_module.write_text(
        "# Generated build resource.\nimport base64\n"
        f"DATA = base64.b85decode({encoded!r})\n"
        f"ICON = base64.b85decode({base64.b85encode((BASE_DIR / 'assets' / 'icon-128.png').read_bytes()).decode('ascii')!r})\n",
        encoding="utf-8",
    )

    add_data = []

    hidden_imports = [
        "PySide6.QtUiTools",
        "PySide6.QtCore",
        "PySide6.QtGui",
        "PySide6.QtWidgets",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebChannel",
        "PySide6.QtNetwork",
        "keyring.backends.Windows",
        "markdown.extensions.tables",
        "markdown.extensions.fenced_code",
        "markdown.extensions.nl2br",
        "pygments",
        "pygments.lexers",
        "pygments.formatters",
        "httpx",
        "database",
        "database.database",
        "database.models",
        "core",
        "core.config",
        "core.key_storage",
        "core.provider_manager",
        "core.model_manager",
        "core.chat_manager",
        "core.streaming_worker",
        "core.settings_manager",
        "core.web_bridge",
        "core.tools",
        "core.scheduler",
        "core.voice",
        "core.bootstrap",
        "core.shortcut",
        "core.video_preview",
        "PySide6.QtMultimedia",
        "PySide6.QtMultimediaWidgets",
        "speech_recognition",
        "widgets",
        "widgets.ui_loader",
        "widgets.main_window",
        "core.frontend_resource",
        "core._frontend_bundle"
    ]

    excludes = [
        "numpy",
        "scipy",
        "matplotlib",
        "pandas",
        "PIL",
        "tkinter",
        "pytest"
    ]

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name=Nexus AI",
        "--specpath", str(BASE_DIR / "build_tools" / "spec"),
        "--noconsole",
        "--clean",
        "--noconfirm"
    ]

    for ex in excludes:
        cmd.extend(["--exclude-module", ex])

    for d in add_data:
        cmd.extend(["--add-data", d])

    for hi in hidden_imports:
        cmd.extend(["--hidden-import", hi])

    icon_path = BASE_DIR / "assets" / "icon.ico"
    if icon_path.exists():
        cmd.extend(["--icon", str(icon_path)])
    version_file = BASE_DIR / "build_tools" / "version_info.txt"
    if version_file.exists():
        cmd.extend(["--version-file", str(version_file)])

    cmd.append(str(BASE_DIR / "app" / "main.py"))

    print("\nRunning PyInstaller command:")
    print(" ".join(cmd))
    print("\nBuilding package...")

    # Legacy portable builds stored user data beside the EXE. Current builds use
    # %APPDATA%\NexusAIChat, so preserve any legacy directory as a backup but never
    # package it into a new release.
    import shutil
    data_dir = BASE_DIR / "dist" / "Nexus AI" / "NexusAI_Data"
    saved_dir = BASE_DIR / "build" / "NexusAI_Data.backup"
    keep_data = os.environ.get("NEXUS_KEEP_DATA") == "1"
    if data_dir.is_dir():
        if saved_dir.exists():
            shutil.rmtree(saved_dir, ignore_errors=True)
        saved_dir.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(str(data_dir), str(saved_dir), dirs_exist_ok=True)
        print(f"Old user data backed up to: {saved_dir}")
        try:
            shutil.rmtree(data_dir)
        except PermissionError as e:
            print("\nBuild FAILED: a file in dist\\Nexus AI is still in use.")
            print(f"  {e}")
            print("Close Nexus AI completely (check the system tray / Task Manager) and run the build again.")
            return 1

    try:
        result = subprocess.run(cmd, cwd=str(BASE_DIR))
    finally:
        bundle_module.unlink(missing_ok=True)
        if keep_data and saved_dir.is_dir():
            data_dir.parent.mkdir(parents=True, exist_ok=True)
            if data_dir.exists():
                shutil.rmtree(data_dir)
            shutil.copytree(str(saved_dir), str(data_dir))
            print(f"User data restored: {data_dir}")
        elif data_dir.exists():
            shutil.rmtree(data_dir, ignore_errors=True)
    if result.returncode == 0:
        audit = subprocess.run([sys.executable, str(BASE_DIR / "build_tools" / "audit_release.py")], cwd=str(BASE_DIR))
        if audit.returncode != 0:
            return audit.returncode
        print("\n" + "=" * 60)
        print("Build SUCCESSFUL! Standalone application created at:")
        print(f"  {BASE_DIR / 'dist' / 'Nexus AI'}")
        print(f"Executable: {BASE_DIR / 'dist' / 'Nexus AI' / 'Nexus AI.exe'}")
        print("=" * 60)
        return 0
    else:
        print("\nBuild FAILED with exit code:", result.returncode)
        return result.returncode

if __name__ == "__main__":
    raise SystemExit(build())
