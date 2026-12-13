"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
import time
import uuid
import logging
from typing import Dict, List, Optional
from PySide6.QtCore import QObject, Signal, Slot

from database.database import Database
from database.models import Conversation, Message
from core.provider_manager import ProviderManager
from core.streaming_worker import StreamingWorker
from core import tools as tool_mod

logger = logging.getLogger("NexusAI.ChatManager")

NEW_CHAT_TITLES = ("New Chat", "Cuộc trò chuyện mới", "")

def history_text(content: str, keep_media: bool = False) -> str:
    """Prepare stored message text for the model.

    keep_media=True keeps the [MEDIA:...] data so providers can send the real image/video;
    older turns get a short placeholder instead to avoid resending large base64 payloads.
    """

    import json
    import re
    from core.streaming_worker import TOOL_MARK

    def repl(m):
        try:
            t = json.loads(m.group(1))
            out = (t.get("output") or "")[:1500]
            return f"\n[Đã chạy {t.get('label', t.get('name', 'tool'))}: {t.get('command', '')}]\n{out}\n"
        except Exception:
            return ""
    text = re.sub(re.escape(TOOL_MARK) + r"(.*?)" + re.escape(TOOL_MARK), repl, content or "", flags=re.S)
    text = re.sub(r"\[PATH:([^|\]\n]+)\|([^|\]\n]+)\|(\d+)\]",
                  lambda m: f"[Tệp trên thiết bị: {m.group(1)}; đường dẫn: {m.group(2)}; {m.group(3)} bytes]", text)
    if keep_media:
        return text

    def media(m):
        return f"[Tệp đính kèm: {m.group(1)} ({m.group(2)})]"
    return re.sub(r"\[MEDIA:([^|\]\n]+)\|([^|\]\n]+)\|[^|\]\n]+\|[^\]\n]*\]", media, text)

class _Run:
    __slots__ = ("worker", "conv_id", "prov_id", "model_id", "msg_id", "started")

    def __init__(self, worker, conv_id, prov_id, model_id):
        self.worker = worker
        self.conv_id = conv_id
        self.prov_id = prov_id
        self.model_id = model_id
        self.msg_id = str(uuid.uuid4())
        self.started = time.monotonic()

    def elapsed(self) -> float:
        return round(time.monotonic() - self.started, 1)

