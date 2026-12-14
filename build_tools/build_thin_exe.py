"""Build a one-file Nexus AI executable containing app code, but no third-party GUI/network packages."""
import base64
import os
import subprocess
import sys
import zipfile
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

BASE_DIR = Path(__file__).resolve().parent.parent


def build():
    subprocess.check_call(["node", str(BASE_DIR / "build_tools" / "compile_frontend.js")], cwd=BASE_DIR)
    frontend = BASE_DIR / "frontend" / "dist"
    bundle_zip = BASE_DIR / "build" / "thin_frontend_bundle.zip"
    generated = BASE_DIR / "core" / "_frontend_bundle.py"
    bundle_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(bundle_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in frontend.rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(frontend).as_posix())
    data = base64.b85encode(bundle_zip.read_bytes()).decode("ascii")
    icon = base64.b85encode((BASE_DIR / "assets" / "icon-128.png").read_bytes()).decode("ascii")
    generated.write_text(
        "import base64\n" + f"DATA=base64.b85decode({data!r})\nICON=base64.b85decode({icon!r})\n",
        encoding="utf-8",
    )

    output = BASE_DIR / "dist" / "thin"
    excludes = [
        "PySide6", "shiboken6", "httpx", "httpcore", "keyring", "markdown", "pygments",
        "speech_recognition", "PIL", "pytest", "numpy", "scipy", "matplotlib", "pandas", "tkinter",
    ]
    hidden = [
        "app.main", "core.bootstrap", "core.config", "core.frontend_resource", "core._frontend_bundle",
        "core.settings_manager", "core.shortcut", "core.provider_manager", "core.model_manager",
        "core.chat_manager", "core.streaming_worker", "core.web_bridge", "core.tools", "core.scheduler",
        "core.voice", "core.video_preview", "database.database", "database.models",
        "providers.base_provider", "providers.openai_compatible", "providers.anthropic_provider",
        "providers.gemini_provider", "providers.ollama_provider", "widgets.main_window",
    ]
    for package in ("urllib", "email", "http", "xml", "asyncio", "concurrent", "importlib", "sqlite3", "html"):
        hidden.extend(collect_submodules(package))
    cmd = [
        sys.executable, "-m", "PyInstaller", "--name=Nexus AI", "--onefile", "--noconsole",
        "--clean", "--noconfirm", "--distpath", str(output),
        "--workpath", str(BASE_DIR / "build" / "thin"),
        "--specpath", str(BASE_DIR / "build_tools" / "spec"),
    ]
    stable_abi = Path(sys.base_prefix) / "python3.dll"
    if stable_abi.exists():
        cmd += ["--add-binary", f"{stable_abi};."]
    for name in excludes:
        cmd += ["--exclude-module", name]
    for name in hidden:
        cmd += ["--hidden-import", name]
    icon_path = BASE_DIR / "assets" / "icon.ico"
    if icon_path.exists():
        cmd += ["--icon", str(icon_path)]
    cmd.append(str(BASE_DIR / "app" / "main.py"))
    try:
        subprocess.check_call(cmd, cwd=BASE_DIR)
    finally:
        generated.unlink(missing_ok=True)
    exe = output / "Nexus AI.exe"
    if not exe.exists():
        raise SystemExit("Thin executable was not created")
    print(exe, exe.stat().st_size)


if __name__ == "__main__":
    build()
