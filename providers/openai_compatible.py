"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
import json
import logging
from typing import List, Dict, Any, Generator, Tuple, Optional
import httpx

from providers.base_provider import BaseProvider
from database.models import ProviderConfig
from providers.media_parts import split_media
from core import tools as tool_mod

logger = logging.getLogger("NexusAI.OpenAICompat")

class OpenAICompatibleProvider(BaseProvider):
    def __init__(self, config: ProviderConfig, api_key: str = "", proxy: str = ""):
        super().__init__(config, api_key, proxy)

    def _get_headers(self) -> Dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "NexusAIChat/1.0"
        }
        if self.config.auth_type == "bearer" and self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        elif self.config.auth_type == "header" and self.api_key:
            headers["api-key"] = self.api_key

        if self.config.custom_headers:
            headers.update(self.config.custom_headers)
        return headers

    def _get_chat_url(self) -> str:
        base = self.config.base_url.rstrip("/")
        endpoint = self.config.api_endpoint.strip()
        if endpoint:
            if not endpoint.startswith("/"):
                endpoint = "/" + endpoint
            return f"{base}{endpoint}"
        if base.endswith("/chat/completions"):
            return base
        return f"{base}/chat/completions"

    def _get_models_url(self) -> str:
        base = self.config.base_url.rstrip("/")
        if base.endswith("/chat/completions"):
            base = base[:-len("/chat/completions")]
        return f"{base}/models"

    def _get_client_kwargs(self) -> Dict[str, Any]:
        kwargs = {"timeout": httpx.Timeout(self.config.timeout, connect=10.0)}
        if self.proxy:
            kwargs["proxy"] = self.proxy
        return kwargs

    def test_connection(self) -> Tuple[bool, str]:
        models_url = self._get_models_url()
        try:
            with httpx.Client(**self._get_client_kwargs()) as client:
                res = client.get(models_url, headers=self._get_headers())
                if res.status_code == 200:
                    try:
                        data = res.json()
                        models_count = len(data.get("data", []))
                        return True, f"Connection successful! Found {models_count} models."
                    except Exception:
                        return True, "Connection successful (HTTP 200 OK)."
                elif res.status_code in (401, 403):
                    return False, self._format_http_error(res.status_code, res.text)
                else:
                    chat_url = self._get_chat_url()
                    test_payload = {
                        "model": self.config.default_model or "test",
                        "messages": [{"role": "user", "content": "ping"}],
                        "max_tokens": 1
                    }
                    res_chat = client.post(chat_url, headers=self._get_headers(), json=test_payload)
                    if res_chat.status_code in (200, 400, 422):
                        return True, f"Server reachable (HTTP {res_chat.status_code})."
                    return False, self._format_http_error(res_chat.status_code, res_chat.text)
        except httpx.ConnectError:
            return False, f"Could not connect to server at {self.config.base_url}. Verify the URL and ensure the server is online."
        except httpx.TimeoutException:
            return False, f"Connection timed out after {self.config.timeout}s."
        except Exception as e:
            return False, f"Connection test error: {str(e)}"

    def fetch_models(self) -> List[str]:
        models_url = self._get_models_url()
        try:
            with httpx.Client(**self._get_client_kwargs()) as client:
                res = client.get(models_url, headers=self._get_headers())
                if res.status_code == 200:
                    data = res.json()
                    models = []
                    if "data" in data and isinstance(data["data"], list):
                        for item in data["data"]:
                            if isinstance(item, dict) and "id" in item:
                                models.append(item["id"])
                    elif "models" in data and isinstance(data["models"], list):
                        for item in data["models"]:
                            if isinstance(item, dict) and "name" in item:
                                models.append(item["name"])
                            elif isinstance(item, str):
                                models.append(item)
                    return sorted(models)
                else:
                    logger.warning(f"Failed to fetch models from {models_url}: {res.status_code}")
                    return []
        except Exception as e:
            logger.warning(f"Error fetching models: {e}")
            return []

    def _prepare_payload(
        self,
        messages: List[Dict[str, str]],
        model: str,
        system_prompt: str = "",
        temperature: float = 0.7,
        max_tokens: int = 4096,
        top_p: float = 1.0,
        frequency_penalty: float = 0.0,
        stream: bool = False
    ) -> Dict[str, Any]:
        formatted_messages = []
        if system_prompt.strip():
            formatted_messages.append({"role": "system", "content": system_prompt.strip()})

        for m in messages:
            role = m.get("role", "user")
            text, media = split_media(m.get("content", ""))
            if media and role == "user":
                parts = []
                if text:
                    parts.append({"type": "text", "text": text})
                for item in media:
                    if item["mime"].startswith("image/"):
                        parts.append({"type": "image_url", "image_url": {"url": item["data_url"]}})
                    else:
                        parts.append({"type": "text", "text": f"Attached file: {item['name']} ({item['mime']}, {item['size']} bytes)"})
                content = parts
            else:
                content = text
            formatted_messages.append({"role": role, "content": content})

        payload = {
            "model": model,
            "messages": formatted_messages,
            "temperature": max(0.0, min(2.0, temperature)),
            "stream": stream
        }
        if max_tokens > 0:
            payload["max_tokens"] = max_tokens
        if top_p < 1.0:
            payload["top_p"] = top_p
        if frequency_penalty != 0.0:
            payload["frequency_penalty"] = frequency_penalty
        if self.tools_enabled:
            payload["tools"] = tool_mod.native_tool_schemas()
            payload["tool_choice"] = "auto"

        return payload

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
        url = self._get_chat_url()
        self.last_error = ""
        payload = self._prepare_payload(
            messages, model, system_prompt, temperature, max_tokens, top_p, frequency_penalty, stream=True
        )
        effort = self._effort()
        if effort:
            payload["reasoning_effort"] = effort

        import time as _time
        RETRY_STATUS = {429, 500, 502, 503, 504}
        attempts = 3
        got_content = False
        finish_reason = ""
        tool_calls = {}
        try:

            silence_timeout = min(120, max(30, int(self.config.timeout or 60)))
            timeout = httpx.Timeout(connect=15.0, read=float(silence_timeout), write=30.0, pool=15.0)
            with httpx.Client(timeout=timeout, proxy=self.proxy or None) as client:
                for attempt in range(attempts):
                    if stop_event and stop_event.is_set():
                        return
                    response_cm = client.stream("POST", url, headers=self._get_headers(), json=payload)
                    response = response_cm.__enter__()
                    try:
                        if response.status_code == 400 and "reasoning_effort" in payload:

                            response.read()
                            payload.pop("reasoning_effort", None)
                            continue
                        if response.status_code in (400, 404, 422) and "tools" in payload:
                            # Some nominally OpenAI-compatible servers reject native tool schemas.
                            # Fall back to the XML protocol from the system prompt for this request.
                            response.read()
                            payload.pop("tools", None)
                            payload.pop("tool_choice", None)
                            continue
                        if response.status_code in RETRY_STATUS and attempt < attempts - 1:
                            body = response.read().decode("utf-8", errors="replace")
                            if any(k in body.lower() for k in ("quota", "billing", "credit", "insufficient")):

                                self.last_error = self._format_http_error(response.status_code, body)
                                return
                            logger.warning(f"{self.config.name} {response.status_code}, retrying ({attempt + 1}): {body[:200]}")
                            _time.sleep(1.5 * (attempt + 1))
                            continue
                        if response.status_code != 200:
                            error_body = response.read().decode("utf-8", errors="replace")
                            self.last_error = self._format_http_error(response.status_code, error_body)
                            return

                        for line in response.iter_lines():
                            if stop_event and stop_event.is_set():
                                logger.info("Generation stopped by user.")
                                return
                            line_str = (line or "").strip()
                            if not line_str:
                                continue
                            if line_str.startswith("data:"):
                                data_str = line_str[5:].strip()
                            elif line_str.startswith("{"):
                                data_str = line_str
                            else:
                                continue
                            if data_str == "[DONE]":
                                break
                            try:
                                chunk_json = json.loads(data_str)
                            except json.JSONDecodeError:
                                continue
                            err = chunk_json.get("error")
                            if err:
                                self.last_error = "Lỗi từ máy chủ: " + self._server_message(json.dumps({"error": err}))
                                return
                            choices = chunk_json.get("choices") or []
                            if not choices:
                                continue
                            choice = choices[0] or {}
                            finish_reason = choice.get("finish_reason") or finish_reason
                            delta = choice.get("delta") or choice.get("message") or {}
                            content = delta.get("content") or ""
                            if isinstance(content, list):
                                content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
                            if content:
                                got_content = True
                                yield content
                            for item in delta.get("tool_calls") or []:
                                index = item.get("index", 0)
                                call = tool_calls.setdefault(index, {"name": "", "arguments": ""})
                                fn = item.get("function") or {}
                                call["name"] = fn.get("name") or call["name"]
                                call["arguments"] += fn.get("arguments") or ""
                        break
                    finally:
                        response_cm.__exit__(None, None, None)

            if tool_calls and not self.last_error:
                for call in tool_calls.values():
                    try:
                        params = json.loads(call["arguments"] or "{}")
                    except json.JSONDecodeError:
                        params = {"command": call["arguments"]}
                    name, attrs, body = tool_mod._map_invoke(call["name"], {str(k): str(v) for k, v in params.items()})
                    yield f'\n<tool name="{name}"' + "".join(f' {k}="{str(v).replace(chr(34), "&quot;")}"' for k, v in attrs.items()) + f'>{body}</tool>'
                got_content = True
            if not got_content and not self.last_error and not (stop_event and stop_event.is_set()):
                why = {
                    "length": "model dùng hết giới hạn token trước khi trả lời (hãy tăng MAX TOKENS hoặc giảm mức suy luận)",
                    "content_filter": "câu trả lời bị bộ lọc nội dung của nhà cung cấp chặn",
                    "safety": "câu trả lời bị bộ lọc an toàn chặn",
                }.get(finish_reason, f"lý do kết thúc: {finish_reason}" if finish_reason else "máy chủ đóng kết nối mà không gửi nội dung")
                self.last_error = f"{self.config.name} trả về câu trả lời rỗng — {why}."
        except httpx.ConnectError:
            self.last_error = f"Không kết nối được tới {self.config.name} ({url}). Kiểm tra mạng hoặc URL API."
        except httpx.ReadTimeout:
            self.last_error = (f"{self.config.name} im lặng quá {silence_timeout} giây nên đã dừng chờ. "
                               "Máy chủ có thể đang quá tải hoặc model đang treo — hãy thử lại hoặc đổi model.")
        except httpx.TimeoutException:
            self.last_error = f"{self.config.name} không phản hồi (hết thời gian chờ)."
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
        url = self._get_chat_url()
        payload = self._prepare_payload(
            messages, model, system_prompt, temperature, max_tokens, top_p, frequency_penalty, stream=False
        )

        try:
            with httpx.Client(**self._get_client_kwargs()) as client:
                response = client.post(url, headers=self._get_headers(), json=payload)
                if response.status_code != 200:
                    return self._format_http_error(response.status_code, response.text)
                data = response.json()
                choices = data.get("choices", [])
                if choices:
                    message = choices[0].get("message", {}) or {}
                    content = message.get("content") or ""
                    calls = []
                    for item in message.get("tool_calls") or []:
                        fn = item.get("function") or {}
                        try:
                            params = json.loads(fn.get("arguments") or "{}")
                        except json.JSONDecodeError:
                            params = {"command": fn.get("arguments") or ""}
                        name, attrs, body = tool_mod._map_invoke(fn.get("name", ""), {str(k): str(v) for k, v in params.items()})
                        calls.append(f'<tool name="{name}"' + "".join(f' {k}="{str(v).replace(chr(34), "&quot;")}"' for k, v in attrs.items()) + f'>{body}</tool>')
                    return content + ("\n" if content and calls else "") + "\n".join(calls)
                return ""
        except Exception as e:
            return f"Error: {str(e)}"
