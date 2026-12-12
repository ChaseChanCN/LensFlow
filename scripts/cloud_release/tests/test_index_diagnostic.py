"""No network: ensure diagnostic uses only fixed read-only schema projections."""

import importlib.util
import json

import pytest

from scripts.cloud_release import index_diagnostic as cli

spec = importlib.util.spec_from_file_location("readonly_index_diag_test", cli.REMOTE)
remote = importlib.util.module_from_spec(spec)
spec.loader.exec_module(remote)


@pytest.mark.parametrize("valid", [True, False])
def test_catalog_requires_expected_copy_owner_and_never_queries_business_rows(
    monkeypatch, valid
):
    params = {
        "role": "fixture_app",
        "source": "fixture_app",
        "restore": "lf_cr_restore_" + "a" * 16,
        "comment": "reviewed-owner",
        "dbCID": "own-db",
    }
    monkeypatch.setattr(remote, "PARAMS", params)

    def command(args):
        assert args[:5] == remote.DOCKER + ["exec", "own-db"]
        assert "-w" in args and "BEGIN READ ONLY;" in args[-1]
        assert "pg_index" in args[-1] and "FROM users" not in args[-1]
        return json.dumps(
            {
                "database": params["restore"],
                "role": params["role"],
                "owner": params["role"],
                "revision": "f2b4c6d8e090",
                "comment": "reviewed-owner" if valid else "someone-else",
                "indexes": [
                    {
                        "table_name": "fixture",
                        "name": "fixture_idx",
                        "definition": "CREATE INDEX fixture_idx ON fixture (id)",
                    }
                ],
            }
        )

    monkeypatch.setattr(remote, "command", command)
    if valid:
        assert ("fixture", "fixture_idx") in remote.catalog(params["restore"])
    else:
        with pytest.raises(RuntimeError, match="RESTORE_OWNERSHIP"):
            remote.catalog(params["restore"])


def test_bound_source_compiles_without_contacting_any_service(tmp_path, monkeypatch):
    origin = tmp_path / "plan.json"
    origin.write_text(
        json.dumps(
            {
                "remote": {
                    "pgPlan": {
                        "source_database": "fixture_app",
                        "restore_database": "lf_cr_restore_" + "a" * 16,
                        "app_role": "fixture_app",
                        "owner_marker": "b" * 32,
                    },
                    "hostGuard": {
                        "containerIDs": {"db": "own-db"},
                        "imageIDs": {"db": "sha256:" + "c" * 64},
                    },
                }
            }
        )
    )
    monkeypatch.setattr(cli, "ORIGIN", origin)
    code = cli.source("d" * 32)
    compile(code, "readonly-diag", "exec")
    assert "PREFLIGHT_NONCE=" in code and "remoteStateWrites" in code
    with pytest.raises(RuntimeError):
        cli.source("unbound")
