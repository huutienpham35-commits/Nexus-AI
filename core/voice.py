"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
import array
import logging
import threading

from PySide6.QtCore import QObject, QTimer, Signal, Slot, QIODevice
from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices

logger = logging.getLogger("NexusAI.Voice")

RATE = 16000
SILENCE_RMS = 450
SILENCE_STOP_MS = 1600
NO_SPEECH_MS = 8000
MAX_MS = 60000

class VoiceRecorder(QObject):

    state = Signal(str, str)
    _result = Signal(str, str)

    def __init__(self, language: str = "vi-VN", parent=None):
        super().__init__(parent)
        self.language = language
        self.source = None
        self.io = None
        self.buf = bytearray()
        self.heard = False
        self.silent_ms = 0
        self.total_ms = 0
        self._cancelled = False
        self._result.connect(self._on_result)
        self.poll = QTimer(self)
        self.poll.setInterval(100)
        self.poll.timeout.connect(self._read)

    def is_active(self) -> bool:
        return self.source is not None

    @Slot()
    def start(self):
        if self.source is not None:
            return
        dev = QMediaDevices.defaultAudioInput()
        if dev.isNull():
            self.state.emit("error", "Không tìm thấy micro. Hãy cắm micro hoặc bật quyền micro trong Windows.")
            return
        fmt = QAudioFormat()
        fmt.setSampleRate(RATE)
        fmt.setChannelCount(1)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        if not dev.isFormatSupported(fmt):
            logger.info("16 kHz mono not native; Qt will resample")
        self.buf = bytearray()
        self.heard = False
        self.silent_ms = 0
        self.total_ms = 0
        self._cancelled = False
        self.source = QAudioSource(dev, fmt, self)
        self.io = self.source.start()
        if self.io is None:
            self.source = None
            self.state.emit("error", "Không mở được micro (Windows có thể đang chặn quyền micro cho ứng dụng).")
            return
        self.poll.start()
        self.state.emit("listening", dev.description())

    def _read(self):
        if not self.io:
            return
        data = bytes(self.io.readAll())
        if data:
            self.buf.extend(data)
            samples = array.array("h", data[: len(data) - (len(data) % 2)])
            rms = int((sum(s * s for s in samples) / max(1, len(samples))) ** 0.5) if samples else 0
            self.state.emit("level", str(min(100, rms // 40)))
            if rms > SILENCE_RMS:
                self.heard = True
                self.silent_ms = 0
            else:
                self.silent_ms += 100
        self.total_ms += 100
        if (self.heard and self.silent_ms >= SILENCE_STOP_MS) or self.total_ms >= MAX_MS:
            self.stop()
        elif not self.heard and self.total_ms >= NO_SPEECH_MS:
            self.cancel()
            self.state.emit("error", "Không nghe thấy tiếng nói. Hãy kiểm tra micro và thử lại.")

    def _close(self):
        self.poll.stop()
        if self.source is not None:
            try:
                if self.io:
                    self.buf.extend(bytes(self.io.readAll()))
            except Exception:
                pass
            self.source.stop()
            self.source.deleteLater()
        self.source = None
        self.io = None

    @Slot()
    def cancel(self):
        self._cancelled = True
        was = self.source is not None
        self._close()
        if was:
            self.state.emit("idle", "")

    @Slot()
    def stop(self):
        if self.source is None:
            return
        self._close()
        audio = bytes(self.buf)
        if len(audio) < RATE * 2 * 0.3:
            self.state.emit("error", "Đoạn ghi âm quá ngắn.")
            return
        self.state.emit("processing", "")
        threading.Thread(target=self._transcribe, args=(audio,), daemon=True).start()

    def _transcribe(self, audio: bytes):
        try:
            import speech_recognition as sr
        except ImportError:
            self._result.emit("error", "Thiếu thư viện SpeechRecognition (pip install SpeechRecognition).")
            return
        try:
            data = sr.AudioData(audio, RATE, 2)
            text = sr.Recognizer().recognize_google(data, language=self.language)
            self._result.emit("done", text)
        except sr.UnknownValueError:
            self._result.emit("error", "Không nhận ra lời nói. Hãy nói rõ hơn và thử lại.")
        except sr.RequestError as e:
            self._result.emit("error", f"Không kết nối được dịch vụ nhận giọng nói (cần Internet): {e}")
        except Exception as e:
            self._result.emit("error", f"Lỗi nhận giọng nói: {e}")

    @Slot(str, str)
    def _on_result(self, kind: str, text: str):
        if self._cancelled and kind == "done":
            return
        self.state.emit(kind, text)
