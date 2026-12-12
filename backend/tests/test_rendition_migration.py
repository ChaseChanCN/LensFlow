from io import StringIO

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from alembic import command
from app.core.config import settings


def test_sqlite_upgrade_empty_downgrade_and_refuse_history_loss(tmp_path, monkeypatch):
    path = tmp_path / "rendition-migration.sqlite"
    monkeypatch.setattr(settings, "db_sqlite_path", str(path))
    config = Config("alembic.ini")
    command.upgrade(config, "c9d1e3f5a767")
    engine = create_engine("sqlite:///" + path.as_posix())
    with engine.begin() as c:
        c.execute(
            text("INSERT INTO users(id,name,role,is_active) VALUES(1,'kept','photographer',1)")
        )
    command.upgrade(config, "head")
    engine.dispose()  # Refresh SQLite's pooled schema cache after external Alembic DDL.
    schema = inspect(engine)
    assert len(schema.get_foreign_keys("photo_renditions")) == 3
    assert len(schema.get_unique_constraints("photo_renditions")) == 3
    command.downgrade(config, "c9d1e3f5a767")
    engine.dispose()
    assert "photo_renditions" not in inspect(engine).get_table_names()
    with engine.connect() as c:
        assert c.scalar(text("SELECT name FROM users WHERE id=1")) == "kept"
    command.upgrade(config, "head")
    engine.dispose()
    with engine.begin() as c:
        c.execute(
            text(
                "INSERT INTO orders(id,booking_id,client_id,photographer_id,status) "
                "VALUES(1,1,1,1,'WAITING_UPLOAD')"
            )
        )
        c.execute(
            text(
                "INSERT INTO photos(id,order_id,filename,storage_key,mime,size_bytes) "
                "VALUES(1,1,'x.jpg','x.jpg','image/jpeg',10)"
            )
        )
        c.execute(
            text(
                "INSERT INTO photo_renditions(order_id,photo_id,user_id,request_id,"
                "draft_revision,version_no,parameters_json,source_sha256,state,lease_token,"
                "lease_expires_at,mime) VALUES(1,1,1,'kept',1,1,'{}',:hash,'queued',"
                "'lease',CURRENT_TIMESTAMP,'image/jpeg')"
            ),
            {"hash": "a" * 64},
        )
    with pytest.raises(RuntimeError, match="history exists"):
        command.downgrade(config, "c9d1e3f5a767")
    with engine.connect() as c:
        assert c.scalar(text("SELECT count(*) FROM photo_renditions")) == 1
        assert c.scalar(text("SELECT version_num FROM alembic_version")) == "d0f2a4b6c878"
    engine.dispose()


def test_postgresql_ddl_generation_only(monkeypatch):
    # Deliberately offline: this is compatibility evidence, not a live PG migration.
    monkeypatch.setattr(settings, "db_type", "postgresql")
    monkeypatch.setattr(settings, "db_pg_driver", "psycopg2")
    output = StringIO()
    config = Config("alembic.ini", output_buffer=output)
    command.upgrade(config, "c9d1e3f5a767:d0f2a4b6c878", sql=True)
    ddl = output.getvalue()
    assert "CREATE TABLE photo_renditions" in ddl and "parameters_json JSON" in ddl
    assert "uq_rendition_request" in ddl and "FOREIGN KEY(photo_id)" in ddl
