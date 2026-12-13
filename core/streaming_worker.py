"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
import datetime
import json
import threading
import logging
import uuid
from pathlib import Path
from typing import List, Dict, Optional
from PySide6.QtCore import QThread, Signal

from providers.base_provider import BaseProvider
from core import tools as tool_mod

logger = logging.getLogger("NexusAI.StreamingWorker")

MAX_TOOL_ROUNDS = 6

TOOL_MARK = "\u2063NXTOOL"

def tool_block(data: dict) -> str:
    return f"\n\n{TOOL_MARK}{json.dumps(data, ensure_ascii=False)}{TOOL_MARK}\n\n"

class StreamingWorker(QThread):
    token_received = Signal(str)
    finished = Signal(str)
    error = Signal(str)
    stopped = Signal()

    tool_event = Signal(str)

    def __init__(
        self,
        provider: BaseProvider,
        messages: List[Dict[str, str]],
        model: str,
        system_prompt: str = "",
        temperature: float = 0.7,
        max_tokens: int = 4096,
        top_p: float = 1.0,
        frequency_penalty: float = 0.0,
        enable_streaming: bool = True,
        tools_enabled: bool = False,
        reasoning_effort: str = "",
        auto_approve: bool = False,
        scheduler=None,
        parent=None
    ):
        super().__init__(parent)
        self.provider = provider
        self.messages = list(messages)
        self.model = model
        self.system_prompt = system_prompt
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.top_p = top_p
        self.frequency_penalty = frequency_penalty
        self.enable_streaming = enable_streaming
        self.tools_enabled = tools_enabled
        self.reasoning_effort = reasoning_effort
        self.auto_approve = auto_approve
        self.scheduler = scheduler

        self._stop_event = threading.Event()
        self._accumulated_text = ""
        self._approval_event = threading.Event()
        self._approval_result = False
        self.pending_tool: Optional[dict] = None

        self._steer_lock = threading.Lock()
        self._steered: List[str] = []
        self._steer_event = threading.Event()

    def steer(self, text: str):

        with self._steer_lock:
            self._steered.append(text)
            self._steer_event.set()

    def _take_steered(self) -> List[str]:
        with self._steer_lock:
            out, self._steered = self._steered, []
            if not self._steered:
                self._steer_event.clear()
        return out

    def stop(self):

        self._stop_event.set()
        self._approval_event.set()

    def resolve_approval(self, tool_id: str, approved: bool):
        if not self.pending_tool or self.pending_tool.get("id") != tool_id:
            return False
        self._approval_result = bool(approved)
        self._approval_event.set()
        return True

    def _emit(self, text: str):
        if text:
            self._accumulated_text += text
            self.token_received.emit(text)

    def _one_round(self, messages: List[Dict[str, str]], system_prompt: str) -> Optional[str]:

        self.provider.reasoning_effort = self.reasoning_effort
        self.provider.tools_enabled = self.tools_enabled
        round_text = ""
        shown = 0
        if self.enable_streaming and self.provider.config.enable_streaming:
            for chunk in self.provider.stream_chat(
                messages=messages,
                model=self.model,
                system_prompt=system_prompt,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                top_p=self.top_p,
                frequency_penalty=self.frequency_penalty,
                stop_event=self._stop_event
            ):
                if self._stop_event.is_set():
                    return None
                if not chunk:
                    continue
                round_text += chunk
                if self.tools_enabled:
                    safe = tool_mod.safe_stream_len(round_text)
                    if safe > shown:
                        self._emit(round_text[shown:safe])
                        shown = safe
                else:
                    self._emit(chunk)
                    shown = len(round_text)
        else:
            result = self.provider.generate_chat(
                messages=messages,
                model=self.model,
                system_prompt=system_prompt,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                top_p=self.top_p,
                frequency_penalty=self.frequency_penalty
            )
            round_text = result or ""
        if self._stop_event.is_set():
            return None

        cut = tool_mod.find_tool_start(round_text) if self.tools_enabled else -1
        end = cut if cut >= 0 else len(round_text)
        if end > shown:
            self._emit(round_text[shown:end])
        return round_text

    @staticmethod
    def _safe_len(text: str) -> int:

        cut = text.find("<tool")
        if cut >= 0:
            return cut
        lt = text.rfind("<")
        if lt >= 0 and "<tool".startswith(text[lt:lt + 5]) and len(text) - lt < 5:
            return lt
        return len(text)

    def _run_tool(self, name: str, attrs: dict, body: str) -> Optional[str]:

        tid = uuid.uuid4().hex[:8]
        info = {
            "id": tid,
            "name": name,
            "label": tool_mod.TOOL_LABELS.get(name, name.upper()),
            "command": tool_mod.describe_call(name, attrs, body),
        }
        risky = tool_mod.is_risky(name, attrs, body)
        if risky and not self.auto_approve:
            self._approval_event.clear()
            self._approval_result = False
            self.pending_tool = dict(info, phase="pending", risky=True)
            self.tool_event.emit(json.dumps(self.pending_tool, ensure_ascii=False))
            self._approval_event.wait()
            self.pending_tool = None
            if self._stop_event.is_set():
                return None
            if not self._approval_result:
                denied = dict(info, phase="denied", output="Người dùng đã TỪ CHỐI chạy lệnh này.", exit_code=-1, risky=True)
                self.tool_event.emit(json.dumps(denied, ensure_ascii=False))
                self._accumulated_text += tool_block(denied)
                return f"### {info['label']}: {info['command']}\nNgười dùng đã TỪ CHỐI chạy lệnh này. Không được chạy lại; hãy hỏi người dùng muốn làm gì tiếp."

        self.tool_event.emit(json.dumps(dict(info, phase="running", risky=risky), ensure_ascii=False))
        started = datetime.datetime.now()
        out, code = tool_mod.execute_tool(
            name, attrs, body, scheduler=self.scheduler, stop_event=self._stop_event
        )
        dur = round((datetime.datetime.now() - started).total_seconds(), 1)
        done = dict(info, phase="done", output=out, exit_code=code, duration=dur, risky=risky)
        self.tool_event.emit(json.dumps(done, ensure_ascii=False))
        self._accumulated_text += tool_block(done)
        return f"### {info['label']}: {info['command']}\n[exit code {code}]\n{out}"

    def run(self):
        self._accumulated_text = ""
        try:
            system_prompt = self.system_prompt or ""
            if self.tools_enabled:
                instr = tool_mod.TOOL_INSTRUCTIONS.replace("{home}", str(Path.home())).replace(
                    "{now}", datetime.datetime.now().strftime("%Y-%m-%d %H:%M (%A)"))
                system_prompt = (instr + "\n\n" + system_prompt).strip()
            else:
                disabled = (
                    "Terminal và công cụ đang TẮT cho lượt này. Hãy trả lời tự nhiên dựa trên ngữ cảnh. "
                    "Nếu người dùng hỏi về terminal hoặc lệnh, hãy giải thích hoặc đưa lệnh mẫu hữu ích, đồng thời "
                    "nói ngắn gọn rằng bạn không thể chạy lệnh trong lượt này vì Terminal đang tắt. "
                    "Không được tạo thẻ <tool>, không được trả lời rỗng."
                )
                system_prompt = (disabled + "\n\n" + system_prompt).strip()

            messages = list(self.messages)
            rounds = MAX_TOOL_ROUNDS if self.tools_enabled else 1
            r = 0
            while r < rounds + 4:
                r += 1
                text = self._one_round(messages, system_prompt)
                if text is None:
                    self.stopped.emit()
                    return
                if getattr(self.provider, "last_error", ""):
                    self.error.emit(self.provider.last_error)
                    return

                calls = tool_mod.parse_tool_calls(text) if self.tools_enabled and r <= rounds else []
                steered = self._take_steered()
                if not calls:
                    if not steered:

                        self._steer_event.wait(0.2)
                        steered = self._take_steered()
                    if not steered:
                        break

                    messages.append({"role": "assistant", "content": text})
                    messages.append({"role": "user", "content": "\n\n".join(steered)})
                    self._emit("\n\n")
                    continue

                results = []
                for name, attrs, body in calls:
                    if self._stop_event.is_set():
                        self.stopped.emit()
                        return
                    res = self._run_tool(name, attrs, body)
                    if res is None:
                        self.stopped.emit()
                        return
                    results.append(res)

                messages.append({"role": "assistant", "content": text})
                extra = ("\n\n[NGƯỜI DÙNG VỪA NHẮN THÊM]\n" + "\n\n".join(steered)) if steered else ""
                messages.append({"role": "user", "content": "[KẾT QUẢ CÔNG CỤ]\n" + "\n\n".join(results) + extra})

            final = self._accumulated_text.strip()
            if not final:
                fallback = (
                    "Mình chưa nhận được nội dung trả lời từ model. "
                    "Vui lòng gửi lại câu hỏi hoặc chọn model khác."
                )
                self._emit(fallback)
                final = fallback
            self.finished.emit(final)
        except Exception as e:
            logger.error(f"Worker exception: {e}")
            self.error.emit(str(e))
