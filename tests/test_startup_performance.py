import zipfile
import uuid
import os
from pathlib import Path

from database.database import Database
from database.models import Conversation, Message
from core.tools import inspect_archive, read_archive_entry


def test_default_data_location_is_roaming_appdata():
    from core.config import USER_DATA_DIR

    expected = Path(os.environ["APPDATA"]) / "NexusAIChat"
    assert USER_DATA_DIR == expected


def test_conversation_previews_do_not_load_message_history(tmp_path):
    db = Database(tmp_path / "test.db")
    conv = db.create_conversation(Conversation(id=str(uuid.uuid4()), title="Preview test"))
    db.add_message(Message(id=str(uuid.uuid4()), conversation_id=conv.id, role="user", content="latest user message"))
    db.add_message(Message(id=str(uuid.uuid4()), conversation_id=conv.id, role="assistant", content="assistant response"))

    assert db.get_conversation_previews()[conv.id] == "latest user message"


def test_zip_can_be_inspected_and_read_without_extracting(tmp_path):
    archive = tmp_path / "source.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("src/main.py", "print('hello')")

    listing, status = inspect_archive(str(archive))
    content, read_status = read_archive_entry(str(archive), "src/main.py")

    assert status == 0
    assert "src/main.py" in listing
    assert read_status == 0
    assert content == "print('hello')"
    assert not (tmp_path / "src").exists()
