"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
import logging
from typing import List, Optional
from database.database import Database
from database.models import ModelConfig

logger = logging.getLogger("NexusAI.ModelManager")

class ModelManager:
    def __init__(self, db: Database):
        self.db = db

    def get_models_for_provider(self, provider_id: str) -> List[ModelConfig]:
        return self.db.get_models_for_provider(provider_id)

    def add_custom_model(self, provider_id: str, model_name: str, display_name: str = "", context_window: int = 8192) -> ModelConfig:
        model_id = f"{provider_id}_custom_{model_name.replace('/', '_').replace(':', '_')}"
        cfg = ModelConfig(
            id=model_id,
            provider_id=provider_id,
            model_name=model_name,
            display_name=display_name or model_name,
            is_custom=True,
            context_window=context_window
        )
        self.db.add_or_update_model(cfg)
        return cfg

    def delete_model(self, model_id: str):
        self.db.delete_model(model_id)

    def set_favorite(self, model_id: str, is_fav: bool):
        self.db.set_model_favorite(model_id, is_fav)

    def set_default(self, provider_id: str, model_id: str):
        self.db.set_default_model(provider_id, model_id)
