import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "staging.py"
spec = importlib.util.spec_from_file_location("s1operator", SCRIPT)
operator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(operator)


class Guards(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(
            dir=SCRIPT.parents[2] / ".cache", prefix="s1-guard-"
        )
        self.root = Path(self.temp.name)
        for folder in [
            "backend/app",
            "backend/alembic",
            "backend/tests",
            "backend/scripts",
            "deploy/staging",
            "scripts/staging",
        ]:
            (self.root / folder).mkdir(parents=True)
        for file in [
            "backend/alembic.ini",
            "backend/pyproject.toml",
            "backend/app/main.py",
        ]:
            (self.root / file).write_text("synthetic fixture")
        self.patches = [
            patch.object(operator, "ROOT", self.root),
            patch.object(operator, "DEPLOY", self.root / "deploy/staging"),
            patch.object(operator, "RUNTIME", self.root / "deploy/staging/.runtime"),
            patch.dict(os.environ, {}, clear=True),
        ]
        for p in self.patches:
            p.start()
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            operator.init_runtime()
        self.public = json.loads(stream.getvalue())
        self.ns = self.public["namespace"]
        self.folder = operator.RUNTIME / self.ns
        self.original = (self.folder / "env").read_text()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.temp.cleanup()

    def modify(self, key, value):
        entries = dict(line.split("=", 1) for line in self.original.splitlines())
        entries[key] = value
        (self.folder / "env").write_text(
            "".join(k + "=" + v + "\n" for k, v in entries.items())
        )

    def test_safe_generated_runtime_and_no_secret_output(self):
        _, env = operator.preflight(self.ns)
        for key in ["S1_JWT", "S1_DB_PASSWORD", "S1_ADMIN_PASSWORD"]:
            self.assertNotIn(env[key], json.dumps(self.public))

    def test_production_namespace_rejected(self):
        with self.assertRaises(operator.Refused):
            operator.preflight("production")

    def test_changed_owner_marker_refused(self):
        self.modify("S1_OWNER_MARKER", "s1-owned:" + "1" * 64)
        with self.assertRaises(operator.Refused):
            operator.preflight(self.ns)

    def test_development_database_refused(self):
        self.modify("S1_DB_NAME", "lensflow")
        with self.assertRaises(operator.Refused):
            operator.preflight(self.ns)

    def test_wrong_database_role_refused(self):
        self.modify("S1_DB_USER", "postgres")
        with self.assertRaises(operator.Refused):
            operator.preflight(self.ns)

    def test_weak_secret_refused(self):
        self.modify("S1_JWT", "changeme")
        with self.assertRaises(operator.Refused):
            operator.preflight(self.ns)

    def test_shared_secrets_refused(self):
        env = dict(line.split("=", 1) for line in self.original.splitlines())
        self.modify("S1_DB_PASSWORD", env["S1_ADMIN_PASSWORD"])
        with self.assertRaises(operator.Refused):
            operator.preflight(self.ns)

    def test_source_drift_refused(self):
        (self.root / "backend/app/main.py").write_text("modified")
        with self.assertRaises(operator.Refused):
            operator.preflight(self.ns)

    def test_context_drift_refused(self):
        (self.folder / "context/backend/app/main.py").write_text("injected")
        with self.assertRaises(operator.Refused):
            operator.preflight(self.ns)

    def test_foreign_build_context_refused(self):
        self.modify("S1_BUILD_CONTEXT", "/etc")
        with self.assertRaises(operator.Refused):
            operator.preflight(self.ns)

    def test_privileged_port_refused(self):
        self.modify("S1_HTTP_PORT", "80")
        with self.assertRaises(operator.Refused):
            operator.preflight(self.ns)

    def test_caller_production_environment_refused(self):
        with patch.dict(os.environ, {"APP_ENV": "production"}):
            with self.assertRaises(operator.Refused):
                operator.preflight(self.ns)

    def test_compose_override_refused(self):
        with patch.dict(os.environ, {"COMPOSE_FILE": "production.yml"}):
            with self.assertRaises(operator.Refused):
                operator.preflight(self.ns)

    def test_foreign_docker_resource_label_refused(self):
        _, env = operator.preflight(self.ns)

        class R:
            stdout = "existing"

        class Inspected:
            stdout = json.dumps(
                [{"Config": {"Labels": {"lensflow.s1.owner": "foreign"}}}]
            )

        with patch.object(operator.subprocess, "run", side_effect=[R(), Inspected()]):
            with self.assertRaises(operator.Refused):
                operator.resource_guard(self.ns, env)

    def test_actual_compose_mounts_and_isolation(self):
        import yaml

        spec = yaml.safe_load(
            (SCRIPT.parents[2] / "deploy/staging/compose.staging.yml").read_text()
        )
        self.assertTrue(spec["networks"]["isolated"]["internal"])
        self.assertEqual(spec["services"]["api"]["networks"], ["isolated"])
        self.assertEqual(spec["services"]["db"]["networks"], ["isolated"])
        self.assertEqual(
            set(spec["services"]["proxy"]["networks"]), {"isolated", "edge"}
        )
        self.assertNotIn("ports", spec["services"]["db"])
        self.assertEqual(
            spec["services"]["proxy"]["labels"]["lensflow.s1.source"],
            "${S1_SOURCE_SHA:?}",
        )
        self.assertIn(
            "thumbnail_cache:/srv/lensflow/media.lensflow-cache",
            spec["services"]["api"]["volumes"],
        )
        for key in ["api", "proxy"]:
            service = spec["services"][key]
            self.assertTrue(service["read_only"])
            self.assertEqual(service["cap_drop"], ["ALL"])
            self.assertTrue(
                all(m.startswith("/") and ":" in m for m in service["tmpfs"])
            )
            self.assertNotIn("container_name", service)

    def test_source_refresh_keeps_credentials_and_old_context(self):
        _, before = operator.preflight(self.ns)
        (self.root / "backend/app/main.py").write_text("new reviewed source")
        with patch.object(operator, "resource_guard"):
            change = operator.refresh_source(self.ns)
        _, after = operator.preflight(self.ns)
        self.assertEqual(change["status"], "STAGED_SOURCE_ONLY")
        for key in [
            "S1_JWT",
            "S1_DB_PASSWORD",
            "S1_OWNER_MARKER",
            "S1_DB_NAME",
            "S1_HTTP_PORT",
        ]:
            self.assertEqual(before[key], after[key])
        self.assertTrue((self.folder / "context").is_dir())
        self.assertNotEqual(before["S1_SOURCE_SHA"], after["S1_SOURCE_SHA"])

    def test_readonly_nginx_has_no_implicit_writable_temp_paths(self):
        config = (SCRIPT.parents[2] / "deploy/staging/nginx.conf").read_text()
        for directive in [
            "client_body_temp_path",
            "proxy_temp_path",
            "fastcgi_temp_path",
            "uwsgi_temp_path",
            "scgi_temp_path",
        ]:
            self.assertIn(directive + " /tmp/", config)
        self.assertIn("error_log /dev/null crit;", config)
        self.assertIn("proxy_hide_header X-Content-Type-Options;", config)

    def test_private_env_and_key_files_never_enter_build_context(self):
        before = operator.source_sha()
        private = self.root / "deploy/staging/.env.staging"
        private.write_text("SYNTHETIC_SECRET_SENTINEL")
        key = self.root / "backend/app/unused-test.pfx"
        key.write_bytes(b"SYNTHETIC_PRIVATE_KEY_SENTINEL")
        target = self.folder / "private-file-check"
        operator.copy_context(target)
        self.assertFalse((target / "deploy/staging/.env.staging").exists())
        self.assertFalse((target / "backend/app/unused-test.pfx").exists())
        self.assertEqual(before, operator.source_sha())


if __name__ == "__main__":
    unittest.main()
