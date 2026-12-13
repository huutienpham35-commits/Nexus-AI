"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
import sqlite3
import json
import logging
import shutil
import uuid
import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any

from core.config import DB_PATH, BACKUP_DIR
from database.models import Conversation, Message, ProviderConfig, ModelConfig, SystemPromptPreset, Folder

logger = logging.getLogger("NexusAI.Database")

BUILTIN_PROVIDER_IDS = {
    "openai", "anthropic", "gemini", "deepseek", "openrouter", "groq", "mistral",
    "xai", "together", "fireworks", "ollama", "lmstudio", "custom",
}

SEEDED_MODEL_IDS = {
    "openai_gpt4o", "openai_gpt4o_mini", "openai_o3_mini", "openai_o1",
    "anth_claude_37_sonnet", "anth_claude_35_sonnet", "anth_claude_35_haiku",
    "gem_20_flash", "gem_15_pro", "gem_15_flash", "ds_chat", "ds_reasoner",
    "groq_llama33_70b", "groq_mixtral", "ollama_llama32", "ollama_deepseek_r1",
    "lmstudio_local", "custom_default",
}

class Database:
    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = Path(db_path) if db_path else Path(DB_PATH)
        self._ensure_db_dir()
        self.init_db()

    def _ensure_db_dir(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def init_db(self):

        with self.get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                is_pinned INTEGER DEFAULT 0,
                provider_id TEXT NOT NULL,
                model_id TEXT NOT NULL,
                system_prompt TEXT DEFAULT '',
                temperature REAL DEFAULT 0.7,
                max_tokens INTEGER DEFAULT 4096,
                top_p REAL DEFAULT 1.0,
                frequency_penalty REAL DEFAULT 0.0,
                context_limit INTEGER DEFAULT 20
            );
            """)

            cursor.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                model_used TEXT DEFAULT '',
                provider_used TEXT DEFAULT '',
                tokens_used INTEGER DEFAULT 0,
                is_error INTEGER DEFAULT 0,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
            );
            """)

            cursor.execute("""
            CREATE TABLE IF NOT EXISTS providers (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                provider_type TEXT NOT NULL,
                base_url TEXT NOT NULL,
                api_endpoint TEXT DEFAULT '',
                auth_type TEXT DEFAULT 'bearer',
                custom_headers TEXT DEFAULT '{}',
                default_model TEXT DEFAULT '',
                timeout INTEGER DEFAULT 60,
                enable_streaming INTEGER DEFAULT 1,
                is_enabled INTEGER DEFAULT 1,
                is_default INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """)

            cursor.execute("""
            CREATE TABLE IF NOT EXISTS models (
                id TEXT PRIMARY KEY,
                provider_id TEXT NOT NULL,
                model_name TEXT NOT NULL,
                display_name TEXT NOT NULL,
                is_custom INTEGER DEFAULT 0,
                is_favorite INTEGER DEFAULT 0,
                is_default INTEGER DEFAULT 0,
                context_window INTEGER DEFAULT 8192,
                FOREIGN KEY (provider_id) REFERENCES providers(id) ON DELETE CASCADE
            );
            """)

            cursor.execute("""
            CREATE TABLE IF NOT EXISTS system_prompts (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                is_default INTEGER DEFAULT 0
            );
            """)

            cursor.execute("""
            CREATE TABLE IF NOT EXISTS folders (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """)

            cols = [r[1] for r in cursor.execute("PRAGMA table_info(conversations)").fetchall()]
            if "folder_id" not in cols:
                cursor.execute("ALTER TABLE conversations ADD COLUMN folder_id TEXT DEFAULT ''")
            mcols = [r[1] for r in cursor.execute("PRAGMA table_info(messages)").fetchall()]
            if "duration" not in mcols:
                cursor.execute("ALTER TABLE messages ADD COLUMN duration REAL DEFAULT 0")

            cursor.execute("CREATE INDEX IF NOT EXISTS idx_messages_conversation_created ON messages(conversation_id, created_at)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_conversations_pinned_updated ON conversations(is_pinned DESC, updated_at DESC)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_conversations_folder ON conversations(folder_id)")

            cursor.execute("""
            DELETE FROM models
            WHERE is_custom = 1 AND model_name = provider_id || '-default'
            """)

            conn.commit()

        self._seed_default_providers()
        self._seed_default_prompts()

    def _seed_default_providers(self):

        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM providers")
            count = cursor.fetchone()[0]
            if count > 0:
                return

            now = datetime.datetime.now().isoformat()
            default_providers = [
                ProviderConfig(
                    id="openai",
                    name="OpenAI",
                    provider_type="openai_compatible",
                    base_url="https://api.openai.com/v1",
                    api_endpoint="/chat/completions",
                    auth_type="bearer",
                    default_model="gpt-4o",
                    is_default=True,
                    created_at=now,
                    updated_at=now
                ),
                ProviderConfig(
                    id="anthropic",
                    name="Anthropic Claude",
                    provider_type="anthropic",
                    base_url="https://api.anthropic.com/v1",
                    api_endpoint="/messages",
                    auth_type="header",
                    default_model="claude-3-7-sonnet-20250219",
                    created_at=now,
                    updated_at=now
                ),
                ProviderConfig(
                    id="gemini",
                    name="Google Gemini",
                    provider_type="gemini",
                    base_url="https://generativelanguage.googleapis.com/v1beta",
                    api_endpoint="",
                    auth_type="header",
                    default_model="gemini-2.0-flash",
                    created_at=now,
                    updated_at=now
                ),
                ProviderConfig(
                    id="deepseek",
                    name="DeepSeek",
                    provider_type="openai_compatible",
                    base_url="https://api.deepseek.com/v1",
                    api_endpoint="/chat/completions",
                    auth_type="bearer",
                    default_model="deepseek-chat",
                    created_at=now,
                    updated_at=now
                ),
                ProviderConfig(
                    id="openrouter",
                    name="OpenRouter",
                    provider_type="openai_compatible",
                    base_url="https://openrouter.ai/api/v1",
                    api_endpoint="/chat/completions",
                    auth_type="bearer",
                    default_model="anthropic/claude-3.5-sonnet",
                    created_at=now,
                    updated_at=now
                ),
                ProviderConfig(
                    id="groq",
                    name="Groq",
                    provider_type="openai_compatible",
                    base_url="https://api.groq.com/openai/v1",
                    api_endpoint="/chat/completions",
                    auth_type="bearer",
                    default_model="llama-3.3-70b-versatile",
                    created_at=now,
                    updated_at=now
                ),
                ProviderConfig(
                    id="mistral",
                    name="Mistral AI",
                    provider_type="openai_compatible",
                    base_url="https://api.mistral.ai/v1",
                    api_endpoint="/chat/completions",
                    auth_type="bearer",
                    default_model="mistral-large-latest",
                    created_at=now,
                    updated_at=now
                ),
                ProviderConfig(
                    id="xai",
                    name="xAI Grok",
                    provider_type="openai_compatible",
                    base_url="https://api.x.ai/v1",
                    api_endpoint="/chat/completions",
                    auth_type="bearer",
                    default_model="grok-2-latest",
                    created_at=now,
                    updated_at=now
                ),
                ProviderConfig(
                    id="together",
                    name="Together AI",
                    provider_type="openai_compatible",
                    base_url="https://api.together.xyz/v1",
                    api_endpoint="/chat/completions",
                    auth_type="bearer",
                    default_model="meta-llama/Llama-3.3-70B-Instruct-Turbo",
                    created_at=now,
                    updated_at=now
                ),
                ProviderConfig(
                    id="fireworks",
                    name="Fireworks AI",
                    provider_type="openai_compatible",
                    base_url="https://api.fireworks.ai/inference/v1",
                    api_endpoint="/chat/completions",
                    auth_type="bearer",
                    default_model="accounts/fireworks/models/llama-v3p3-70b-instruct",
                    created_at=now,
                    updated_at=now
                ),
                ProviderConfig(
                    id="ollama",
                    name="Ollama (Local)",
                    provider_type="ollama",
                    base_url="http://localhost:11434",
                    api_endpoint="/api/chat",
                    auth_type="none",
                    default_model="llama3.2:latest",
                    created_at=now,
                    updated_at=now
                ),
                ProviderConfig(
                    id="lmstudio",
                    name="LM Studio (Local)",
                    provider_type="openai_compatible",
                    base_url="http://localhost:1234/v1",
                    api_endpoint="/chat/completions",
                    auth_type="none",
                    default_model="local-model",
                    created_at=now,
                    updated_at=now
                ),
                ProviderConfig(
                    id="custom",
                    name="Custom OpenAI Compatible",
                    provider_type="openai_compatible",
                    base_url="http://localhost:8000/v1",
                    api_endpoint="/chat/completions",
                    auth_type="bearer",
                    default_model="default",
                    created_at=now,
                    updated_at=now
                )
            ]

            for p in default_providers:
                cursor.execute("""
                INSERT INTO providers (id, name, provider_type, base_url, api_endpoint, auth_type, custom_headers, default_model, timeout, enable_streaming, is_enabled, is_default, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    p.id, p.name, p.provider_type, p.base_url, p.api_endpoint,
                    p.auth_type, json.dumps(p.custom_headers), p.default_model,
                    p.timeout, int(p.enable_streaming), int(p.is_enabled),
                    int(p.is_default), p.created_at, p.updated_at
                ))

            initial_models = [
                ModelConfig("openai_gpt4o", "openai", "gpt-4o", "GPT-4o (Omni)", is_default=True, is_favorite=True),
                ModelConfig("openai_gpt4o_mini", "openai", "gpt-4o-mini", "GPT-4o Mini", is_favorite=True),
                ModelConfig("openai_o3_mini", "openai", "o3-mini", "o3-mini (Reasoning)", is_favorite=True),
                ModelConfig("openai_o1", "openai", "o1", "o1 Full", is_favorite=False),
                ModelConfig("anth_claude_37_sonnet", "anthropic", "claude-3-7-sonnet-20250219", "Claude 3.7 Sonnet", is_default=True, is_favorite=True),
                ModelConfig("anth_claude_35_sonnet", "anthropic", "claude-3-5-sonnet-20241022", "Claude 3.5 Sonnet", is_favorite=True),
                ModelConfig("anth_claude_35_haiku", "anthropic", "claude-3-5-haiku-20241022", "Claude 3.5 Haiku", is_favorite=True),
                ModelConfig("gem_20_flash", "gemini", "gemini-2.0-flash", "Gemini 2.0 Flash", is_default=True, is_favorite=True),
                ModelConfig("gem_15_pro", "gemini", "gemini-1.5-pro", "Gemini 1.5 Pro", is_favorite=True),
                ModelConfig("gem_15_flash", "gemini", "gemini-1.5-flash", "Gemini 1.5 Flash"),
                ModelConfig("ds_chat", "deepseek", "deepseek-chat", "DeepSeek Chat (V3)", is_default=True, is_favorite=True),
                ModelConfig("ds_reasoner", "deepseek", "deepseek-reasoner", "DeepSeek R1 (Reasoner)", is_favorite=True),
                ModelConfig("groq_llama33_70b", "groq", "llama-3.3-70b-versatile", "Llama 3.3 70B (Groq)", is_default=True, is_favorite=True),
                ModelConfig("groq_mixtral", "groq", "mixtral-8x7b-32768", "Mixtral 8x7B (Groq)"),
                ModelConfig("ollama_llama32", "ollama", "llama3.2:latest", "Llama 3.2 (Local)", is_default=True, is_favorite=True),
                ModelConfig("ollama_deepseek_r1", "ollama", "deepseek-r1:latest", "DeepSeek R1 (Local)", is_favorite=True),
                ModelConfig("lmstudio_local", "lmstudio", "local-model", "Loaded Model", is_default=True, is_favorite=True),
                ModelConfig("custom_default", "custom", "default", "Custom Model", is_default=True, is_favorite=True),
            ]

            for m in initial_models:
                cursor.execute("""
                INSERT INTO models (id, provider_id, model_name, display_name, is_custom, is_favorite, is_default, context_window)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    m.id, m.provider_id, m.model_name, m.display_name,
                    int(m.is_custom), int(m.is_favorite), int(m.is_default), m.context_window
                ))

            conn.commit()

    def _seed_default_prompts(self):

        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM system_prompts")
            if cursor.fetchone()[0] > 0:
                return

            presets = [
                ("default", "General Assistant", "You are a helpful, respectful, and honest assistant. Answer concisely and accurately.", 1),
                ("coder", "Senior Software Architect", "You are a world-class senior software engineer and architect. Provide clean, secure, idiomatic, and well-documented code with explanations.", 0),
                ("creative", "Creative Writer & Thinker", "You are an imaginative and thoughtful creative writer. Craft engaging, vivid, and polished text.", 0),
                ("translator", "Expert Translator", "You are an expert polyglot translator. Translate accurately while preserving nuance, cultural context, and tone.", 0),
                ("academic", "Academic Researcher", "You are an academic researcher. Analyze issues with rigorous logic, structured arguments, and cite principles.", 0)
            ]

            cursor.executemany("""
            INSERT INTO system_prompts (id, title, content, is_default)
            VALUES (?, ?, ?, ?)
            """, presets)
            conn.commit()

    def create_conversation(self, conv: Conversation) -> Conversation:
        with self.get_connection() as conn:
            conn.execute("""
            INSERT INTO conversations (id, title, created_at, updated_at, is_pinned, provider_id, model_id, system_prompt, temperature, max_tokens, top_p, frequency_penalty, context_limit, folder_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                conv.id, conv.title, conv.created_at, conv.updated_at, conv.is_pinned,
                conv.provider_id, conv.model_id, conv.system_prompt, conv.temperature,
                conv.max_tokens, conv.top_p, conv.frequency_penalty, conv.context_limit,
                conv.folder_id or ""
            ))
            conn.commit()
        return conv

    def get_conversation(self, conv_id: str) -> Optional[Conversation]:
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,))
            row = cursor.fetchone()
            if not row:
                return None
            return self._row_to_conversation(row)

    @staticmethod
    def _row_to_conversation(r) -> Conversation:
        return Conversation(
            id=r["id"],
            title=r["title"],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
            is_pinned=r["is_pinned"],
            provider_id=r["provider_id"],
            model_id=r["model_id"],
            system_prompt=r["system_prompt"],
            temperature=r["temperature"],
            max_tokens=r["max_tokens"],
            top_p=r["top_p"],
            frequency_penalty=r["frequency_penalty"],
            context_limit=r["context_limit"],
            folder_id=(r["folder_id"] if "folder_id" in r.keys() else "") or ""
        )

    def get_all_conversations(self, search_query: str = "") -> List[Conversation]:
        with self.get_connection() as conn:
            if search_query.strip():
                pattern = f"%{search_query.strip()}%"
                cursor = conn.execute("""
                SELECT DISTINCT c.* FROM conversations c
                LEFT JOIN messages m ON c.id = m.conversation_id
                WHERE c.title LIKE ? OR m.content LIKE ?
                ORDER BY c.is_pinned DESC, c.updated_at DESC
                """, (pattern, pattern))
            else:
                cursor = conn.execute("""
                SELECT * FROM conversations
                ORDER BY is_pinned DESC, updated_at DESC
                """)

            rows = cursor.fetchall()
            return [self._row_to_conversation(r) for r in rows]

    def get_conversation_previews(self) -> Dict[str, str]:
        """Fetch only one latest user message per conversation, without loading attachments/history."""
        with self.get_connection() as conn:
            rows = conn.execute("""
                SELECT c.id,
                    COALESCE(
                        (SELECT m.content FROM messages m
                         WHERE m.conversation_id = c.id AND m.role = 'user'
                         ORDER BY m.created_at DESC LIMIT 1),
                        (SELECT m.content FROM messages m
                         WHERE m.conversation_id = c.id
                         ORDER BY m.created_at DESC LIMIT 1),
                        ''
                    ) AS preview
                FROM conversations c
            """).fetchall()
            return {row["id"]: row["preview"] for row in rows}

    def get_conversations(self, search_query: str = ""):
        return self.get_all_conversations(search_query)

    def update_conversation(self, conv: Conversation):
        with self.get_connection() as conn:
            conn.execute("""
            UPDATE conversations
            SET title = ?, updated_at = ?, is_pinned = ?, provider_id = ?, model_id = ?,
                system_prompt = ?, temperature = ?, max_tokens = ?, top_p = ?,
                frequency_penalty = ?, context_limit = ?, folder_id = ?
            WHERE id = ?
            """, (
                conv.title, conv.updated_at, conv.is_pinned, conv.provider_id, conv.model_id,
                conv.system_prompt, conv.temperature, conv.max_tokens, conv.top_p,
                conv.frequency_penalty, conv.context_limit, conv.folder_id or "", conv.id
            ))
            conn.commit()

    def delete_messages_for_conversation(self, conv_id: str):
        with self.get_connection() as conn:
            conn.execute("DELETE FROM messages WHERE conversation_id = ?", (conv_id,))
            conn.commit()

    def get_folders(self) -> List[Folder]:
        with self.get_connection() as conn:
            rows = conn.execute("SELECT * FROM folders ORDER BY created_at ASC").fetchall()
            return [Folder(id=r["id"], name=r["name"], created_at=r["created_at"]) for r in rows]

    def create_folder(self, name: str) -> Folder:
        folder = Folder(id=str(uuid.uuid4()), name=name.strip())
        with self.get_connection() as conn:
            conn.execute("INSERT INTO folders (id, name, created_at) VALUES (?, ?, ?)",
                         (folder.id, folder.name, folder.created_at))
            conn.commit()
        return folder

    def rename_folder(self, folder_id: str, name: str):
        with self.get_connection() as conn:
            conn.execute("UPDATE folders SET name = ? WHERE id = ?", (name.strip(), folder_id))
            conn.commit()

    def delete_folder(self, folder_id: str):

        with self.get_connection() as conn:
            conn.execute("UPDATE conversations SET folder_id = '' WHERE folder_id = ?", (folder_id,))
            conn.execute("DELETE FROM folders WHERE id = ?", (folder_id,))
            conn.commit()

    def set_conversation_folder(self, conv_id: str, folder_id: str):
        with self.get_connection() as conn:
            conn.execute("UPDATE conversations SET folder_id = ? WHERE id = ?", (folder_id or "", conv_id))
            conn.commit()

    def delete_conversation(self, conv_id: str):
        with self.get_connection() as conn:
            conn.execute("DELETE FROM messages WHERE conversation_id = ?", (conv_id,))
            conn.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
            conn.commit()

    def clear_all_conversations(self):
        with self.get_connection() as conn:
            conn.execute("DELETE FROM messages")
            conn.execute("DELETE FROM conversations")
            conn.commit()

    def add_message(self, msg: Message) -> Message:
        with self.get_connection() as conn:
            conn.execute("""
            INSERT INTO messages (id, conversation_id, role, content, created_at, model_used, provider_used, tokens_used, is_error, duration)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                msg.id, msg.conversation_id, msg.role, msg.content, msg.created_at,
                msg.model_used, msg.provider_used, msg.tokens_used, msg.is_error,
                float(msg.duration or 0)
            ))
            now = datetime.datetime.now().isoformat()
            conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, msg.conversation_id))
            conn.commit()
        return msg

    def get_messages_for_conversation(self, conv_id: str, limit: Optional[int] = None) -> List[Message]:
        with self.get_connection() as conn:
            if limit:
                cursor = conn.execute("""
                SELECT * FROM (
                    SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at DESC LIMIT ?
                ) ORDER BY created_at ASC
                """, (conv_id, limit))
            else:
                cursor = conn.execute("SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC", (conv_id,))
            rows = cursor.fetchall()
            return [
                Message(
                    id=r["id"],
                    conversation_id=r["conversation_id"],
                    role=r["role"],
                    content=r["content"],
                    created_at=r["created_at"],
                    model_used=r["model_used"],
                    provider_used=r["provider_used"],
                    tokens_used=r["tokens_used"],
                    is_error=r["is_error"],
                    duration=(r["duration"] if "duration" in r.keys() else 0) or 0
                ) for r in rows
            ]

    def update_message_content(self, msg_id: str, new_content: str, is_error: int = 0):
        with self.get_connection() as conn:
            conn.execute("UPDATE messages SET content = ?, is_error = ? WHERE id = ?", (new_content, is_error, msg_id))
            conn.commit()

    def delete_messages_after(self, conv_id: str, message_id: str):

        with self.get_connection() as conn:
            cursor = conn.execute("SELECT created_at FROM messages WHERE id = ?", (message_id,))
            row = cursor.fetchone()
            if row:
                timestamp = row["created_at"]
                conn.execute("DELETE FROM messages WHERE conversation_id = ? AND created_at >= ?", (conv_id, timestamp))
                conn.commit()

    def delete_message(self, msg_id: str):
        with self.get_connection() as conn:
            conn.execute("DELETE FROM messages WHERE id = ?", (msg_id,))
            conn.commit()

    def get_providers(self) -> List[ProviderConfig]:
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT * FROM providers ORDER BY is_default DESC, name ASC")
            rows = cursor.fetchall()
            result = []
            for r in rows:
                headers = {}
                try:
                    headers = json.loads(r["custom_headers"]) if r["custom_headers"] else {}
                except Exception:
                    pass
                result.append(ProviderConfig(
                    id=r["id"],
                    name=r["name"],
                    provider_type=r["provider_type"],
                    base_url=r["base_url"],
                    api_endpoint=r["api_endpoint"],
                    auth_type=r["auth_type"],
                    custom_headers=headers,
                    default_model=r["default_model"],
                    timeout=r["timeout"],
                    enable_streaming=bool(r["enable_streaming"]),
                    is_enabled=bool(r["is_enabled"]),
                    is_default=bool(r["is_default"]),
                    created_at=r["created_at"],
                    updated_at=r["updated_at"]
                ))
            return result

    def get_provider(self, provider_id: str) -> Optional[ProviderConfig]:
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT * FROM providers WHERE id = ?", (provider_id,))
            r = cursor.fetchone()
            if not r:
                return None
            headers = {}
            try:
                headers = json.loads(r["custom_headers"]) if r["custom_headers"] else {}
            except Exception:
                pass
            return ProviderConfig(
                id=r["id"],
                name=r["name"],
                provider_type=r["provider_type"],
                base_url=r["base_url"],
                api_endpoint=r["api_endpoint"],
                auth_type=r["auth_type"],
                custom_headers=headers,
                default_model=r["default_model"],
                timeout=r["timeout"],
                enable_streaming=bool(r["enable_streaming"]),
                is_enabled=bool(r["is_enabled"]),
                is_default=bool(r["is_default"]),
                created_at=r["created_at"],
                updated_at=r["updated_at"]
            )

    def save_provider(self, provider: ProviderConfig):
        now = datetime.datetime.now().isoformat()
        with self.get_connection() as conn:
            conn.execute("""
            INSERT INTO providers (id, name, provider_type, base_url, api_endpoint, auth_type, custom_headers, default_model, timeout, enable_streaming, is_enabled, is_default, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name,
                provider_type = excluded.provider_type,
                base_url = excluded.base_url,
                api_endpoint = excluded.api_endpoint,
                auth_type = excluded.auth_type,
                custom_headers = excluded.custom_headers,
                default_model = excluded.default_model,
                timeout = excluded.timeout,
                enable_streaming = excluded.enable_streaming,
                is_enabled = excluded.is_enabled,
                is_default = excluded.is_default,
                updated_at = excluded.updated_at
            """, (
                provider.id, provider.name, provider.provider_type, provider.base_url,
                provider.api_endpoint, provider.auth_type, json.dumps(provider.custom_headers),
                provider.default_model, provider.timeout, int(provider.enable_streaming),
                int(provider.is_enabled), int(provider.is_default), provider.created_at, now
            ))
            conn.commit()

    def delete_provider(self, provider_id: str):
        with self.get_connection() as conn:
            conn.execute("DELETE FROM models WHERE provider_id = ?", (provider_id,))
            conn.execute("DELETE FROM providers WHERE id = ?", (provider_id,))
            conn.commit()

    def set_default_provider(self, provider_id: str):
        with self.get_connection() as conn:
            conn.execute("UPDATE providers SET is_default = 0")
            conn.execute("UPDATE providers SET is_default = 1 WHERE id = ?", (provider_id,))
            conn.commit()

    def get_models_for_provider(self, provider_id: str) -> List[ModelConfig]:
        with self.get_connection() as conn:
            cursor = conn.execute("""
            SELECT * FROM models
            WHERE provider_id = ?
            ORDER BY is_default DESC, is_favorite DESC, display_name ASC
            """, (provider_id,))
            rows = cursor.fetchall()
            return [
                ModelConfig(
                    id=r["id"],
                    provider_id=r["provider_id"],
                    model_name=r["model_name"],
                    display_name=r["display_name"],
                    is_custom=bool(r["is_custom"]),
                    is_favorite=bool(r["is_favorite"]),
                    is_default=bool(r["is_default"]),
                    context_window=r["context_window"]
                ) for r in rows
            ]

    def get_all_models(self) -> List[ModelConfig]:
        with self.get_connection() as conn:
            cursor = conn.execute("""
            SELECT * FROM models
            ORDER BY provider_id ASC, is_default DESC, is_favorite DESC, display_name ASC
            """)
            return [
                ModelConfig(
                    id=r["id"],
                    provider_id=r["provider_id"],
                    model_name=r["model_name"],
                    display_name=r["display_name"],
                    is_custom=bool(r["is_custom"]),
                    is_favorite=bool(r["is_favorite"]),
                    is_default=bool(r["is_default"]),
                    context_window=r["context_window"]
                ) for r in cursor.fetchall()
            ]

    def add_or_update_model(self, model: ModelConfig):
        with self.get_connection() as conn:
            conn.execute("""
            INSERT INTO models (id, provider_id, model_name, display_name, is_custom, is_favorite, is_default, context_window)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                display_name = excluded.display_name,
                is_custom = excluded.is_custom,
                is_favorite = excluded.is_favorite,
                is_default = excluded.is_default,
                context_window = excluded.context_window
            """, (
                model.id, model.provider_id, model.model_name, model.display_name,
                int(model.is_custom), int(model.is_favorite), int(model.is_default), model.context_window
            ))
            conn.commit()

    def delete_model(self, model_id: str):
        with self.get_connection() as conn:
            conn.execute("DELETE FROM models WHERE id = ?", (model_id,))
            conn.commit()

    def set_model_favorite(self, model_id: str, is_fav: bool):
        with self.get_connection() as conn:
            conn.execute("UPDATE models SET is_favorite = ? WHERE id = ?", (int(is_fav), model_id))
            conn.commit()

    def set_default_model(self, provider_id: str, model_id: str):
        with self.get_connection() as conn:
            conn.execute("UPDATE models SET is_default = 0 WHERE provider_id = ?", (provider_id,))
            conn.execute("UPDATE models SET is_default = 1 WHERE id = ?", (model_id,))
            cursor = conn.execute("SELECT model_name FROM models WHERE id = ?", (model_id,))
            r = cursor.fetchone()
            if r:
                conn.execute("UPDATE providers SET default_model = ? WHERE id = ?", (r["model_name"], provider_id))
            conn.commit()

    def get_system_prompts(self) -> List[SystemPromptPreset]:
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT * FROM system_prompts ORDER BY is_default DESC, title ASC")
            rows = cursor.fetchall()
            return [
                SystemPromptPreset(
                    id=r["id"],
                    title=r["title"],
                    content=r["content"],
                    is_default=bool(r["is_default"])
                ) for r in rows
            ]

    def save_system_prompt(self, preset: SystemPromptPreset):
        with self.get_connection() as conn:
            conn.execute("""
            INSERT INTO system_prompts (id, title, content, is_default)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                title = excluded.title,
                content = excluded.content,
                is_default = excluded.is_default
            """, (preset.id, preset.title, preset.content, int(preset.is_default)))
            conn.commit()

    def delete_system_prompt(self, preset_id: str):
        with self.get_connection() as conn:
            conn.execute("DELETE FROM system_prompts WHERE id = ?", (preset_id,))
            conn.commit()

    def backup_database(self, target_path: Optional[str] = None) -> str:

        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        if target_path:
            dst = Path(target_path)
        else:
            dst = BACKUP_DIR / f"nexus_chat_backup_{timestamp}.db"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(self.db_path, dst)
        return str(dst)

    def export_conversation_to_json(self, conv_id: str) -> str:
        conv = self.get_conversation(conv_id)
        if not conv:
            return ""
        messages = self.get_messages_for_conversation(conv_id)
        data = {
            "conversation": {
                "id": conv.id,
                "title": conv.title,
                "created_at": conv.created_at,
                "updated_at": conv.updated_at,
                "provider_id": conv.provider_id,
                "model_id": conv.model_id,
                "system_prompt": conv.system_prompt,
                "temperature": conv.temperature,
                "max_tokens": conv.max_tokens,
                "top_p": conv.top_p,
            },
            "messages": [
                {
                    "role": m.role,
                    "content": m.content,
                    "created_at": m.created_at,
                    "model_used": m.model_used,
                    "provider_used": m.provider_used
                } for m in messages
            ]

        }
        return json.dumps(data, indent=2, ensure_ascii=False)

    def export_conversation_to_markdown(self, conv_id: str) -> str:
        conv = self.get_conversation(conv_id)
        if not conv:
            return ""
        messages = self.get_messages_for_conversation(conv_id)
        lines = [f"# {conv.title}", f"*Exported on {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*", ""]
        if conv.system_prompt:
            lines.extend(["> **System Prompt:**", f"> {conv.system_prompt}", ""])

        for m in messages:
            role_name = "👤 You" if m.role == "user" else f"🤖 AI ({m.model_used or 'Assistant'})"
            lines.append(f"### {role_name}")
            lines.append(f"*{m.created_at}*")
            lines.append("")
            lines.append(m.content)
            lines.append("")
            lines.append("---")
            lines.append("")
        return "\n".join(lines)

    def export_conversation_to_txt(self, conv_id: str) -> str:
        conv = self.get_conversation(conv_id)
        if not conv:
            return ""
        messages = self.get_messages_for_conversation(conv_id)
        lines = [f"CONVERSATION: {conv.title}", "=" * 50, ""]
        for m in messages:
            role_tag = "[USER]" if m.role == "user" else f"[AI - {m.model_used}]"
            lines.append(f"{role_tag} ({m.created_at}):")
            lines.append(m.content)
            lines.append("-" * 30)
            lines.append("")
        return "\n".join(lines)

    def import_conversation_from_json(self, json_str: str) -> Optional[str]:
        try:
            data = json.loads(json_str)
            conv_data = data.get("conversation", {})
            msgs_data = data.get("messages", [])

            conv_id = str(uuid.uuid4())
            conv = Conversation(
                id=conv_id,
                title=conv_data.get("title", "Imported Chat"),
                provider_id=conv_data.get("provider_id", "openai"),
                model_id=conv_data.get("model_id", "gpt-4o"),
                system_prompt=conv_data.get("system_prompt", ""),
                temperature=float(conv_data.get("temperature", 0.7)),
                max_tokens=int(conv_data.get("max_tokens", 4096)),
                top_p=float(conv_data.get("top_p", 1.0)),
            )
            self.create_conversation(conv)

            for m in msgs_data:
                msg = Message(
                    id=str(uuid.uuid4()),
                    conversation_id=conv_id,
                    role=m.get("role", "user"),
                    content=m.get("content", ""),
                    created_at=m.get("created_at", datetime.datetime.now().isoformat()),
                    model_used=m.get("model_used", ""),
                    provider_used=m.get("provider_used", "")
                )
                self.add_message(msg)
            return conv_id
        except Exception as e:
            logger.error(f"Failed to import conversation: {e}")
            return None
