"""Opt-in isolated browser smoke harness. Never imports fixtures into the real database.

Run only as `uvicorn tests.browser_app:app --host 127.0.0.1 --port 8765`.
The test account is created only in a disposable temporary directory.
"""
from pathlib import Path
from tempfile import TemporaryDirectory

from app.cli import migrate
from app.core.config import Settings
from app.core.security import hasher
from app.main import create_app
from app.models import User
from tests.conftest import TEST_PASSWORD

temporary = TemporaryDirectory(prefix="granite-browser-smoke-")
app = create_app(Settings(database_path=Path(temporary.name) / "smoke.sqlite3",
                          groq_api_key="", groq_model="", _env_file=None,
                          allowed_origins=["http://127.0.0.1:8765"]))
migrate(app.state.engine)
with app.state.sessions() as db:
    db.add(User(email="admin@example.com", role="admin", password_hash=hasher.hash(TEST_PASSWORD)))
    db.commit()