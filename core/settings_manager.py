"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
import json
import logging
from pathlib import Path
from typing import Any, Dict

from core.config import SETTINGS_PATH

logger = logging.getLogger("NexusAI.Settings")

DEFAULT_SETTINGS: Dict[str, Any] = {
    "theme": "dark",
    "font_size": 14,
    "chat_bubble_style": "modern",
    "sidebar_width": 270,
    "sidebar_collapsed": False,

    "default_provider": "openai",
    "default_model": "gpt-4o",
    "temperature": 0.7,
    "max_tokens": 4096,
    "top_p": 1.0,
    "frequency_penalty": 0.0,
    "context_limit": 20,
    "enable_streaming": True,
    "auto_scroll": True,
    "send_on_enter": True,

    "request_timeout": 60,
    "http_proxy": "",
    "https_proxy": "",
    "debug_logging": False,

    "ui": {},

    "verified_providers": [],
    "user_avatar": "",
    "sidebar_banner": "",
    "bot_name": "Nexus AI",
    "user_name": "",
    "user_email": "",
    "about_me": ""
}

class SettingsManager:
    def __init__(self, path: Path = SETTINGS_PATH):
        self.path = path
        self._settings = self._load()

    def _load(self) -> Dict[str, Any]:
        if not self.path.exists():
            self._save(DEFAULT_SETTINGS)
            return dict(DEFAULT_SETTINGS)
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
                merged = json.loads(json.dumps(DEFAULT_SETTINGS))
                merged.update(data)
                return merged
        except Exception as e:
            logger.error(f"Error loading settings from {self.path}: {e}")
            return dict(DEFAULT_SETTINGS)

    def _save(self, data: Dict[str, Any]):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Error saving settings to {self.path}: {e}")

    def get(self, key: str, default: Any = None) -> Any:
        if key in self._settings and self._settings[key] is not None:
            return self._settings[key]
        return default if default is not None else DEFAULT_SETTINGS.get(key)

    def set(self, key: str, value: Any):
        self._settings[key] = value
        self._save(self._settings)

    def get_all(self) -> Dict[str, Any]:
        return dict(self._settings)

    def update(self, updates: Dict[str, Any]):
        self._settings.update(updates)
        self._save(self._settings)

    def reset_to_defaults(self):
        self._settings = dict(DEFAULT_SETTINGS)
        self._save(self._settings)