class ChatManager(QObject):
    chunk_received = Signal(str, str)
    response_completed = Signal(str, object)
    response_error = Signal(str, str)
    generation_stopped = Signal(str)
    tool_event = Signal(str, str)

    def __init__(self, db: Database, provider_mgr: ProviderManager, parent=None):
        super().__init__(parent)
        self.db = db
        self.provider_mgr = provider_mgr
        self.runs: Dict[str, _Run] = {}
        self._retired_workers: List[StreamingWorker] = []
        self.active_conv_id: Optional[str] = None
        self.last_duration = 0.0

        self.tools_enabled = False
        self.auto_approve = False
        self.reasoning_effort = ""
        self.extra_system_prompt = ""
        self.scheduler = None

    @property
    def current_worker(self) -> Optional[StreamingWorker]:
        r = self.runs.get(self.active_conv_id or "")
        return r.worker if r else None

    def get_or_create_conversation(self, conv_id: Optional[str] = None) -> Conversation:
        if conv_id:
            conv = self.db.get_conversation(conv_id)
            if conv:
                self.active_conv_id = conv.id
                return conv

        providers = self.db.get_providers()
        default_prov = next((p for p in providers if p.is_default), providers[0] if providers else None)
        conv = Conversation(
            id=str(uuid.uuid4()),
            title="Cuộc trò chuyện mới",
            provider_id=default_prov.id if default_prov else "openai",
            model_id=default_prov.default_model if default_prov else "gpt-4o"
        )
        self.db.create_conversation(conv)
        self.active_conv_id = conv.id
        return conv

    def send_user_message(self, conv_id: str, content: str,
                          override_provider: Optional[str] = None, override_model: Optional[str] = None) -> Message:
        conv = self.db.get_conversation(conv_id) or self.get_or_create_conversation(conv_id)
        # Stop (and persist) any previous run BEFORE inserting the new user message, otherwise the
        # old partial answer is saved after it and the history ends with an assistant turn.
        self.stop_generation(conv.id)
        prov_id = override_provider or conv.provider_id
        model_id = override_model or conv.model_id

        if conv.title in NEW_CHAT_TITLES and not self.db.get_messages_for_conversation(conv.id):
            first_line = content.strip().split("\n")[0]
            conv.title = (first_line[:35].strip() + ("..." if len(first_line) > 35 else "")) or conv.title
        conv.provider_id = prov_id
        conv.model_id = model_id
        self.db.update_conversation(conv)

        user_msg = Message(id=str(uuid.uuid4()), conversation_id=conv.id, role="user", content=content,
                           provider_used=prov_id, model_used=model_id)
        self.db.add_message(user_msg)
        self._generate_response_for(conv, prov_id, model_id)
        return user_msg

    def _generate_response_for(self, conv: Conversation, prov_id: str, model_id: str):
        self.stop_generation(conv.id)

        prov = self.provider_mgr.get_provider_instance(prov_id)
        if not prov:
            self.db.add_message(Message(id=str(uuid.uuid4()), conversation_id=conv.id, role="assistant",
                                        content=f"Không tìm thấy nhà cung cấp '{prov_id}'.", provider_used=prov_id,
                                        model_used=model_id, is_error=1))
            self.response_error.emit(conv.id, f"Không tìm thấy nhà cung cấp '{prov_id}'.")
            return

        all_msgs = self.db.get_messages_for_conversation(conv.id, limit=conv.context_limit)
        usable = [m for m in all_msgs if not m.is_error]
        last_user = next((m.id for m in reversed(usable) if m.role == "user"), None)
        history = [{"role": m.role, "content": history_text(m.content, keep_media=(m.id == last_user))} for m in usable]
        memory = tool_mod.agent_context()
        system_prompt = "\n\n".join(p for p in (memory, self.extra_system_prompt.strip(), (conv.system_prompt or "").strip()) if p)

        worker = StreamingWorker(
            provider=prov, messages=history, model=model_id, system_prompt=system_prompt,
            temperature=conv.temperature, max_tokens=conv.max_tokens, top_p=conv.top_p,
            frequency_penalty=conv.frequency_penalty, enable_streaming=True,
            tools_enabled=self.tools_enabled, reasoning_effort=self.reasoning_effort,
            auto_approve=self.auto_approve, scheduler=self.scheduler,
        )
        run = _Run(worker, conv.id, prov_id, model_id)
        self.runs[conv.id] = run
        # Do not change active_conv_id here: a queued message flushed for a background
        # conversation would otherwise make the UI jump to that conversation.

        worker.token_received.connect(self._on_token)
        worker.finished.connect(self._on_finished)
        worker.error.connect(self._on_error)
        worker.stopped.connect(self._on_stopped)
        worker.tool_event.connect(self._on_tool_event)
        worker.start()

    def _retire(self, worker: StreamingWorker):
        # The custom `finished` signal is emitted from inside run(), i.e. while the QThread is
        # still running. Dropping the last Python reference now would destroy a running QThread
        # (Qt aborts the process). Keep it alive until the thread has really exited.
        self._retired_workers = [w for w in self._retired_workers if w.isRunning()]
        if worker not in self._retired_workers:
            self._retired_workers.append(worker)

    def _run_for_sender(self) -> Optional[_Run]:
        w = self.sender()
        for r in self.runs.values():
            if r.worker is w:
                return r
        return None

    @Slot(str)
    def _on_token(self, token: str):
        r = self._run_for_sender()
        if r:
            self.chunk_received.emit(r.conv_id, token)

    @Slot(str)
    def _on_tool_event(self, data: str):
        r = self._run_for_sender()
        if r:
            self.tool_event.emit(r.conv_id, data)

    @Slot(str)
    def _on_finished(self, full_text: str):
        r = self._run_for_sender()
        if not r:
            return
        self.runs.pop(r.conv_id, None)
        self._retire(r.worker)
        self.last_duration = r.elapsed()
        msg = Message(id=r.msg_id, conversation_id=r.conv_id, role="assistant", content=full_text,
                      provider_used=r.prov_id, model_used=r.model_id, duration=self.last_duration)
        if self.db.get_conversation(r.conv_id):
            self.db.add_message(msg)
        self.response_completed.emit(r.conv_id, msg)

    @Slot(str)
    def _on_error(self, error_msg: str):
        r = self._run_for_sender()
        if not r:
            return
        self.runs.pop(r.conv_id, None)
        self._retire(r.worker)
        self.last_duration = r.elapsed()
        partial = (r.worker._accumulated_text or "").strip()
        if partial and self.db.get_conversation(r.conv_id):
            self.db.add_message(Message(id=str(uuid.uuid4()), conversation_id=r.conv_id, role="assistant", content=partial,
                                        provider_used=r.prov_id, model_used=r.model_id, duration=self.last_duration))
        if self.db.get_conversation(r.conv_id):
            self.db.add_message(Message(id=r.msg_id, conversation_id=r.conv_id, role="assistant", content=error_msg,
                                        provider_used=r.prov_id, model_used=r.model_id, is_error=1,
                                        duration=self.last_duration))
        self.response_error.emit(r.conv_id, error_msg)

    @Slot()
    def _on_stopped(self):
        r = self._run_for_sender()
        if r:
            self.runs.pop(r.conv_id, None)
            self._retire(r.worker)
            self.generation_stopped.emit(r.conv_id)

    def is_generating(self, conv_id: Optional[str] = None) -> bool:
        if conv_id is None:
            return any(r.worker.isRunning() for r in self.runs.values())
        r = self.runs.get(conv_id)
        return bool(r and r.worker.isRunning())

    def generating_ids(self) -> List[str]:
        return [cid for cid, r in self.runs.items() if r.worker.isRunning()]

    def steer(self, conv_id: str, content: str) -> bool:

        r = self.runs.get(conv_id)
        if not r or not r.worker.isRunning():
            return False
        self.db.add_message(Message(id=str(uuid.uuid4()), conversation_id=conv_id, role="user", content=content,
                                    provider_used=r.prov_id, model_used=r.model_id))
        r.worker.steer(content)
        return True

    def send_or_steer(self, conv_id: str, content: str, prov_id: str, model_id: str):

        if self.steer(conv_id, content):
            return "steered"
        self.send_user_message(conv_id, content, prov_id, model_id)
        return "sent"

    def pending_tool(self, conv_id: str) -> Optional[dict]:
        r = self.runs.get(conv_id)
        return r.worker.pending_tool if r else None

    def resolve_approval(self, conv_id: str, tool_id: str, approved: bool):
        r = self.runs.get(conv_id)
        if r:
            return r.worker.resolve_approval(tool_id, approved)
        return False

    def stop_generation(self, conv_id: str, save_partial: bool = True, emit: bool = True):

        self._retired_workers = [w for w in self._retired_workers if w.isRunning()]
        r = self.runs.pop(conv_id, None)
        if not r:
            return
        w = r.worker
        # Disconnect first so a final signal emitted right after stop() cannot be handled twice.
        for sig in (w.token_received, w.finished, w.error, w.stopped, w.tool_event):
            try:
                sig.disconnect()
            except (RuntimeError, TypeError):
                pass
        w.stop()
        partial = (w._accumulated_text or "").strip()
        if save_partial and partial and self.db.get_conversation(conv_id):
            self.db.add_message(Message(id=r.msg_id, conversation_id=conv_id, role="assistant",
                                        content=partial + "\n\n*(Đã dừng)*", provider_used=r.prov_id,
                                        model_used=r.model_id, duration=r.elapsed()))
        if not w.wait(1000):
            self._retired_workers.append(w)
        if emit:
            self.generation_stopped.emit(conv_id)

    def stop_current_generation(self):
        if self.active_conv_id:
            self.stop_generation(self.active_conv_id)

    def stop_all(self, save_partial: bool = True):
        for cid in list(self.runs.keys()):
            self.stop_generation(cid, save_partial=save_partial)

    def regenerate_last_response(self, conv_id: str):
        conv = self.db.get_conversation(conv_id)
        if not conv:
            return
        # Stop without saving: otherwise the partial answer is re-inserted after we delete it
        # and the new request's history ends with an assistant turn.
        self.stop_generation(conv_id, save_partial=False, emit=False)
        msgs = self.db.get_messages_for_conversation(conv_id)
        while msgs and msgs[-1].role == "assistant":
            self.db.delete_message(msgs[-1].id)
            msgs.pop()
        self._generate_response_for(conv, conv.provider_id, conv.model_id)

    def edit_message_and_resend(self, conv_id: str, message_id: str, new_content: str):
        conv = self.db.get_conversation(conv_id)
        if not conv:
            return
        self.stop_generation(conv_id, save_partial=False, emit=False)
        msgs = self.db.get_messages_for_conversation(conv_id)
        idx = next((i for i, m in enumerate(msgs) if m.id == message_id), None)
        if idx is None:
            return
        for m in msgs[idx + 1:]:
            self.db.delete_message(m.id)
        self.db.update_message_content(message_id, new_content)
        self._generate_response_for(conv, conv.provider_id, conv.model_id)
