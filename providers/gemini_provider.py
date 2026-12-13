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

logger = logging.getLogger("NexusAI.Gemini")

class GeminiProvider(BaseProvider):
    def __init__(self, config: ProviderConfig, api_key: str = "", proxy: str = ""):
        super().__init__(config, api_key, proxy)

    def _get_headers(self) -> Dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key,
            "User-Agent": "NexusAIChat/1.0"
        }
        if self.config.custom_headers:
            headers.update(self.config.custom_headers)
        return headers

    def _clean_model_name(self, model: str) -> str:

        if model.startswith("models/"):
            return model[len("models/"):]
        return model

    def _get_client_kwargs(self) -> Dict[str, Any]:
        kwargs = {
            "timeout": httpx.Timeout(min(120, max(30, self.config.timeout)), connect=8.0),
            "http2": True,
            "limits": httpx.Limits(max_keepalive_connections=5, max_connections=10, keepalive_expiry=30.0),
        }
        if self.proxy:
            kwargs["proxy"] = self.proxy
        return kwargs

    def test_connection(self) -> Tuple[bool, str]:
        base = self.config.base_url.rstrip("/")
        if not base.endswith("/v1beta"):
            base = f"{base}/v1beta"
        url = f"{base}/models"
        try:
            with httpx.Client(**self._get_client_kwargs()) as client:
                res = client.get(url, headers=self._get_headers())
                if res.status_code == 200:
                    data = res.json()
                    models = [m.get("name", "") for m in data.get("models", []) if "generateContent" in m.get("supportedGenerationMethods", [])]
                    return True, f"Connection successful! Found {len(models)} Gemini models."
                elif res.status_code in (400, 401, 403):
                    return False, self._format_http_error(res.status_code, res.text)
                else:
                    return False, f"HTTP Error {res.status_code}: {res.text[:200]}"
        except httpx.ConnectError:
            return False, f"Could not connect to Google API at {self.config.base_url}."
        except httpx.TimeoutException:
            return False, f"Connection timed out after {self.config.timeout}s."
        except Exception as e:
            return False, f"Connection test error: {str(e)}"

    def fetch_models(self) -> List[str]:
        base = self.config.base_url.rstrip("/")
        if not base.endswith("/v1beta"):
            base = f"{base}/v1beta"
        url = f"{base}/models"
        try:
            with httpx.Client(**self._get_client_kwargs()) as client:
                res = client.get(url, headers=self._get_headers())
                if res.status_code == 200:
                    data = res.json()
                    models = []
                    for m in data.get("models", []):
                        methods = m.get("supportedGenerationMethods", [])
                        if "generateContent" in methods:
                            name = m.get("name", "")
                            models.append(self._clean_model_name(name))
                    return sorted(models)
        except Exception as e:
            logger.warning(f"Error fetching Gemini models: {e}")
        return [
            "gemini-2.0-flash",
            "gemini-2.0-flash-lite",
            "gemini-1.5-pro",
            "gemini-1.5-flash"
        ]

    def _prepare_payload(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str = "",
        temperature: float = 0.7,
        max_tokens: int = 4096,
        top_p: float = 1.0
    ) -> Dict[str, Any]:
        contents = []
        for m in messages:
            role = m.get("role", "user")
            gemini_role = "model" if role == "assistant" else "user"
            content, media = split_media(m.get("content", ""))
            parts = []
            if content:
                parts.append({"text": content})
            if role != "assistant":
                for item in media:
                    payload = data_payload(item["data_url"])
                    if payload:
                        parts.append({"inline_data": {"mime_type": item["mime"], "data": payload}})
            if parts:
                contents.append({"role": gemini_role, "parts": parts})

        payload: Dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "temperature": max(0.0, min(2.0, temperature)),
                "maxOutputTokens": max_tokens or 4096,
                "topP": top_p
            }
        }
        if system_prompt.strip():
            payload["systemInstruction"] = {
                "parts": [{"text": system_prompt.strip()}]
            }
        return payload

    @staticmethod
    def _thinking_config(model: str, effort: str) -> Dict[str, Any]:

        name = model.lower()
        if "gemini-3" in name:
            levels = {"": "minimal", "low": "low", "medium": "medium", "high": "high"}
            return {"thinkingLevel": levels.get(effort, "minimal")}
        if "2.5" in name:
            if not effort:

                return {"thinkingBudget": 128 if "pro" in name else 0}
            budgets = {"low": 512, "medium": 2048, "high": 8192}
            return {"thinkingBudget": budgets.get(effort, 512)}
        return {}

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
        base = self.config.base_url.rstrip("/")
        model_name = self._clean_model_name(model)
        url = f"{base}/models/{model_name}:streamGenerateContent?alt=sse"

        payload = self._prepare_payload(messages, system_prompt, temperature, max_tokens, top_p)
        thinking = self._thinking_config(model_name, self._effort())
        if thinking:
            payload["generationConfig"]["thinkingConfig"] = thinking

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
                                candidates = chunk.get("candidates", [])
                                if candidates:
                                    parts = candidates[0].get("content", {}).get("parts", [])
                                    for p in parts:
                                        if p.get("thought") is True:
                                            continue
                                        t = p.get("text", "")
                                        if t:
                                            yield t
                            except json.JSONDecodeError:
                                continue
        except httpx.ConnectError:
            self.last_error = f"Không kết nối được: Unable to reach Gemini API."
        except httpx.TimeoutException:
            self.last_error = f"Hết thời gian chờ: Gemini request timed out."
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
        base = self.config.base_url.rstrip("/")
        model_name = self._clean_model_name(model)
        url = f"{base}/models/{model_name}:generateContent"

        payload = self._prepare_payload(messages, system_prompt, temperature, max_tokens, top_p)

        try:
            with httpx.Client(**self._get_client_kwargs()) as client:
                res = client.post(url, headers=self._get_headers(), json=payload)
                if res.status_code != 200:
                    return self._format_http_error(res.status_code, res.text)
                data = res.json()
                candidates = data.get("candidates", [])
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    return "".join(p.get("text", "") for p in parts)
                return ""
        except Exception as e:
            return f"Error: {str(e)}"
