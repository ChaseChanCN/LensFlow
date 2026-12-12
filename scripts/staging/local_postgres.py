"""Start only a newly initialized loopback PostgreSQL cluster, never an OS service."""

import json
import os
import secrets
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOME = ROOT / ".cache/s1/postgres"
BIN = Path(os.environ.get("S1_POSTGRES_BIN", "C:/Program Files/PostgreSQL/18/bin"))


def start():
    HOME.mkdir(parents=True, exist_ok=False)
    token = secrets.token_hex(16)
    password = secrets.token_hex(32)
    user = "s1_" + token
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    pw = HOME / "init-password"
    pw.write_text(password)
    env = os.environ.copy()
    env["PGPASSWORD"] = password
    commands = [
        [
            str(BIN / "initdb.exe"),
            "-D",
            str(HOME / "data"),
            "-U",
            user,
            "--pwfile=" + str(pw),
            "--auth-host=scram-sha-256",
            "--auth-local=scram-sha-256",
            "--encoding=UTF8",
            "--locale=C",
        ],
        [
            str(BIN / "pg_ctl.exe"),
            "start",
            "-D",
            str(HOME / "data"),
            "-l",
            str(HOME / "server.log"),
            "-o",
            f"-h 127.0.0.1 -p {port} -c max_connections=30 -c shared_buffers=32MB",
            "-w",
        ],
    ]
    records = []
    try:
        for cmd in commands:
            # Windows postgres inherits pipe handles; use regular files for pg_ctl.
            with (HOME / "launcher.log").open("a", encoding="utf-8") as log:
                r = subprocess.run(cmd, env=env, stdout=log, stderr=subprocess.STDOUT)
            records.append(
                {
                    "command": [Path(cmd[0]).name, *cmd[1:]],
                    "exit": r.returncode,
                    "log": ".cache/s1/postgres/launcher.log",
                }
            )
            if r.returncode:
                raise RuntimeError("Independent PostgreSQL initialization failed")
    finally:
        pw.unlink(missing_ok=True)
        evidence = ROOT / "docs/staging/evidence/local-postgres-start.json"
        evidence.write_text(json.dumps(records, indent=2))
    config = {
        "host": "127.0.0.1",
        "port": port,
        "user": user,
        "password": password,
        "database": "postgres",
        "marker": token,
        "data": str(HOME / "data"),
    }
    (HOME / "owner.json").write_text(json.dumps(config))
    print(
        json.dumps(
            {
                "host": config["host"],
                "port": port,
                "independentCluster": True,
                "dataUnderIgnoredCache": True,
                "credentialsPrinted": False,
            }
        )
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["restart"]:
        config = json.loads((HOME / "owner.json").read_text())
        assert Path(config["data"]).resolve() == (HOME / "data").resolve()
        assert config["user"] == "s1_" + config["marker"]
        with (HOME / "launcher-restart.log").open("a") as log:
            r = subprocess.run(
                [
                    str(BIN / "pg_ctl.exe"),
                    "start",
                    "-D",
                    config["data"],
                    "-l",
                    str(HOME / "server.log"),
                    "-o",
                    f"-h 127.0.0.1 -p {config['port']} -c max_connections=30 -c shared_buffers=32MB",  # noqa: E501 -- keep SQL/protocol literal intact
                    "-w",
                ],
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        print(
            json.dumps(
                {
                    "command": "pg_ctl start existing S1-owned cluster",
                    "exit": r.returncode,
                }
            )
        )
    else:
        start()
