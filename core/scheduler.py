"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
import datetime
import json
import logging
import re
import threading
import uuid
from pathlib import Path
from typing import List, Tuple

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from core.config import USER_DATA_DIR
from core import tools as tool_mod

logger = logging.getLogger("NexusAI.Scheduler")
SCHEDULE_FILE = USER_DATA_DIR / "schedules.json"
_REL = re.compile(r"^\+?(\d+)\s*([smhd])$", re.I)
_UNIT = {"s": 1, "m": 60, "h": 3600, "d": 86400}

def _parse_span(text: str) -> int:
    m = _REL.match((text or "").strip())
    return int(m.group(1)) * _UNIT[m.group(2).lower()] if m else 0

def _parse_at(text: str) -> datetime.datetime:
    text = (text or "").strip()
    now = datetime.datetime.now()
    if not text:
        return now + datetime.timedelta(minutes=1)
    span = _parse_span(text)
    if span:
        return now + datetime.timedelta(seconds=span)
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S", "%d/%m/%Y %H:%M"):
        try:
            return datetime.datetime.strptime(text, fmt)
        except ValueError:
            pass
    m = re.match(r"^(\d{1,2}):(\d{2})$", text)
    if m:
        t = now.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
        return t if t > now else t + datetime.timedelta(days=1)
    raise ValueError(f"Không hiểu thời điểm '{text}'. Dùng 'YYYY-MM-DD HH:MM', 'HH:MM' hoặc '+10m'.")

class Scheduler(QObject):

    task_ran = Signal(str, str, str, int)
    changed = Signal()
    _done = Signal(str, str, str, int)

    def __init__(self, path: Path = SCHEDULE_FILE, parent=None):
        super().__init__(parent)
        self.path = path
        self._lock = threading.Lock()
        self.tasks: List[dict] = self._load()
        self._running = set()
        self._done.connect(self._on_done)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(15_000)
        QTimer.singleShot(3_000, self._tick)

    def _load(self) -> List[dict]:
        try:
            return json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else []
        except Exception:
            return []

    def _save(self):
        with self._lock:
            self.path.write_text(json.dumps(self.tasks, ensure_ascii=False, indent=1), encoding="utf-8")
        self.changed.emit()

    def add(self, command: str, at: str, every: str = "", title: str = "") -> Tuple[str, int]:
        if not command:
            return "Thiếu lệnh cần chạy.", 1
        try:
            when = _parse_at(at)
        except ValueError as e:
            return str(e), 1
        repeat = _parse_span(every) if every else 0
        task = {
            "id": uuid.uuid4().hex[:6],
            "title": title or command[:60],
            "command": command,
            "next_run": when.isoformat(timespec="seconds"),
            "every": repeat,
            "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "last_run": "",
            "last_output": "",
        }
        with self._lock:
            self.tasks.append(task)
        self._save()
        rep = f", lặp lại mỗi {every}" if repeat else ""
        return f"Đã đặt lịch #{task['id']}: chạy lúc {when:%d/%m/%Y %H:%M}{rep}.\nLệnh: {command}", 0

    def cancel(self, task_id: str) -> Tuple[str, int]:
        with self._lock:
            before = len(self.tasks)
            self.tasks = [t for t in self.tasks if t["id"] != task_id.lstrip("#")]
            removed = before != len(self.tasks)
        if removed:
            self._save()
            return f"Đã huỷ lịch #{task_id.lstrip('#')}.", 0
        return f"Không có lịch #{task_id}.", 1

    def describe(self) -> str:
        if not self.tasks:
            return "Chưa có lịch nào."
        lines = []
        for t in self.tasks:
            rep = f" · lặp mỗi {t['every']}s" if t["every"] else ""
            lines.append(f"#{t['id']} · {t['next_run'].replace('T', ' ')}{rep} · {t['command']}")
        return "\n".join(lines)

    def list(self) -> List[dict]:
        with self._lock:
            return [dict(t) for t in self.tasks]

    @Slot()
    def _tick(self):
        now = datetime.datetime.now()
        due = []
        with self._lock:
            for t in self.tasks:
                if t["id"] in self._running:
                    continue
                try:
                    if datetime.datetime.fromisoformat(t["next_run"]) <= now:
                        due.append(dict(t))
                        self._running.add(t["id"])
                except ValueError:
                    continue
        for t in due:
            threading.Thread(target=self._run, args=(t,), daemon=True).start()

    def _run(self, t: dict):
        out, code = tool_mod.run_command(t["command"])
        self._done.emit(t["id"], t["command"], out, code)

    @Slot(str, str, str, int)
    def _on_done(self, task_id: str, command: str, out: str, code: int):
        title = command
        with self._lock:
            self._running.discard(task_id)
            for t in list(self.tasks):
                if t["id"] != task_id:
                    continue
                title = t["title"]
                t["last_run"] = datetime.datetime.now().isoformat(timespec="seconds")
                t["last_output"] = out[-2000:]
                if t["every"]:
                    nxt = datetime.datetime.fromisoformat(t["next_run"])
                    now = datetime.datetime.now()
                    while nxt <= now:
                        nxt += datetime.timedelta(seconds=t["every"])
                    t["next_run"] = nxt.isoformat(timespec="seconds")
                else:
                    self.tasks.remove(t)
        self._save()
        logger.info(f"Scheduled task {task_id} finished with code {code}")
        self.task_ran.emit(title, command, out, code)
