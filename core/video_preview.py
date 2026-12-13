"""
TÁC GIẢ : PHẠM HỮU TIẾN

Native video support. The embedded Chromium build has no H.264/AAC decoder, so
videos are decoded by Qt Multimedia instead: a thumbnailer for the chat cards
and a small player window for playback.
"""
import base64
import logging
import os
import time
from pathlib import Path

from PySide6.QtCore import QBuffer, QEvent, QIODevice, QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QImage
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoSink
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget,
)

logger = logging.getLogger("NexusAI.Video")

THUMB_WIDTH = 360
THUMB_TIMEOUT_MS = 9000


def video_cache_dir() -> Path:
    import tempfile
    folder = Path(tempfile.gettempdir()) / "NexusAI" / "video-cache"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def cleanup_video_cache(max_age_days: int = 3) -> None:
    try:
        limit = time.time() - max_age_days * 86400
        for item in video_cache_dir().iterdir():
            try:
                if item.is_file() and item.stat().st_mtime < limit:
                    item.unlink()
            except OSError:
                pass
    except OSError:
        pass


class VideoThumbnailer(QObject):
    """Extracts one frame per video, one video at a time (keeps CPU/RAM low)."""

    ready = Signal(str, str, int)  # key, jpeg data url ("" on failure), duration in ms

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue: list[tuple[str, str]] = []
        self._busy = False
        self._player = None
        self._sink = None
        self._key = ""
        self._seeked = False
        self._target_ms = 0
        self._fallback: QImage | None = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._on_timeout)

    def request(self, key: str, path: str) -> None:
        if any(k == key for k, _ in self._queue) or (self._busy and self._key == key):
            return
        self._queue.append((key, path))
        self._next()

    def _next(self) -> None:
        if self._busy or not self._queue:
            return
        self._busy = True
        self._key, path = self._queue.pop(0)
        self._seeked = False
        self._target_ms = 0
        self._fallback = None
        self._player = QMediaPlayer(self)
        self._sink = QVideoSink(self)
        self._player.setVideoSink(self._sink)
        self._sink.videoFrameChanged.connect(self._on_frame)
        self._player.errorOccurred.connect(self._on_error)
        self._player.setSource(QUrl.fromLocalFile(path))
        self._player.play()
        self._timer.start(THUMB_TIMEOUT_MS)

    def _on_frame(self, frame) -> None:
        if not self._busy or not frame.isValid():
            return
        image = frame.toImage()
        if image.isNull():
            return
        if self._fallback is None:
            self._fallback = image
        duration = self._player.duration() if self._player else 0
        if not self._seeked and duration > 2000:
            # The very first frame is often black; grab one a little further in.
            self._seeked = True
            self._target_ms = min(duration // 8, 1500)
            self._player.setPosition(self._target_ms)
            return
        if self._seeked and frame.startTime() >= 0 and frame.startTime() / 1000.0 < self._target_ms * 0.85:
            return
        self._finish(image, duration)

    def _on_error(self, error, message) -> None:
        logger.warning("Video thumbnail failed: %s", message)
        self._finish(None, 0)

    def _on_timeout(self) -> None:
        duration = self._player.duration() if self._player else 0
        self._finish(self._fallback, duration)

    def _finish(self, image: QImage | None, duration: int) -> None:
        if not self._busy:
            return
        self._busy = False
        self._timer.stop()
        key = self._key
        data_url = ""
        if image is not None and not image.isNull():
            try:
                scaled = image.scaledToWidth(THUMB_WIDTH, Qt.TransformationMode.SmoothTransformation)
                buf = QBuffer()
                buf.open(QIODevice.OpenModeFlag.WriteOnly)
                scaled.save(buf, "JPG", 82)
                data_url = "data:image/jpeg;base64," + base64.b64encode(bytes(buf.data())).decode("ascii")
            except Exception:
                logger.exception("Could not encode video thumbnail")
        player, sink = self._player, self._sink
        self._player = self._sink = None
        if player is not None:
            try:
                player.stop()
                player.setVideoSink(None)
            except Exception:
                pass
            player.deleteLater()
        if sink is not None:
            sink.deleteLater()
        self.ready.emit(key, data_url, max(0, int(duration)))
        QTimer.singleShot(0, self._next)


def _fmt_time(ms: int) -> str:
    seconds = max(0, int(ms // 1000))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


class VideoPlayerDialog(QDialog):
    STYLE = """
        QDialog { background: #0b0b0d; }
        QLabel { color: #e8e8ec; font-size: 12px; }
        QLabel#err { color: #ff9a9a; font-size: 13px; padding: 8px; }
        QPushButton { background: #24242a; color: #f2f2f5; border: 0; border-radius: 8px; padding: 7px 14px; font-weight: 600; }
        QPushButton:hover { background: #33333b; }
        QSlider::groove:horizontal { height: 4px; background: #34343c; border-radius: 2px; }
        QSlider::sub-page:horizontal { background: #7c6cff; border-radius: 2px; }
        QSlider::handle:horizontal { width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; background: #ffffff; }
    """

    def __init__(self, path: str, title: str, parent=None):
        super().__init__(parent, Qt.WindowType.Window | Qt.WindowType.WindowCloseButtonHint
                         | Qt.WindowType.WindowMinMaxButtonsHint | Qt.WindowType.WindowTitleHint)
        self._path = path
        self.setWindowTitle(title or "Video")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setStyleSheet(self.STYLE)
        self.resize(980, 640)
        self._scrubbing = False

        self.video = QVideoWidget(self)
        self.video.setMinimumSize(320, 180)
        self.video.installEventFilter(self)

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(0.8)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)

        self.error_label = QLabel("", self)
        self.error_label.setObjectName("err")
        self.error_label.setWordWrap(True)
        self.error_label.hide()

        self.play_btn = QPushButton("PHÁT", self)
        self.play_btn.setFixedWidth(92)
        self.play_btn.clicked.connect(self.toggle_play)
        self.time_label = QLabel("0:00 / 0:00", self)
        self.time_label.setMinimumWidth(96)
        self.seek = QSlider(Qt.Orientation.Horizontal, self)
        self.seek.setRange(0, 0)
        self.seek.sliderPressed.connect(self._on_scrub_start)
        self.seek.sliderReleased.connect(self._on_scrub_end)
        self.seek.sliderMoved.connect(self.player.setPosition)
        self.volume = QSlider(Qt.Orientation.Horizontal, self)
        self.volume.setRange(0, 100)
        self.volume.setValue(80)
        self.volume.setFixedWidth(90)
        self.volume.valueChanged.connect(lambda v: self.audio.setVolume(v / 100.0))
        self.full_btn = QPushButton("TOÀN MÀN HÌNH", self)
        self.full_btn.clicked.connect(self.toggle_fullscreen)
        self.system_btn = QPushButton("MỞ BẰNG ỨNG DỤNG KHÁC", self)
        self.system_btn.clicked.connect(self._open_external)

        controls = QHBoxLayout()
        controls.setContentsMargins(12, 8, 12, 12)
        controls.setSpacing(10)
        controls.addWidget(self.play_btn)
        controls.addWidget(self.seek, 1)
        controls.addWidget(self.time_label)
        controls.addWidget(QLabel("ÂM LƯỢNG", self))
        controls.addWidget(self.volume)
        controls.addWidget(self.full_btn)
        self.controls = QWidget(self)
        self.controls.setLayout(controls)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.video, 1)
        layout.addWidget(self.error_label)
        layout.addWidget(self.system_btn, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.controls)
        self.system_btn.hide()

        self.player.durationChanged.connect(self._on_duration)
        self.player.positionChanged.connect(self._on_position)
        self.player.playbackStateChanged.connect(self._on_state)
        self.player.errorOccurred.connect(self._on_error)
        self.player.setSource(QUrl.fromLocalFile(path))
        self.player.play()

    # --- controls -------------------------------------------------------
    def toggle_play(self) -> None:
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            if self.player.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia:
                self.player.setPosition(0)
            self.player.play()

    def toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
            self.full_btn.setText("TOÀN MÀN HÌNH")
        else:
            self.showFullScreen()
            self.full_btn.setText("THU NHỎ")

    def _open_external(self) -> None:
        try:
            os.startfile(self._path)
        except OSError:
            logger.exception("Cannot open video externally")

    def _on_scrub_start(self) -> None:
        self._scrubbing = True

    def _on_scrub_end(self) -> None:
        self._scrubbing = False
        self.player.setPosition(self.seek.value())

    def _on_duration(self, duration: int) -> None:
        self.seek.setRange(0, max(0, duration))
        self._update_time(self.player.position())

    def _on_position(self, position: int) -> None:
        if not self._scrubbing:
            self.seek.setValue(position)
        self._update_time(position)

    def _update_time(self, position: int) -> None:
        self.time_label.setText(f"{_fmt_time(position)} / {_fmt_time(self.player.duration())}")

    def _on_state(self, state) -> None:
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.play_btn.setText("TẠM DỪNG" if playing else "PHÁT")

    def _on_error(self, error, message) -> None:
        self.error_label.setText("Không phát được video này: " + (message or "định dạng không được hỗ trợ."))
        self.error_label.show()
        self.system_btn.show()

    # --- events ---------------------------------------------------------
    def eventFilter(self, obj, event):
        if obj is self.video:
            if event.type() == QEvent.Type.MouseButtonRelease:
                self.toggle_play()
                return True
            if event.type() == QEvent.Type.MouseButtonDblClick:
                self.toggle_fullscreen()
                return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key == Qt.Key.Key_Space:
            self.toggle_play()
        elif key == Qt.Key.Key_F:
            self.toggle_fullscreen()
        elif key == Qt.Key.Key_Escape:
            if self.isFullScreen():
                self.toggle_fullscreen()
            else:
                self.close()
        elif key == Qt.Key.Key_Left:
            self.player.setPosition(max(0, self.player.position() - 5000))
        elif key == Qt.Key.Key_Right:
            self.player.setPosition(self.player.position() + 5000)
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        try:
            self.player.stop()
            self.player.setVideoOutput(None)
            self.player.setSource(QUrl())
        except Exception:
            pass
        super().closeEvent(event)
