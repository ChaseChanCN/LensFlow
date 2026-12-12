"""Create-only S1-Build preparation/report/seal. No remote or Engine operations."""

import argparse
from datetime import UTC, datetime
from pathlib import Path

from .build_manifest import manifest
from .build_release import BASES
from .common import ROOT, Refused, canonical, file_sha, load, write_new
from .package_source import package as source_package
from .release_context import dependencies, package, verify_context_inventory

DOCS = ROOT / "docs/staging-build"
EVIDENCE = DOCS / "evidence"
BUNDLE = ROOT / "artifacts/staging-build/prebuild"


def prepare():
    value = manifest()
    _, deps = dependencies()
    BUNDLE.mkdir(parents=True, exist_ok=False)
    for sub in ("manifests", "config"):
        (BUNDLE / sub).mkdir()
    write_new(BUNDLE / "manifests/source-manifest.json", value)
    write_new(BUNDLE / "manifests/dependencies.json", deps)
    source = source_package(ROOT, value, BUNDLE / "source.tar.gz")
    context = package(ROOT, value, BUNDLE / "context.tar.gz")
    verify_context_inventory(BUNDLE / "context.tar.gz", value, deps)
    for name in ("compose.staging.yml", "compose.low-resource.yml"):
        with (BUNDLE / "config" / name).open("xb") as out:
            out.write((ROOT / "deploy/staging-v2" / name).read_bytes())
    with (BUNDLE / "config/env.example").open("xb") as out:
        out.write((ROOT / "deploy/staging-v2/.env.example").read_bytes())
    # Relative Compose binds require these actual approved files, not just YAML.
    (BUNDLE / "config/proxy").mkdir()
    for name in ("init-db.sh", "proxy/nginx.conf"):
        with (BUNDLE / "config" / name).open("xb") as out:
            out.write((ROOT / "deploy/staging-v2" / name).read_bytes())
    write_new(EVIDENCE / "source-manifest.json", value)
    write_new(
        EVIDENCE / "context-verification.json",
        {
            **context,
            "sourceArchive": source,
            "offlineConsumerVerified": True,
            "hostCacheRequiredForConsumerVerification": False,
        },
    )
    print(canonical(context).decode(), end="")


