"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import os
import base64
import functools
import re
import json
import logging
import uuid
import datetime
import tempfile
from typing import Optional
from PySide6.QtCore import QObject, Signal, Slot, QThread, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog

from database.database import Database, BUILTIN_PROVIDER_IDS
from database.models import Conversation, Message, ProviderConfig
from core.chat_manager import ChatManager
from core.settings_manager import SettingsManager
from core.provider_manager import ProviderManager
from core.model_manager import ModelManager
from core.key_storage import get_api_key
from core.config import DB_PATH, BACKUP_DIR
from core import tools as tool_mod

logger = logging.getLogger("NexusAI.WebBridge")

EXPORT_DIR = Path.home() / "Downloads" / "NexusAI"
EMPTY_PREVIEW = "Chưa có tin nhắn"
_VIDEO_MEDIA_RE = re.compile(r"\n*\[MEDIA:([^|\]\n]+)\|video/[^|\]\n]*\|[^|\]\n]+\|[^\]\n]*\]", re.I)


def _strip_video(text: str):
    """Video attachments are not supported: drop them and return the removed file names."""
    names = []
    def take(m):
        names.append(m.group(1))
        return ""
    return _VIDEO_MEDIA_RE.sub(take, text or "").strip(), names

class TestWorker(QThread):

    result_ready = Signal(str, bool, str)

    def __init__(self, provider_mgr: ProviderManager, config: ProviderConfig, api_key: str):
        super().__init__()
        self.provider_mgr = provider_mgr
        self.config = config
        self.api_key = api_key

    def run(self):
        try:
            success, msg = self.provider_mgr.test_provider(self.config, self.api_key)
            if success:
                try:
                    self.provider_mgr.save_provider(self.config, self.api_key or None)
                except Exception as e:
                    logger.error(f"Failed to persist provider after test: {e}")
                try:
                    n = len(self.provider_mgr.fetch_and_sync_models(self.config.id) or [])
                    if n:
                        msg = f"KẾT NỐI THÀNH CÔNG! TÌM THẤY {n} MODEL."
                    else:
                        msg = "KẾT NỐI THÀNH CÔNG!"
                except Exception as e:
                    logger.warning(f"Model sync failed for {self.config.id}: {e}")
            self.result_ready.emit(self.config.id, success, msg)
        except Exception as e:
            self.result_ready.emit(self.config.id, False, f"Lỗi kiểm tra kết nối: {str(e)}")

class CommandWorker(QThread):
    result_ready = Signal(str, str)

    def __init__(self, cmd: str):
        super().__init__()
        self.cmd = cmd

    def run(self):
        output, _code = tool_mod.run_command(self.cmd)
        self.result_ready.emit(self.cmd, output)

