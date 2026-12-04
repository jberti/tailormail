"""The backup script takes a real dump that restores into an empty database (R11.5)."""

import os
import subprocess
import time
from pathlib import Path

import pgserver
import pytest
from sqlalchemy import create_engine, text

SCRIPT = Path(__file__).resolve().parents[2] / "deploy" / "backup" / "backup.sh"
BIN = Path(pgserver.__file__).parent / "pginstall" / "bin"


@pytest.fixture
def server(tmp_path):
    srv = pgserver.get_server(tmp_path / "pg", cleanup_mode="delete")
    yield srv, tmp_path
    srv.cleanup()


def libpq_env(srv, tmp_path, **extra):
    uri = srv.get_uri()  # postgresql://postgres:@/postgres?host=<socket dir>
    socket_dir = uri.split("host=")[1]
    return {
        **os.environ,
        "PATH": f"{BIN}:{os.environ['PATH']}",
        "PGHOST": socket_dir,
        "PGUSER": "postgres",
        "PGDATABASE": "postgres",
        "BACKUP_DIR": str(tmp_path / "backups"),
        "BACKUP_ONCE": "1",
        **extra,
    }


def test_backup_dump_restores_into_a_new_database(server):
    srv, tmp_path = server
    engine = create_engine(srv.get_uri().replace("postgresql://", "postgresql+psycopg://", 1))
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE recipients_demo (email text primary key)"))
        conn.execute(text("INSERT INTO recipients_demo VALUES ('a@example.com'), ('b@example.com')"))

    result = subprocess.run(
        ["sh", str(SCRIPT)], env=libpq_env(srv, tmp_path), capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0, result.stderr
    dumps = list((tmp_path / "backups").glob("tailormail-*.dump"))
    assert len(dumps) == 1 and dumps[0].stat().st_size > 0
    assert not list((tmp_path / "backups").glob("*.partial"))

    env = libpq_env(srv, tmp_path)
    subprocess.run([str(BIN / "createdb"), "restored"], env=env, check=True)
    subprocess.run([str(BIN / "pg_restore"), "--dbname=restored", str(dumps[0])], env=env, check=True)
    restored = create_engine(
        srv.get_uri().replace("postgresql://", "postgresql+psycopg://", 1).replace("/postgres?", "/restored?")
    )
    with restored.connect() as conn:
        rows = conn.execute(text("SELECT email FROM recipients_demo ORDER BY email")).scalars().all()
    assert rows == ["a@example.com", "b@example.com"]
    # the documented restore over an existing database also works
    with restored.begin() as conn:
        conn.execute(text("INSERT INTO recipients_demo VALUES ('later@example.com')"))
    subprocess.run(
        [str(BIN / "pg_restore"), "--clean", "--if-exists", "--no-owner", "--dbname=restored", str(dumps[0])],
        env=env,
        check=True,
    )
    with restored.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM recipients_demo")).scalar() == 2


def test_old_backups_are_pruned_and_failures_leave_no_partial_file(server):
    srv, tmp_path = server
    backups = tmp_path / "backups"
    backups.mkdir()
    old, recent = backups / "tailormail-20200101-000000.dump", backups / "tailormail-20991231-000000.dump"
    for f in (old, recent):
        f.write_bytes(b"x")
    forty_days_ago = time.time() - 40 * 86400
    os.utime(old, (forty_days_ago, forty_days_ago))
    result = subprocess.run(
        ["sh", str(SCRIPT)],
        env=libpq_env(srv, tmp_path, BACKUP_RETENTION_DAYS="14"),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert not old.exists() and recent.exists()

    broken = subprocess.run(
        ["sh", str(SCRIPT)],
        env=libpq_env(srv, tmp_path, PGDATABASE="does_not_exist"),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert broken.returncode != 0 and "backup FAILED" in broken.stderr
    assert not list(backups.glob("*.partial"))