def reports():
    now = datetime.now(UTC).isoformat()
    value = load(EVIDENCE / "source-manifest.json")
    if manifest() != value:
        raise Refused("SOURCE_CHANGED_AFTER_PACKAGE")
    discovery_path = EVIDENCE / "builder-discovery-final.json"
    discovery = load(
        discovery_path
        if discovery_path.exists()
        else EVIDENCE / "builder-discovery.json"
    )
    resource = discovery["resources"]
    actual_path = ROOT / "artifacts/staging-build/run-01/result.json"
    actual = load(actual_path) if actual_path.exists() else None
    status = (
        "LOCAL_RUNTIME_VERIFIED"
        if actual
        and isinstance(actual.get("runtime"), dict)
        and actual["runtime"].get("status") == "VERIFIED_LOCAL_RUNTIME"
        else "IMAGE_BUILD_READY"
        if actual and actual.get("status") == "VERIFIED_IMAGE_EXPORT"
        else "PARTIAL_ACCEPTANCE"
        if actual
        else "BUILD_BLOCKED_RESOURCES"
        if discovery["status"] == "VERIFIED_BUILDER"
        else "BUILD_BLOCKED_NO_EXECUTABLE_BUILDER"
    )

    def emit(name, body):
        write_new(
            EVIDENCE / name,
            {
                "at": now,
                "environment": "LOCAL_S1_BUILD_ONLY",
                "sourceSHA256": value["sourceSHA256"],
                "sharedServerConnections": 0,
                **body,
            },
        )

    emit(
        "builder-resources.json",
        {
            **resource,
            "wslVirtualDiskIsNotPhysicalFreeSpace": True,
            "engineDataRoot": (discovery.get("engine") or {})
            .get("info", {})
            .get("DockerRootDir"),
            "existingImageBytes": "NOT_VERIFIED_WITHOUT_ENGINE",
            "baseImageBytes": "NOT_VERIFIED_WITHOUT_IMAGE_PULL",
            "policy": "10GiB free output/host storage + 2GiB available RAM conservative build/export gate, not vendor minimum",
        },
    )
    if actual:
        emit(
            "build-command.json",
            {
                "executed": True,
                "resultFile": str(actual_path.relative_to(ROOT)),
                "commands": load(actual_path.parent / "commands.json"),
                "result": actual,
            },
        )
    else:
        emit(
            "build-command.json",
            {
                "executed": False,
                "exitCode": None,
                "imageId": None,
                "reason": discovery["status"],
                "resourceBudgetPassed": resource["budgetPassed"],
                "nextCommand": "python -m scripts.staging_v2.build_release --docker <official-local-docker.exe> --endpoint npipe:////./pipe/dockerDesktopLinuxEngine --manifest artifacts/staging-build/prebuild/manifests/source-manifest.json --context artifacts/staging-build/prebuild/context.tar.gz --output artifacts/staging-build/run-01 --oci-output --repeat --runtime",
            },
        )
    for name, field in (
        ("image-inspection.json", "api"),
        ("image-digests.json", "apiArchive"),
        ("export-verification.json", "archives"),
        ("runtime-verification.json", "runtime"),
    ):
        body = actual.get(field) if actual else None
        emit(
            name,
            {
                "status": "RECORDED_ACTUAL_RESULT"
                if isinstance(body, dict)
                else "NOT_VERIFIED",
                "result": body,
                "executed": isinstance(body, dict),
                "imageId": actual.get("imageId") if actual else None,
            },
        )
    compose = actual_path.parent / "compose-validation.json"
    emit(
        "compose-validation.json",
        load(compose)
        if actual and compose.exists()
        else {
            "status": "NOT_VERIFIED",
            "actualComposeParserExecuted": False,
            "exitCode": None,
            "note": "Resolved-JSON unit fixtures are policy tests, not actual Compose execution",
        },
    )
    emit(
        "blocker-matrix.json",
        {
            "finalDecision": status,
            "builder": discovery["status"],
            "dependencies": "VERIFIED_DEPENDENCIES",
            "source": "VERIFIED_SOURCE",
            "hostStorageBudget": "PASSED"
            if resource["budgetPassed"]
            else "BUILD_BLOCKED_RESOURCES",
            "userSelectedAction": "User prepares disk and enables Docker Desktop; no permission to auto-install",
            "remoteDeployment": "NOT_AUTHORIZED_AND_PROHIBITED_THIS_MILESTONE",
        },
    )
    tests = load(EVIDENCE / "security-test-results.json")
    emit("test-results.json", tests)
    required = [
        {"name": name, "pinnedReference": ref}
        for name, ref in BASES.items()
        if name != "python"
    ]
    image_list = actual.get("archives", {}) if actual else {}
    write_new(
        BUNDLE / "manifests/images.json",
        {
            "status": "EXPORTED" if image_list else "IMAGES_NOT_BUILT",
            "images": image_list,
            "requiredOfficialRuntimeImages": required,
            "apiImageId": actual.get("imageId") if actual else None,
        },
    )
    write_new(
        BUNDLE / "manifests/compose.json",
        {
            "status": "SOURCE_CONFIG_ONLY" if not actual else "SEE_RUNTIME_EVIDENCE",
            "files": [
                {"file": "config/" + name, "sha256": file_sha(BUNDLE / "config" / name)}
                for name in (
                    "compose.staging.yml",
                    "compose.low-resource.yml",
                    "env.example",
                    "init-db.sh",
                    "proxy/nginx.conf",
                )
            ],
        },
    )
    write_new(
        BUNDLE / "manifests/delivery.json",
        {
            "format": "LENSFLOW_S1_BUILD_DELIVERY_V1",
            "decision": status,
            "deployable": False,
            "sourceSHA256": value["sourceSHA256"],
            "sourceFormat": "LENSFLOW_SOURCE_MANIFEST_V2",
            "imageArchivesPresent": bool(image_list),
            "sourceArchivesAreNotImages": True,
            "serverDeploymentAuthorized": False,
            "requirements": "Linux amd64; new owned PG volumes; loopback high port; fresh deployment authorization and resource admission required",
        },
    )
    sections = [
        (
            "01-builder-discovery.md",
            "构建器发现",
            f"本轮实际Windows安装/注册信息、CLI、服务、管道、Hyper-V及Ubuntu工具/socket检查见evidence/builder-discovery.json。状态：{discovery['status']}。不连接未知远程Builder或原共享服务器。CLI安装、Engine连通、Linux模式、构建能力分别验证；没有Engine不能推断镜像/缓存大小。Hyper-V权限不足保留NOT_VERIFIED。",
        ),
        (
            "02-builder-resource-budget.md",
            "构建资源",
            f"本机CPU {resource['cpuCount']}；当前宿主可用内存{resource['memoryAvailableBytes'] / 1024**3:.2f}GiB，项目所在宿主盘余量{resource['artifactFilesystemFreeBytes'] / 1024**3:.2f}GiB。WSL VHD位于C盘，虚拟root余量不计为宿主余量。本轮保守门槛为10GiB可用磁盘及2GiB可用内存，预算通过={resource['budgetPassed']}；不是Docker官方最低要求。未清理缓存/镜像/卷/其他应用。",
        ),
        (
            "03-source-manifest-v2-validation.md",
            "V2源码",
            "首先验证S1-RD bd72…5a6f及84条冻结记录完整。当前为增加构建审计工具、四项补充依赖和独立配方后的新候选；保留V2算法及旧文件，未重写A/B/C/RD摘要。Windows/Linux复算与独立验包见cross-platform-source.json/context-verification.json。",
        ),
        (
            "04-dependency-supply-chain.md",
            "依赖供应链",
            "49项冻结wheel真实SHA/大小/版本/CPython3.12/manylinux标签核验通过，但原闭包缺uvicorn[standard]的4项。用户明确批准后，仅从pypi.org/files.pythonhosted.org HTTPS下载httptools/uvloop/watchfiles/websockets稳定兼容wheel，校验官方JSON SHA，不改原49版本。新锁53项，完整运行依赖/extras闭包通过；不编译sdist、不读取pip凭据/未知镜像源。原始缺口与完成记录均保留。",
        ),
        (
            "05-api-image-build.md",
            "API构建",
            "复用V2 Manifest/源码验证/旧配方，新增deploy/staging-v2/build配方只使用53项hash锁并关闭pip字节码预编译。固定Python基础镜像，依赖安装network=none，无联网回退；User10001、只读运行参数。build_release复用本地socket规则，不使用用户未知Buildx远程实例，不push。实际执行/退出码以build-command.json为准，无日志不宣称构建通过。",
        ),
        (
            "06-image-identity-and-digests.md",
            "镜像身份",
            "Source SHA、context SHA、config/Image ID、OCI manifest/index JSON摘要、registry RepoDigest、archive SHA分别记录。Docker save准确标为Docker Archive；OCI layout需真实oci-layout/index/descriptor/blob/config/layer链核验。不把Source SHA当镜像摘要。没有实际镜像时ID与Digest保持null/NOT_VERIFIED；没有registry digest准确标REGISTRY_DIGEST_NOT_AVAILABLE。",
        ),
        (
            "07-postgres-and-nginx-images.md",
            "基础镜像",
            "保持S1-RD固定的官方postgres16/nginx摘要。存在本地Engine并通过预算后才可按摘要拉取并检查linux/amd64/RepoDigest。无Engine时不伪造镜像或获取性。PG默认不发布端口；新uid70专属卷初始化与Nginx uid10001只读/tmp权限必须实测。原共享服务器的PG/Nginx没有访问。",
        ),
        (
            "08-oci-export-verification.md",
            "归档复验",
            "新增独立流式解析工具验证Docker/OCI归档，检查路径/重复/链接、config ID、每层diff_id及tar结构、OCI size/digest和gzip解压预算。合成归档单测只证明验证器行为，不证明生产镜像导出。真实导出后需另一Python进程复验。Docker/OCI导出支持度、重复无缓存构建Image ID是否相同，只有实际执行后记录。",
        ),
        (
            "09-compose-runtime-validation.md",
            "Compose",
            "增加真实Compose JSON结构适配：映射mount对象、回环端口、环境/命令/镜像源、资源限制，复用原V2策略。纯JSON输入只返回POLICY_PASSED，不冒充真实CLI。actual Compose config须在本地以进程内一次性密钥解析，输出只投影变量名和安全参数，不保存解析后的密钥值。真实结果见compose-validation.json。",
        ),
        (
            "10-local-container-runtime.md",
            "本地运行",
            "仅--runtime显式本地验收：新随机namespace/owner、独占PG卷，确认无碰撞；PG健康→空库归属迁移→API ready→loopback proxy→合成CLI fixture。1张640×360JPEG，业务26请求+安全9请求+额外1次grant；无并发压测。原业务接口未改。最终仅按owner+project精确停止本轮容器，保存数据卷，不prune。未运行则不复用RD的SQLite/旧PG成果冒充。",
        ),
        (
            "11-security-regression.md",
            "安全回归",
            f"本轮工具回归实际计数/命令/退出码见evidence/test-results.json：{tests.get('summary', 'see evidence')}。覆盖ABI/Unicode/路径/源码变化、extras缺口、来源白名单、镜像层及凭据泄漏、Compose越界、Docker子进程不继承远端context/应用凭据等。无真实Engine时均不把模拟对象标为运行验证。",
        ),
        (
            "12-offline-delivery-manifest.md",
            "离线移交",
            "prebuild包含V2源码清单、53依赖清单、源码tar.gz、离线上下文、Compose和必需的init-db.sh/proxy配置，env.example为空模板。SHA全列于checksums.sha256。无镜像时images.json清楚写IMAGES_NOT_BUILT，不生成空的伪OCI文件。可独立按清单验上下文，无需原宿主.cache；未来导入仍需准确镜像归档/ID/digest和新服务器准入授权。",
        ),
        (
            "13-build-blockers.md",
            "阻断与最短路线",
            "用户选择自行准备磁盘并启用Docker Desktop，本轮不自动安装。准备完成后检查已安装签名CLI、明确本地npipe的docker info(OSType=linux/Architecture=amd64)、docker version与compose version，再确认宿主磁盘至少通过本轮10GiB门槛。运行prebuild/BUILD.md精确命令。WSL已安装但没有Docker不等于已有Builder；不触碰原共享服务器或购买第三方CI。",
        ),
        (
            "14-s1-build-final-report.md",
            "最终报告",
            f"最终决策：{status}。源码和53项依赖已核验，旧84条RD证据及A/B/C保持。实际镜像、Image ID、OCI摘要、导出、Compose和本地容器结果均以机器证据为准；不存在的结果不填成功。Builder状态{discovery['status']}，资源门槛通过={resource['budgetPassed']}。没有服务器部署授权；本轮服务器连接0、未修改客户端、未读取生产凭据。不能进入公网HTTPS或真机验收。",
        ),
    ]
    for name, title, body in sections:
        with (DOCS / name).open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(
                f"# S1-Build — {title}\n\n{body}\n\n时间：{now}。V2 source SHA256：`{value['sourceSHA256']}`。\n"
            )
    with (BUNDLE / "BUILD.md").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(
            '# S1-Build prebuild：源码/上下文，非镜像交付\n\n本轮构建器状态及镜像缺口以manifests/delivery.json为准。不得据此部署服务器。\n\n在主项目根目录、Docker Desktop Linux Engine与宿主预算通过后执行：\n\n```powershell\npython -m scripts.staging_v2.build_release --docker "C:/Users/Chase/AppData/Local/Programs/DockerDesktop/resources/bin/docker.exe" --endpoint npipe:////./pipe/dockerDesktopLinuxEngine --manifest artifacts/staging-build/prebuild/manifests/source-manifest.json --context artifacts/staging-build/prebuild/context.tar.gz --output artifacts/staging-build/run-01 --oci-output --repeat --runtime\n```\n\nDocker路径以实际已核验签名的安装位置为准。若Engine不支持OCI exporter，保留该次实际失败记录，另用新run目录并去掉--oci-output输出Docker Archive，不改名冒充OCI。不得选择未知远程Buildx实例。\n\n独立离线验包（不依赖宿主wheel缓存）：\n\n```text\npython -m scripts.staging_v2.release_context --archive artifacts/staging-build/prebuild/context.tar.gz --manifest artifacts/staging-build/prebuild/manifests/source-manifest.json --dependencies artifacts/staging-build/prebuild/manifests/dependencies.json\n```\n\n独立已授权Linux Builder可将已核验context作为Docker stdin，使用deploy/staging-v2/build/Dockerfile、linux/amd64、network=none及LENSFLOW_SOURCE_SHA256构建；不要在原共享服务器运行。全部密码只在未来本地运行进程内生成，不加入构建参数或传输包。\n'
        )
    checks = []
    for p in sorted(BUNDLE.rglob("*")):
        if p.is_file():
            checks.append(f"{file_sha(p)}  {p.relative_to(BUNDLE).as_posix()}")
    with (BUNDLE / "checksums.sha256").open(
        "x", encoding="utf-8", newline="\n"
    ) as stream:
        stream.write("\n".join(checks) + "\n")
    print(
        canonical(
            {
                "decision": status,
                "docs": len(sections),
                "sourceSHA256": value["sourceSHA256"],
            }
        ).decode()
    )


