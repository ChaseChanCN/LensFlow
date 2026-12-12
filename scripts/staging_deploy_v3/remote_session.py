"""Sealed native-SSH upload/watch sessions. prepare is strictly local.

execute requires a new human H approval, a pinned exact plan, an interactive
Windows console and a create-only budget. It never reads the SSH password.
"""

import argparse
import hashlib
import io
import json
import os
import queue
import re
import secrets
import shlex
import socket
import struct
import subprocess
import sys
import tarfile
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

from scripts.staging_v2.build_manifest import manifest
from scripts.staging_v2.common import (
    ROOT,
    Refused,
    canonical,
    file_sha,
    load,
    path_under,
    public_bytes,
    write_new,
)

from . import native_preflight, policy
from .policy import validate_environment

PLAN_ID = "remote-deploy-02"
OUT = ROOT / "docs/staging-deploy-v3/evidence" / PLAN_ID
PRIVATE = ROOT / ".agentwork/staging-deploy-v3" / PLAN_ID
SCOPE_DOC = ROOT / "docs/staging-deploy-v3/24-remote-deployment-approval-02.md"
SSH = Path(r"C:\Windows\System32\OpenSSH\ssh.exe")
HOST = "8.138.5.87"
FINGERPRINT = "SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw"
SOURCE = "0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6"
CANDIDATE = ROOT / "artifacts/staging-deploy-v3/release-candidate-01"
FRAME = "LENSFLOW_V3_FRAME "
FORMAT = "LENSFLOW_V3_REMOTE_SESSION_V1"
OPERATIONS = tuple(
    f"scripts/staging_deploy_v3/{name}.py"
    for name in [
        "__init__",
        "remote_guard",
        "remote_runtime",
        "daemon_launcher",
        "business_driver",
        "business",
    ]
) + tuple(
    f"scripts/staging_v2/{name}.py"
    for name in [
        "__init__",
        "common",
        "image_archive",
        "build_manifest",
        "smoke_test",
        "run_bounded_e2e",
    ]
)

# The command contains no program, secret, path supplied by a user, or shell
# expansion. The sealed source and scope follow as bounded stdin frames.
BOOTSTRAP = """import sys,json
def read_exact(n):
 if not 0<n<=262144:raise ValueError('FRAME_SIZE')
 data=bytearray()
 while len(data)<n:
  part=sys.stdin.buffer.read(n-len(data))
  if not part:raise EOFError('FRAME_TRUNCATED')
  data.extend(part)
 return bytes(data)
def framed():
 return read_exact(int.from_bytes(read_exact(4),'big'))
source=framed();scope=json.loads(framed());namespace={}
if sys.version_info<(3,11):
 print('LENSFLOW_V3_FRAME '+json.dumps({'nonce':scope['nonce'],'kind':'result','value':{'status':'PYTHON_3_11_REQUIRED'}}),flush=True)
 raise SystemExit(2)
exec(compile(source,'<sealed-lensflow-v3>','exec'),namespace)
namespace['entry'](scope,sys.stdin.buffer)
"""


def output(name):
    if not re.fullmatch(r"[a-z][a-z0-9.-]*\.(json|tar|txt|known_hosts)", name):
        raise Refused("FIXED_SESSION_OUTPUT_REQUIRED")
    path_under(ROOT, OUT.relative_to(ROOT).as_posix())
    return path_under(OUT, name)


def launchers():
    return [
        ROOT / "scripts/staging_deploy_v3/run-approved-deploy-02.cmd",
        ROOT / "scripts/staging_deploy_v3/run-approved-watch-02.cmd",
    ]


def program():
    modules = {}
    for name in ["remote_guard", "remote_runtime"]:
        path = path_under(ROOT, f"scripts/staging_deploy_v3/{name}.py")
        text = path.read_text(encoding="utf-8")
        compile(text, str(path), "exec")
        modules[name] = text
    prefix = "MODULES=" + repr(modules) + "\n"
    entry = """
def entry(scope,stream):
 import json,sys,types
 nonce=scope['nonce']
 def emit(kind,value):
  if kind not in ['public','ready','private','result']:raise ValueError('FRAME_KIND')
  envelope={'nonce':nonce,'kind':kind,'value':value}
  print('LENSFLOW_V3_FRAME '+json.dumps(envelope,sort_keys=True,separators=(',',':'),allow_nan=False),flush=True)
 try:
  for name in ['remote_guard','remote_runtime']:
   module=types.ModuleType(name);sys.modules[name]=module
   module.__file__=scope['guardScope']['root']+'/tools/scripts/staging_deploy_v3/'+name+'.py'
   exec(compile(MODULES[name],'<sealed-'+name+'>','exec'),module.__dict__)
  sys.modules['remote_runtime'].main(scope,stream,emit)
 except BaseException as exc:
  emit('result',{'status':'REMOTE_FIXED_PROGRAM_FAILED','errorType':type(exc).__name__})
"""
    data = (prefix + entry).encode("utf-8")
    if len(data) > 262144:
        raise Refused("SEALED_REMOTE_SOURCE_BUDGET")
    return data


