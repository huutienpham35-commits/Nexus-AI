"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
import logging
from typing import List, Optional, Tuple, Dict

from database.database import Database
from database.models import ProviderConfig, ModelConfig
from core.key_storage import get_api_key, set_api_key, delete_api_key
from core.settings_manager import SettingsManager

from providers.base_provider import BaseProvider
from providers.openai_compatible import OpenAICompatibleProvider
from providers.anthropic_provider import AnthropicProvider
from providers.gemini_provider import GeminiProvider
from providers.ollama_provider import OllamaProvider

logger = logging.getLogger("NexusAI.ProviderManager")

class ProviderManager:
    def __init__(self, db: Database, settings: SettingsManager):
        self.db = db
        self.settings = settings

    def get_provider_instance(self, provider_id: str) -> Optional[BaseProvider]:
        config = self.db.get_provider(provider_id)
        if not config:
            logger.warning(f"Provider not found: {provider_id}")
            return None

        api_key = get_api_key(provider_id)
        proxy = self.settings.get("https_proxy") or self.settings.get("http_proxy") or ""

        ptype = config.provider_type.lower()
        if ptype in ("openai_compatible", "custom"):
            return OpenAICompatibleProvider(config, api_key, proxy)
        elif ptype == "anthropic":
            return AnthropicProvider(config, api_key, proxy)
        elif ptype == "gemini":
            return GeminiProvider(config, api_key, proxy)
        elif ptype == "ollama":
            return OllamaProvider(config, api_key, proxy)
        else:
            return OpenAICompatibleProvider(config, api_key, proxy)

    def test_provider(self, config: ProviderConfig, api_key: str) -> Tuple[bool, str]:
        proxy = self.settings.get("https_proxy") or self.settings.get("http_proxy") or ""
        ptype = config.provider_type.lower()

        if ptype in ("openai_compatible", "custom"):
            prov = OpenAICompatibleProvider(config, api_key, proxy)
        elif ptype == "anthropic":
            prov = AnthropicProvider(config, api_key, proxy)
        elif ptype == "gemini":
            prov = GeminiProvider(config, api_key, proxy)
        elif ptype == "ollama":
            prov = OllamaProvider(config, api_key, proxy)
        else:
            prov = OpenAICompatibleProvider(config, api_key, proxy)

        return prov.test_connection()

    def fetch_and_sync_models(self, provider_id: str) -> List[str]:

        prov = self.get_provider_instance(provider_id)
        if not prov:
            return []

        models = prov.fetch_models()
        if models:
            for m_name in models:
                model_id = f"{provider_id}_{m_name.replace('/', '_').replace(':', '_')}"
                self.db.add_or_update_model(ModelConfig(
                    id=model_id,
                    provider_id=provider_id,
                    model_name=m_name,
                    display_name=m_name,
                    is_custom=False
                ))
        return models

    def save_provider(self, config: ProviderConfig, api_key: Optional[str] = None):
        self.db.save_provider(config)
        if api_key is not None:
            set_api_key(config.id, api_key)

    def delete_provider(self, provider_id: str):
        self.db.delete_provider(provider_id)
        delete_api_key(provider_id)

    def get_api_key(self, provider_id: str) -> str:
        return get_api_key(provider_id)
