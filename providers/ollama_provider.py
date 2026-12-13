"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
import json
import logging
from typing import List, Dict, Any, Generator, Tuple, Optional
import httpx

from providers.base_provider import BaseProvider
from database.models import ProviderConfig

logger = logging.getLogger("NexusAI.Ollama")

class OllamaProvider(BaseProvider):
    def __init__(self, config: ProviderConfig, api_key: str = "", proxy: str = ""):
        super().__init__(config, api_key, proxy)

    def _get_headers(self) -> Dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "NexusAIChat/1.0"
        }
        if self.config.custom_headers:
            headers.update(self.config.custom_headers)
        return headers

    def _get_client_kwargs(self) -> Dict[str, Any]:
        return {"timeout": httpx.Timeout(self.config.timeout, connect=5.0)}

    def test_connection(self) -> Tuple[bool, str]:
        base = self.config.base_url.rstrip("/")
        url = f"{base}/api/tags"
        try:
            with httpx.Client(**self._get_client_kwargs()) as client:
                res = client.get(url, headers=self._get_headers())
                if res.status_code == 200:
                    data = res.json()
                    models = [m.get("name") for m in data.get("models", [])]
                    return True, f"Ollama is running! Found {len(models)} local models."
                return False, f"Ollama returned HTTP {res.status_code}."
        except httpx.ConnectError:
            return False, f"Cannot connect to Ollama at {self.config.base_url}. Is Ollama installed and running? (Run 'ollama serve')"
        except httpx.TimeoutException:
            return False, f"Connection timed out."
        except Exception as e:
            return False, f"Error: {str(e)}"

    def fetch_models(self) -> List[str]:
        base = self.config.base_url.rstrip("/")
        url = f"{base}/api/tags"
        try:
            with httpx.Client(**self._get_client_kwargs()) as client:
                res = client.get(url, headers=self._get_headers())
                if res.status_code == 200:
                    data = res.json()
                    return sorted([m.get("name") for m in data.get("models", []) if "name" in m])
        except Exception as e:
            logger.warning(f"Error fetching Ollama models: {e}")
        return ["llama3.2:latest", "deepseek-r1:latest", "mistral:latest"]

    def _prepare_payload(
        self,
        messages: List[Dict[str, str]],
        model: str,
        system_prompt: str = "",
        temperature: float = 0.7,
        max_tokens: int = 4096,
        top_p: float = 1.0,
        stream: bool = True
    ) -> Dict[str, Any]:
        formatted = []
        if system_prompt.strip():
            formatted.append({"role": "system", "content": system_prompt.strip()})

        for m in messages:
            formatted.append({
                "role": m.get("role", "user"),
                "content": m.get("content", "")
            })

        return {
            "model": model,
            "messages": formatted,
            "options": {
                "temperature": max(0.0, min(2.0, temperature)),
                "top_p": top_p,
                "num_predict": max_tokens or 4096
            },
            "stream": stream
        }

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
        url = f"{base}/api/chat"
        payload = self._prepare_payload(messages, model, system_prompt, temperature, max_tokens, top_p, stream=True)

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

                        try:
                            chunk = json.loads(line)
                            msg = chunk.get("message", {})
                            content = msg.get("content", "")
                            if content:
                                yield content
                            if chunk.get("done", False):
                                break
                        except json.JSONDecodeError:
                            continue
        except httpx.ConnectError:
            self.last_error = f"Không kết nối được: Could not reach Ollama at {url}. Ensure Ollama is running."
        except httpx.TimeoutException:
            self.last_error = f"Hết thời gian chờ: Ollama request timed out."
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
        url = f"{base}/api/chat"
        payload = self._prepare_payload(messages, model, system_prompt, temperature, max_tokens, top_p, stream=False)

        try:
            with httpx.Client(**self._get_client_kwargs()) as client:
                res = client.post(url, headers=self._get_headers(), json=payload)
                if res.status_code != 200:
                    return self._format_http_error(res.status_code, res.text)
                data = res.json()
                return data.get("message", {}).get("content", "")
        except Exception as e:
            return f"Error: {str(e)}"
