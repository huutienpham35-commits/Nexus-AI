"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
import json
import logging
from typing import List, Dict, Any, Generator, Tuple, Optional
import httpx

from providers.base_provider import BaseProvider
from database.models import ProviderConfig
from providers.media_parts import split_media, data_payload

logger = logging.getLogger("NexusAI.Anthropic")

class AnthropicProvider(BaseProvider):
    def __init__(self, config: ProviderConfig, api_key: str = "", proxy: str = ""):
        super().__init__(config, api_key, proxy)

    def _get_headers(self) -> Dict[str, str]:
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
            "User-Agent": "NexusAIChat/1.0"
        }
        if self.config.custom_headers:
            headers.update(self.config.custom_headers)
        return headers

    def _get_messages_url(self) -> str:
        base = self.config.base_url.rstrip("/")
        if base.endswith("/messages"):
            return base
        return f"{base}/messages"

    def _get_models_url(self) -> str:
        base = self.config.base_url.rstrip("/")
        if base.endswith("/messages"):
            base = base[:-len("/messages")]
        return f"{base}/models"

    def _get_client_kwargs(self) -> Dict[str, Any]:
        kwargs = {"timeout": httpx.Timeout(self.config.timeout, connect=10.0)}
        if self.proxy:
            kwargs["proxy"] = self.proxy
        return kwargs

    def test_connection(self) -> Tuple[bool, str]:
        url = self._get_models_url()
        try:
            with httpx.Client(**self._get_client_kwargs()) as client:
                res = client.get(url, headers=self._get_headers())
                if res.status_code == 200:
                    data = res.json()
                    count = len(data.get("data", []))
                    return True, f"Connection successful! Found {count} Claude models."
                elif res.status_code in (401, 403):
                    return False, self._format_http_error(res.status_code, res.text)
                else:
                    msg_url = self._get_messages_url()
                    test_payload = {
                        "model": self.config.default_model or "claude-3-haiku-20240307",
                        "max_tokens": 1,
                        "messages": [{"role": "user", "content": "hi"}]
                    }
                    res_msg = client.post(msg_url, headers=self._get_headers(), json=test_payload)
                    if res_msg.status_code == 200:
                        return True, "Connection successful! Anthropic API is active."
                    return False, self._format_http_error(res_msg.status_code, res_msg.text)
        except httpx.ConnectError:
            return False, f"Could not connect to Anthropic at {self.config.base_url}."
        except httpx.TimeoutException:
            return False, f"Connection timed out after {self.config.timeout}s."
        except Exception as e:
            return False, f"Connection test error: {str(e)}"

    def fetch_models(self) -> List[str]:
        url = self._get_models_url()
        try:
            with httpx.Client(**self._get_client_kwargs()) as client:
                res = client.get(url, headers=self._get_headers())
                if res.status_code == 200:
                    data = res.json()
                    models = [m.get("id") for m in data.get("data", []) if "id" in m]
                    return sorted(models)
        except Exception as e:
            logger.warning(f"Error fetching Anthropic models: {e}")
        return [
            "claude-3-7-sonnet-20250219",
            "claude-3-5-sonnet-20241022",
            "claude-3-5-haiku-20241022",
            "claude-3-opus-20240229",
            "claude-3-haiku-20240307"
        ]

    def _prepare_messages(self, messages: List[Dict[str, str]]) -> List[Dict[str, str]]:

        formatted = []
        for m in messages:
            role = m.get("role", "user")
            if role not in ("user", "assistant"):
                role = "user"
            text, media = split_media(m.get("content", ""))
            if media and role == "user":
                content = []
                if text:
                    content.append({"type": "text", "text": text})
                for item in media:
                    payload = data_payload(item["data_url"])
                    if payload and item["mime"].startswith("image/"):
                        content.append({"type": "image", "source": {"type": "base64", "media_type": item["mime"], "data": payload}})
                    else:
                        content.append({"type": "text", "text": f"Attached file: {item['name']} ({item['mime']}, {item['size']} bytes)"})
            else:
                content = text
            if not content:
                continue
            if formatted and formatted[-1]["role"] == role and isinstance(content, str) and isinstance(formatted[-1]["content"], str):
                formatted[-1]["content"] += f"\n\n{content}"
            else:
                formatted.append({"role": role, "content": content})

        if not formatted or formatted[0]["role"] != "user":
            formatted.insert(0, {"role": "user", "content": "Hello"})
        return formatted

    def stream_chat(*args, **kwargs):
        return BaseProvider._track_empty(args[0], args[0]._stream_chat_raw(*args[1:], **kwargs))

    def _stream_chat_raw(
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
        self.last_error = ""
        url = self._get_messages_url()
        payload: Dict[str, Any] = {
            "model": model,
            "messages": self._prepare_messages(messages),
            "max_tokens": max_tokens or 4096,
            "temperature": max(0.0, min(1.0, temperature)),
            "stream": True
        }
        if system_prompt.strip():
            payload["system"] = system_prompt.strip()

        try:
            with httpx.Client(**self._get_client_kwargs()) as client:
                with client.stream("POST", url, headers=self._get_headers(), json=payload) as response:
                    if response.status_code != 200:
                        error_body = response.read().decode("utf-8", errors="replace")
                        self.last_error = self._format_http_error(response.status_code, error_body)
                        return

                    for line in response.iter_lines():
                        if stop_event and stop_event.is_set():
                            break
                        if not line or not line.strip():
                            continue

                        line_str = line.strip()
                        if line_str.startswith("data: "):
                            data_str = line_str[6:].strip()
                            try:
                                chunk = json.loads(data_str)
                                event_type = chunk.get("type")
                                if event_type == "content_block_delta":
                                    delta = chunk.get("delta", {})
                                    if delta.get("type") == "text_delta":
                                        yield delta.get("text", "")
                                elif event_type == "message_stop":
                                    break
                            except json.JSONDecodeError:
                                continue
        except httpx.ConnectError:
            self.last_error = f"Không kết nối được: Unable to reach Anthropic API."
        except httpx.TimeoutException:
            self.last_error = f"Hết thời gian chờ: Anthropic request timed out."
        except Exception as e:
            self.last_error = f"Lỗi khi nhận phản hồi: {e}"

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
        url = self._get_messages_url()
        payload: Dict[str, Any] = {
            "model": model,
            "messages": self._prepare_messages(messages),
            "max_tokens": max_tokens or 4096,
            "temperature": max(0.0, min(1.0, temperature)),
            "stream": False
        }
        if system_prompt.strip():
            payload["system"] = system_prompt.strip()

        try:
            with httpx.Client(**self._get_client_kwargs()) as client:
                res = client.post(url, headers=self._get_headers(), json=payload)
                if res.status_code != 200:
                    return self._format_http_error(res.status_code, res.text)
                data = res.json()
                content_blocks = data.get("content", [])
                text_parts = [b.get("text", "") for b in content_blocks if b.get("type") == "text"]
                return "".join(text_parts)
        except Exception as e:
            return f"Error: {str(e)}"
