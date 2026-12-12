# ruff: noqa: E402 -- isolated operator dependencies before third-party imports
"""Clean only a specifically identified failed local S1 E2E run."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / ".cache/s1-pg-libs")]
import psutil
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

run = sys.argv[1]
assert run.replace("-", "").isalnum()
folder = (ROOT / ".cache" / run).resolve()
assert folder.is_relative_to(ROOT / ".cache")
source = folder / "backend"
stopped = []
for proc in psutil.process_iter(["pid", "name"]):
    if proc.info["name"] not in {"python.exe", "python"}:
        continue
    try:
        if Path(proc.cwd()).resolve() != source or "uvicorn" not in proc.cmdline():
            continue
        owned = [proc, *proc.children(recursive=True)]
        for child in reversed(owned):
            child.terminate()
            stopped.append(child.pid)
        _, alive = psutil.wait_procs(owned, timeout=10)
        for child in alive:
            child.kill()
    except psutil.NoSuchProcess:
        pass
owner = json.loads((ROOT / ".cache/s1/postgres/owner.json").read_text())
assert owner["user"] == "s1_" + owner["marker"] and owner["host"] == "127.0.0.1"
url = URL.create(
    "postgresql+psycopg2",
    username=owner["user"],
    password=owner["password"],
    host=owner["host"],
    port=owner["port"],
    database="postgres",
)
engine = create_engine(
    url, hide_parameters=True, connect_args={"options": "-c statement_timeout=60000"}
)
cleaned = []
for file in folder.glob("lensflow_s1_*/owner.json"):
    identity = json.loads(file.read_text())
    name = identity["namespace"] + "_app"
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as db:
        row = db.execute(
            text(
                "SELECT oid,pg_get_userbyid(datdba),shobj_description(oid,'pg_database') FROM pg_database WHERE datname=:name"  # noqa: E501 -- keep SQL/protocol literal intact
            ),
            {"name": name},
        ).one_or_none()
        if row:
            assert row[1:] == (name, identity["marker"])
            db.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datid=:oid AND pid<>pg_backend_pid()"  # noqa: E501 -- keep SQL/protocol literal intact
                ),
                {"oid": row[0]},
            )
            quoted = engine.dialect.identifier_preparer.quote(name)
            db.exec_driver_sql("DROP DATABASE " + quoted)
            db.exec_driver_sql("DROP ROLE " + quoted)
            cleaned.append({"database": name, "oid": row[0]})
engine.dispose()
result = {
    "run": run,
    "stoppedOwnedPIDs": stopped,
    "cleanedOwnedDatabases": cleaned,
    "status": "RECOVERED_CLEANUP_ONLY",
    "priorBusinessResult": "NOT_PROMOTED",
}
(ROOT / "docs/staging/evidence" / run / "cleanup-recovery.json").write_text(
    json.dumps(result, indent=2)
)
print(json.dumps(result))