def make_operations(path):
    records = []
    with (
        path.open("xb") as stream,
        tarfile.open(fileobj=stream, mode="w", format=tarfile.USTAR_FORMAT) as archive,
    ):
        for relative in OPERATIONS:
            source = path_under(ROOT, relative)
            data = source.read_bytes()
            if len(data) > 262144:
                raise Refused("OPERATOR_SOURCE_BUDGET")
            public_bytes(data)
            compile(data, relative, "exec")
            mode = 0o755 if relative.endswith("daemon_launcher.py") else 0o644
            info = tarfile.TarInfo(relative)
            info.size, info.mode, info.mtime = len(data), mode, 0
            archive.addfile(info, io.BytesIO(data))
            records.append(
                {
                    "path": relative,
                    "bytes": len(data),
                    "mode": mode,
                    "sha256": hashlib.sha256(data).hexdigest(),
                }
            )
    return {"bytes": path.stat().st_size, "sha256": file_sha(path), "files": records}


def prepare():
    if os.name != "nt" or not SSH.is_file():
        raise Refused("NATIVE_WINDOWS_CLIENT_REQUIRED")
    if OUT.exists() or PRIVATE.exists():
        raise Refused("CREATE_ONLY_REMOTE_PLAN_EXISTS")
    path_under(ROOT, PRIVATE.relative_to(ROOT).as_posix())
    if manifest()["sourceSHA256"] != SOURCE:
        raise Refused("FROZEN_PRODUCT_SOURCE_CHANGED")
    bundle = load(CANDIDATE / "bundle-identity.json")
    candidate = CANDIDATE / "lensflow-staging-v3-candidate.tar"
    expected = bundle["bundle"]
    if (
        bundle.get("sourceSHA256") != SOURCE
        or bundle.get("remoteDeploymentApproved") is not False
        or candidate.is_symlink()
        or candidate.stat().st_size != expected["archiveBytes"]
        or file_sha(candidate) != expected["archiveSHA256"]
    ):
        raise Refused("SEALED_CANDIDATE_REQUIRED")
    source = program()
    for item in launchers():
        if not item.is_file() or item.is_symlink():
            raise Refused("REVIEWED_NATIVE_LAUNCHERS_REQUIRED")
    trust = Path(os.environ["USERPROFILE"]) / ".ssh/known_hosts"
    if trust.is_symlink() or not trust.is_file():
        raise Refused("EXISTING_PUBLIC_HOST_TRUST_REQUIRED")
    known = subprocess.run(
        [str(native_preflight.KEYGEN), "-F", HOST, "-f", str(trust)],
        capture_output=True,
        timeout=10,
        check=False,
    )
    keys = set()
    for line in known.stdout.decode(errors="replace").splitlines():
        parts = line.split()
        if (
            len(parts) >= 3
            and parts[1] == "ssh-ed25519"
            and native_preflight.fingerprint(parts[2]) == FINGERPRINT
        ):
            keys.add(parts[2])
    if len(keys) != 1:
        raise Refused("EXACT_KNOWN_PUBLIC_ED25519_REQUIRED")
    OUT.mkdir(parents=True)
    PRIVATE.mkdir(parents=True)
    pin = output("approved.known_hosts")
    with pin.open("x", encoding="ascii") as stream:
        stream.write(f"{HOST} ssh-ed25519 {next(iter(keys))}\n")
    operations = make_operations(output("operations.tar"))
    suffix = secrets.token_hex(8)
    candidate_manifest = load(CANDIDATE / "MANIFEST.json")
    scope = {
        "format": "LENSFLOW_REMOTE_DEPLOYMENT_SCOPE_V3",
        "guardScope": {
            "namespace": "lensflow_s1_" + suffix,
            "owner": "s1-owned:" + secrets.token_hex(32),
            "root": "/opt/lensflow-staging-v3",
            "loopbackPort": 47115,
            "subnets": ["172.30.240.0/28", "172.30.240.16/28"],
        },
        "unitName": f"lensflow-v3-{suffix}.service",
        "sliceName": f"lensflowv3{suffix}.slice",
        "sourceSHA256": SOURCE,
        "candidate": {
            "bytes": expected["archiveBytes"],
            "sha256": expected["archiveSHA256"],
        },
        "candidateManifestSHA256": bundle["candidateManifestSHA256"],
        "operations": operations,
        "images": candidate_manifest["images"],
        "allowSyntheticDelivery": True,
        "businessContract": {
            "allowSyntheticDelivery": True,
            "maxOrders": 3,
            "maxOriginalPhotos": 3,
            "photoWidth": 640,
            "photoHeight": 360,
        },
    }
    from .remote_guard import validate_scope

    validate_scope(scope["guardScope"])
    plan = {
        "format": FORMAT + "_PLAN",
        "status": "PREPARED_NOT_AUTHORIZED",
        "preparedAtUTC": datetime.now(UTC).isoformat(),
        "host": HOST,
        "user": "root",
        "port": 22,
        "fingerprint": FINGERPRINT,
        "scope": scope,
        "sourceSHA256": SOURCE,
        "programSHA256": hashlib.sha256(source).hexdigest(),
        "bootstrapSHA256": hashlib.sha256(BOOTSTRAP.encode()).hexdigest(),
        "wrapperSHA256": file_sha(Path(__file__)),
        "argumentHelperSHA256": file_sha(Path(native_preflight.__file__)),
        "clientSHA256": file_sha(SSH),
        "policySHA256": file_sha(Path(policy.__file__)),
        "pythonExecutableSHA256": file_sha(Path(sys.executable)),
        "pinSHA256": file_sha(pin),
        "trustFileSHA256": file_sha(trust),
        "launcherSHA256": {x.name: file_sha(x) for x in launchers()},
        "maxConnections": 2,
        "passwordPromptsPerConnection": 1,
        "deployTimeoutSeconds": 1800,
        "watchTimeoutSeconds": 3600,
        "localForwardPort": 18000,
    }
    write_new(output("plan-draft.json"), plan)
    return plan


