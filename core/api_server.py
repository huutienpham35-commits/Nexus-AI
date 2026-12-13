"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
import json
import logging
import threading
from typing import Optional
from pathlib import Path
from flask import Flask, request, jsonify, Response, send_from_directory
from flask_cors import CORS

from core.config import BASE_DIR
from database.database import Database
from database.models import Conversation, Message, ProviderConfig, ModelConfig
from core.settings_manager import SettingsManager
from core.provider_manager import ProviderManager
from core.model_manager import ModelManager
from core.chat_manager import ChatManager

logger = logging.getLogger("NexusAI.ApiServer")

def create_app(
    db: Database,
    settings_mgr: SettingsManager,
    provider_mgr: ProviderManager,
    model_mgr: ModelManager,
    chat_mgr: ChatManager,
    dist_dir: Optional[Path] = None
) -> Flask:
    app = Flask(__name__, static_folder=None)
    CORS(app)

    frontend_dist = dist_dir or (BASE_DIR / "frontend" / "dist")

    @app.route("/", defaults={"path": ""})
    @app.route("/<path:path>")
    def serve_frontend(path):
        if frontend_dist.exists():
            target = frontend_dist / path
            if path and target.exists() and target.is_file():
                return send_from_directory(str(frontend_dist), path)
            return send_from_directory(str(frontend_dist), "index.html")
        return (
            "<html><body style='font-family:sans-serif;padding:40px;background:#111;color:#eee'>"
            "<h2>Nexus AI Backend Active</h2>"
            "<p>Frontend build in progress. Refresh once completed.</p>"
            "</body></html>"
        )

    @app.route("/api/status", methods=["GET"])
    def get_status():
        return jsonify({
            "status": "online",
            "app": "Nexus AI",
            "version": "1.0.0"
        })

    @app.route("/api/settings", methods=["GET"])
    def get_settings():
        return jsonify(settings_mgr.get_all())

    @app.route("/api/settings", methods=["POST"])
    def update_settings():
        data = request.json or {}
        settings_mgr.update(data)
        return jsonify({"success": True, "settings": settings_mgr.get_all()})

    @app.route("/api/conversations", methods=["GET"])
    def list_conversations():
        q = request.args.get("q", "")
        conversations = db.get_all_conversations(q)
        result = []
        for c in conversations:
            result.append({
                "id": c.id,
                "title": c.title,
                "provider_id": c.provider_id,
                "model_id": c.model_id,
                "is_pinned": bool(c.is_pinned),
                "system_prompt": c.system_prompt,
                "temperature": c.temperature,
                "max_tokens": c.max_tokens,
                "top_p": c.top_p,
                "created_at": c.created_at,
                "updated_at": c.updated_at
            })
        return jsonify(result)

    @app.route("/api/conversations", methods=["POST"])
    def create_conversation():
        data = request.json or {}
        import uuid
        conv_id = data.get("id") or str(uuid.uuid4())
        providers = db.get_providers()
        default_p = next((p for p in providers if p.is_default), providers[0] if providers else None)
        p_id = data.get("provider_id") or (default_p.id if default_p else "openai")
        m_id = data.get("model_id") or (default_p.default_model if default_p else "gpt-4o")

        conv = Conversation(
            id=conv_id,
            title=data.get("title", "New Chat"),
            provider_id=p_id,
            model_id=m_id,
            system_prompt=data.get("system_prompt", "")
        )
        db.create_conversation(conv)
        return jsonify({
            "id": conv.id,
            "title": conv.title,
            "provider_id": conv.provider_id,
            "model_id": conv.model_id,
            "is_pinned": False,
            "system_prompt": conv.system_prompt
        })

    @app.route("/api/conversations/<conv_id>", methods=["GET"])
    def get_conversation(conv_id):
        conv = db.get_conversation(conv_id)
        if not conv:
            return jsonify({"error": "Conversation not found"}), 404

        messages = db.get_messages_for_conversation(conv_id)
        return jsonify({
            "conversation": {
                "id": conv.id,
                "title": conv.title,
                "provider_id": conv.provider_id,
                "model_id": conv.model_id,
                "is_pinned": bool(conv.is_pinned),
                "system_prompt": conv.system_prompt,
                "temperature": conv.temperature,
                "max_tokens": conv.max_tokens,
                "top_p": conv.top_p
            },
            "messages": [
                {
                    "id": m.id,
                    "role": m.role,
                    "content": m.content,
                    "model_used": m.model_used,
                    "provider_used": m.provider_used,
                    "created_at": m.created_at,
                    "is_error": bool(m.is_error)
                } for m in messages
            ]
        })

    @app.route("/api/conversations/<conv_id>", methods=["PATCH"])
    def update_conversation(conv_id):
        conv = db.get_conversation(conv_id)
        if not conv:
            return jsonify({"error": "Conversation not found"}), 404

        data = request.json or {}
        if "title" in data:
            conv.title = data["title"]
        if "is_pinned" in data:
            conv.is_pinned = 1 if data["is_pinned"] else 0
        if "provider_id" in data:
            conv.provider_id = data["provider_id"]
        if "model_id" in data:
            conv.model_id = data["model_id"]
        if "system_prompt" in data:
            conv.system_prompt = data["system_prompt"]
        if "temperature" in data:
            conv.temperature = float(data["temperature"])
        if "max_tokens" in data:
            conv.max_tokens = int(data["max_tokens"])
        if "top_p" in data:
            conv.top_p = float(data["top_p"])

        db.update_conversation(conv)
        return jsonify({"success": True})

    @app.route("/api/conversations/<conv_id>", methods=["DELETE"])
    def delete_conversation(conv_id):
        db.delete_conversation(conv_id)
        return jsonify({"success": True})

    active_stop_events = {}

    @app.route("/api/conversations/<conv_id>/messages", methods=["POST"])
    def send_chat_message(conv_id):
        conv = db.get_conversation(conv_id)
        if not conv:
            return jsonify({"error": "Conversation not found"}), 404

        data = request.json or {}
        prompt = data.get("content", "").strip()
        if not prompt:
            return jsonify({"error": "Content cannot be empty"}), 400

        prov_id = data.get("provider_id") or conv.provider_id
        model_id = data.get("model_id") or conv.model_id

        msgs = db.get_messages_for_conversation(conv_id)
        if not msgs:
            first_line = prompt.split("\n")[0][:35].strip()
            conv.title = first_line or "New Chat"
            db.update_conversation(conv)

        import uuid
        user_msg = Message(
            id=str(uuid.uuid4()),
            conversation_id=conv_id,
            role="user",
            content=prompt,
            provider_used=prov_id,
            model_used=model_id
        )
        db.add_message(user_msg)

        prov = provider_mgr.get_provider_instance(prov_id)
        if not prov:
            return jsonify({"error": f"Provider '{prov_id}' not found."}), 400

        all_msgs = db.get_messages_for_conversation(conv_id, limit=conv.context_limit)
        history = [{"role": m.role, "content": m.content} for m in all_msgs]

        stop_event = threading.Event()
        active_stop_events[conv_id] = stop_event

        def stream_generator():
            accumulated = []
            asst_msg_id = str(uuid.uuid4())
            try:
                for chunk in prov.stream_chat(
                    messages=history,
                    model=model_id,
                    system_prompt=conv.system_prompt,
                    temperature=conv.temperature,
                    max_tokens=conv.max_tokens,
                    top_p=conv.top_p,
                    stop_event=stop_event
                ):
                    if stop_event.is_set():
                        break
                    accumulated.append(chunk)
                    data_packet = json.dumps({"token": chunk, "msg_id": asst_msg_id})
                    yield f"data: {data_packet}\n\n"

                final_text = "".join(accumulated)
                asst_msg = Message(
                    id=asst_msg_id,
                    conversation_id=conv_id,
                    role="assistant",
                    content=final_text + (" *(Stopped)*" if stop_event.is_set() else ""),
                    provider_used=prov_id,
                    model_used=model_id
                )
                db.add_message(asst_msg)
                yield f"data: {json.dumps({'done': True, 'msg_id': asst_msg_id, 'full_text': final_text})}\n\n"
            except Exception as e:
                err_text = str(e)
                yield f"data: {json.dumps({'error': err_text})}\n\n"
            finally:
                if conv_id in active_stop_events:
                    del active_stop_events[conv_id]

        return Response(stream_generator(), mimetype="text/event-stream")

    @app.route("/api/conversations/<conv_id>/stop", methods=["POST"])
    def stop_stream(conv_id):
        if conv_id in active_stop_events:
            active_stop_events[conv_id].set()
            return jsonify({"success": True})
        return jsonify({"success": False, "message": "No active generation"})

    @app.route("/api/conversations/<conv_id>/regenerate", methods=["POST"])
    def regenerate_response(conv_id):
        msgs = db.get_messages_for_conversation(conv_id)
        if msgs and msgs[-1].role == "assistant":
            db.delete_message(msgs[-1].id)
        msgs_remaining = db.get_messages_for_conversation(conv_id)
        if not msgs_remaining or msgs_remaining[-1].role != "user":
            return jsonify({"error": "No prompt to regenerate"}), 400

        conv = db.get_conversation(conv_id)
        prov = provider_mgr.get_provider_instance(conv.provider_id)
        if not prov:
            return jsonify({"error": "Provider not found"}), 400

        history = [{"role": m.role, "content": m.content} for m in msgs_remaining]
        stop_event = threading.Event()
        active_stop_events[conv_id] = stop_event
        import uuid

        def stream_generator():
            accumulated = []
            asst_msg_id = str(uuid.uuid4())
            try:
                for chunk in prov.stream_chat(
                    messages=history,
                    model=conv.model_id,
                    system_prompt=conv.system_prompt,
                    temperature=conv.temperature,
                    max_tokens=conv.max_tokens,
                    top_p=conv.top_p,
                    stop_event=stop_event
                ):
                    if stop_event.is_set():
                        break
                    accumulated.append(chunk)
                    yield f"data: {json.dumps({'token': chunk, 'msg_id': asst_msg_id})}\n\n"

                final_text = "".join(accumulated)
                asst_msg = Message(
                    id=asst_msg_id,
                    conversation_id=conv_id,
                    role="assistant",
                    content=final_text + (" *(Stopped)*" if stop_event.is_set() else ""),
                    provider_used=conv.provider_id,
                    model_used=conv.model_id
                )
                db.add_message(asst_msg)
                yield f"data: {json.dumps({'done': True, 'msg_id': asst_msg_id, 'full_text': final_text})}\n\n"
            except Exception as e:
                yield f"data: {json.dumps({'error': str(e)})}\n\n"
            finally:
                if conv_id in active_stop_events:
                    del active_stop_events[conv_id]

        return Response(stream_generator(), mimetype="text/event-stream")

    @app.route("/api/providers", methods=["GET"])
    def list_providers():
        providers = db.get_providers()
        from core.key_storage import mask_key
        result = []
        for p in providers:
            raw_key = provider_mgr.get_api_key(p.id)
            result.append({
                "id": p.id,
                "name": p.name,
                "provider_type": p.provider_type,
                "base_url": p.base_url,
                "api_endpoint": p.api_endpoint,
                "auth_type": p.auth_type,
                "default_model": p.default_model,
                "timeout": p.timeout,
                "enable_streaming": p.enable_streaming,
                "is_enabled": p.is_enabled,
                "is_default": p.is_default,
                "has_key": bool(raw_key),
                "masked_key": mask_key(raw_key)
            })
        return jsonify(result)

    @app.route("/api/providers", methods=["POST"])
    def save_provider():
        data = request.json or {}
        p_id = data.get("id") or data.get("name", "").strip().lower().replace(" ", "_")
        if not p_id:
            import uuid
            p_id = f"prov_{uuid.uuid4().hex[:8]}"

        cfg = ProviderConfig(
            id=p_id,
            name=data.get("name", "Unnamed Provider"),
            provider_type=data.get("provider_type", "openai_compatible"),
            base_url=data.get("base_url", "https://api.openai.com/v1"),
            api_endpoint=data.get("api_endpoint", ""),
            auth_type=data.get("auth_type", "bearer"),
            custom_headers=data.get("custom_headers", {}),
            default_model=data.get("default_model", ""),
            timeout=int(data.get("timeout", 60)),
            enable_streaming=bool(data.get("enable_streaming", True)),
            is_enabled=bool(data.get("is_enabled", True)),
            is_default=bool(data.get("is_default", False))
        )
        api_key = data.get("api_key")
        provider_mgr.save_provider(cfg, api_key if api_key is not None else None)
        if cfg.is_default:
            db.set_default_provider(cfg.id)

        return jsonify({"success": True, "id": cfg.id})

    @app.route("/api/providers/<p_id>", methods=["DELETE"])
    def delete_provider(p_id):
        provider_mgr.delete_provider(p_id)
        return jsonify({"success": True})

    @app.route("/api/providers/<p_id>/test", methods=["POST"])
    def test_provider(p_id):
        data = request.json or {}
        cfg = db.get_provider(p_id)
        if not cfg:
            cfg = ProviderConfig(
                id=p_id,
                name=data.get("name", "Test"),
                provider_type=data.get("provider_type", "openai_compatible"),
                base_url=data.get("base_url", ""),
                api_endpoint=data.get("api_endpoint", ""),
                auth_type=data.get("auth_type", "bearer"),
                custom_headers=data.get("custom_headers", {}),
                default_model=data.get("default_model", "")
            )
        api_key = data.get("api_key") or provider_mgr.get_api_key(p_id)
        success, message = provider_mgr.test_provider(cfg, api_key)
        return jsonify({"success": success, "message": message})

    @app.route("/api/providers/<p_id>/fetch-models", methods=["POST"])
    def fetch_models(p_id):
        models = provider_mgr.fetch_and_sync_models(p_id)
        return jsonify({"success": True, "count": len(models), "models": models})

    @app.route("/api/models", methods=["GET"])
    def list_models():
        p_id = request.args.get("providerId")
        if not p_id:
            providers = db.get_providers()
            p_id = providers[0].id if providers else "openai"

        models = model_mgr.get_models_for_provider(p_id)
        return jsonify([
            {
                "id": m.id,
                "provider_id": m.provider_id,
                "model_name": m.model_name,
                "display_name": m.display_name,
                "is_custom": m.is_custom,
                "is_favorite": m.is_favorite,
                "is_default": m.is_default,
                "context_window": m.context_window
            } for m in models
        ])

    @app.route("/api/models", methods=["POST"])
    def add_or_update_model():
        data = request.json or {}
        p_id = data.get("provider_id")
        m_name = data.get("model_name")
        if not p_id or not m_name:
            return jsonify({"error": "provider_id and model_name required"}), 400

        m = model_mgr.add_custom_model(
            p_id, m_name, data.get("display_name", m_name), data.get("context_window", 8192)
        )
        return jsonify({"success": True, "model": {"id": m.id, "name": m.model_name}})

    @app.route("/api/models/<m_id>", methods=["DELETE"])
    def delete_model(m_id):
        model_mgr.delete_model(m_id)
        return jsonify({"success": True})

    @app.route("/api/models/<m_id>/favorite", methods=["POST"])
    def toggle_favorite(m_id):
        data = request.json or {}
        is_fav = bool(data.get("is_favorite", True))
        model_mgr.set_favorite(m_id, is_fav)
        return jsonify({"success": True})

    @app.route("/api/models/<m_id>/default", methods=["POST"])
    def set_default_model(m_id):
        p_id = request.json.get("provider_id")
        if p_id:
            model_mgr.set_default(p_id, m_id)
            return jsonify({"success": True})
        return jsonify({"error": "provider_id required"}), 400

    @app.route("/api/data/backup", methods=["POST"])
    def backup_db():
        path = db.backup_database()
        return jsonify({"success": True, "backup_path": path})

    @app.route("/api/data/import", methods=["POST"])
    def import_chat():
        data = request.json or {}
        raw_json = json.dumps(data)
        conv_id = db.import_conversation_from_json(raw_json)
        if conv_id:
            return jsonify({"success": True, "conv_id": conv_id})
        return jsonify({"error": "Failed to import"}), 400

    @app.route("/api/data/clear", methods=["POST"])
    def clear_all_data():
        db.clear_all_conversations()
        return jsonify({"success": True})

    return app
