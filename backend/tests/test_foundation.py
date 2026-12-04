import json
import os

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from app.config import Settings
from app.logging_setup import redact_processor


def test_redaction_masks_sensitive_keys():
    event = {
        "event": "login",
        "password": "hunter2",
        "headers": {"Authorization": "Bearer abc", "x-api-key": "sk-1", "accept": "json"},
        "body_html": "<p>full email</p>",
        "recipient": "a@b.com",
    }
    out = redact_processor(None, "info", event)
    dumped = json.dumps(out)
    assert "hunter2" not in dumped and "Bearer abc" not in dumped and "sk-1" not in dumped
    assert "full email" not in dumped
    assert out["headers"]["accept"] == "json"
    assert out["recipient"] == "a@b.com"


def test_file_secrets_are_read(tmp_path, monkeypatch):
    secret = tmp_path / "secret_key"
    secret.write_text("from-file\n")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.setenv("SECRET_KEY_FILE", str(secret))
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://x/y")
    s = Settings(_env_file=None)
    assert s.secret_key == "from-file"


def test_missing_required_secret_fails(monkeypatch):
    import pytest
    from pydantic import ValidationError

    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("SECRET_KEY_FILE", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://x/y")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_healthz():
    from fastapi.testclient import TestClient

    from app.main import app

    assert TestClient(app).get("/healthz").json() == {"status": "ok"}


def test_migrations_apply_and_downgrade(database_url):
    tables = set(inspect(create_engine(database_url)).get_table_names())
    for t in (
        "users",
        "sessions",
        "recipients",
        "segments",
        "templates",
        "campaigns",
        "weekly_contents",
        "runs",
        "messages",
        "agent_credentials",
        "settings",
        "device_tokens",
        "notifications",
        "audit_log",
    ):
        assert t in tables
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "alembic"))
    cfg.attributes["url"] = database_url
    command.downgrade(cfg, "base")
    assert "users" not in set(inspect(create_engine(database_url)).get_table_names())
    command.upgrade(cfg, "head")
