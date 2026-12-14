"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger("NexusAI.Shortcut")

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_PS_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$sh = New-Object -ComObject WScript.Shell
$link = Join-Path ([Environment]::GetFolderPath('Desktop')) ($env:NX_NAME + '.lnk')
if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link -Force }
$sc = $sh.CreateShortcut($link)
$sc.TargetPath = $env:NX_TARGET
$sc.WorkingDirectory = $env:NX_WORKDIR
$sc.IconLocation = $env:NX_ICON + ',0'
$sc.Description = $env:NX_NAME
$sc.Save()
Add-Type -Namespace Nx -Name Shell -MemberDefinition '[System.Runtime.InteropServices.DllImport("shell32.dll")] public static extern void SHChangeNotify(int e, int f, System.IntPtr a, System.IntPtr b);'
[Nx.Shell]::SHChangeNotify(0x08000000, 0, [IntPtr]::Zero, [IntPtr]::Zero)
Write-Output $link
"""


def _local_root() -> Path:
    root = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "NexusAI"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _ascii_target(target: Path) -> Path:
    try:
        str(target.resolve()).encode("ascii")
        return target.resolve()
    except (UnicodeEncodeError, OSError):
        pass
    root = _local_root()
    junction = root / "App"
    desired = target.resolve().parent
    current = junction / target.name
    if current.exists():
        try:
            if junction.resolve() == desired:
                return current
        except OSError:
            pass
    if junction.exists() or junction.is_symlink():
        subprocess.run(["cmd.exe", "/d", "/c", "rmdir", str(junction)], capture_output=True, creationflags=_NO_WINDOW)
    result = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(junction), str(desired)],
                            capture_output=True, creationflags=_NO_WINDOW)
    return current if result.returncode == 0 and current.exists() else target


def _ascii_icon(icon_source: Path) -> Path:
    dest = _local_root() / "nexus.ico"
    try:
        if icon_source.exists():
            shutil.copyfile(icon_source, dest)
            return dest
    except OSError:
        logger.warning("Could not copy icon to %s", dest)
    return dest if dest.exists() else icon_source


def create_desktop_shortcut(target: str, name: str, icon: str = "") -> str:
    if os.name != "nt":
        return ""
    target_path = _ascii_target(Path(target))
    icon_path = _ascii_icon(Path(icon)) if icon else target_path
    env = dict(os.environ, NX_NAME=name, NX_TARGET=str(target_path),
               NX_WORKDIR=str(target_path.parent), NX_ICON=str(icon_path))
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", _PS_SCRIPT],
            capture_output=True, text=True, env=env, timeout=30, creationflags=_NO_WINDOW,
            encoding="utf-8", errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        logger.exception("Could not run PowerShell to create the shortcut")
        return ""
    if result.returncode != 0:
        logger.warning("Could not create desktop shortcut: %s", (result.stderr or result.stdout).strip())
        return ""
    return (result.stdout or "").strip().splitlines()[-1] if result.stdout.strip() else ""


def ensure_desktop_shortcut(settings_mgr, name: str, icon: str = "") -> None:
    if not getattr(sys, "frozen", False):
        return
    target = str(Path(sys.executable).resolve())
    signature = target + "|shortcut-v7-direct-ascii-target"
    if settings_mgr.get("desktop_shortcut_target", "") == signature:
        return
    link = create_desktop_shortcut(target, name, icon)
    if link:
        settings_mgr.set("desktop_shortcut_target", signature)
        logger.info("Desktop shortcut created: %s", link)
