import sqlite3

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from app.core.database import Base


def test_migration_matches_models(app):
    with app.state.engine.connect() as connection:
        context = MigrationContext.configure(connection)
        assert compare_metadata(context, Base.metadata) == []
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
        assert connection.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
        jobs_sql = connection.exec_driver_sql("SELECT sql FROM sqlite_master WHERE name='jobs'").scalar()
        assert "ck_jobs_status" in jobs_sql


def test_consistent_backup_is_restorable(app, tmp_path):
    path = app.state.settings.db_path
    backup = tmp_path / "restore.sqlite3"
    with sqlite3.connect(path) as source, sqlite3.connect(backup) as target:
        source.backup(target)
        assert target.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert target.execute("SELECT count(*) FROM users").fetchone()[0] == 4
        assert target.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0007"