def seal_plan():
    """Bind the complete human-review document after prepare and before approval."""
    plan = load(output("plan-draft.json"))
    if output("plan.json").exists() or not SCOPE_DOC.is_file():
        raise Refused("CREATE_ONLY_PLAN_AND_SCOPE_DOCUMENT_REQUIRED")
    verify_plan_sources(plan)
    plan["scopeDocumentSHA256"] = file_sha(SCOPE_DOC)
    write_new(output("plan.json"), plan)
    return {
        "status": "SEALED_NOT_AUTHORIZED",
        "planSHA256": file_sha(output("plan.json")),
    }


def verify_plan_sources(plan):
    checks = {
        "host": HOST,
        "user": "root",
        "port": 22,
        "fingerprint": FINGERPRINT,
        "format": FORMAT + "_PLAN",
        "sourceSHA256": SOURCE,
        "wrapperSHA256": file_sha(Path(__file__)),
        "argumentHelperSHA256": file_sha(Path(native_preflight.__file__)),
        "programSHA256": hashlib.sha256(program()).hexdigest(),
        "bootstrapSHA256": hashlib.sha256(BOOTSTRAP.encode()).hexdigest(),
        "clientSHA256": file_sha(SSH),
        "policySHA256": file_sha(Path(policy.__file__)),
        "pythonExecutableSHA256": file_sha(Path(sys.executable)),
        "maxConnections": 2,
        "passwordPromptsPerConnection": 1,
        "deployTimeoutSeconds": 1800,
        "watchTimeoutSeconds": 3600,
        "localForwardPort": 18000,
        "launcherSHA256": {x.name: file_sha(x) for x in launchers()},
        "pinSHA256": file_sha(output("approved.known_hosts")),
        "trustFileSHA256": file_sha(
            Path(os.environ["USERPROFILE"]) / ".ssh/known_hosts"
        ),
    }
    if any(plan.get(k) != v for k, v in checks.items()):
        raise Refused("SEALED_NATIVE_SOURCE_CLIENT_OR_SCOPE_CHANGED")
    validate_plan_scope(plan["scope"])
    if manifest()["sourceSHA256"] != SOURCE:
        raise Refused("FROZEN_PRODUCT_SOURCE_CHANGED")
    if file_sha(output("operations.tar")) != plan["scope"]["operations"]["sha256"]:
        raise Refused("SEALED_OPERATIONS_CHANGED")
    for row in plan["scope"]["operations"]["files"]:
        path = path_under(ROOT, row["path"])
        if path.stat().st_size != row["bytes"] or file_sha(path) != row["sha256"]:
            raise Refused("SEALED_OPERATOR_SOURCE_CHANGED")
    archive = CANDIDATE / "lensflow-staging-v3-candidate.tar"
    if (
        archive.stat().st_size != plan["scope"]["candidate"]["bytes"]
        or file_sha(archive) != plan["scope"]["candidate"]["sha256"]
    ):
        raise Refused("SEALED_RELEASE_CANDIDATE_CHANGED")


