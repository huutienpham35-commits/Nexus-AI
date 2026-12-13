"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Generator, Tuple, Optional
from database.models import ProviderConfig

class BaseProvider(ABC):
    def __init__(self, config: ProviderConfig, api_key: str = "", proxy: str = ""):
        self.config = config
        self.api_key = api_key
        self.proxy = proxy

        self.last_error = ""

        self.reasoning_effort = ""
        self.tools_enabled = False

    def _effort(self) -> str:
        e = (self.reasoning_effort or "").lower()
        return e if e in ("low", "medium", "high") else ""

    @abstractmethod
    def test_connection(self) -> Tuple[bool, str]:

        pass

    @abstractmethod
    def fetch_models(self) -> List[str]:

        pass

    @abstractmethod
    def stream_chat(
        self,
        messages: List[Dict[str, str]],
        model: str,
        system_prompt: str = "",
        temperature: float = 0.7,
        max_tokens: int = 4096,
        top_p: float = 1.0,
        frequency_penalty: float = 0.0,
        stop_event: Optional[Any] = None
    ) -> Generator[str, None, None]:

        pass

    @abstractmethod
    def generate_chat(
        self,
        messages: List[Dict[str, str]],
        model: str,
        system_prompt: str = "",
        temperature: float = 0.7,
        max_tokens: int = 4096,
        top_p: float = 1.0,
        frequency_penalty: float = 0.0
    ) -> str:

        pass

    @staticmethod
    def _track_empty(provider, gen):

        got = False
        for chunk in gen:
            if chunk:
                got = True
            yield chunk
        if not got and not provider.last_error:
            provider.last_error = f"{provider.config.name} trả về câu trả lời rỗng (máy chủ đóng kết nối mà không gửi nội dung)."

    @staticmethod
    def _server_message(error_text: str) -> str:

        import json as _json
        import re as _re
        text = (error_text or "").strip()
        try:
            data = _json.loads(text)
            if isinstance(data, list) and data:
                data = data[0]
            err = data.get("error", data) if isinstance(data, dict) else data
            if isinstance(err, dict):
                msg = err.get("message") or err.get("detail") or err.get("error") or ""
                code = err.get("code") or err.get("type") or err.get("status") or ""
                msg = str(msg).strip()
                if code and str(code) not in msg:
                    msg = f"{msg} ({code})" if msg else str(code)
                if msg:
                    return msg[:500]
            elif isinstance(err, str) and err.strip():
                return err.strip()[:500]
        except Exception:
            pass
        text = _re.sub(r"<[^>]+>", " ", text)
        text = " ".join(text.split())
        return text[:500]

    def _format_http_error(self, status_code: int, error_text: str) -> str:

        name = self.config.name
        reasons = {
            400: "Yêu cầu không hợp lệ (model hoặc tham số không được hỗ trợ).",
            401: f"API key của {name} sai hoặc đã bị thu hồi.",
            402: f"Tài khoản {name} hết tiền / hết hạn mức thanh toán.",
            403: f"API key của {name} không có quyền dùng model này.",
            404: "Không tìm thấy model hoặc URL API.",
            408: f"{name} hết thời gian chờ xử lý.",
            413: "Nội dung gửi đi quá dài so với giới hạn của model.",
            429: f"Vượt giới hạn tốc độ hoặc đã HẾT QUOTA của {name}.",
            500: f"Máy chủ {name} gặp lỗi nội bộ.",
            502: f"Máy chủ {name} trả về lỗi cổng (Bad Gateway).",
            503: f"Máy chủ {name} đang quá tải hoặc model tạm ngừng phục vụ.",
            504: f"Máy chủ {name} không phản hồi kịp (Gateway Timeout).",
        }
        reason = reasons.get(status_code, f"{name} trả về lỗi.")
        detail = self._server_message(error_text)
        generic = {"service unavailable", "bad gateway", "internal server error", "unauthorized", "forbidden", "not found"}
        if detail and detail.lower().strip(" .") not in generic:
            return f"Lỗi {status_code}: {reason}\nChi tiết từ máy chủ: {detail}"
        return f"Lỗi {status_code}: {reason}"
