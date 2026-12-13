"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
import logging
import base64
import os
import sys
import json
import platform

logger = logging.getLogger("NexusAI.KeyStorage")

_BASE_SERVICE_NAME = "NexusAIChat_Providers"

def _service_name() -> str:
    try:
        from core.config import INSTALL_ID
    except Exception:
        INSTALL_ID = "legacy"
    if not INSTALL_ID or INSTALL_ID == "legacy":
        return _BASE_SERVICE_NAME
    return f"{_BASE_SERVICE_NAME}_{INSTALL_ID}"

SERVICE_NAME = _service_name()

try:
    import keyring
    import keyring.errors
    KEYRING_AVAILABLE = True
except ImportError:
    KEYRING_AVAILABLE = False
    logger.warning("Keyring library not available, using fallback storage.")

def _get_machine_id() -> bytes:

    raw = f"{platform.node()}-{platform.machine()}-{os.environ.get('USERNAME', 'default')}"
    return raw.encode("utf-8")

def _xor_crypt(data: str, key: bytes) -> str:

    data_bytes = data.encode("utf-8")
    key_len = len(key)
    crypted = bytes([b ^ key[i % key_len] for i, b in enumerate(data_bytes)])
    return base64.b64encode(crypted).decode("ascii")

def _xor_decrypt(data_str: str, key: bytes) -> str:

    try:
        crypted = base64.b64decode(data_str.encode("ascii"))
        key_len = len(key)
        decrypted = bytes([b ^ key[i % key_len] for i, b in enumerate(crypted)])
        return decrypted.decode("utf-8")
    except Exception:
        return ""

def set_api_key(provider_id: str, api_key: str) -> bool:

    if not provider_id:
        return False
    if not api_key:
        delete_api_key(provider_id)
        return True

    if KEYRING_AVAILABLE:
        try:
            keyring.set_password(SERVICE_NAME, provider_id, api_key)
            return True
        except Exception as e:
            logger.warning(f"Keyring set_password failed ({e}), attempting fallback.")

    try:
        from core.config import USER_DATA_DIR
        secret_file = USER_DATA_DIR / ".vault"
        vault = {}
        if secret_file.exists():
            try:
                vault = json.loads(secret_file.read_text(encoding="utf-8"))
            except Exception:
                vault = {}
        vault[provider_id] = _xor_crypt(api_key, _get_machine_id())
        secret_file.write_text(json.dumps(vault), encoding="utf-8")
        return True
    except Exception as e:
        logger.error(f"Fallback key storage failed: {e}")
        return False

def get_api_key(provider_id: str) -> str:

    if not provider_id:
        return ""

    if KEYRING_AVAILABLE:
        try:
            val = keyring.get_password(SERVICE_NAME, provider_id)
            if val is not None:
                return val
        except Exception as e:
            logger.warning(f"Keyring get_password failed ({e}), checking fallback.")

    try:
        from core.config import USER_DATA_DIR
        secret_file = USER_DATA_DIR / ".vault"
        if secret_file.exists():
            vault = json.loads(secret_file.read_text(encoding="utf-8"))
            enc = vault.get(provider_id, "")
            if enc:
                return _xor_decrypt(enc, _get_machine_id())
    except Exception as e:
        logger.error(f"Fallback key retrieval failed: {e}")

    return ""

def delete_api_key(provider_id: str) -> bool:

    if not provider_id:
        return False

    success = False
    if KEYRING_AVAILABLE:
        try:
            keyring.delete_password(SERVICE_NAME, provider_id)
            success = True
        except Exception:
            pass

    try:
        from core.config import USER_DATA_DIR
        secret_file = USER_DATA_DIR / ".vault"
        if secret_file.exists():
            vault = json.loads(secret_file.read_text(encoding="utf-8"))
            if provider_id in vault:
                del vault[provider_id]
                secret_file.write_text(json.dumps(vault), encoding="utf-8")
                success = True
    except Exception:
        pass

    return success

def mask_key(key: str) -> str:

    if not key:
        return ""
    if len(key) <= 8:
        return "•" * len(key)
    return key[:4] + "•" * (len(key) - 8) + key[-4:]