def validate_plan_scope(scope):
    from .remote_guard import validate_scope

    fields = {
        "format",
        "guardScope",
        "unitName",
        "sliceName",
        "sourceSHA256",
        "candidate",
        "candidateManifestSHA256",
        "operations",
        "images",
        "allowSyntheticDelivery",
        "businessContract",
    }
    if not isinstance(scope, dict) or set(scope) != fields:
        raise Refused("EXACT_SCOPED_DEPLOYMENT_FIELDS_REQUIRED")
    validate_scope(scope["guardScope"])
    guard = scope["guardScope"]
    suffix = guard["namespace"].removeprefix("lensflow_s1_")
    if (
        scope["format"] != "LENSFLOW_REMOTE_DEPLOYMENT_SCOPE_V3"
        or scope["sourceSHA256"] != SOURCE
        or scope["unitName"] != f"lensflow-v3-{suffix}.service"
        or scope["sliceName"] != f"lensflowv3{suffix}.slice"
        or scope["allowSyntheticDelivery"] is not True
        or guard["subnets"] != ["172.30.240.0/28", "172.30.240.16/28"]
    ):
        raise Refused("EXACT_OWNED_NAMESPACE_UNIT_NETWORK_SCOPE_REQUIRED")
    business = scope["businessContract"]
    expected_business = {
        "allowSyntheticDelivery": True,
        "maxOrders": 3,
        "maxOriginalPhotos": 3,
        "photoWidth": 640,
        "photoHeight": 360,
    }
    if (
        not isinstance(business, dict)
        or set(business) != set(expected_business)
        or business.get("allowSyntheticDelivery") is not True
        or any(
            type(business.get(k)) is not int or business[k] != v
            for k, v in expected_business.items()
            if k != "allowSyntheticDelivery"
        )
    ):
        raise Refused("EXACT_SYNTHETIC_BUSINESS_CONTRACT_REQUIRED")
    bundle = load(CANDIDATE / "bundle-identity.json")
    candidate_manifest = load(CANDIDATE / "MANIFEST.json")
    if (
        scope["candidate"]
        != {
            "bytes": bundle["bundle"]["archiveBytes"],
            "sha256": bundle["bundle"]["archiveSHA256"],
        }
        or scope["candidateManifestSHA256"] != bundle["candidateManifestSHA256"]
        or scope["images"] != candidate_manifest["images"]
    ):
        raise Refused("CANDIDATE_IMAGE_PROOFS_CHANGED")
    ops = scope["operations"]
    if (
        not isinstance(ops, dict)
        or set(ops) != {"bytes", "sha256", "files"}
        or type(ops["bytes"]) is not int
        or not 0 < ops["bytes"] <= 2 * 1024**2
        or not re.fullmatch(r"[0-9a-f]{64}", ops["sha256"])
    ):
        raise Refused("BOUNDED_OPERATOR_ARCHIVE_REQUIRED")
    if (
        not isinstance(ops["files"], list)
        or len(ops["files"]) != len(OPERATIONS)
        or {row.get("path") for row in ops["files"]} != set(OPERATIONS)
    ):
        raise Refused("EXACT_OPERATOR_FILE_SET_REQUIRED")
    for row in ops["files"]:
        expected_mode = 0o755 if row["path"].endswith("daemon_launcher.py") else 0o644
        if (
            set(row) != {"path", "bytes", "sha256", "mode"}
            or type(row["bytes"]) is not int
            or not 0 <= row["bytes"] <= 262144
            or type(row["mode"]) is not int
            or row["mode"] != expected_mode
            or not isinstance(row["sha256"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"])
        ):
            raise Refused("OPERATOR_FILE_IDENTITY_REQUIRED")


def authorize(grant, reference, mode, now=None):
    if mode not in {"deploy", "watch"}:
        raise Refused("FIXED_REMOTE_MODE_REQUIRED")
    fields = {
        "format",
        "humanReference",
        "issuedAtUTC",
        "expiresAtUTC",
        "planSHA256",
        "remoteDeploymentApproved",
        "maxConnections",
        "deployConnections",
        "watchConnections",
        "passwordPromptsPerConnection",
        "postgresqlOnly",
        "mysqlWrites",
        "otherProjectWrites",
    }
    if not isinstance(grant, dict) or set(grant) != fields:
        raise Refused("EXACT_NEW_H_GRANT_REQUIRED")
    if (
        not isinstance(reference, str)
        or not re.fullmatch(r"[A-Za-z0-9:/_.-]{10,256}", reference)
        or reference != grant.get("humanReference")
    ):
        raise Refused("CURRENT_H_HUMAN_REPLY_REQUIRED")
    fixed = {
        "format": FORMAT + "_GRANT",
        "remoteDeploymentApproved": True,
        "postgresqlOnly": True,
        "mysqlWrites": False,
        "otherProjectWrites": False,
    }
    if any(
        grant.get(k) is not v if isinstance(v, bool) else grant.get(k) != v
        for k, v in fixed.items()
    ):
        raise Refused("ONLY_EXACT_ISOLATED_PG_SCOPE_ALLOWED")
    for key, value in {
        "maxConnections": 2,
        "deployConnections": 1,
        "watchConnections": 1,
        "passwordPromptsPerConnection": 1,
    }.items():
        if type(grant.get(key)) is not int or grant[key] != value:
            raise Refused("TWO_STAGE_ONE_CONNECTION_BUDGET_REQUIRED")
    try:
        current = now or datetime.now(UTC)
        issued = datetime.fromisoformat(grant["issuedAtUTC"])
        expires = datetime.fromisoformat(grant["expiresAtUTC"])
        if (
            issued.utcoffset().total_seconds() != 0
            or expires.utcoffset().total_seconds() != 0
            or not issued <= current < expires
            or not 120 <= (expires - current).total_seconds() <= 4 * 3600
            or not 0 < (expires - issued).total_seconds() <= 4 * 3600
        ):
            raise ValueError()
    except (TypeError, ValueError, AttributeError, KeyError):
        raise Refused("ABSOLUTE_UTC_FOUR_HOUR_H_WINDOW_REQUIRED") from None
    if file_sha(output("plan.json")) != grant["planSHA256"]:
        raise Refused("APPROVED_PLAN_CHANGED")
    plan = load(output("plan.json"))
    verify_plan_sources(plan)
    if issued < datetime.fromisoformat(plan["preparedAtUTC"]) or file_sha(
        SCOPE_DOC
    ) != plan.get("scopeDocumentSHA256"):
        raise Refused("APPROVAL_MUST_FOLLOW_SEALED_REVIEWABLE_SCOPE")
    if output(mode + "-start.json").exists() or output(mode + "-result.json").exists():
        raise Refused("THIS_CONNECTION_BUDGET_ALREADY_CONSUMED")
    if mode == "watch":
        previous = load(output("deploy-result.json"))
        if (
            previous.get("status") != "VERIFIED_NATIVE_DEPLOYMENT_SESSION"
            or not PRIVATE.joinpath("runtime-private.json").is_file()
        ):
            raise Refused("SUCCESSFUL_DEPLOYMENT_REQUIRED_BEFORE_TUNNEL")
        private_payload(
            load(PRIVATE / "runtime-private.json"), plan, grant["expiresAtUTC"]
        )
    return plan


def arguments(plan, nonce, mode):
    args = native_preflight.native_arguments(output("approved.known_hosts"), nonce)
    args[0] = str(SSH)
    args[-1] = "/usr/bin/python3 -u -c " + shlex.quote(BOOTSTRAP)
    if mode == "watch":
        args[args.index("ClearAllForwardings=yes")] = "ClearAllForwardings=no"
        args[-2:-2] = [
            "-o",
            "ExitOnForwardFailure=yes",
            "-o",
            "GatewayPorts=no",
            "-L",
            f"127.0.0.1:{plan['localForwardPort']}:127.0.0.1:47115",
        ]
    return args


def private_payload(value, plan, expires):
    if not isinstance(value, dict) or set(value) != {"environment", "accounts"}:
        raise Refused("EXACT_PRIVATE_ACCOUNT_FRAME_REQUIRED")
    env, accounts = value["environment"], value["accounts"]
    validate_environment(env)
    guard = plan["scope"]["guardScope"]
    if (
        env["S1_NAMESPACE"] != guard["namespace"]
        or env["S1_OWNER_MARKER"] != guard["owner"]
        or env["S1_HTTP_PORT"] != "47115"
        or env["LENSFLOW_SOURCE_SHA256"] != SOURCE
        or env["S1_SYNTHETIC_EXPIRES_AT"] != expires
    ):
        raise Refused("PRIVATE_FRAME_SCOPE_MISMATCH")
    roles = {
        "photographer": "photographer",
        "client": "client",
        "other-photographer": "photographer",
        "other-client": "client",
    }
    if not isinstance(accounts, dict) or set(accounts) != set(roles):
        raise Refused("EXACT_FOUR_SYNTHETIC_ACCOUNTS_REQUIRED")
    for key, role in roles.items():
        row = accounts[key]
        if (
            not isinstance(row, dict)
            or set(row) != {"email", "role", "password"}
            or row["email"] != f"{key}.{guard['namespace']}@example.com"
            or row["role"] != role
            or not isinstance(row["password"], str)
            or not re.fullmatch(r"[0-9a-f]{32,128}", row["password"])
        ):
            raise Refused("SYNTHETIC_ACCOUNT_IDENTITY_MISMATCH")
    return value


def credential_strings(value):
    """Collect private strings even from a rejected/duplicate private envelope."""
    result = set()
    if not isinstance(value, dict):
        return result
    environment, accounts = value.get("environment"), value.get("accounts")
    if isinstance(environment, dict):
        for key in ("S1_DB_PASSWORD", "S1_ADMIN_PASSWORD", "S1_JWT"):
            secret = environment.get(key)
            if isinstance(secret, str) and len(secret) >= 16:
                result.add(secret)
    if isinstance(accounts, dict):
        for row in accounts.values():
            secret = row.get("password") if isinstance(row, dict) else None
            if isinstance(secret, str) and len(secret) >= 16:
                result.add(secret)
    return result


def frame(line, nonce):
    if len(line) > 262144 or not line.startswith(FRAME):
        raise Refused("FIXED_BOUNDED_REMOTE_FRAME_REQUIRED")

    def unique(pairs):
        result = {}
        for key, item in pairs:
            if key in result:
                raise Refused("DUPLICATE_REMOTE_FRAME_KEY")
            result[key] = item
        return result

    try:
        value = json.loads(
            line[len(FRAME) :],
            object_pairs_hook=unique,
            parse_constant=lambda _: (_ for _ in ()).throw(Refused("NONFINITE_FRAME")),
        )
    except ValueError:
        raise Refused("REMOTE_FRAME_JSON_INVALID") from None
    if (
        not isinstance(value, dict)
        or set(value) != {"nonce", "kind", "value"}
        or value["nonce"] != nonce
        or value["kind"] not in {"ready", "public", "private", "result"}
        or not isinstance(value["value"], dict)
    ):
        raise Refused("REMOTE_FRAME_SCOPE_OR_KIND_MISMATCH")
    return value


def execute(grant, reference, mode):
    plan = authorize(grant, reference, mode)
    if os.name != "nt" or not os.isatty(0):
        raise Refused("MANUAL_NATIVE_WINDOWS_CONSOLE_REQUIRED")
    if mode == "watch":
        with socket.socket() as check:
            check.bind(("127.0.0.1", plan["localForwardPort"]))
    nonce = secrets.token_hex(16)
    duration = min(
        plan[mode + "TimeoutSeconds"],
        int(
            (
                datetime.fromisoformat(grant["expiresAtUTC"]) - datetime.now(UTC)
            ).total_seconds()
        )
        - 10,
    )
    scope = {
        **plan["scope"],
        "mode": mode,
        "nonce": nonce,
        "windowExpiresUTC": grant["expiresAtUTC"],
        "maxSessionSeconds": duration,
    }
    source, scoped = program(), canonical(scope)
    if len(scoped) > 262144:
        raise Refused("SCOPED_METADATA_BUDGET")
    write_new(
        output(mode + "-start.json"),
        {
            "humanReference": reference,
            "startedAtUTC": datetime.now(UTC).isoformat(),
            "planSHA256": grant["planSHA256"],
            "connectionsUsedThisStage": 1,
            "automaticRetry": False,
        },
    )
    print(
        "LensFlow approved "
        + mode
        + ": enter the SSH password once in this native console. It is not echoed or stored. Do not send it in chat.",
        flush=True,
    )
    env = {
        k: v for k, v in os.environ.items() if k not in {"SSH_ASKPASS", "SSH_AUTH_SOCK"}
    }
    env["SSH_ASKPASS_REQUIRE"] = "never"
    began = time.monotonic()
    events, frames, flags = (
        [],
        [],
        {
            "hostKeyVerified": False,
            "authenticated": False,
            "outputBudgetExceeded": False,
        },
    )
    ready, finished = threading.Event(), threading.Event()
    problems = queue.Queue()
    private_values, remote_result = [], []
    known_secrets = (
        credential_strings(
            private_payload(
                load(PRIVATE / "runtime-private.json"), plan, grant["expiresAtUTC"]
            )
        )
        if mode == "watch"
        else set()
    )
    try:
        child = subprocess.Popen(
            arguments(plan, nonce, mode),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
    except OSError:
        result = {
            "status": "NATIVE_START_FAILED_BUDGET_CONSUMED",
            "automaticRetry": False,
            "connectionClosed": True,
        }
        write_new(output(mode + "-result.json"), result)
        return result

    def problem(code):
        problems.put(code)
        if "BUDGET" in code:
            flags["outputBudgetExceeded"] = True
        finished.set()
        ready.set()
        if child.poll() is None:
            try:
                child.kill()
            except OSError:
                pass

    def errors():
        data = bytearray()
        while part := child.stderr.read1(2048):
            data.extend(part)
            if len(data) > 131072:
                problem("STDERR_BUDGET_EXCEEDED")
                return
            text = data.decode(errors="replace")
            match = re.search(
                r"Server host key:\s+ssh-ed25519\s+(SHA256:[A-Za-z0-9+/]+)", text
            )
            if match:
                if match.group(1) != FINGERPRINT:
                    problem("HOST_KEY_MISMATCH")
                    return
                flags["hostKeyVerified"] = True
            if "Authenticated to " in text:
                flags["authenticated"] = True
            if (
                "Permission denied" in text
                or "REMOTE HOST IDENTIFICATION HAS CHANGED" in text
                or "Host key verification failed" in text
            ):
                problem("NATIVE_AUTH_OR_HOST_IDENTITY_FAILED")
                return

    def results():
        total = 0
        try:
            while raw := child.stdout.readline(262145):
                total += len(raw)
                if total > 2 * 1024**2 or len(raw) > 262144:
                    raise Refused("STDOUT_BUDGET_EXCEEDED")
                line = raw.decode("utf-8", errors="strict").rstrip("\r\n")
                if not line.startswith(FRAME):
                    continue  # Untrusted raw stdout is never persisted or relayed.
                item = frame(line, nonce)
                kind, value = item["kind"], item["value"]
                if kind == "private":
                    known_secrets.update(credential_strings(value))
                    if any(
                        secret.encode() in canonical(frames) for secret in known_secrets
                    ):
                        frames.clear()
                        remote_result.clear()
                        raise Refused("EARLIER_PUBLIC_FRAME_CONTAINED_PRIVATE_VALUE")
                    if mode != "deploy" or private_values:
                        raise Refused("UNEXPECTED_PRIVATE_FRAME")
                    value = private_payload(value, plan, grant["expiresAtUTC"])
                    write_new(PRIVATE / "runtime-private.json", value)
                    private_values.append(value)
                    print(
                        "Synthetic account material received into the private local directory.",
                        flush=True,
                    )
                    continue
                public_bytes(canonical(value))
                if any(secret.encode() in canonical(value) for secret in known_secrets):
                    raise Refused("PUBLIC_FRAME_CONTAINS_PRIVATE_VALUE")
                if len(frames) >= 512:
                    raise Refused("PUBLIC_FRAME_COUNT_BUDGET")
                frames.append(
                    {
                        "kind": kind,
                        "value": value,
                        "seconds": round(time.monotonic() - began, 3),
                    }
                )
                if kind == "ready":
                    if (
                        ready.is_set()
                        or value.get("nonce", nonce) != nonce
                        or value.get("mode", mode) != mode
                    ):
                        raise Refused("UNEXPECTED_OR_DUPLICATE_READY")
                    ready.set()
                    if mode == "watch":
                        write_new(
                            output("watch-live.json"),
                            {
                                "status": "VERIFIED_APPROVED_TUNNEL_READY",
                                "localForwardPort": plan["localForwardPort"],
                                "remoteLoopbackPort": 47115,
                                "nonce": nonce,
                                "observedAtUTC": datetime.now(UTC).isoformat(),
                            },
                        )
                elif kind == "result":
                    if remote_result:
                        raise Refused("DUPLICATE_FINAL_RESULT")
                    remote_result.append(value)
                    finished.set()
                # No untrusted remote value is relayed, even before the private
                # frame reveals the exact strings needing retrospective redaction.
                print("LF_V3 " + kind + " frame " + str(len(frames)), flush=True)
        except (ValueError, TypeError, KeyError, AttributeError, IndexError, OSError):
            problem("REMOTE_RESULT_PROJECTION_REFUSED")

    def send():
        try:
            child.stdin.write(
                struct.pack(">I", len(source))
                + source
                + struct.pack(">I", len(scoped))
                + scoped
            )
            child.stdin.flush()
            if mode == "deploy":
                if not ready.wait(duration) or not problems.empty():
                    return
                for path, proof in [
                    (
                        CANDIDATE / "lensflow-staging-v3-candidate.tar",
                        scope["candidate"],
                    ),
                    (output("operations.tar"), scope["operations"]),
                ]:
                    digest, size = hashlib.sha256(), 0
                    with path.open("rb") as data:
                        while part := data.read(65536):
                            child.stdin.write(part)
                            size += len(part)
                            digest.update(part)
                    child.stdin.flush()
                    if size != proof["bytes"] or digest.hexdigest() != proof["sha256"]:
                        raise Refused("UPLOADED_LOCAL_INPUT_CHANGED")
                child.stdin.close()
            else:
                # This is only a lifetime token. Runtime watch treats clean EOF as
                # leaving its already-verified independent systemd service alive.
                until = time.monotonic() + duration
                while not finished.wait(0.5) and time.monotonic() < until:
                    finish_file = output("watch-finish.json")
                    if finish_file.exists():
                        if load(finish_file) != {"finish": True}:
                            raise Refused("FIXED_WATCH_FINISH_CONTROL_REQUIRED")
                        finished.set()
                child.stdin.close()
        except (OSError, Refused, ValueError):
            if child.poll() is None:
                problem("SEALED_UPLOAD_STREAM_FAILED")

    threads = [threading.Thread(target=f, daemon=True) for f in [errors, results, send]]
    for thread in threads:
        thread.start()
    timed_out = False
    try:
        code = child.wait(timeout=duration + 5)
    except subprocess.TimeoutExpired:
        timed_out = True
        child.kill()
        code = child.wait(timeout=3)
    finished.set()
    ready.set()
    for thread in threads:
        thread.join(timeout=2)
    failure = problems.get() if not problems.empty() else None
    if timed_out:
        failure = "NATIVE_SESSION_DEADLINE_EXCEEDED"
    if not failure and (
        code
        or not flags["hostKeyVerified"]
        or not flags["authenticated"]
        or not remote_result
    ):
        failure = "NATIVE_SESSION_OR_FINAL_RESULT_FAILED"
    if not failure and not str(remote_result[0].get("status", "")).startswith(
        "VERIFIED_"
    ):
        failure = "REMOTE_STAGE_REPORTED_FAILURE"
    if not failure and mode == "deploy" and not private_values:
        failure = "DEPLOYMENT_ACCOUNT_MATERIAL_MISSING"
    result = {
        "status": failure
        or (
            "VERIFIED_NATIVE_DEPLOYMENT_SESSION"
            if mode == "deploy"
            else "VERIFIED_NATIVE_WATCH_SESSION"
        ),
        "mode": mode,
        "exitCode": code,
        "seconds": round(time.monotonic() - began, 3),
        "flags": flags,
        "events": events,
        "frames": frames,
        "remoteResult": remote_result[0] if remote_result else None,
        "connectionClosed": True,
        "automaticRetry": False,
        "rawStdoutPersisted": False,
        "rawStderrPersisted": False,
        "sshPasswordReadOrStored": False,
        "privateMaterialInPublicResult": False,
    }
    if any(secret.encode() in canonical(result) for secret in known_secrets):
        result["status"] = "PUBLIC_RESULT_PRIVATE_VALUE_REFUSED"
        result["frames"] = []
        result["remoteResult"] = None
    write_new(output(mode + "-result.json"), result)
    return {k: result[k] for k in ["status", "mode", "exitCode", "seconds"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["prepare", "seal", "execute"])
    parser.add_argument("--mode", choices=["deploy", "watch"])
    parser.add_argument("--plan-id", choices=[PLAN_ID])
    args = parser.parse_args()
    if args.operation == "prepare":
        print(canonical(prepare()).decode(), end="")
        return 0
    if args.operation == "seal":
        print(canonical(seal_plan()).decode(), end="")
        return 0
    if not args.mode:
        raise Refused("EXPLICIT_SESSION_MODE_REQUIRED")
    if args.plan_id != PLAN_ID:
        raise Refused("EXPLICIT_NEW_H_PLAN_ID_REQUIRED")
    reference_path = output("approval-reference.txt")
    if reference_path.is_symlink() or reference_path.stat().st_size > 512:
        raise Refused("EXACT_H_REPLY_REFERENCE_REQUIRED")
    reference = reference_path.read_text(encoding="utf-8").strip()
    result = execute(load(output("grant.json")), reference, args.mode)
    print(canonical(result).decode(), end="")
    return 0 if result["status"].startswith("VERIFIED_") else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (Refused, OSError) as exc:
        print(
            "SESSION_REFUSED: "
            + (str(exc) if isinstance(exc, Refused) else type(exc).__name__),
            flush=True,
        )
        raise SystemExit(2) from None
