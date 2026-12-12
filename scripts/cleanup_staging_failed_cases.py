"""Recover only databases named in this S1 run's retained failed DROP traces."""

import json
import ipaddress
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".cache/s1-pg-libs"))
import psycopg2
from psycopg2 import sql

owner = json.loads((ROOT / ".cache/s1/postgres/owner.json").read_text())
expected = (ROOT / ".cache/s1/postgres/data").resolve()
assert owner["host"] == "127.0.0.1" and owner["user"] == "s1_" + owner["marker"]
assert Path(owner["data"]).resolve() == expected
catalog = json.loads(
    (ROOT / "docs/staging/evidence/local-postgres-final-catalog.json").read_text()
)
traces = [
    ROOT / "docs/staging/evidence" / p
    for p in ["pg-s1-first/tests.log", "pg-s1-retest-01/tests.log"]
]
history = "\n".join(p.read_text(encoding="utf-8") for p in traces)
approved = catalog["remainingNonTemplateDatabases"]
assert len(approved) == 4
for item in approved:
    assert re.fullmatch(r"lensflow_test_[0-9a-f]{32}", item["name"])
    assert re.fullmatch(r"lensflow-pg-owned:[0-9a-f]{64}", item["marker"])
    assert item["owner"] == owner["user"]
    assert "DROP DATABASE " + item["name"] in history
connection = psycopg2.connect(
    host=owner["host"],
    port=owner["port"],
    user=owner["user"],
    password=owner["password"],
    dbname="postgres",
    connect_timeout=5,
)
connection.autocommit = True
removed = []
try:
    with connection.cursor() as db:
        db.execute(
            "SELECT current_setting('data_directory'),inet_server_addr()::text,current_user"
        )
        data, host, actor = db.fetchone()
        assert (
            Path(data).resolve() == expected
            and ipaddress.ip_interface(host).ip == ipaddress.ip_address("127.0.0.1")
            and actor == owner["user"]
        )
        db.execute("SET statement_timeout='60000ms'")
        for item in approved:
            db.execute(
                "SELECT oid,pg_get_userbyid(datdba),shobj_description(oid,'pg_database') FROM pg_database WHERE datname=%s",
                (item["name"],),
            )
            assert db.fetchone() == (item["oid"], item["owner"], item["marker"])
            db.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datid=%s AND pid<>pg_backend_pid()",
                (item["oid"],),
            )
            db.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(item["name"])))
            removed.append(
                {
                    "database": item["name"],
                    "oid": item["oid"],
                    "ownershipVerified": True,
                }
            )
        db.execute(
            "SELECT count(*) FROM pg_database WHERE NOT datistemplate AND datname<>'postgres'"
        )
        remaining = db.fetchone()[0]
finally:
    connection.close()
record = {
    "status": "PASS" if remaining == 0 else "REVIEW_REQUIRED",
    "removed": removed,
    "remainingNonTemplateDatabases": remaining,
    "scope": "Only fresh S1 local cluster + exact failed trace names/OIDs/owners/markers; not name-only cleanup",
    "sourceEvidence": [str(p.relative_to(ROOT)) for p in traces],
}
with (ROOT / "docs/staging/evidence/local-owned-failure-cleanup.json").open(
    "x"
) as file:
    json.dump(record, file, indent=2)
print(json.dumps(record))
