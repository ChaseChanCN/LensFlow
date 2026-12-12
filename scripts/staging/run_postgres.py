"""Run current backend against the new S1 cluster, without reading backend/.env."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("suite", choices=["existing", "s1"])
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    if not args.run.replace("-", "").isalnum():
        raise SystemExit("Invalid run label")
    out = ROOT / "docs/staging/evidence" / args.run
    out.mkdir(exist_ok=False)
    copy = ROOT / ".cache" / args.run / "backend"
    copy.mkdir(parents=True, exist_ok=False)
    for name in ["app", "alembic", "tests", "scripts"]:
        shutil.copytree(
            ROOT / "backend" / name,
            copy / name,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    for name in ["alembic.ini", "pyproject.toml"]:
        shutil.copy2(ROOT / "backend" / name, copy / name)
    owner = json.loads((ROOT / ".cache/s1/postgres/owner.json").read_text())
    assert Path(owner["data"]).resolve() == (ROOT / ".cache/s1/postgres/data").resolve()
    assert owner["host"] == "127.0.0.1" and owner["user"] == "s1_" + owner["marker"]
    sys.path.insert(0, str(ROOT / ".cache/s1-pg-libs"))
    sys.path.insert(0, str(copy / "scripts"))
    from postgres_sandbox import ACK
    from sqlalchemy.engine import URL

    admin = URL.create(
        "postgresql+psycopg2",
        username=owner["user"],
        password=owner["password"],
        host=owner["host"],
        port=owner["port"],
        database="postgres",
    )
    env = os.environ.copy()
    env.update(
        {
            "LENSFLOW_PG_TEST_ADMIN_DSN": admin.render_as_string(hide_password=False),
            "LENSFLOW_PG_TEST_ALLOW_CREATE": ACK,
            "APP_ENV": "development",
            "WECHAT_AUTH_ENABLED": "false",
            "WECHAT_APP_SECRET": "",
            "WECHAT_AUTH_PEPPER": "",
            "SMS_ENABLED": "false",
            "NOTIFICATIONS_ENABLED": "false",
            "DB_TYPE": "postgresql",
            "DB_PG_HOST": owner["host"],
            "DB_PG_PORT": str(owner["port"]),
            "DB_PG_USER": owner["user"],
            "DB_PG_PASSWORD": owner["password"],
            "DB_PG_NAME": "postgres",
            "PYTHONPATH": os.pathsep.join(
                [
                    str(copy),
                    str(ROOT / ".cache/s1-pg-libs"),
                    str(ROOT / "scripts/staging"),
                ]
            ),
        }
    )
    if args.suite == "existing":
        cmd = [
            sys.executable,
            str(copy / "scripts/test_postgres.py"),
            "--require-postgres",
            "--",
            "-q",
            "--junitxml=" + str(out / "tests.xml"),
        ]
    else:
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            str(ROOT / "scripts/staging/tests"),
            "--confcutdir=" + str(ROOT / "scripts/staging/tests"),
            "-q",
            "--tb=short",
            "--junitxml=" + str(out / "tests.xml"),
        ]
    with (out / "tests.log").open("w", encoding="utf-8") as log:
        r = subprocess.run(cmd, cwd=copy, env=env, stdout=log, stderr=subprocess.STDOUT)
    result = {
        "suite": args.suite,
        "exit": r.returncode,
        "command": ["python", "isolated postgres launcher", args.suite],
        "realPostgres": True,
        "sourceCopy": str(copy.relative_to(ROOT)),
        "envFilesCopied": False,
        "databaseTarget": {
            "host": owner["host"],
            "port": owner["port"],
            "cluster": "new S1-owned PostgreSQL only",
        },
    }
    (out / "result.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result))
    return r.returncode


if __name__ == "__main__":
    raise SystemExit(main())
