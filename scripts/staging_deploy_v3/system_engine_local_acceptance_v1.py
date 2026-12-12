"""Real local-only System Engine test, with an independently owned sentinel.

Starts no host services, never connects SSH, never builds/pulls/prunes. Existing
objects are protected by the adapter. Only this new sentinel is stopped here.
"""

import secrets
import shutil
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from scripts.staging_v2.build_release import Engine, host_memory, resource_gate
from scripts.staging_v2.common import ROOT, Refused, canonical, write_new

from . import system_engine_local_v1 as runtime
from .system_engine_adapter import selected

DOCKER = r"C:\Program Files\Docker\Docker\resources\bin\docker.exe"
ENDPOINT = "npipe:////./pipe/dockerDesktopLinuxEngine"
API = "sha256:8df4b957d20cfcc47ccd240c9fdeb958bcc3f10aeaf8ce9e14f7bac6a0f229d0"
PG = "sha256:f4610795587492cd4fb887c2dc3de301b813278bb6f616992061141b5f15ac36"
NGINX = "sha256:47928bf67eb62a1863cb08d9ecb52d3e704304ba614eaee17884204677702951"
SOURCE = "0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6"


def main():
    resource_gate(shutil.disk_usage(ROOT).free, host_memory()["available"])
    suffix = datetime.now(UTC).strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)
    relative = "artifacts/staging-deploy-v3/system-engine-real-" + suffix
    out = ROOT / relative
    out.mkdir(exist_ok=False)
    engine = Engine(DOCKER, ENDPOINT, out)
    engine.confirm_local_linux()
    # Verify the existing fixture image locally. No image download is permitted.
    if selected(engine, ["image", "inspect", NGINX], [".Id"])[0] != NGINX:
        raise Refused("LOCAL_SENTINEL_IMAGE_MISMATCH")
    sentinel_name = "lf-engine-qa-" + suffix
    marker = "qa-owned:" + secrets.token_hex(16)
    cid = None
    proof = {
        "remoteUsed": False,
        "output": relative,
        "status": "LOCAL_ACCEPTANCE_PARTIAL",
    }
    try:
        created = engine.run(
            [
                "run",
                "--pull",
                "never",
                "-d",
                "--name",
                sentinel_name,
                "--network",
                "none",
                "--read-only",
                "--user",
                "10001:10001",
                "--memory",
                "16m",
                "--memory-swap",
                "16m",
                "--cpus",
                "0.1",
                "--pids-limit",
                "16",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges:true",
                "--label",
                "lensflow.local.qa=" + marker,
                "--entrypoint",
                "/bin/sleep",
                NGINX,
                "1800",
            ],
            timeout=45,
        )
        if created.returncode:
            raise Refused("LOCAL_SENTINEL_START_FAILED")
        cid = created.stdout.decode().strip()
        fields = [
            ".Id",
            ".State.Status",
            ".Image",
            '(index .Config.Labels "lensflow.local.qa")',
        ]
        before = selected(engine, ["inspect", cid], fields)
        if before != [cid, "running", NGINX, marker]:
            raise Refused("LOCAL_SENTINEL_IDENTITY_FAILED")
        private = ".agentwork/staging-deploy-v3/system-engine-real-" + suffix
        args = SimpleNamespace(
            private_dir=private,
            port=None,
            image=API,
            source=SOURCE,
            postgres_image=PG,
            nginx_image=NGINX,
            expires_at=(datetime.now(UTC) + timedelta(hours=3)).isoformat(),
        )
        scope = runtime.prepare(args)
        args.docker, args.endpoint, args.output = (
            DOCKER,
            ENDPOINT,
            relative + "/runtime",
        )
        args.allow_synthetic_delivery, args.keep_running = True, False
        result = runtime.execute(args)
        after = selected(engine, ["inspect", cid], fields)
        proof.update(
            namespace=scope["namespace"],
            sentinelId=cid,
            unrelatedSentinelUnchanged=before == after,
            runtimeStatus=result["status"],
            runtimeCleanup=result.get("cleanup"),
            protectedResourcesPreserved=result.get(
                "protectedResourcesPreserved", False
            ),
        )
        if (
            result["status"] != "VERIFIED_LOCAL_SYSTEM_ENGINE_POSTGRES_V3_E2E"
            or before != after
        ):
            raise Refused(
                result.get("reason", "REAL_LOCAL_WORKFLOW_OR_SENTINEL_FAILED")
            )
        if result.get("cleanup", {}).get("volumesDeleted") is not False:
            raise Refused("REAL_LOCAL_SCOPED_STOP_REQUIRED")
        if result["systemEngineChecks"][-1]["stage"] != "after-scoped-stop":
            raise Refused("REAL_LOCAL_FINAL_BASELINE_CHECK_REQUIRED")
        proof["status"] = "VERIFIED_REAL_LOCAL_SYSTEM_ENGINE_ADAPTER_E2E"
    except Exception as exc:  # noqa: BLE001 -- no raw Docker/HTTP diagnostics in public evidence
        proof["reason"] = (
            str(exc)
            if isinstance(exc, Refused)
            else "LOCAL_ACCEPTANCE_OPERATION_FAILED"
        )
    finally:
        if cid:
            checked = selected(
                engine,
                ["inspect", cid],
                [".Id", '(index .Config.Labels "lensflow.local.qa")'],
            )
            if (
                checked != [cid, marker]
                or engine.run(["stop", "--time", "5", cid], timeout=15).returncode
            ):
                proof["sentinelStop"] = "NOT_VERIFIED"
            else:
                proof["sentinelStop"] = (
                    "VERIFIED_EXACT_OWN_QA_CONTAINER_STOPPED_RETAINED"
                )
        write_new(
            out / "commands.json",
            {"commands": engine.records, "secretsPersisted": False},
        )
        write_new(out / "result.json", proof)
    print(canonical(proof).decode(), end="")
    return (
        0 if proof["status"] == "VERIFIED_REAL_LOCAL_SYSTEM_ENGINE_ADAPTER_E2E" else 2
    )


if __name__ == "__main__":
    raise SystemExit(main())
