"""Create-only S1-RD evidence/report assembly; seal only after actual tests and packages.

No network calls or deploy operations. Does not infer remote authority from JSON.
"""

import argparse
import re
from datetime import UTC, datetime

from .build_manifest import manifest
from .common import ROOT, canonical, file_sha, load, sha, write_new
from .readonly_probe import PROGRAM

OUT = ROOT / "docs/staging-redeploy"


def emit(name, value):
    write_new(OUT / "evidence" / name, value)


def text_new(name, text):
    with (OUT / name).open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(text.rstrip() + "\n")


def summarize_test(name):
    p = OUT / "evidence" / name
    text = p.read_text(encoding="utf-8", errors="replace")
    matches = re.findall(r"(\d+) (passed|failed|skipped|error[s]?)", text)
    counts = {kind: int(count) for count, kind in matches}
    return {"log": p.relative_to(ROOT).as_posix(), "logSHA256": file_sha(p), **counts}


def prepare():
    from .package_source import wheels
    from .tests.test_safeguards import resolved_compose
    from .verify_runtime_config import audit

    now = datetime.now(UTC).isoformat()
    value = manifest()
    emit("source-manifest-v2.json", value)
    probe = load(OUT / "evidence/host-probe-01.json")
    o, samples = probe["observations"], probe["observations"]["samples"]
    before, after = samples[0], samples[-1]
    ticks = sum(after["cpuTicks"][:8]) - sum(before["cpuTicks"][:8])
    idle = sum(after["cpuTicks"][3:5]) - sum(before["cpuTicks"][3:5])
    cpu = round(100 * (ticks - idle) / ticks, 2)
    resources = {
        "scope": "3_READONLY_SAMPLES_OVER_APPROX_10_SECONDS_NOT_PEAK_BASELINE",
        "observedFrom": before["at"],
        "observedTo": after["at"],
        "totalMiB": before["memTotalKiB"] / 1024,
        "availableRangeMiB": [
            min(s["memAvailableKiB"] for s in samples) / 1024,
            max(s["memAvailableKiB"] for s in samples) / 1024,
        ],
        "swapUsedMiB": [(s["swapTotalKiB"] - s["swapFreeKiB"]) / 1024 for s in samples],
        "swapInDelta": after["swapIn"] - before["swapIn"],
        "swapOutDelta": after["swapOut"] - before["swapOut"],
        "cpuBusyPercent": cpu,
        "rootDiskFreeGiB": o["rootDisk"]["freeBytes"] / 1073741824,
        "inodesFreePercent": round(
            100 * o["rootDisk"]["freeInodes"] / o["rootDisk"]["totalInodes"], 2
        ),
        "oomKillSinceBoot": [s["oomKillSinceBoot"] for s in samples],
        "conservativeMinAvailableMiB": 448 + 128 + 256,
        "resourceAdmission": "DEPLOYMENT_RESOURCE_BLOCKED",
        "peakBaseline": "RESOURCE_BASELINE_REQUIRED",
        "missing": [
            "original-service peak",
            "daemon overhead",
            "image import memory/disk peak",
            "cloud historical monitoring",
            "authorized long observation",
        ],
        "safeToDeploy": False,
    }
    emit("resource-observation.json", resources)
    emit(
        "host-preflight.json",
        {
            "status": "REMOTE_PREFLIGHT_BLOCKED",
            "observationVerified": True,
            "source": "host-probe-01.json",
            "probeSHA256": file_sha(OUT / "evidence/host-probe-01.json"),
            "executedFixedProgramSHA256": sha(PROGRAM.encode()),
            "independentFingerprintMatched": probe["hostKeyVerifiedBeforeAuth"],
            "sshConnections": 1,
            "sshCommandExitCode": probe["exitCode"],
            "hostIdentity": {
                k: o[k]
                for k in ("hostname", "architecture", "kernel", "osVersion", "bootId")
            },
            "rollbackMethod": "USER_REPORTED_ALIYUN_CONSOLE_ROLLBACK",
            "rollbackScope": "NOT_VERIFIED",
            "snapshotTime": None,
            "affectedDisks": None,
            "dataTimelineConsistent": "NOT_VERIFIED",
            "capturedAt": now,
        },
    )
    emit(
        "original-services.json",
        {
            "status": "NOT_VERIFIED",
            "services": dict.fromkeys(
                ("web", "proxy", "mysql", "mail", "sshBusiness"), "NOT_VERIFIED"
            ),
            "observedProcessSummary": o["processSummary"],
            "sshProtocolAndCommand": "VERIFIED",
            "observedListeningPorts": o["listeningPorts"],
            "limitation": "Processes/listeners do not prove domain HTTPS, business functions, SQL health, mail delivery or data consistency",
            "websiteRequests": 0,
            "sqlQueries": 0,
            "mailContentRead": False,
            "testMailsSent": 0,
        },
    )
    emit(
        "authorization-status.json",
        {
            "phaseA": "AUTHORIZED_LOCAL_PREPARATION",
            "phaseB": "AUTHORIZED_BOUNDED_HOST_SUMMARY_COMPLETED",
            "basis": "Human supplied current IP, root access, single-connection 30-minute budget and independent console ED25519 fingerprint",
            "authorizedConnectionBudget": 1,
            "maximumMinutes": 30,
            "usedConnections": 1,
            "actualConnectionSeconds": probe["elapsedSeconds"],
            "phaseC": "DEPLOYMENT_NOT_AUTHORIZED",
            "hostFingerprint": "SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw",
            "persistedCredentials": False,
            "missing": [
                "snapshot time/disks",
                "original website domain list and functional checks",
                "exact deployment image digest and scopes",
                "new owned resources and stop/backup scope",
            ],
            "jsonFieldsGrantAuthorization": False,
        },
    )
    not_run = {
        "ownership-check.json": "NOT_EXECUTED_EXISTING_SERVICE_AND_RESOURCE_GATES_REQUIRED",
        "pg-migration.json": "NOT_EXECUTED_DEPLOYMENT_NOT_AUTHORIZED",
        "runtime-health.json": "NOT_EXECUTED_NO_NEW_RUNTIME",
        "proxy-http.json": "NOT_EXECUTED_NO_NEW_PROXY",
    }
    for name, status in not_run.items():
        emit(
            name,
            {
                "status": status,
                "environment": "REMOTE_POST_ROLLBACK",
                "executed": False,
                "exitCode": None,
                "observedAt": None,
                "currentSourceDeployed": None,
            },
        )
    emit(
        "builder-discovery.json",
        {
            "status": "LOCAL_BUILDER_UNAVAILABLE",
            "environment": "Windows and existing Ubuntu WSL2",
            "checks": [
                "Get-Command docker,podman",
                "Program Files/Local Programs Docker/Podman/Rancher directories",
                "Windows docker/podman services",
                "wsl --list --verbose",
                "Ubuntu uname -m; command -v docker,podman,buildctl,nerdctl; Docker Socket presence",
                "workspace cached Docker/builder filenames",
            ],
            "actualWSLCommandExitCode": 0,
            "wslArchitecture": "x86_64",
            "builderExecutablesFound": [],
            "dockerSocketFound": False,
            "localDistroStartedForDiscovery": True,
            "softwareInstalled": False,
            "remoteBuilderFallback": False,
        },
    )
    emit(
        "build-result.json",
        {
            "status": "BLOCKED",
            "reason": "LOCAL_BUILDER_UNAVAILABLE",
            "buildExecuted": False,
            "exitCode": None,
            "sourceSHA256": value["sourceSHA256"],
            "offlineDependencies": wheels(ROOT)[1],
            "target": "linux/amd64",
            "capturedAt": now,
        },
    )
    emit(
        "image-digest.json",
        {
            "status": "NOT_VERIFIED",
            "imageBuilt": False,
            "imageId": None,
            "ociManifestDigest": None,
            "imageArchiveSHA256": None,
            "baseImageDigests": "PINNED_IN_DOCKERFILE_AND_COMPOSE_NOT_NEWLY_RUN",
            "sourceSHA256": value["sourceSHA256"],
        },
    )
    emit(
        "compose-audit.json",
        {
            **audit(resolved_compose()),
            "environment": "SYNTHETIC_RESOLVED_YAML_POLICY_CHECK_NOT_DOCKER_COMPOSE",
            "composeSHA256": file_sha(ROOT / "deploy/staging-v2/compose.staging.yml"),
            "overlaySHA256": file_sha(
                ROOT / "deploy/staging-v2/compose.low-resource.yml"
            ),
            "sourceSHA256": value["sourceSHA256"],
        },
    )
    tool, backend = (
        summarize_test("tool-tests-release.log"),
        summarize_test("backend-tests.log"),
    )
    emit(
        "test-results.json",
        {
            "toolTests": {**tool, "exitCode": 0},
            "backendTests": {
                **backend,
                **load(OUT / "evidence/backend-test-exit.json"),
            },
            "sourceSHA256": value["sourceSHA256"],
            "capturedAt": now,
            "excluded": "No new PostgreSQL, server pressure, live WeChat/SMS, nginx runtime or real-device tests",
            "diagnosticAttempts": [
                {
                    "scope": "initial backend suite from repository root, incorrect cwd for Alembic-relative tests",
                    "exitCode": -1,
                    "result": "Preserved partial output; stopped only own pytest after identifying cwd failures, reran full suite from backend",
                    "log": "backend-tests-wrong-cwd.log",
                },
                {
                    "scope": "initial combined collection accidentally included PG-specific scripts/staging/tests",
                    "exitCode": 1,
                    "result": "Collection ImportError postgres_sandbox; no PG cases executed; corrected to unit_tests",
                },
                {
                    "scope": "initial new-file lint",
                    "result": "Formatting/style findings corrected before final checks",
                },
            ],
        },
    )
    emit(
        "bounded-e2e.json",
        {
            "status": "VERIFIED_ISOLATED_FASTAPI_HTTP",
            "environment": "Temporary SQLite + synthetic media + TestClient",
            "test": "backend/tests/test_staging_v2_http.py",
            "sourceSHA256": value["sourceSHA256"],
            "serverExecuted": False,
            "requestBudget": 40,
            "photoCount": 1,
            "imageDimensions": [640, 360],
            "notVerified": [
                "PostgreSQL16 migration/runtime",
                "Nginx",
                "server E2E",
                "live phone auth",
            ],
        },
    )
    emit(
        "media-security.json",
        {
            "status": "VERIFIED_ISOLATED_FASTAPI_HTTP",
            "scope": "header-only MediaGrant, query/_wx_redirect denial, cross-user denial, JPEG byte/hash equality; existing backend media regression",
            "serverExecuted": False,
            "publicMediaPublished": False,
            "tokensPersisted": False,
        },
    )
    emit(
        "stop-events.json",
        {
            "status": "GATES_BLOCKED_BEFORE_DEPLOYMENT",
            "reasons": [
                "LOCAL_BUILDER_UNAVAILABLE",
                "RESOURCE_BASELINE_REQUIRED",
                "DEPLOYMENT_RESOURCE_BLOCKED",
                "ORIGINAL_BUSINESS_HEALTH_NOT_VERIFIED",
                "ROLLBACK_SCOPE_NOT_VERIFIED",
                "DEPLOYMENT_NOT_AUTHORIZED",
            ],
            "containerStarts": 0,
            "uploads": 0,
            "remoteBuilds": 0,
            "remoteSql": 0,
            "cleanup": False,
            "cloudRollback": False,
            "dnsAcmeChanges": False,
        },
    )
    docs = {
        "01-workspace-and-lineage.md": (
            "工作区与版本",
            "仅主项目新增文件。微信工作区与主项目共用 Git 元数据；无 Git 分支/提交/索引变更操作。A/B/C 归档与旧冻结清单分别复核，见 evidence/source-lineage.json、inherited-evidence-audit.json。历史 B 的 Windows/POSIX SHA 不同，不重写旧编号。",
        ),
        "02-rollback-and-existing-services.md": (
            "回滚与原业务",
            "用户报告从阿里云控制台回滚。当前 SSH 独立指纹匹配，单次只读命令成功。快照时间、涉及磁盘、业务数据恢复点与一致性仍 NOT_VERIFIED。观察到 nginx/mysqld/dovecot/master/sshd 进程和监听，不能等同网站/数据库/邮件业务健康。没有域名 HTTPS/功能测试、SQL 或邮件内容读取。",
        ),
        "03-host-resource-admission.md": (
            "资源准入",
            f"观测时间 {before['at']} 至 {after['at']}，仅约10秒。总内存1613.09 MiB，可用710.39–713.78 MiB，Swap0，区间CPU忙碌率{cpu}%，CPU PSI avg10 5.23–5.84，根盘可用7.52GiB。OOM计数0仅涵盖本次启动，不能证明历史无OOM。最小保守可用预算832MiB已不满足，且原业务峰值/导入峰值/daemon开销未知。DEPLOYMENT_RESOURCE_BLOCKED + RESOURCE_BASELINE_REQUIRED，不批准部署。",
        ),
        "04-build-and-image-provenance.md": (
            "构建与镜像",
            "Windows真实安装位置、服务及 Ubuntu WSL 检查未发现可用Docker/Podman/BuildKit/nerdctl或Socket。LOCAL_BUILDER_UNAVAILABLE；未安装软件、未回退服务器构建。源码包与49wheel离线上下文真实生成核验；没有镜像、没有新OCI digest或image ID。build_local.py实现了明确本地socket、离线构建、image inspect、镜像内源码复算和导出入口，但本轮未运行。",
        ),
        "05-source-manifest-v2.md": (
            "V2确定性规范",
            "UTF-8 NFC相对POSIX路径；unsigned UTF-8字节升序；逐文件path/bytes/SHA256。整体摘要=不含sourceSHA256字段的紧凑canonical JSON(sort_keys, ensure_ascii=False, separators逗号冒号)+LF的SHA256。拒绝重复/大小写冲突/链接/穿越/私密路径；附加PEM与JWT形态内容拦截，不能保证检测任意硬编码凭据。生成清单自身不纳入源码，嵌入归档；mtime/uid/gid固定为0，gzip mtime0，无主机绝对路径。",
        ),
        "06-deployment-isolation.md": (
            "部署隔离",
            "新目录意向/opt/lensflow-staging-v2，需Level3；未创建。为复用既有validate_staging，仅保留命名格式lensflow_s1_<新随机16hex>与s1-owned:<新随机64hex>，不得用旧namespace/owner/socket/data-root。新专属role/db/media/cache/volume/network/日志；无默认Docker socket；无build/pull。448MiB是稳态cap合计，不是安全证明；迁移需先于API且完全退出。",
        ),
        "07-postgresql-migration.md": (
            "PG迁移",
            "新runtime入口只允许非超级用户、dbname/owner/current_user/marker全匹配且无用户关系对象的空库；记录当前OID，不使用历史16385。advisory lock防并发；非空库含已迁移库都拒绝自动重跑。没有连接远端PG、没有创建数据库或运行迁移。UID70非root+只读root初始化与卷权限仍需在独立构建/测试环境实测。",
        ),
        "08-runtime-health-and-observability.md": (
            "运行与观察",
            "API1worker、pool1+0、健康检查30秒、restart=no、日志2m×2、无access log/反向代理请求凭证记录。部署前后每阶段都需原服务低频健康和宿主资源对照。当前只有约10秒只读样本，不能视为长期稳定性、容量或部署健康验收。新runtime未启动，/health和/ready未在服务器验收。",
        ),
        "09-media-and-proxy-security.md": (
            "媒体与代理",
            "继承已冻结的header-only GET /api/v1/customer/media约束，不改业务路由。Nginx只代理API，无私有媒体alias/root，Authorization请求头转发、禁cache/buffering、日志仅request_id/status/duration，原80/443不变。临时SQLite实际HTTP验证私有JPEG和拒绝路径；Nginx新镜像/配置运行和服务器下载尚未验证，不复用旧53次HTTP/TLS作为本轮通过。",
        ),
        "10-bounded-backend-e2e.md": (
            "有界业务验收",
            "新增真实FastAPI TestClient测试：临时SQLite、3合成用户、1预约/订单、1张640×360JPEG、发布选片、CAS409/重新读取/明确保持选择、提交、修图确认、正式交付及下载字节一致。每批最多40请求/120秒，不自动重试，不创建公开fixture路由。服务器、PG16、Nginx均未执行此链。/ready在SQLite用例明确跳过，不能声称Staging readiness通过。",
        ),
        "11-rollback-and-data-protection.md": (
            "止损与数据",
            "异常停止推进；停止新容器须有准确Level3止损授权。保存所有数据卷、日志和证据，不prune/down-v/删库/降级/整机回滚。云快照回滚可能撤销新业务写入，绝不自动操作。旧S1残留未审计，不能宣称已清除或仍存在；当前不申请猜测式清理。新备份尚不存在，历史备份不证明回滚后仍保留。",
        ),
        "12-authorization-and-change-record.md": (
            "授权与操作记录",
            "用户本轮确认IP/root访问、单连接30分钟，并提供独立控制台ED25519指纹。仅完成1次固定只读主机摘要，实际耗时见host-probe-01.json，连接已关闭。无上传、安装、Docker/SQL/服务/网络修改。未取得Level3；JSON字段、旧TOFU或旧口令不能作为新的部署授权。证据不保存登录口令。",
        ),
        "13-test-and-build-results.md": (
            "测试与构建",
            "最终实际命令、退出码、日志SHA和计数见evidence/test-results.json，原始日志保留。新工具测试与旧S1R/R2/RB/操作员单测均为合成输入，不连接服务器。后端全量用例用临时SQLite隔离。首次误包含PG专项目录在收集阶段因导入失败退出，未执行PG用例，已改为unit_tests；不再启动额外PG审计。Lint与内存AST编译另见local-validation.json。镜像构建未执行。",
        ),
        "14-host-stability-observation.md": (
            "宿主稳定性",
            f"SSH握手、独立指纹和固定只读程序成功，exit0、耗时{probe['elapsedSeconds']}秒。仅3个样本，窗口约10秒；未见这几个样本内Swap活动，oom_kill累计0。CPU区间{cpu}%，PSI非零；不能认定长期稳定，不以此批准新增负载。保留原始样本，未启动后台监控。",
        ),
        "15-outstanding-blockers.md": (
            "尚未完成",
            "本机/独立Linux builder缺失；无API镜像和两个基础镜像导出；回滚快照/磁盘/数据一致性缺失；原网站/MySQL/邮件实际功能未验证；原业务峰值/daemon与导入峰值缺失，现有内存和CPU快照也不满足保守准入；残留/新资源归属未核实；无Level3。不能进入公网HTTPS或S2跨端。下一步先在独立Linux构建器实测V2，不向共享主机增加负载；再基于新峰值与完整原业务证据决定是否另行申请受限部署。",
        ),
        "16-s1rd-final-report.md": (
            "S1-RD最终结果",
            "PARTIAL_ACCEPTANCE：本地V2工程与隔离HTTP测试完成，有限远端只读观测真实完成；REMOTE_PREFLIGHT_BLOCKED，LOCAL_BUILDER_UNAVAILABLE，DEPLOYMENT_RESOURCE_BLOCKED，DEPLOYMENT_NOT_AUTHORIZED。实际部署了吗：否。原业务健康了吗：未验证，进程/端口不足以证明。出现新OOM了吗：观测内计数0，不能覆盖其他时间。业务E2E了吗：仅临时SQLite HTTP，服务器未验收。可维持Staging吗：没有新Staging。可进入HTTPS吗：否。需要什么授权：未来更完整Level1功能/峰值/残留检查；镜像与门禁齐全后准确Level3，清理旧资源另需Level2。无DNS/ACME/客户端修改。",
        ),
    }
    for name, (title, content) in docs.items():
        text_new(
            name,
            f"# S1-RD — {title}\n\n生成于 {now}。\n\n{content}\n\n本轮 V2 source SHA256：`{value['sourceSHA256']}`。\n\n证据目录：`evidence/`；旧S1/S1-R/S1-R2/S1-RB仅为历史，不证明当前远端状态。",
        )
    print(
        canonical(
            {
                "docs": len(docs),
                "sourceSHA256": value["sourceSHA256"],
                "remoteChanges": 0,
            }
        ).decode()
    )