def seal():
    from scripts.staging_rollback.common import SCAN_SKIP, snapshot

    before = load(EVIDENCE / "workspace-before.json")
    after = {
        "scanPolicy": "S1_RB_PUBLIC_SOURCE_V1",
        "excludedDirectories": sorted(SCAN_SKIP),
        "roots": [snapshot(Path(r["root"])) for r in before["roots"]],
    }
    write_new(EVIDENCE / "workspace-after.json", after)
    protections = []
    changed = []
    for index, (a, b) in enumerate(zip(before["roots"], after["roots"])):
        x = {f["file"]: f["sha256"] for f in a["files"]}
        y = {f["file"]: f["sha256"] for f in b["files"]}
        differences = [
            {
                "file": p,
                "action": "added"
                if p not in x
                else "deleted"
                if p not in y
                else "modified",
            }
            for p in sorted(x.keys() | y.keys())
            if x.get(p) != y.get(p)
        ]
        if index == 0:
            changed = differences
        protections.append(
            {
                "root": a["root"],
                "clientUnchanged": not differences if index else None,
                "existingFilesChanged": sum(
                    d["action"] != "added" for d in differences
                ),
                "headBranchUnchanged": a["head"] == b["head"]
                and a["branch"] == b["branch"],
                "worktreesUnchanged": a["worktrees"] == b["worktrees"],
                "trackedListUnchanged": a["tracked"] == b["tracked"],
            }
        )
    write_new(EVIDENCE / "protected-roots.json", {"roots": protections})
    write_new(
        EVIDENCE / "changed-files.json",
        {"main": changed, "lateSealMetadataExcluded": True},
    )
    rd = load(ROOT / "docs/staging-redeploy/evidence/evidence-sha256.json")
    drift = [
        f["file"] for f in rd["files"] if file_sha(ROOT / f["file"]) != f["sha256"]
    ]
    if drift:
        raise Refused("RD_FROZEN_EVIDENCE_DRIFT")
    write_new(
        EVIDENCE / "historical-preservation.json",
        {
            "rdEntries": len(rd["files"]),
            "mismatches": drift,
            "initialABCRecord": "rd-baseline-check.json",
            "originalRecordsOverwritten": False,
        },
    )
    files = list(DOCS.rglob("*")) + list(BUNDLE.rglob("*"))
    initial = {f["file"] for f in before["roots"][0]["files"]}
    files += [
        p
        for d in (ROOT / "scripts/staging_v2", ROOT / "deploy/staging-v2/build")
        for p in d.rglob("*")
        if p.is_file()
        and p.relative_to(ROOT).as_posix() not in initial
        and "__pycache__" not in p.parts
    ]
    entries = [
        {
            "file": p.relative_to(ROOT).as_posix(),
            "bytes": p.stat().st_size,
            "sha256": file_sha(p),
        }
        for p in sorted(set(files))
        if p.is_file()
    ]
    write_new(
        EVIDENCE / "evidence-sha256.json",
        {"format": "S1_BUILD_EVIDENCE_V1", "selfExcluded": True, "files": entries},
    )
    print(
        canonical(
            {
                "entries": len(entries),
                "rdUnchanged": not drift,
                "protection": protections,
            }
        ).decode()
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["prepare", "reports", "seal"])
    operation = parser.parse_args().operation
    {"prepare": prepare, "reports": reports, "seal": seal}[operation]()
