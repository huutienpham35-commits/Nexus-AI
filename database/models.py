"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
from dataclasses import dataclass, field
from typing import Optional, Dict, Any
import datetime

@dataclass
class Conversation:
    id: str
    title: str = "New Chat"
    created_at: str = field(default_factory=lambda: datetime.datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.datetime.now().isoformat())
    is_pinned: int = 0
    provider_id: str = "openai"
    model_id: str = "gpt-4o"
    system_prompt: str = ""
    temperature: float = 0.7
    max_tokens: int = 4096
    top_p: float = 1.0
    frequency_penalty: float = 0.0
    context_limit: int = 20
    folder_id: str = ""

@dataclass
class Folder:
    id: str
    name: str
    created_at: str = field(default_factory=lambda: datetime.datetime.now().isoformat())

@dataclass
class Message:
    id: str
    conversation_id: str
    role: str
    content: str
    created_at: str = field(default_factory=lambda: datetime.datetime.now().isoformat())
    model_used: str = ""
    provider_used: str = ""
    tokens_used: int = 0
    is_error: int = 0
    duration: float = 0.0

@dataclass
class ProviderConfig:
    id: str
    name: str
    provider_type: str
    base_url: str
    api_endpoint: str = ""
    auth_type: str = "bearer"
    custom_headers: Dict[str, str] = field(default_factory=dict)
    default_model: str = ""
    timeout: int = 60
    enable_streaming: bool = True
    is_enabled: bool = True
    is_default: bool = False
    created_at: str = field(default_factory=lambda: datetime.datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.datetime.now().isoformat())

@dataclass
class ModelConfig:
    id: str
    provider_id: str
    model_name: str
    display_name: str
    is_custom: bool = False
    is_favorite: bool = False
    is_default: bool = False
    context_window: int = 8192

@dataclass
class SystemPromptPreset:
    id: str
    title: str
    content: str
    is_default: bool = False
