import os
import tempfile

import pytest
from cryptography.fernet import Fernet

# Environment must be set before the app is imported.
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://placeholder/placeholder")  # replaced by _migrated
os.environ.setdefault("SECRET_KEY", "test-secret-key-test-secret-key-0123456789")
os.environ.setdefault("ENCRYPTION_KEY", Fernet.generate_key().decode())
os.environ.setdefault("UNSUBSCRIBE_SECRET", "test-unsubscribe-secret")
os.environ.setdefault("PUBLIC_BASE_URL", "http://testserver")
os.environ.setdefault("FIRST_ADMIN_EMAIL", "")
os.environ.setdefault("FIRST_ADMIN_PASSWORD", "")


@pytest.fixture(scope="session")
def database_url():
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        yield url
        return
    import pgserver

    tmp = tempfile.mkdtemp(prefix="tailormail-pg-")
    server = pgserver.get_server(tmp, cleanup_mode="delete")
    yield server.get_uri().replace("postgresql://", "postgresql+psycopg://", 1)
    server.cleanup()


@pytest.fixture(scope="session", autouse=True)
def _migrated(database_url):
    os.environ["DATABASE_URL"] = database_url
    from alembic import command
    from alembic.config import Config

    from app.config import get_settings
    from app.db import reset_engine

    get_settings.cache_clear()
    reset_engine()
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "alembic"))
    cfg.attributes["url"] = database_url
    command.upgrade(cfg, "head")
    yield


@pytest.fixture
def db():
    from sqlalchemy import text

    from app.db import Base, get_engine, new_session

    session = new_session()
    yield session
    session.close()
    with get_engine().begin() as conn:
        names = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
        conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))


@pytest.fixture
def client(db):
    from fastapi.testclient import TestClient

    from app.main import app
    from app.services.auth import login_limiter

    login_limiter.clear()
    return TestClient(app)


class Factory:
    def __init__(self, db, client):
        self.db = db
        self.client = client

    def user(self, email="op@example.com", role="operator", password="correct-horse-1", **kw):
        from app.models.users import User
        from app.services.auth import hash_password

        u = User(
            email=email,
            password_hash=hash_password(password),
            role=role,
            must_change_password=kw.pop("must_change_password", False),
            **kw,
        )
        self.db.add(u)
        self.db.commit()
        return u

    def login(self, email, password="correct-horse-1"):
        r = self.client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, r.text
        return r.json()

    def headers(self, email, password="correct-horse-1"):
        return {"Authorization": f"Bearer {self.login(email, password)['access_token']}"}

    def admin_headers(self):
        self.user("admin@example.com", "admin")
        return self.headers("admin@example.com")

    def operator_headers(self):
        self.user("operator@example.com", "operator")
        return self.headers("operator@example.com")


@pytest.fixture
def make(db, client):
    return Factory(db, client)