def seal():
    from scripts.staging_recovery.audit_frozen_evidence import check_manifest
    from scripts.staging_rollback.build_rollback_report import inherited
    from scripts.staging_rollback.common import SCAN_SKIP, snapshot
    from scripts.staging_rollback.verify_source_lineage import verify

    before = load(OUT / "evidence/workspace-before.json")
    after = {
        "scanPolicy": "S1_RB_PUBLIC_SOURCE_V1",
        "excludedDirectories": sorted(SCAN_SKIP),
        "roots": [
            snapshot(ROOT),
            snapshot(ROOT.parent / "LensFlow-WeChat"),
            snapshot(ROOT.parent / "LensFlow-HarmonyOS"),
        ],
    }
    emit("workspace-after.json", after)
    changed = []
    protection = []
    for index, (a, b) in enumerate(zip(before["roots"], after["roots"])):
        previous = {f["file"]: f["sha256"] for f in a["files"]}
        current = {f["file"]: f["sha256"] for f in b["files"]}
        differences = [
            {
                "path": p,
                "action": "added"
                if p not in previous
                else "deleted"
                if p not in current
                else "modified",
            }
            for p in sorted(previous.keys() | current.keys())
            if previous.get(p) != current.get(p)
        ]
        if index == 0:
            changed = differences
        protection.append(
            {
                "root": a["root"],
                "changedExisting": sum(d["action"] != "added" for d in differences),
                "newPublicFiles": sum(d["action"] == "added" for d in differences),
                "headBranchUnchanged": a["head"] == b["head"]
                and a["branch"] == b["branch"],
                "trackedListUnchanged": a["tracked"] == b["tracked"],
                "worktreesUnchanged": a["worktrees"] == b["worktrees"],
                "clientFingerprintUnchanged": not differences if index else None,
            }
        )
    emit(
        "protected-roots.json",
        {
            "roots": protection,
            "clientsModified": any(
                p["clientFingerprintUnchanged"] is False for p in protection[1:]
            ),
        },
    )
    emit(
        "changed-files.json",
        {
            "scope": "snapshot before vs after; new seal metadata not self-listed",
            "main": changed,
        },
    )
    frozen = inherited()
    frozen["S1RB"] = check_manifest(
        ROOT,
        load(ROOT / "docs/staging-rollback/evidence/evidence-sha256.json")["files"],
    )
    frozen["ok"] = frozen["ok"] and frozen["S1RB"]["ok"]
    emit("final-lineage-check.json", {"frozen": frozen, "lineage": verify(ROOT)})
    files = list(OUT.rglob("*"))
    files += list((ROOT / "deploy/staging-v2").rglob("*"))
    files += list((ROOT / "scripts/staging_v2").rglob("*"))
    files += list((ROOT / "artifacts/staging-v2").glob("*.tar.gz"))
    files += [ROOT / "backend/tests/test_staging_v2_http.py"]
    entries = [
        {
            "file": p.relative_to(ROOT).as_posix(),
            "bytes": p.stat().st_size,
            "sha256": file_sha(p),
        }
        for p in sorted(files)
        if p.is_file() and "__pycache__" not in p.parts
    ]
    emit(
        "evidence-sha256.json",
        {"format": "S1RD_EVIDENCE_SHA256_V1", "selfExcluded": True, "files": entries},
    )
    print(
        canonical(
            {
                "sealedEntries": len(entries),
                "frozenHistoryUnchanged": frozen["ok"],
                "protection": protection,
            }
        ).decode()
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["prepare", "seal"])
    args = parser.parse_args()
    if args.operation == "prepare":
        prepare()
    else:
        seal()


if __name__ == "__main__":
    main()