def _safe_filename(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", name or "").strip(" .")
    return (name or "hoi-thoai")[:80]

def _guarded(fn):
    """Exceptions raised inside a QWebChannel slot are swallowed by Qt and leave the
    React UI waiting forever (spinner never stops). Log them and tell the UI instead."""
    @functools.wraps(fn)
    def wrapper(self, *args, **kwargs):
        try:
            return fn(self, *args, **kwargs)
        except Exception as e:
            logger.exception(f"Bridge slot {fn.__name__} failed")
            try:
                self.notify.emit("error", f"Lỗi nội bộ ({fn.__name__}): {e}")
                self._emit_generating()
            except Exception:
                pass
            return None
    return wrapper

class WebBridge(QObject):
    conversationsUpdated = Signal(str, str)
    foldersUpdated = Signal(str)
    conversationLoaded = Signal(str, str)
    streamChunk = Signal(str, str)
    streamFinished = Signal(str, str)
    streamError = Signal(str, str)
    streamStopped = Signal(str)
    themeChanged = Signal(str)
    modelsUpdated = Signal(str, str)
    providersDataUpdated = Signal(str)
    testResult = Signal(str, bool, str)
    exportResult = Signal(str, str)
    profileUpdated = Signal(str, str, str, str, str, str)
    uiSettingsLoaded = Signal(str)
    commandExecuted = Signal(str, str)
    notify = Signal(str, str)
    toolEvent = Signal(str, str)
    generatingChanged = Signal(str)
    schedulesUpdated = Signal(str)
    voiceState = Signal(str, str)
    videoThumbReady = Signal(str, str, int)
    filesSelected = Signal(str)
    initialDataReady = Signal()

    openSettingsRequested = Signal(int)
    openChatConfigRequested = Signal()
    openAboutRequested = Signal()
    changeViewRequested = Signal(str, str)

    def __init__(
        self,
        db: Database,
        chat_mgr: ChatManager,
        settings_mgr: SettingsManager,
        provider_mgr: ProviderManager,
        model_mgr: ModelManager,
        parent=None
    ):
        super().__init__(parent)
        self.db = db
        self.chat_mgr = chat_mgr
        self.settings_mgr = settings_mgr
        self.provider_mgr = provider_mgr
        self.model_mgr = model_mgr
        self._test_workers = []
        self._cmd_workers = []
        saved_ui = self.settings_mgr.get("ui", {}) or {}
        self._notify_device = bool(saved_ui.get("notifyDone", True))
        self._notify_sound = bool(saved_ui.get("notifySound", False))

        self.chat_mgr.chunk_received.connect(self._on_chunk_received)
        self.chat_mgr.response_completed.connect(self._on_response_completed)
        self.chat_mgr.response_error.connect(self._on_response_error)
        self.chat_mgr.generation_stopped.connect(self._on_generation_stopped)
        self.chat_mgr.tool_event.connect(self._on_tool_event)
        self.notify.connect(self._on_app_notify)

        from core.scheduler import Scheduler
        self.scheduler = Scheduler(parent=self)
        self.chat_mgr.scheduler = self.scheduler
        self.scheduler.changed.connect(self._emit_schedules)
        self.scheduler.task_ran.connect(self._on_schedule_ran)

        from core.voice import VoiceRecorder
        self.voice = VoiceRecorder(parent=self)
        self.voice.state.connect(self._on_voice_state)

        from core.video_preview import VideoThumbnailer, cleanup_video_cache
        cleanup_video_cache()
        self._video_paths = {}
        self._video_players = []
        self._thumbnailer = VideoThumbnailer(self)
        self._thumbnailer.ready.connect(self.videoThumbReady)

    def _emit_generating(self):
        self.generatingChanged.emit(json.dumps(self.chat_mgr.generating_ids()))

    def _native_notify(self, title: str, message: str, sound: bool = False):
        window = self.parent()
        if window and hasattr(window, "show_native_notification"):
            window.show_native_notification(title, message[:240], self._notify_device, sound and self._notify_sound)

    @Slot(str, str)
    def _on_app_notify(self, kind: str, message: str):
        titles = {"success": "THÀNH CÔNG", "error": "ĐÃ XẢY RA LỖI", "info": "THÔNG BÁO"}
        self._native_notify(titles.get(kind, "THÔNG BÁO"), message, True)

    @Slot(str, str)
    @_guarded
    def _on_tool_event(self, conv_id: str, data: str):
        self.toolEvent.emit(conv_id, data)
        try:
            event = json.loads(data or "{}")
        except Exception:
            event = {}
        if event.get("phase") == "pending":
            self._native_notify("LỆNH CHỜ DUYỆT",
                                f"{event.get('label', 'Công cụ')}: {event.get('command', '')}", True)

    @Slot(str, str)
    @_guarded
    def _on_voice_state(self, state: str, text: str):
        self.voiceState.emit(state, text)

    @Slot()
    @_guarded
    def _emit_schedules(self):
        self.schedulesUpdated.emit(json.dumps(self.scheduler.list(), ensure_ascii=False))

    @Slot(str, str, str, int)
    @_guarded
    def _on_schedule_ran(self, title: str, command: str, out: str, code: int):
        kind = "success" if code == 0 else "error"
        self.notify.emit(kind, f"Lịch \"{title[:60]}\" đã chạy xong (exit {code}).")
    @staticmethod
    def _msg_dict(m: Message) -> dict:
        return {
            "id": m.id,
            "role": m.role,
            "content": m.content,
            "model_used": m.model_used,
            "provider_used": m.provider_used,
            "created_at": m.created_at,
            "timestamp": m.created_at,
            "is_error": bool(m.is_error),
            "duration": m.duration or 0,
        }

    def _verified(self) -> set:
        return set(self.settings_mgr.get("verified_providers", []) or [])

    def _set_verified(self, provider_id: str, ok: bool):
        v = self._verified()
        if ok:
            v.add(provider_id)
        else:
            v.discard(provider_id)
        self.settings_mgr.set("verified_providers", sorted(v))

    @Slot(str, str)
    @_guarded
    def _on_chunk_received(self, conv_id: str, chunk: str):
        self.streamChunk.emit(conv_id, chunk)

    @Slot(str, object)
    @_guarded
    def _on_response_completed(self, conv_id: str, asst_msg: Message):
        self.streamFinished.emit(conv_id, json.dumps(self._msg_dict(asst_msg), ensure_ascii=False))
        conv = self.db.get_conversation(conv_id)
        self._native_notify("ĐÃ TRẢ LỜI XONG", conv.title if conv else "Phản hồi đã sẵn sàng.", True)
        self._emit_generating()
        self.refresh_conversations(active_id=self.chat_mgr.active_conv_id or conv_id)

    @Slot(str, str)
    @_guarded
    def _on_response_error(self, conv_id: str, error_msg: str):
        self.streamError.emit(conv_id, error_msg)
        self._native_notify("ĐÃ XẢY RA LỖI", error_msg, True)
        self._emit_generating()
        self.refresh_conversations(active_id=self.chat_mgr.active_conv_id or conv_id)

    @Slot(str)
    @_guarded
    def _on_generation_stopped(self, conv_id: str):
        self.streamStopped.emit(conv_id)
        self._emit_generating()
        self.refresh_conversations(active_id=self.chat_mgr.active_conv_id or conv_id)

    @Slot()
    @_guarded
    def requestInitialData(self):

        logger.info("React UI requested initial data")
        self.uiSettingsLoaded.emit(json.dumps(self.settings_mgr.get("ui", {}) or {}, ensure_ascii=False))
        self.themeChanged.emit(self.settings_mgr.get("theme", "linen"))
        self._emit_profile()

        convs = self.db.get_all_conversations()
        active_id = convs[0].id if convs else self.chat_mgr.get_or_create_conversation().id
        self.chat_mgr.active_conv_id = active_id

        if not self.settings_mgr.get("verified_migrated", False):
            self.settings_mgr.set("verified_migrated", True)
            for p in self.db.get_providers():
                if get_api_key(p.id):
                    self.testProviderConnection(p.id, "", "")

        self.refresh_models()
        self.refresh_providers_detailed()
        self.refresh_conversations(active_id=active_id)
        self.selectConversation(active_id)
        self._emit_schedules()
        self._emit_generating()
        self.initialDataReady.emit()

    def _emit_profile(self):
        s = self.settings_mgr
        self.profileUpdated.emit(
            s.get("user_avatar", ""), s.get("sidebar_banner", ""), s.get("bot_name", "Nexus AI"),
            s.get("user_name", ""), s.get("user_email", ""), s.get("about_me", "")
        )

    @Slot(str, str, str, str)
    @_guarded
    def sendUserMessage(self, text: str, provider_id: str, model_id: str, conv_id: str = ""):

        text, dropped = _strip_video(text)
        if dropped:
            self.notify.emit("error", "Không hỗ trợ gửi video: " + ", ".join(dropped))
        if not text:
            return
        logger.info(f"User sent message ({provider_id}/{model_id}): {text[:40]}")
        if not provider_id or not model_id:
            self.notify.emit("error", "Chưa có model nào. Hãy thêm API key và kiểm tra kết nối trong Cài đặt.")
            return
        conv = self.chat_mgr.get_or_create_conversation(conv_id or self.chat_mgr.active_conv_id)
        self.chat_mgr.active_conv_id = conv.id
        self.chat_mgr.send_user_message(conv.id, text, provider_id, model_id)
        self._emit_generating()
        self.refresh_conversations(active_id=conv.id)

    @Slot(str)
    @_guarded
    def setRequestOptions(self, options_json: str):

        try:
            o = json.loads(options_json or "{}")
        except Exception:
            o = {}
        self.chat_mgr.tools_enabled = bool(o.get("tools"))
        self.chat_mgr.auto_approve = bool(o.get("auto_approve"))
        effort = str(o.get("reasoning") or "")
        self.chat_mgr.reasoning_effort = effort if effort in ("low", "medium", "high") else ""
        self.chat_mgr.extra_system_prompt = str(o.get("extra_prompt") or "")
        self._notify_device = bool(o.get("notify_device", True))
        self._notify_sound = bool(o.get("notify_sound", False))

    @Slot()
    @_guarded
    def stopCurrentGeneration(self):
        logger.info("User requested stop generation")
        self.chat_mgr.stop_current_generation()

    @Slot(str, str, str, str)
    @_guarded
    def steerMessage(self, conv_id: str, text: str, provider_id: str = "", model_id: str = ""):

        text, dropped = _strip_video(text)
        if dropped:
            self.notify.emit("error", "Không hỗ trợ gửi video: " + ", ".join(dropped))
        if not text:
            return
        conv = self.db.get_conversation(conv_id)
        if conv:
            self.chat_mgr.send_or_steer(
                conv.id, text, provider_id or conv.provider_id, model_id or conv.model_id
            )
            self._emit_generating()
        self.refresh_conversations(active_id=self.chat_mgr.active_conv_id or conv_id)

    @Slot(str)
    @_guarded
    def stopGeneration(self, conv_id: str):
        self.chat_mgr.stop_generation(conv_id or self.chat_mgr.active_conv_id or "")

    @Slot(str, str, bool)
    @_guarded
    def resolveToolApproval(self, conv_id: str, tool_id: str, approved: bool):
        self.chat_mgr.resolve_approval(conv_id, tool_id, approved)

    @Slot(str)
    @_guarded
    def regenerateLast(self, conv_id: str):
        self.chat_mgr.regenerate_last_response(conv_id or self.chat_mgr.active_conv_id)
        self._emit_generating()

    @Slot(str, str, str)
    @_guarded
    def editAndResend(self, conv_id: str, message_id: str, new_content: str):
        new_content, dropped = _strip_video(new_content)
        if dropped:
            self.notify.emit("error", "Không hỗ trợ gửi video: " + ", ".join(dropped))
        if not new_content:
            return
        self.chat_mgr.edit_message_and_resend(conv_id, message_id, new_content)
        self._emit_generating()
        self.selectConversation(conv_id)

    @Slot()
    @_guarded
    def startVoice(self):
        self.voice.start()

    @Slot()
    @_guarded
    def stopVoice(self):
        self.voice.stop()

    @Slot()
    @_guarded
    def cancelVoice(self):
        self.voice.cancel()

    @Slot(str)
    @_guarded
    def cancelSchedule(self, task_id: str):
        msg, code = self.scheduler.cancel(task_id)
        self.notify.emit("success" if code == 0 else "error", msg)

    @Slot(str)
    @_guarded
    def deleteMessage(self, msg_id: str):
        self.db.delete_message(msg_id)
        self.refresh_conversations(active_id=self.chat_mgr.active_conv_id or "")

    @Slot(str)
    @_guarded
    def clearConversationMessages(self, conv_id: str):
        conv_id = conv_id or self.chat_mgr.active_conv_id
        if not conv_id:
            return
        self.chat_mgr.stop_generation(conv_id, save_partial=False, emit=False)
        self._emit_generating()
        self.db.delete_messages_for_conversation(conv_id)
        self.selectConversation(conv_id)
        self.refresh_conversations(active_id=conv_id)
        self.notify.emit("success", "Đã xoá toàn bộ tin nhắn của hội thoại này.")

    @Slot()
    @_guarded
    def createNewChat(self):
        self.createNewChatInFolder("")

    @Slot(str)
    @_guarded
    def createNewChatInFolder(self, folder_id: str):
        conv = self.chat_mgr.get_or_create_conversation()
        if folder_id:
            self.db.set_conversation_folder(conv.id, folder_id)
        self.chat_mgr.active_conv_id = conv.id
        self.refresh_conversations(active_id=conv.id)
        self.selectConversation(conv.id)

    @Slot(str, str)
    @_guarded
    def renameConversation(self, conv_id: str, new_title: str):
        conv = self.db.get_conversation(conv_id)
        if conv and new_title.strip():
            conv.title = new_title.strip()
            self.db.update_conversation(conv)
            self.refresh_conversations(active_id=self.chat_mgr.active_conv_id or conv_id)

    @Slot(str)
    @_guarded
    def togglePinConversation(self, conv_id: str):
        conv = self.db.get_conversation(conv_id)
        if conv:
            conv.is_pinned = 0 if conv.is_pinned else 1
            self.db.update_conversation(conv)
            self.refresh_conversations(active_id=self.chat_mgr.active_conv_id or conv_id)

    @Slot(str)
    @_guarded
    def selectConversation(self, conv_id: str):
        conv = self.db.get_conversation(conv_id)
        if not conv:
            return
        self.chat_mgr.active_conv_id = conv_id
        msgs = [self._msg_dict(m) for m in self.db.get_messages_for_conversation(conv_id)]
        conv_dict = {
            "id": conv.id,
            "title": conv.title,
            "provider_id": conv.provider_id,
            "model_id": conv.model_id,
            "system_prompt": conv.system_prompt,
            "temperature": conv.temperature,
            "max_tokens": conv.max_tokens,
            "top_p": conv.top_p,
            "context_limit": conv.context_limit,
            "folder_id": conv.folder_id,
            "generating": self.chat_mgr.is_generating(conv.id),
            "pending_tool": self.chat_mgr.pending_tool(conv.id),
        }
        self.conversationLoaded.emit(json.dumps(conv_dict, ensure_ascii=False), json.dumps(msgs, ensure_ascii=False))

    def _delete_ids(self, ids):
        ids = [i for i in ids if i]
        for cid in ids:

            self.chat_mgr.stop_generation(cid, save_partial=False, emit=False)
            self.db.delete_conversation(cid)
        self._emit_generating()
        remaining = self.db.get_all_conversations()
        active = self.chat_mgr.active_conv_id
        if not remaining or active in ids or not any(c.id == active for c in remaining):
            new_active = remaining[0].id if remaining else self.chat_mgr.get_or_create_conversation().id
            self.chat_mgr.active_conv_id = new_active
            self.refresh_conversations(active_id=new_active)
            self.selectConversation(new_active)
        else:
            self.refresh_conversations(active_id=active)
        logger.info(f"Deleted {len(ids)} conversation(s)")

    @Slot(str)
    @_guarded
    def deleteConversation(self, conv_id: str):
        self._delete_ids([conv_id])
        self.notify.emit("success", "Đã xoá hội thoại.")

    @Slot(str)
    @_guarded
    def deleteConversations(self, ids_json: str):
        try:
            ids = json.loads(ids_json or "[]")
        except Exception:
            ids = []
        if ids:
            self._delete_ids(ids)
            self.notify.emit("success", f"Đã xoá {len(ids)} hội thoại.")

    @Slot(str, str)
    @_guarded
    def moveConversations(self, ids_json: str, folder_id: str):
        try:
            ids = json.loads(ids_json or "[]")
        except Exception:
            ids = []
        for cid in ids:
            self.db.set_conversation_folder(cid, folder_id)
        self.refresh_conversations(active_id=self.chat_mgr.active_conv_id or "")
        if ids:
            self.notify.emit("success", f"Đã chuyển {len(ids)} hội thoại.")

    @Slot()
    @_guarded
    def clearAllHistory(self):
        self.chat_mgr.stop_all(save_partial=False)
        self.db.clear_all_conversations()
        self._emit_generating()
        new_conv = self.chat_mgr.get_or_create_conversation()
        self.chat_mgr.active_conv_id = new_conv.id
        self.refresh_conversations(active_id=new_conv.id)
        self.selectConversation(new_conv.id)
        logger.info("Cleared all conversation history")
        self.notify.emit("success", "Đã xoá toàn bộ lịch sử trò chuyện.")

    @Slot(str)
    @_guarded
    def createFolder(self, name: str):
        if name.strip():
            self.db.create_folder(name)
            self.refresh_conversations(active_id=self.chat_mgr.active_conv_id or "")

    @Slot(str, str)
    @_guarded
    def renameFolder(self, folder_id: str, name: str):
        if name.strip():
            self.db.rename_folder(folder_id, name)
            self.refresh_conversations(active_id=self.chat_mgr.active_conv_id or "")

    @Slot(str)
    @_guarded
    def deleteFolder(self, folder_id: str):
        self.db.delete_folder(folder_id)
        self.refresh_conversations(active_id=self.chat_mgr.active_conv_id or "")

    @Slot(str, str)
    @_guarded
    def setConversationFolder(self, conv_id: str, folder_id: str):
        self.db.set_conversation_folder(conv_id, folder_id)
        self.refresh_conversations(active_id=self.chat_mgr.active_conv_id or conv_id)

    @Slot(str)
    @_guarded
    def changeTheme(self, theme_name: str):
        self.settings_mgr.set("theme", theme_name)
        self.themeChanged.emit(theme_name)

    @Slot(str)
    @_guarded
    def saveUiSettings(self, ui_json: str):

        try:
            data = json.loads(ui_json or "{}")
            if isinstance(data, dict):
                self.settings_mgr.set("ui", data)
                self._notify_device = bool(data.get("notifyDone", True))
                self._notify_sound = bool(data.get("notifySound", False))
        except Exception as e:
            logger.error(f"Invalid UI settings payload: {e}")

    @Slot(str, str)
    @_guarded
    def changeModel(self, provider_id: str, model_id: str):
        active_id = self.chat_mgr.active_conv_id
        conv = self.db.get_conversation(active_id) if active_id else None
        if conv:
            conv.provider_id = provider_id
            conv.model_id = model_id
            self.db.update_conversation(conv)

    @Slot(str, str)
    @_guarded
    def selectModel(self, provider_id: str, model_id: str):
        self.changeModel(provider_id, model_id)

    @Slot(str, str, float, int, float, int)
    @_guarded
    def saveConversationSettings(self, conv_id: str, system_prompt: str, temperature: float,
                                 max_tokens: int, top_p: float, context_limit: int):
        conv = self.db.get_conversation(conv_id or self.chat_mgr.active_conv_id or "")
        if conv:
            conv.system_prompt = system_prompt
            conv.temperature = float(temperature)
            conv.max_tokens = int(max_tokens)
            conv.top_p = float(top_p)
            conv.context_limit = int(context_limit)
            self.db.update_conversation(conv)
            self.notify.emit("success", "Đã lưu tham số hội thoại.")

    @Slot(str, str, str, str, str, str)
    @_guarded
    def saveUserProfile(self, avatar_url: str, banner_url: str, bot_name: str,
                        user_name: str = "", user_email: str = "", about_me: str = ""):
        s = self.settings_mgr
        s.update({
            "user_avatar": avatar_url or "",
            "sidebar_banner": banner_url or "",
            "bot_name": bot_name.strip() or "Nexus AI",
            "user_name": user_name.strip(),
            "user_email": user_email.strip(),
            "about_me": about_me.strip(),
        })
        self._emit_profile()

    @Slot(str)
    @_guarded
    def openExternal(self, url: str):
        if url and re.match(r"^(https?|mailto|tg):", url, re.I):
            QDesktopServices.openUrl(QUrl(url))

    @Slot(str, str, str)
    @_guarded
    def openMediaData(self, name: str, mime: str, data_url: str):
        try:
            if not data_url.startswith("data:") or "," not in data_url:
                return
            head, payload = data_url.split(",", 1)
            raw = base64.b64decode(payload) if ";base64" in head else payload.encode("utf-8")
            if len(raw) > 30 * 1024 * 1024:
                return
            safe_name = re.sub(r"[^\w.() -]", "_", Path(name).name, flags=re.UNICODE) or "media.bin"
            folder = Path(tempfile.gettempdir()) / "NexusAI" / "media-preview"
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / f"{uuid.uuid4().hex[:8]}-{safe_name}"
            target.write_bytes(raw)
            os.startfile(str(target))
        except Exception:
            logger.exception("Failed to open media with the system application")

    @Slot(str, str, str)
    @_guarded
    def registerVideo(self, key: str, name: str, data_url: str):
        """Decode an attached video to a cache file and extract a thumbnail with Qt Multimedia."""
        try:
            if key in self._video_paths and Path(self._video_paths[key]).exists():
                self._thumbnailer.request(key, self._video_paths[key])
                return
            if not data_url.startswith("data:") or "," not in data_url:
                self.videoThumbReady.emit(key, "", 0)
                return
            head, payload = data_url.split(",", 1)
            raw = base64.b64decode(payload) if ";base64" in head else payload.encode("utf-8")
            from core.video_preview import video_cache_dir
            ext = Path(name).suffix.lower()
            if not re.fullmatch(r"\.[a-z0-9]{1,5}", ext or ""):
                ext = ".mp4"
            import hashlib
            target = video_cache_dir() / (hashlib.sha1(raw).hexdigest()[:16] + ext)
            if not target.exists():
                target.write_bytes(raw)
            self._video_paths[key] = str(target)
            self._thumbnailer.request(key, str(target))
        except Exception:
            logger.exception("Failed to register video")
            self.videoThumbReady.emit(key, "", 0)

    @Slot(str, str)
    @_guarded
    def playVideo(self, key: str, title: str):
        path = self._video_paths.get(key, "")
        if not path or not Path(path).exists():
            self.notify.emit("error", "Không tìm thấy tệp video để phát.")
            return
        try:
            from core.video_preview import VideoPlayerDialog
            dialog = VideoPlayerDialog(path, title or "Video", self.parent())
            self._video_players = [d for d in self._video_players if d is not None]
            self._video_players.append(dialog)
            dialog.destroyed.connect(lambda *_: self._video_players.remove(dialog) if dialog in self._video_players else None)
            dialog.show()
            dialog.raise_()
            dialog.activateWindow()
        except Exception:
            logger.exception("Failed to open video player")
            self.notify.emit("error", "Không mở được trình phát video.")

    @Slot()
    @_guarded
    def startDictation(self):

        if sys.platform != "win32":
            self.notify.emit("error", "Nhập giọng nói chỉ hỗ trợ trên Windows.")
            return
        try:
            import ctypes
            user32 = ctypes.windll.user32
            VK_LWIN, VK_H, KEYUP = 0x5B, 0x48, 0x0002
            user32.keybd_event(VK_LWIN, 0, 0, 0)
            user32.keybd_event(VK_H, 0, 0, 0)
            user32.keybd_event(VK_H, 0, KEYUP, 0)
            user32.keybd_event(VK_LWIN, 0, KEYUP, 0)
        except Exception as e:
            logger.error(f"Dictation failed: {e}")
            self.notify.emit("error", "Không mở được Voice Typing của Windows.")

    @Slot(str)
    @_guarded
    def openPath(self, path: str):
        p = Path(path)
        if p.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(p if p.is_dir() else p.parent)))

    @Slot()
    @_guarded
    def chooseAttachments(self):
        paths, _ = QFileDialog.getOpenFileNames(self.parent(), "Chọn tệp đính kèm")
        items = []
        limit = 5 * 1024 * 1024 * 1024
        for raw in paths:
            p = Path(raw).resolve()
            try:
                size = p.stat().st_size
            except OSError:
                continue
            if size > limit:
                self.notify.emit("error", f"Tệp quá lớn (tối đa 5 GB): {p.name}")
                continue
            items.append({"name": p.name, "path": str(p), "size": size, "kind": "path"})
        self.filesSelected.emit(json.dumps(items, ensure_ascii=False))

    @Slot()
    @_guarded
    def openAgentData(self):
        tool_mod.ensure_agent_files()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(tool_mod.MEMORY_DIR)))

    @Slot(str, str, str)
    @_guarded
    def addProvider(self, name: str, base_url: str, api_key: str):

        name, base_url = name.strip(), base_url.strip()
        if not name or not re.match(r"^https?://", base_url, re.I):
            self.notify.emit("error", "Cần nhập tên và URL API hợp lệ (bắt đầu bằng http:// hoặc https://).")
            return
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "provider"
        pid, i = slug, 2
        while pid in BUILTIN_PROVIDER_IDS or self.db.get_provider(pid):
            pid, i = f"{slug}-{i}", i + 1
        prov = ProviderConfig(id=pid, name=name, provider_type="openai_compatible",
                              base_url=base_url.rstrip("/"), api_endpoint="/chat/completions")
        self.provider_mgr.save_provider(prov, api_key.strip() or None)
        self.refresh_providers_detailed()
        self.notify.emit("info", f"Đã thêm {name}. Đang kiểm tra kết nối...")
        self.testProviderConnection(pid, "", "")

    @Slot(str)
    @_guarded
    def deleteProvider(self, provider_id: str):
        if provider_id in BUILTIN_PROVIDER_IDS:
            self.notify.emit("error", "Không thể xoá nhà cung cấp mặc định.")
            return
        self.provider_mgr.delete_provider(provider_id)
        self._set_verified(provider_id, False)
        self.refresh_providers_detailed()
        self.refresh_models()
        self.notify.emit("success", "Đã xoá nhà cung cấp.")

    @Slot(str, str, str, str)
    @_guarded
    def saveProviderConfig(self, provider_id: str, name: str, base_url: str, api_key: str):

        prov = self.db.get_provider(provider_id)
        if not prov:
            self.notify.emit("error", "Không tìm thấy nhà cung cấp.")
            return
        if provider_id not in BUILTIN_PROVIDER_IDS and base_url.strip():
            prov.base_url = base_url.strip().rstrip("/")
            if name.strip():
                prov.name = name.strip()[:80]
        self.provider_mgr.save_provider(prov, api_key.strip() or None)
        self.refresh_providers_detailed()
        self.testProviderConnection(provider_id, "", "")

    @Slot(str, str, str)
    @_guarded
    def testProviderConnection(self, provider_id: str, arg2: str = "", arg3: str = ""):

        prov = self.db.get_provider(provider_id)
        if not prov:
            self.testResult.emit(provider_id, False, "Không tìm thấy nhà cung cấp.")
            return
        arg2, arg3 = (arg2 or "").strip(), (arg3 or "").strip()
        if re.match(r"^https?://", arg2, re.I):
            base_url, api_key = arg2, arg3
        else:
            base_url, api_key = "", (arg3 or arg2)
        if base_url and provider_id not in BUILTIN_PROVIDER_IDS:
            prov.base_url = base_url.rstrip("/")

        key_to_use = api_key or get_api_key(provider_id)
        if not key_to_use and prov.auth_type != "none" and prov.provider_type != "ollama":
            self._set_verified(provider_id, False)
            self.testResult.emit(provider_id, False, "Chưa nhập API Key / Token.")
            self.refresh_providers_detailed()
            self.refresh_models()
            return

        worker = TestWorker(self.provider_mgr, prov, key_to_use)
        worker.result_ready.connect(self._on_test_finished)
        worker.finished.connect(self._cleanup_workers)
        self._test_workers.append(worker)
        worker.start()

    @Slot()
    @_guarded
    def _cleanup_workers(self):
        self._test_workers = [w for w in self._test_workers if w.isRunning()]
        self._cmd_workers = [w for w in self._cmd_workers if w.isRunning()]

    @Slot(str, bool, str)
    @_guarded
    def _on_test_finished(self, provider_id: str, success: bool, msg: str):
        self._set_verified(provider_id, success)
        self.testResult.emit(provider_id, success, msg)
        self.refresh_models()
        self.refresh_providers_detailed()

    @Slot(str, str)
    @_guarded
    def exportConversation(self, conv_id: str, fmt: str):

        conv = self.db.get_conversation(conv_id or self.chat_mgr.active_conv_id or "")
        if not conv:
            self.exportResult.emit(fmt, "")
            self.notify.emit("error", "Không tìm thấy hội thoại để xuất.")
            return
        fmt = fmt if fmt in ("md", "json", "txt") else "md"
        content = {
            "md": self.db.export_conversation_to_markdown,
            "json": self.db.export_conversation_to_json,
            "txt": self.db.export_conversation_to_txt,
        }[fmt](conv.id)
        try:
            EXPORT_DIR.mkdir(parents=True, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            path = EXPORT_DIR / f"{_safe_filename(conv.title)}_{stamp}.{fmt}"
            path.write_text(content, encoding="utf-8")
            self.exportResult.emit(fmt, str(path))
        except Exception as e:
            logger.error(f"Export failed: {e}")
            self.exportResult.emit(fmt, "")
            self.notify.emit("error", f"Xuất file thất bại: {e}")

    @Slot()
    @_guarded
    def backupDatabase(self):
        try:
            path = self.db.backup_database()
            self.exportResult.emit("backup", path)
        except Exception as e:
            self.notify.emit("error", f"Sao lưu thất bại: {e}")

    @Slot(str)
    @_guarded
    def importConversationJson(self, json_text: str):
        new_id = self.db.import_conversation_from_json(json_text)
        if new_id:
            self.refresh_conversations(active_id=new_id)
            self.selectConversation(new_id)
            self.notify.emit("success", "Đã nhập hội thoại.")
        else:
            self.notify.emit("error", "Tệp JSON không hợp lệ.")

    @Slot(result=str)
    def getDataInfo(self) -> str:
        db_path = Path(DB_PATH)
        size = db_path.stat().st_size if db_path.exists() else 0
        return json.dumps({
            "db_path": str(db_path),
            "db_size": size,
            "backup_dir": str(BACKUP_DIR),
            "export_dir": str(EXPORT_DIR),
            "conversations": len(self.db.get_all_conversations()),
        }, ensure_ascii=False)

    @Slot(str)
    @_guarded
    def runTerminalCommand(self, cmd: str):
        w = CommandWorker(cmd)
        w.result_ready.connect(self._on_command_done)
        w.finished.connect(self._cleanup_workers)
        self._cmd_workers.append(w)
        w.start()

    @Slot(str, str)
    @_guarded
    def _on_command_done(self, cmd: str, out: str):
        self.commandExecuted.emit(cmd, out)

    def refresh_conversations(self, active_id: str = ""):
        convs = self.db.get_all_conversations()
        if not convs:
            first = self.chat_mgr.get_or_create_conversation()
            convs = [first]
            active_id = first.id
        elif not active_id:
            active_id = convs[0].id

        conv_list = []
        previews = self.db.get_conversation_previews()
        for c in convs:
            last = previews.get(c.id) or EMPTY_PREVIEW
            last = re.sub(r"\u2063?NXTOOL\{.*?\}\u2063?NXTOOL", "", last, flags=re.S)
            last = re.sub(r"<tool\b[^>]*>[\s\S]*?</tool>", "", last, flags=re.I)
            last = tool_mod.strip_tool_calls(last)
            last = re.sub(r"\n*\[MEDIA:[^|\]\n]+\|[^|\]\n]+\|[^|\]\n]+\|[^\]\n]*\]", "", last)
            last = re.sub(r"\n*\[TỆP: [^\]\n]+\][\s\S]*", "", last).strip() or EMPTY_PREVIEW
            conv_list.append({
                "id": c.id,
                "title": c.title,
                "created_at": c.created_at,
                "updated_at": c.updated_at,
                "is_pinned": c.is_pinned,
                "folder_id": c.folder_id or "",
                "last_message": " ".join(last.split())[:60],
            })
        folders = [{"id": f.id, "name": f.name} for f in self.db.get_folders()]
        self.foldersUpdated.emit(json.dumps(folders, ensure_ascii=False))
        self.conversationsUpdated.emit(json.dumps(conv_list, ensure_ascii=False), active_id)

    def refresh_models(self):

        verified = self._verified()
        provs = {p.id: p for p in self.db.get_providers() if p.is_enabled and p.id in verified}
        prov_list = [{"id": p.id, "name": p.name} for p in provs.values()]
        model_list = []
        for m in self.db.get_all_models():
            p = provs.get(m.provider_id)
            if not p:
                continue
            model_list.append({
                "db_id": m.id,
                "id": m.model_name,
                "name": m.display_name,
                "provider_id": p.id,
                "provider_name": p.name,
                "full_name": f"{p.name} • {m.display_name}",
                "is_favorite": bool(m.is_favorite),
            })
        self.modelsUpdated.emit(json.dumps(prov_list, ensure_ascii=False),
                                json.dumps(model_list, ensure_ascii=False))

    @Slot(str, bool)
    @_guarded
    def setModelFavorite(self, model_id: str, is_favorite: bool):
        self.db.set_model_favorite(model_id, is_favorite)
        self.refresh_models()

    def refresh_providers_detailed(self):
        verified = self._verified()
        prov_list = []
        for p in self.db.get_providers():
            api_k = get_api_key(p.id)
            prov_list.append({
                "id": p.id,
                "name": p.name,
                "provider_type": p.provider_type,
                "base_url": p.base_url,
                "default_model": p.default_model,
                "is_enabled": bool(p.is_enabled),
                "is_builtin": p.id in BUILTIN_PROVIDER_IDS,
                "has_key": bool(api_k),
                "verified": p.id in verified,
                "model_count": len(self.db.get_models_for_provider(p.id)),
                "api_key": api_k or "",
            })

        prov_list.sort(key=lambda x: (x["is_builtin"], not x["verified"], x["name"].lower()))
        self.providersDataUpdated.emit(json.dumps(prov_list, ensure_ascii=False))
