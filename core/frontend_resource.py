"""Serve an embedded frontend ZIP from loopback without writing it to disk."""
import io
import mimetypes
import secrets
import sys
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PySide6.QtGui import QIcon, QPixmap

try:
    from core._frontend_bundle import DATA as BUNDLE_DATA, ICON as ICON_DATA
except ImportError:
    BUNDLE_DATA = None
    ICON_DATA = None


def packaged_frontend_available():
    return bool(getattr(sys, "frozen", False) and BUNDLE_DATA)


def packaged_app_icon():
    if ICON_DATA:
        pixmap = QPixmap()
        if pixmap.loadFromData(ICON_DATA):
            return QIcon(pixmap)
    return QIcon()


class EmbeddedFrontendServer:
    def __init__(self):
        if not BUNDLE_DATA:
            raise RuntimeError("Embedded frontend bundle is unavailable")
        self._archive = zipfile.ZipFile(io.BytesIO(BUNDLE_DATA), "r")
        self._token = secrets.token_urlsafe(24)
        archive = self._archive
        token = self._token

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                prefix = f"/{token}/"
                if not self.path.startswith(prefix):
                    self.send_error(404)
                    return
                path = self.path[len(prefix):].split("?", 1)[0] or "index.html"
                try:
                    content = archive.read(path)
                except KeyError:
                    self.send_error(404)
                    return
                mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
                if path.endswith(".js"):
                    mime = "text/javascript"
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(content)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(content)

            def log_message(self, *_args):
                return

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, name="NexusFrontend", daemon=True)

    def start(self):
        self._thread.start()
        port = self._server.server_address[1]
        return f"http://127.0.0.1:{port}/{self._token}/index.html"

    def close(self):
        self._server.shutdown()
        self._server.server_close()
        self._archive.close()
