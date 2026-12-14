"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
import sys
import os
import faulthandler
import threading
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.bootstrap import ensure_dependencies
if not ensure_dependencies():
    sys.exit(1)

import logging
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QLockFile
from PySide6.QtGui import QIcon

from core.config import APP_NAME, APP_VERSION, LOG_FILE, ASSETS_DIR
from database.database import Database
from core.settings_manager import SettingsManager
from core.shortcut import ensure_desktop_shortcut
from core.frontend_resource import packaged_app_icon
from core.provider_manager import ProviderManager
from core.model_manager import ModelManager
from widgets.main_window import MainWindow

def setup_logging(debug: bool = False):

    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(str(LOG_FILE), encoding="utf-8")
        ]
    )

def install_crash_guards():
    log_dir = Path(LOG_FILE).parent
    log_dir.mkdir(parents=True, exist_ok=True)
    crash_stream = open(log_dir / "native_crash.log", "a", encoding="utf-8", buffering=1)
    faulthandler.enable(file=crash_stream, all_threads=True)

    def log_exception(kind, value, tb):
        logging.getLogger("NexusAI.Crash").critical("Unhandled exception", exc_info=(kind, value, tb))

    def log_thread_exception(args):
        logging.getLogger("NexusAI.Crash").critical(
            "Unhandled thread exception in %s", args.thread.name if args.thread else "unknown",
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback)
        )

    sys.excepthook = log_exception
    threading.excepthook = log_thread_exception


def main():
    os.environ.setdefault(
        "QTWEBENGINE_CHROMIUM_FLAGS",
        "--disable-features=CalculateNativeWinOcclusion"
    )
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_NAME)
        except Exception:
            pass
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

    app = QApplication(sys.argv)
    app.setOrganizationName("Nexus AI")
    app.setOrganizationDomain("nexus.ai")
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    icon_path = ASSETS_DIR / "icon.ico"
    app_icon = packaged_app_icon() if getattr(sys, "frozen", False) else QIcon(str(icon_path))
    if app_icon.isNull():
        app_icon = QIcon(str(ASSETS_DIR / "icon-128.png"))
    app.setWindowIcon(app_icon)
    app.setApplicationVersion(APP_VERSION)

    instance_lock = QLockFile(str(Path(os.environ.get("TEMP", str(PROJECT_ROOT))) / "NexusAIChat.lock"))
    instance_lock.setStaleLockTime(0)
    if not instance_lock.tryLock(100):
        return 0
    app._instance_lock = instance_lock

    if icon_path.exists():
        app.setWindowIcon(app_icon)

    settings_mgr = SettingsManager()
    setup_logging(debug=settings_mgr.get("debug_logging", False))
    install_crash_guards()
    ensure_desktop_shortcut(settings_mgr, APP_NAME, "" if getattr(sys, "frozen", False) else str(icon_path))

    logger = logging.getLogger("NexusAI")
    logger.info(f"Starting {APP_NAME} v{APP_VERSION}...")

    db = Database()

    provider_mgr = ProviderManager(db, settings_mgr)
    model_mgr = ModelManager(db)

    window = MainWindow(
        db=db,
        settings_mgr=settings_mgr,
        provider_mgr=provider_mgr,
        model_mgr=model_mgr
    )
    if icon_path.exists():
        window.setWindowIcon(app_icon)
    window.show()

    sys.exit(app.exec())

if __name__ == "__main__":
    main()
