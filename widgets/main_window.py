"""Native window skeleton hosting the React application."""
import logging
import os
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSettings, QTimer, QUrl
from PySide6.QtWidgets import QApplication, QMainWindow, QVBoxLayout, QSystemTrayIcon, QWidget
from PySide6.QtGui import QIcon
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView

from core.chat_manager import ChatManager
from core.config import BASE_DIR, USER_DATA_DIR
from core.frontend_resource import EmbeddedFrontendServer, packaged_frontend_available
from core.frontend_resource import packaged_app_icon
from core.web_bridge import WebBridge

logger = logging.getLogger("NexusAI.MainWindow")


class LoggingWebPage(QWebEnginePage):
    def javaScriptConsoleMessage(self, level, message, line_number, source_id):
        source = Path(source_id).name if source_id else "frontend"
        log = logger.error if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel else logger.warning
        log("JavaScript %s:%s: %s", source, line_number, message)


class MainWindow(QMainWindow):
    """Thin Qt host; React owns every visible application screen."""

    def __init__(self, db, settings_mgr, provider_mgr, model_mgr, parent=None):
        super().__init__(parent)
        self.db = db
        self.settings_mgr = settings_mgr
        self.provider_mgr = provider_mgr
        self.model_mgr = model_mgr
        self.chat_mgr = ChatManager(db, provider_mgr, self)

        self.web_container = QWidget(self)
        self.setCentralWidget(self.web_container)
        self.setWindowTitle("Nexus AI")

        self._restoring_window = True
        self.resize(1280, 840)
        self._window_settings = QSettings("NexusAI", "NexusAIChat")
        self._window_save_timer = QTimer(self)
        self._window_save_timer.setSingleShot(True)
        self._window_save_timer.setInterval(250)
        self._window_save_timer.timeout.connect(self._save_window_state)
        self._saved_window_rect = self._read_saved_window_rect()
        self._last_normal_rect = self._saved_window_rect
        saved_geometry = self._window_settings.value("main_window/normal_geometry")
        if self._saved_window_rect is not None:
            self.resize(self._saved_window_rect.size())
        elif saved_geometry:
            self.restoreGeometry(saved_geometry)
        self._start_maximized = self._window_settings.value("main_window/maximized", False, type=bool)

        self._setup_webview()
        self._setup_notifications()
        self.menuBar().hide()
        QTimer.singleShot(0, self._finish_window_restore)

    def _setup_notifications(self):
        self.tray_icon = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        icon_path = BASE_DIR / "assets" / "icon.ico"
        icon = self.windowIcon() if not self.windowIcon().isNull() else packaged_app_icon()
        if icon.isNull():
            icon = QIcon(str(icon_path))
        self.tray_icon = QSystemTrayIcon(icon, self)
        self.tray_icon.setToolTip("Nexus AI")
        self.tray_icon.messageClicked.connect(self._restore_from_notification)
        self.tray_icon.show()

    def _restore_from_notification(self):
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    def show_native_notification(self, title: str, message: str, enabled: bool = True, sound: bool = False):
        if sound:
            try:
                if os.name == "nt":
                    import winsound
                    winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
                else:
                    QApplication.beep()
            except Exception:
                logger.exception("Failed to play notification sound")
        if enabled and self.tray_icon is not None:
            self.tray_icon.showMessage(title, message, self.tray_icon.icon(), 10000)

    def _setup_webview(self):
        self.web_view = QWebEngineView(self.web_container)
        layout = QVBoxLayout(self.web_container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.web_view)

        web_data_dir = USER_DATA_DIR / "webengine"
        web_data_dir.mkdir(parents=True, exist_ok=True)
        self.web_profile = QWebEngineProfile("NexusAIChat", self)
        self.web_profile.setPersistentStoragePath(str(web_data_dir / "storage"))
        self.web_profile.setCachePath(str(web_data_dir / "cache"))
        self.web_page = LoggingWebPage(self.web_profile, self.web_view)
        self.web_view.setPage(self.web_page)
        self._web_reload_count = 0
        self.web_page.renderProcessTerminated.connect(self._on_web_process_terminated)
        self.web_page.loadFinished.connect(self._on_web_load_finished)

        settings = self.web_view.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, False)
        self.web_page.featurePermissionRequested.connect(
            lambda origin, feature: self.web_page.setFeaturePermission(
                origin, feature, QWebEnginePage.PermissionPolicy.PermissionGrantedByUser
            )
        )

        self.web_channel = QWebChannel(self)
        self.web_bridge = WebBridge(
            self.db, self.chat_mgr, self.settings_mgr, self.provider_mgr, self.model_mgr, self
        )
        self.web_channel.registerObject("pyBridge", self.web_bridge)
        self.web_page.setWebChannel(self.web_channel)

        if packaged_frontend_available():
            self.frontend_server = EmbeddedFrontendServer()
            self.web_view.load(QUrl(self.frontend_server.start()))
            logger.info("Loaded embedded Nexus AI React UI")
        else:
            html_file = (BASE_DIR / "frontend" / "dist" / "index.html").resolve()
            if not html_file.exists():
                raise FileNotFoundError(f"React frontend not found: {html_file}")
            self.web_view.load(QUrl.fromLocalFile(str(html_file)))
            logger.info("Loaded Nexus AI React UI from %s", html_file)

    def _on_web_process_terminated(self, status, exit_code):
        logger.error("WebEngine render process terminated: status=%s exit_code=%s", status, exit_code)
        self._web_reload_count += 1
        if self._web_reload_count <= 5:
            QTimer.singleShot(500, self.web_view.reload)
        else:
            logger.critical("WebEngine kept terminating; automatic reload disabled for this session")

    def _on_web_load_finished(self, ok):
        if not ok:
            logger.error("React UI failed to load: %s", self.web_view.url().toString())
            return
        QTimer.singleShot(1500, lambda: self.web_page.runJavaScript(
            "JSON.stringify({root:document.getElementById('root')?.childElementCount||0,"
            "boot:document.getElementById('nx-boot')?1:0,"
            "text:(document.body?.innerText||'').slice(0,120),bg:getComputedStyle(document.body).backgroundColor})",
            lambda state: logger.info("React UI state: %s", state),
        ))
        QTimer.singleShot(3500, lambda: self.web_page.runJavaScript(
            "JSON.stringify({boot:document.getElementById('nx-boot')?1:0,"
            "progress:document.querySelector('.startup-progress')?1:0})",
            lambda state: logger.info("React UI ready state: %s", state),
        ))

    def closeEvent(self, event):
        try:
            if QApplication.platformName().lower() not in {"offscreen", "minimal"}:
                self._save_window_state()
            self.chat_mgr.stop_all(save_partial=True)
            self.web_bridge.voice.cancel()
            workers = list(self.chat_mgr._retired_workers) + list(getattr(self.web_bridge, "_test_workers", []))
            for worker in workers:
                if worker.isRunning():
                    worker.wait(3000)
            if self.tray_icon is not None:
                self.tray_icon.hide()
            if hasattr(self, "frontend_server"):
                self.frontend_server.close()
        except Exception as exc:
            logger.warning("Error while shutting down workers: %s", exc)
        super().closeEvent(event)

    def _finish_window_restore(self):
        if self._saved_window_rect is not None:
            self._apply_saved_window_rect()
        if self._start_maximized:
            self.showMaximized()
        self._restoring_window = False

    def _read_saved_window_rect(self):
        keys = ("x", "y", "width", "height")
        values = [self._window_settings.value(f"main_window/{key}") for key in keys]
        if any(value is None for value in values):
            return None
        try:
            x, y, width, height = (int(value) for value in values)
        except (TypeError, ValueError):
            return None
        return QRect(x, y, width, height) if width >= 500 and height >= 350 else None

    def _apply_saved_window_rect(self):
        rect = self._saved_window_rect
        if rect is None:
            return
        screens = QApplication.screens()
        visible = any(screen.availableGeometry().adjusted(-40, -40, 40, 40).intersects(rect) for screen in screens)
        if not visible and screens:
            rect.moveTopLeft(QApplication.primaryScreen().availableGeometry().topLeft() + QPoint(40, 40))
        self.resize(rect.size())
        self.move(rect.topLeft())

    def _save_window_state(self):
        if self._restoring_window or QApplication.platformName().lower() in {"offscreen", "minimal"}:
            return
        maximized = self.isMaximized()
        self._window_settings.setValue("main_window/maximized", maximized)
        if not maximized and not self.isMinimized():
            self._last_normal_rect = QRect(self.frameGeometry().topLeft(), self.size())
        if self._last_normal_rect is not None:
            rect = self._last_normal_rect
            self._window_settings.setValue("main_window/x", rect.x())
            self._window_settings.setValue("main_window/y", rect.y())
            self._window_settings.setValue("main_window/width", rect.width())
            self._window_settings.setValue("main_window/height", rect.height())
        if not maximized and not self.isMinimized():
            self._window_settings.setValue("main_window/normal_geometry", self.saveGeometry())
        self._window_settings.sync()

    def moveEvent(self, event):
        super().moveEvent(event)
        if not self._restoring_window and not self.isMaximized() and not self.isMinimized():
            self._last_normal_rect = QRect(self.frameGeometry().topLeft(), self.size())
            self._window_save_timer.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self._restoring_window and not self.isMaximized() and not self.isMinimized():
            self._last_normal_rect = QRect(self.frameGeometry().topLeft(), self.size())
            self._window_save_timer.start()
