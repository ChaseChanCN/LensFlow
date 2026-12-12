"""Actual Docker Compose merge, synthetic config, no containers or real secrets."""

import json
import secrets
import subprocess
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from scripts.m2_r2.build_release import PREFIX
from scripts.m2_r2.overlay import build

ROOT = Path(__file__).resolve().parents[2]


def main():
    sys.path.insert(0, str(ROOT / "backend"))
    now = datetime.now(UTC)
    delta = build({"sms_access_key_id": "synthetic-key", "sms_access_key_secret": "synthetic-secret",
                   "wechat_app_secret": "synthetic-secret" * 2}, "+8613800138000", "a"*64,
                  "m2r2-0123456789abcdef", now.isoformat(), (now+timedelta(hours=1)).isoformat(),
                  "s"*64, "w"*64)
    with tempfile.TemporaryDirectory(prefix="lensflow-m2r2-compose-") as temp:
        folder = Path(temp)
        env = folder / "synthetic.env"
        env.write_text("\n".join([
            "S1_NAMESPACE=lensflow_s1_0123456789abcdef", "S1_OWNER_MARKER=s1-owned:"+"c"*64,
            "S1_API_IMAGE=synthetic-api:local", "LENSFLOW_SOURCE_SHA256="+"a"*64,
            "S1_ADMIN_PASSWORD="+secrets.token_urlsafe(48),
            "S1_DB_PASSWORD="+secrets.token_urlsafe(48), "S1_JWT="+secrets.token_urlsafe(64),
            "S1_HTTP_PORT=47115",
        ]), encoding="utf-8")
        overlay = folder / "private-synthetic-overlay.json"
        overlay.write_text(json.dumps(delta), encoding="utf-8")
        args = ["compose", "--profile", "tools", "--env-file", str(env), "-f", str(ROOT/"deploy/staging-v2/compose.staging.yml"),
                "-f", str(ROOT/"artifacts/m2-r1/20261102-032802-454afae5932b/compose.m2-r1.override.json")]
        before = json.loads(subprocess.check_output(PREFIX + args + ["config", "--format", "json"]))
        after = json.loads(subprocess.check_output(PREFIX + args + ["-f", str(overlay), "config", "--format", "json"]))
        for name in ("db", "proxy", "migrate"):
            assert before["services"][name] == after["services"][name]
        for name in ("networks", "volumes"):
            assert before[name] == after[name]
        old, new = before["services"]["api"], after["services"]["api"]
        assert set(new["networks"]) == {"isolated", "edge"}
        for key in old:
            if key not in {"image", "environment", "networks", "command"}:
                assert old[key] == new[key], key
        from app.core.auth_staging import validate_auth_staging
        from app.core.config import Settings

        fields = {k.lower(): v for k, v in new["environment"].items()}
        config = Settings(_env_file=None, **fields)
        validate_auth_staging(config, new["environment"])
    report = {"status": "DOCKER_COMPOSE_API_ONLY_DELTA_VERIFIED", "containersStarted": 0,
              "realCredentialsUsed": False, "dbProxyMigrateUnchanged": True,
              "networksAndVolumesUnchanged": True, "apiAddedToExistingEdge": True,
              "temporaryFilesRemoved": not folder.exists()}
    target = ROOT / "docs/handoff/m2-r2-evidence/compose-merge.json"
    target.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
