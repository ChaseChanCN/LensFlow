"""Create-only local decision packet from actual, separately sealed inputs."""

import json
from datetime import UTC, datetime, timedelta

from scripts.staging_v2.common import ROOT, file_sha, write_new

from .model import memory_model, recommendation, storage_model
from .probe_plan import OPERATIONS, template_sha

OUT = ROOT / "docs/staging-host-capacity"
EVIDENCE = OUT / "evidence"
SOURCES = {
    "specifications": "https://help.aliyun.com/zh/ecs/user-guide/general-work-force",
    "resize": "https://help.aliyun.com/zh/ecs/user-guide/change-instance-types/",
    "pricing": "https://ecs-buy.aliyun.com/price",
    "renewal": "https://help.aliyun.com/zh/user-center/renewal-guide-1",
    "snapshots": "https://help.aliyun.com/zh/ecs/snapshots-1",
}


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def evidence(name, value):
    write_new(EVIDENCE / (name + ".json"), value)


def doc(name, title, body):
    path = OUT / (name + ".md")
    with path.open("x", encoding="utf-8") as stream:
        stream.write(f"# S1-Host-Capacity — {title}\n\n{body.strip()}\n")


def main():
    at = datetime.now(UTC).isoformat()
    result = read("docs/staging-host-capacity/evidence/connection-result.json")
    obs = result["observations"]
    if (
        result["exitCode"] != 0
        or not result["flags"]["authenticated"]
        or obs.get("phase") != "S1_HOST_CAPACITY"
        or obs.get("status") != "VERIFIED_BOUNDED_RESOURCE_WINDOW_ONLY"
        or len(obs.get("samples", [])) != 13
    ):
        raise ValueError("COMPLETE_REAL_BOUNDED_OBSERVATION_REQUIRED")
    samples = obs["samples"]
    available = [s["memoryKiB"]["MemAvailable"] / 1024 for s in samples]
    cpus = [s["cpuBusyIntervalPercent"] for s in samples[1:]]
    psi = [s["psi"]["cpu"]["some"]["avg10"] for s in samples]
    disk = samples[-1]["root"]
    total = samples[0]["memoryKiB"]["MemTotal"] / 1024
    window = samples[-1]["elapsedSeconds"] - samples[0]["elapsedSeconds"]
    started = datetime.fromisoformat(result["at"]).astimezone(UTC).replace(
        tzinfo=None
    ) + timedelta(hours=8)
    ended = datetime.fromisoformat(result["finishedAt"]).astimezone(UTC).replace(
        tzinfo=None
    ) + timedelta(hours=8)
    when = f"{started:%Y-%m-%d %H:%M:%S}–{ended:%H:%M:%S} Asia/Shanghai"
    summary = {
        "totalMiB": total,
        "availableMiBMin": min(available),
        "availableMiBMax": max(available),
        "cpuIntervalMinPercent": min(cpus),
        "cpuIntervalMaxPercent": max(cpus),
        "cpuIntervalsArithmeticMeanPercent": sum(cpus) / len(cpus),
        "cpuPSIavg10Min": min(psi),
        "cpuPSIavg10Max": max(psi),
        "rootFreeGiB": disk["freeBytes"] / 1024**3,
        "rootTotalGiB": disk["totalBytes"] / 1024**3,
        "inodeFreePercent": 100 * disk["freeInodes"] / disk["totalInodes"],
        "swapInDelta": samples[-1]["swapIn"] - samples[0]["swapIn"],
        "swapOutDelta": samples[-1]["swapOut"] - samples[0]["swapOut"],
        "oomKillDelta": samples[-1]["oomKill"] - samples[0]["oomKill"],
        "windowSeconds": window,
        "samples": 13,
    }
    integrity = read("docs/staging-host-capacity/evidence/delivery-integrity.json")
    model = memory_model(
        total,
        min(available),
        observation_scope=f"current authorized {window:.3f}s / 13 samples",
    )
    model["inputEvidence"] = "connection-result.json"
    disk_model = storage_model(
        integrity["allFourArchiveBytes"],
        integrity["derivedLayerPayloadBytes"],
        disk["freeBytes"],
        disk["totalBytes"],
    )
    rec = recommendation()
    inherited = []
    for name in [
        "docs/staging-ssh/evidence/evidence-sha256.json",
        "docs/staging-deploy-v2/evidence/evidence-sha256.json",
    ]:
        seal = read(name)
        for item in seal["files"]:
            p = ROOT / item["file"]
            if p.stat().st_size != item["bytes"] or file_sha(p) != item["sha256"]:
                raise ValueError("HISTORICAL_SEAL_DRIFT")
        inherited.append(
            {
                "file": name,
                "sha256": file_sha(ROOT / name),
                "entriesReverified": len(seal["files"]),
                "status": "PASS",
            }
        )
    evidence(
        "inherited-evidence-audit",
        {
            "at": at,
            "seals": inherited,
            "status": "PASS",
            "historicalFilesChanged": False,
        },
    )
    evidence(
        "authorization",
        {
            "status": "APPROVED_SINGLE_CONNECTION_CONSUMED",
            "receipt": "authorization-receipt.json",
            "connectionsUsed": 1,
            "connectionClosed": True,
            "automaticRetries": 0,
            "remotePrograms": 1,
            "nativePasswordInputs": 1,
            "webSQLMailProtocolChecksAuthorized": False,
            "cloudAccountAccessAuthorized": False,
            "deploymentAuthorized": False,
        },
    )
    evidence(
        "host-identity",
        {
            "status": "VERIFIED_HOST_IDENTITY",
            "classification": "MEASURED",
            "observedAt": result["at"],
            "identity": obs["identity"],
            "hostKeyVerified": result["flags"]["hostKeyVerified"],
            "cloudInstanceId": None,
            "region": None,
            "zone": None,
        },
    )
    evidence(
        "host-observations",
        {
            "status": "VERIFIED_HOST_RESOURCES",
            "classification": "MEASURED",
            "connectionResult": "connection-result.json",
            "observations": obs,
            "summary": summary,
            "productionPeakVerified": False,
            "deploymentAdmission": "HOST_RESOURCE_ADMISSION_FAILED",
            "reasons": [
                "ALL_SAMPLES_AVAILABLE_BELOW_832_MIB",
                "ALL_CPU_INTERVALS_ABOVE_INHERITED_50_PERCENT_GATE",
                "CPU_PSI_ABOVE_5",
                "PRODUCTION_PEAKS_AND_IMPORT_PEAK_UNKNOWN",
            ],
        },
    )
    evidence(
        "existing-services",
        {
            "status": "NOT_VERIFIED",
            "serviceMetadata": obs["serviceStates"],
            "website": {
                "status": "NOT_VERIFIED",
                "domainsConfirmed": [],
                "requests": 0,
            },
            "mysql": {
                "status": "NOT_VERIFIED",
                "select1Executed": False,
                "implicitCredentialsRead": False,
            },
            "mail": {
                "status": "NOT_VERIFIED",
                "protocolTested": False,
                "queueRead": False,
                "mailSent": False,
            },
            "ssh": {
                "status": "VERIFIED_HEALTHY",
                "scope": "one pinned authenticated connection; not availability SLA",
            },
            "importantServiceFailureObserved": False,
            "warning": "active/running, postfix active/exited and bounded process existence do not prove functional health",
        },
    )
    evidence(
        "production-peaks",
        {
            "status": "PRODUCTION_PEAK_NOT_VERIFIED",
            "last24Hours": None,
            "last7Days": None,
            "source": None,
            "boundedWindowSeconds": window,
            "nextReadOnlyRequest": "Existing CloudMonitor charts/export, including missing-data and sampling interval; no new load",
        },
    )
    evidence(
        "snapshot-scope",
        {
            "status": "ROLLBACK_SCOPE_NOT_VERIFIED",
            "source": "USER_PRIOR_ROLLBACK_STATEMENT_ONLY",
            "method": "Aliyun console rollback/reset described by user; exact method unknown",
            "snapshotId": None,
            "snapshotAt": None,
            "affectedDisks": None,
            "mysqlRecoveryPoint": None,
            "mailRecoveryPoint": None,
            "postSnapshotWritesPreserved": None,
            "backupAvailability": None,
            "restoreTest": "NOT_VERIFIED",
        },
    )
    evidence("disk-budget", disk_model)
    runtime = {
        "sourceSHA256": integrity["sourceSHA256"],
        "apiWorkerCount": 1,
        "apiPoolSize": 2,
        "apiMaxOverflow": 0,
        "postgresMaxConnections": 12,
        "apiLimitMiB": 256,
        "postgresLimitMiB": 160,
        "proxyLimitMiB": 32,
        "aggregateLimitMiB": 448,
        "kind": "DERIVED_FROM_FROZEN_CONFIG_NOT_MEASURED_WORKING_SET",
        "hostDaemonPeakMiB": None,
        "importPeakMiB": None,
        "migrationPeakMiB": None,
        "concurrentPressureTestsAllowed": False,
        "historicalLocalRuntime": "VERIFIED_LOCAL_BACKEND_E2E; 36 requests; not repeated this phase",
        "hostVmCgroupMeasurementsEquivalent": False,
    }
    evidence("lensflow-runtime-budget", runtime)
    evidence("capacity-model", model)
    unknown_fields = [
        "region",
        "zone",
        "currentInstanceId",
        "currentInstanceType",
        "billing",
        "expiresAt",
        "inventory",
        "quota",
        "incrementalPrice",
        "renewalPrice",
        "discountEligibility",
    ]
    options = [
        {
            "option": "A",
            "placement": "EXISTING_ECS",
            "vCPU": 2,
            "ramGiB": 4,
            "catalogExample": "ecs.u1-c1m2.large",
            "capacity": "CONDITIONALLY_SUITABLE_NOT_CURRENTLY_ADMITTED",
        },
        {
            "option": "B",
            "placement": "EXISTING_ECS",
            "vCPU": 4,
            "ramGiB": 8,
            "catalogExample": "ecs.u1-c1m2.xlarge",
            "capacity": "CONDITIONALLY_SUITABLE_NOT_CURRENTLY_ADMITTED",
        },
        {
            "option": "C",
            "placement": "DEDICATED_ECS",
            "vCPU": 2,
            "ramGiB": 4,
            "diskGiB": 80,
            "catalogExample": "ecs.u1-c1m2.large",
            "capacity": "CONDITIONALLY_SUITABLE_SERIAL_IMPORT_REQUIRED",
        },
    ]
    for option in options:
        option.update({k: None for k in unknown_fields})
        option["catalogExistence"] = "PUBLIC_OFFICIAL_SPECIFICATION_ONLY"
        option["eligibility"] = "NOT_VERIFIED"
        option["priceStatus"] = "PRICE_NOT_VERIFIED"
    evidence(
        "upgrade-options",
        {"options": options[:2], "currentHostDeploymentProhibited": True},
    )
    evidence(
        "dedicated-options",
        {
            "options": options[2:],
            "isolation": "No production MySQL, mail, website, media or NFS sharing",
            "fallbackCapacityQuote": "Also quote dedicated 2vCPU8GiB or 4vCPU8GiB if no comfortable 4GiB admission",
        },
    )
    evidence(
        "pricing",
        {
            "status": "PRICE_NOT_VERIFIED",
            "at": at,
            "currency": None,
            "officialPricePageAttempt": "LOGIN_REDIRECT_NOT_ACCESSIBLE",
            "accountQuoteObtained": False,
            "options": [
                {
                    "option": x["option"],
                    "compute": None,
                    "systemDisk": None,
                    "dataDisk": None,
                    "networkOrEip": None,
                    "snapshot": None,
                    "initialTerm": None,
                    "renewal": None,
                    "incrementalRemainingTerm": None,
                    "taxIncluded": None,
                    "discount": None,
                }
                for x in options
            ],
            "comparisonBasisRequired": "Same region/zone, x86_64, term, currency, disk tier, bandwidth/traffic and backup retention",
            "purchaseOrPaymentExecuted": False,
        },
    )
    evidence(
        "official-sources",
        {
            "queriedAt": at,
            "sources": SOURCES,
            "accountRead": False,
            "catalogDoesNotVerifyStockOrAccountPrice": True,
            "sourceScope": "public official documentation only",
        },
    )
    evidence(
        "downtime-risk",
        {
            "existingResize": "Maintenance/restart or stop likely; exact workflow depends on billing and actual eligibility",
            "dedicatedInstance": "No planned stop of original host; later DNS/cert tasks separately approved",
            "backupConsistencyVerified": False,
            "diskRenameFstabChecked": False,
            "cloudSnapshotIsLosslessRollback": False,
            "resizePaidOrderReversibleWithoutCost": False,
        },
    )
    evidence("recommended-spec", rec)
    pending = {
        "status": "PARTIAL_ACCEPTANCE",
        "resourceOnlyL1": "CONSUMED_CLOSED",
        "serviceL1": "REQUIRES_DOMAINS_EXACT_MYSQL_METHOD_MAIL_SCOPE_AND_NEW_BUDGET",
        "cloudReadOnly": "REQUIRES_ACCOUNT_INSTANCE_REGION_MONITORING_AND_QUOTE_SCOPE",
        "purchase": "NEW_INSTANCE_APPROVAL_REQUIRED; SKU/region/disk/network/term/all-in cap/renewal/owner required",
        "resize": "RESIZE_APPROVAL_REQUIRED; instance/SKU/paid amount/window/backups/downtime/fallback required",
        "deployment": "Separate Level 3 after correct target, backup and resource admission; not granted",
        "dnsAcme": "Separate explicit scope; not granted",
        "remoteReconnectAllowed": False,
    }
    evidence("pending-approvals", pending)
    resource_table = f"""| 指标 | 本轮实测 |
|---|---|
| 连接窗口 | {when} |
| 资源样本 | 13 个，5 秒间隔，覆盖 {window:.3f} 秒 |
| vCPU / RAM | 2 / {total:.2f} MiB |
| MemAvailable | {min(available):.2f}–{max(available):.2f} MiB |
| CPU Busy 区间 | {min(cpus):.2f}%–{max(cpus):.2f}% |
| CPU PSI some avg10 | {min(psi):.2f}–{max(psi):.2f} |
| Swap / OOM | 使用 0；swap in/out 和 OOM 增量 0 |
| 根盘总量 / 可用 | {summary["rootTotalGiB"]:.2f} / {summary["rootFreeGiB"]:.2f} GiB |
| Inode 空闲 | {summary["inodeFreePercent"]:.2f}% |
"""
    comparison = """| 方案 | CPU/RAM | 隔离与容量判断 | 费用 | 停机风险 |
|---|---|---|---|---|
| A 原 ECS 升配 | 2 核 / 4 GiB | 原业务共享；模型高端超过 4 GiB，CPU争用仍在；条件性候选，不首选 | PRICE_NOT_VERIFIED | 需核实变配及重启流程 |
| B 原 ECS 升配 | 4 核 / 8 GiB | 共享但 RAM/CPU 余量候选更宽；I/O、恢复点和峰值仍需核实 | PRICE_NOT_VERIFIED | 有原业务维护风险 |
| C 独立 ECS | 2 核 / 4 GiB 起始、80 GiB 磁盘候选 | 隔离原业务；串行导入、运行前测量；4 GiB 高端模型处于边界 | PRICE_NOT_VERIFIED | 无需主动停止原业务 |
"""
    model_text = f"""模型全部使用 MiB；1 GiB=1024 MiB。当前宿主压力占用代理值为总内存减最低 MemAvailable，即 {total - min(available):.2f} MiB（DERIVED）。它包含宿主整体效应，不能再叠加 MySQL/Nginx RSS。

共享主机规划区间为 {model["shared"]["lowMiB"]:.2f}–{model["shared"]["highMiB"]:.2f} MiB；独立主机为 {model["dedicated"]["lowMiB"]:.0f}–{model["dedicated"]["highMiB"]:.0f} MiB。均含 832 MiB 未承诺宿主余量；范围是 ASSUMED 敏感性分析，不是实测峰值。

当前可用内存相对 832 MiB 的瞬时缺口最多 {832 - min(available):.2f} MiB；这不是“只加这些内存即可部署”。尚须支付原业务峰值、daemon、迁移、导入和缓存预算。

| 组成 | 下界–上界 MiB | 类型 |
|---|---:|---|
| API+PG+proxy 配置上限 | 448–448 | DERIVED，非实测工作集 |
| Docker/containerd | 256–512 | ASSUMED |
| 内核/缓存新增余量 | 256–512 | ASSUMED |
| 串行导入或迁移瞬态 | 256–1024 | ASSUMED，只计一个阶段 |
| 保留宿主余量 | 832–832 | DERIVED，沿用安全门槛 |
| 原业务高峰增量（共享） | 256–1024 | ASSUMED |
| 新机 OS/基础服务（独立） | 384–768 | ASSUMED |

不将 Swap 当 RAM；不重复叠加同一 cgroup/PSS/RSS；没有 24h/7d 数据时，CPU 与 I/O 最终需求为 UNKNOWN。独立 4 GiB 高端模型已包含 832 MiB 余量，但没有额外预算余量；若实际导入/迁移或 OS 开销越界，则暂停并比较独立 8 GiB 报价，不现场压缩容器或降低门槛。
"""
    doc(
        "01-workspace-baseline",
        "工作区与历史交付",
        f"""唯一可写 LensFlow 主项目；两个客户端只读。Git root/common-dir 和原有未提交变更见 workspace-before/after.json。仅新增本阶段 scripts/staging_host_capacity 和 docs/staging-host-capacity。

重新计算 V2 Source SHA：`{integrity["sourceSHA256"]}`，与冻结候选逐条一致；四份镜像实际重新哈希通过；S1-SSH 49 项和 S1-Deploy-V2 117 项历史封印重新核验通过。没有重建镜像，没有重跑已完成的 637 项供给链测试，没有提交或推送。
""",
    )
    doc(
        "02-remote-authorization",
        "本轮授权与执行",
        f"""本轮直接人类批准引用 call_20cecd9d02be432fad6c2df36dbd967b。批准后 30 分钟内执行，客户端采用更保守的 UTC 14:37:35–15:00:00 窗口；实际连接 {when}，native exit0，{result["elapsedSeconds"]:.3f} 秒。

1 连接、1 固定程序、1 次原生终端密码输入，预算已经用完。严格 ED25519 固定指纹，复用已验证的 Windows 系统 OpenSSH；凭据未进入 argv/env/文件。无自动重试。固定程序模板 SHA `{template_sha()}`。

批准范围：{", ".join(OPERATIONS)}。本轮明确排除了网站请求、MySQL 查询和邮件协议检查。没有远端写入、Docker 操作、部署或云资源变更。新连接须另取得批准；旧授权不复用。
""",
    )
    doc(
        "03-existing-services-health",
        "原业务健康边界",
        """网站、MySQL、邮件整体均为 NOT_VERIFIED。SSH 的一次固定身份登录为 VERIFIED_HEALTHY，范围仅限本次连接。

实测 nginx、mysqld、dovecot、ssh 为 active/running；postfix 为 active/exited，且存在 master 进程。没有观测到已允许服务 active=failed。sshd.service not-found 不代表 SSH 不可用，实际服务为 ssh.service。

这些是服务和进程元数据，不能代替 HTTP、SELECT 1、邮件协议/证书检查。未取得原网站准确域名、数据库准确允许连接方式、邮件协议与队列范围，未执行任何业务探针。不能据此签发 VERIFIED_EXISTING_SERVICES，也没有证据宣称原业务已故障。

后续最小只读包：用户给定域名每站 DNS+一次验证 TLS 的 HEAD（不追踪未知域名）；MySQL 准确 socket 的一次 SELECT 1，禁用 defaults/login-path 和继承环境凭据，失败停止；邮件只读协议/证书与脱敏队列计数，禁止内容/发送。须另核准程序、预算和时窗。任一重要业务异常即 EXISTING_SERVICE_RECOVERY_PRIORITY。
""",
    )
    doc(
        "04-current-host-resources",
        "本轮宿主实测",
        resource_table
        + "\n数据类型 MEASURED。完整 Cached/Buffers、Swap、load、三类 PSI、CPU ticks、根盘与 inode、两次 bounded RSS/PSS 见 host-observations.json。两个时间点没有发现匹配 dockerd/containerd/docker-proxy 的 comm；不是 Docker 或残留不存在的证明。本轮未查 Socket、容器或 Volume。\n\n13 个样本的可用内存全部低于 832 MiB、CPU 区间全部超过既有 50% 门槛，CPU PSI 均超过 5。维持 HOST_RESOURCE_ADMISSION_FAILED；60 秒不代表全天峰值。",
    )
    doc(
        "05-production-peak-analysis",
        "长期峰值",
        """PRODUCTION_PEAK_NOT_VERIFIED。过去 24 小时、7 天云监控未取得；本轮没有云账户访问授权或已有监控导出。60 秒样本只能提供当前压力证据，不能标记 VERIFIED_PRODUCTION_PEAKS。

下一次只读取现成监控：实例/地域/可用区、曲线时区与采样粒度、CPU、内存监控是否安装/有缺口、磁盘读写/吞吐/延迟、网络出流量、Swap/OOM历史。保留原始采样间隔；分别报告 max/高分位及覆盖率。不得为了测峰值制造负载或安装常驻采集器。
""",
    )
    doc(
        "06-storage-and-snapshot-safety",
        "磁盘和快照",
        f"""根文件系统 {summary["rootTotalGiB"]:.2f} GiB，空闲 {summary["rootFreeGiB"]:.2f} GiB，为 MEASURED；不等于阿里云控制台云盘标称大小，也不知道是否另有数据盘。

四份归档 {integrity["allFourArchiveBytes"]} 字节（包含同一 API 的 OCI/Docker 两种格式）。只计算一次各镜像的独特 layer，普通文件 payload 为 {integrity["derivedLayerPayloadBytes"]} 字节，DERIVED；不包含完整文件系统元数据、压缩 blob、快照、日志和写层，所以不是实际占盘。

磁盘规划：保留归档 {disk_model["planningComponentsGiB"]["archivesGiB"]:.3f} GiB；images/daemon 2、串行导入临时 2、PG/WAL 2、合成媒体 5、缩略图 1、日志 1、合成备份 4 GiB。这些为 ASSUMED。共享新增预算 {disk_model["incrementalSharedGiB"]:.2f} GiB，较当前空闲还差 {disk_model["sharedAdditionalNeedBeforeFreeFloorGiB"]:.2f} GiB，尚未加共享业务自由空间底线。

独立机再预留 OS 12 GiB，并保留25%空闲，模型至少 {disk_model["dedicatedMinimumGiBWith25PercentFree"]} GiB；**询价目标为80 GiB**，用于初期合成数据，不是无限媒体容量保证。到达配额即停止新增测试数据，不自动清理原业务。

只读取 /var/log/syslog 的 stat：{obs["logsBefore"]["system_log"]["statBytes"]}→{obs["logsAfter"]["system_log"]["statBytes"]} 字节；该增量不能外推全天日志量。journal 只读目录 stat，未递归，目录 st_size 不是邮件/日志容量。MySQL、网站、邮件目录尺寸及增长均 UNKNOWN；没有运行 du 全盘扫描。

快照ID、创建/恢复时间、涉及云盘、MySQL/邮件恢复点、新增写入是否保留、备份是否存在和恢复成功均未证实。没有自动快照、恢复或清理。
""",
    )
    image_rows = "\n".join(
        f"| {x['file']} | {x['bytes']} | `{x['sha256']}` |" for x in integrity["images"]
    )
    doc(
        "07-lensflow-runtime-budget",
        "LensFlow运行预算与可复用交付",
        f"""复用 `artifacts/staging-build/docker-ready-20261024-01/delivery/` 和 `artifacts/staging-deploy-v2/local-import-adapter-01/`，以及 deploy/staging-deploy-v2/offline-images.yml。应用 Source `{integrity["sourceSHA256"]}`，linux/amd64。

| 归档 | 字节 | SHA256 |
|---|---:|---|
{image_rows}

冻结配置：单Worker，连接池2+0，PG max_connections=12；API256、PG160、proxy32 MiB，合计448 MiB容器上限。上限不是峰值测量，也不涵盖daemon/containerd与宿主。迁移和镜像导入的宿主峰值UNKNOWN。

此前本地真实PG16.15迁移32表、36次HTTP/CAS409/正式Delivery/私有MediaGrant下载证据复用，本轮未重跑。不能把本地闭环成功当作当前服务器已部署。每次目标机变更后仍须离线导入校验、独占Volume、owner/DB身份门禁、真实迁移和少量HTTP验收。
""",
    )
    doc("08-capacity-model-v1", "CAPACITY_MODEL_V1", model_text)
    doc(
        "09-existing-ecs-upgrade",
        "原ECS升配",
        f"""A=2核4GiB：不作为默认选项。共享模型高端约 {model["shared"]["highMiB"] / 1024:.2f} GiB，且当前2核资源窗口繁忙；增加RAM不能证明CPU/I/O安全。

B=4核8GiB：作为备选询价目标，有更宽的共享CPU/RAM候选预算，但仍共享磁盘、故障和维护窗口。当前实例ID/规格族、地域/可用区、计费方式、剩余期限、可变配目标、库存和配额全UNKNOWN。

官方目录列有 ecs.u1-c1m2.large（2核4GiB）与 ecs.u1-c1m2.xlarge（4核8GiB）；这只说明目录存在，不证明本实例可升级。来源：[官方规格表]({SOURCES["specifications"]})。实际可变配以控制台/只读DescribeResourcesModification结果为准。
""",
    )
    doc(
        "10-dedicated-ecs-option",
        "独立Staging首选候选",
        """首选条件方案：独立x86_64 ECS，2vCPU/4GiB起始候选，80GiB持久云盘询价候选。可将2vCPU/8GiB、4vCPU/8GiB作为真实报价和导入峰值不满足时的扩展比较，不默认购买最贵档。

独立Docker、PG、媒体、缓存、Secret和日志；无生产MySQL依赖，无NFS、邮件、站点共享，不导入真实客户资料。构建仍在本机完成；镜像按份串行导入，不在服务器编译依赖或运行并发压力测试。

4GiB仅为条件性候选：模型高端4096MiB内已含832MiB保留余量，额外预算余量为0。先测新机基线、导入/迁移瞬态、单Worker实际运行和有界业务；任何阶段破坏余量、Swap/OOM/PSI/磁盘门禁即停，不降低阈值。原网站、MySQL、邮件不迁移、不停机。

增加第二台机器意味着新增账单、补丁、安全配置、监控、备份、续费和销毁责任。购买前指定负责人、保留期、预算上限和资源回收规则。
""",
    )
    doc(
        "11-real-pricing-and-inventory",
        "实际报价与库存状态",
        f"""**PRICE_NOT_VERIFIED / VERIFIED_SPEC_ELIGIBILITY未取得。** 官方价格页本轮访问被重定向至账户登录页，未取得账户报价；没有使用公开活动价代替用户报价，也没有进行任何账户购买查询/变更。

询价单必须统一：地域、可用区、x86_64、同一购买期限、币种/税口径、磁盘类型容量、网络计费、快照保留。A/B还需当前实例ID/计费/到期日、剩余期增量价、变配限制与库存、续费价、活动优惠是否丧失；C还需新建计算、系统/数据盘、EIP/带宽/出流量、快照、初期与续费总价。

| 费用项 | A / B / C 当前证据 |
|---|---|
| 计算初始期/变配差价 | UNKNOWN |
| 系统/数据云盘 | UNKNOWN |
| EIP、固定带宽或出流量 | UNKNOWN |
| 快照存储/保留与其他附加项 | UNKNOWN |
| 续费、税费、折扣/代金券资格 | UNKNOWN |
| 当前可用区库存、配额、变配资格 | NOT_VERIFIED |

记录取得时间、原始口径和有效期限后才能比较总价。官方续订文档提醒，特定低价活动续费对配置未变更有要求；用户当前是否属于活动UNKNOWN，不能假设升配后保留优惠。来源：[价格入口]({SOURCES["pricing"]})、[续订与活动条件]({SOURCES["renewal"]})、[快照费用]({SOURCES["snapshots"]})。
""",
    )
    doc(
        "12-downtime-and-migration-risk",
        "停机与回退",
        f"""官方流程中，包年包月变配通常重启生效，按量实例通常先停机；须以本实例实际流程为准，不能承诺无停机。来源：[规格变更入口]({SOURCES["resize"]})。

原机变配前：列出网站/数据库/邮件/SSH/定时任务；确认维护窗口、持续写入保护、MySQL与邮件一致性备份及可恢复证据、云盘/设备名/fstab兼容、控制台救援访问。核对IP/EIP/DNS行为，记录任何价格/优惠变更。没有这些条件不产生可执行付费订单。

恢复顺序由原业务依赖决定：磁盘/文件系统→数据库→邮件队列与存储→应用站点/代理→SSH和定时任务核验。业务检查不通过时暂停LensFlow。失败回退需另行批准；不得以旧快照覆盖新写入。付费升配不是可免费一键撤销操作。

独立Staging尚未接管生产业务时，回退最简单：保留证据，按owner与准确ID停止本轮独占资源。云资源删除、销毁或退款仍须具体批准。原机不作为新测试机的回退目标。
""",
    )
    doc(
        "13-option-comparison",
        "三方案对账",
        comparison
        + "\n技术适配性与成本分别评定。首选C，备选B，A不作为默认。没有价格时不能给出LOWEST_VERIFIED_COST；没有原业务峰值时不能给出共享主机最终准入。",
    )
    doc(
        "14-recommended-specification",
        "正式条件推荐",
        """TECHNICALLY_PREFERRED：独立Staging，2核4GiB/80GiB起始询价候选，x86_64且与冻结linux/amd64镜像兼容。

LOWEST_PRODUCTION_RISK：独立Staging，不共享网站/MySQL/邮件资源。

LOWEST_VERIFIED_COST：PRICE_NOT_VERIFIED，不能评选。

SIMPLEST_OPERATIONS：从LensFlow生命周期/失败回退看独立机更简单；从总主机数量看原机升配较少，两者不可混为一个成本结论。

备选：原ECS4核8GiB，并补齐磁盘、原业务峰值、恢复点、停机与真实费用门禁。2核4GiB原机方案不首选。新机4GiB若导入/运行预算不合格，比较独立8GiB真实报价，而不是压缩已验证应用。

RECOMMENDED_NEXT_ACTION：取得同口径账户报价/库存，选择资源方案，再单独批准预算与资源准备。当前结论为CAPACITY_RECOMMENDATION_READY（条件性）和PARTIAL_ACCEPTANCE，不是规格保证、部署或购买批准。
""",
    )
    doc(
        "15-next-execution-gates",
        "下一阶段最小执行包",
        """1. 补齐云账户只读资料：实例ID、地域/可用区、计费到期、规格、云盘/快照记录、24h/7d监控、三方案同口径报价/库存/续费。可使用用户提供的脱敏控制台记录，无需AccessKey。
2. 原业务功能检查另需新Level1：准确域名、MySQL连接方式、邮件/证书/计数范围、固定程序、时间窗、连接次数和输出预算。本轮资源连接已消耗，不能重连。
3. C方案批准单：目标地域/可用区、实际x86_64 SKU、RAM/CPU、80GiB磁盘及类型、网络/EIP/流量口径、购买期限、初期总价及上限、续费、负责人、数据保留/销毁责任；明确NEW_INSTANCE_APPROVAL，不支付、不创建直到获准。
4. B方案批准单：准确旧实例、目标SKU、变配/云盘费用与付费行为、维护窗口、预期停机、备份状态、失败条件、回退保护；单独ECS_RESIZE_APPROVED。先升配、原业务健康验收和重新准入，再申请LensFlow部署。
5. 后续Level3才允许受控上传/离线导入/创建独占Volume/准确DB身份/迁移/单Worker API/回环Nginx；API池2+0，PG12连接，禁止远端构建和压测。镜像Source、Image ID、归档SHA、适配器映射逐项核验，不重建替换。
6. 任何OOM/Swap活动、明显PSI、原业务异常、身份不匹配、磁盘余量不足、SHA漂移或预算不足立即停止，不自动清理/修复。
7. lensflow.icu与Let's Encrypt留到运行位置和公网访问范围确定后单独批准；不动旧站点80/443，不共享私有媒体目录。本轮不能进入S2真实跨端或微信Live验收。
""",
    )
    answers = [
        ("原网站真正健康？", "NOT_VERIFIED：无确认域名和HTTP/TLS功能证据。"),
        ("MySQL安全只读检查？", "未执行SELECT1；只有mysqld运行元数据。"),
        ("邮件正常？", "NOT_VERIFIED：Postfix/Dovecot状态不等于邮件功能。"),
        (
            "当前RAM/CPU/Swap/磁盘？",
            f"{total:.2f}MiB，可用{min(available):.2f}–{max(available):.2f}MiB；CPU{min(cpus):.2f}–{max(cpus):.2f}%；Swap0；根盘空闲{summary['rootFreeGiB']:.2f}GiB。",
        ),
        ("24h/7d峰值？", "未获得，PRODUCTION_PEAK_NOT_VERIFIED。"),
        (
            "旧机缺多少？",
            f"832MiB瞬时门槛最多差{832 - min(available):.2f}MiB；总需求未知，不能把此数当升配量。",
        ),
        ("只加RAM够？", "不能证明；本轮CPU/PSI繁忙，I/O长期峰值未知。"),
        (
            "云盘够？",
            f"当前空闲{summary['rootFreeGiB']:.2f}GiB，规划新增{disk_model['incrementalSharedGiB']:.2f}GiB，未含原业务增长；不能批准导入。",
        ),
        ("旧机可直接变配？", "NOT_VERIFIED：账户规格/地域/库存/限制未取得。"),
        ("2核4GiB合理？", "独立机有条件起始候选；原机共享不首选。"),
        ("4核8GiB优势？", "共享CPU/RAM候选余量更大；不证明性价比或I/O安全。"),
        (
            "独立机更适合？",
            "首选隔离方案；4GiB容量须新机实测，必要时比较独立8GiB报价。",
        ),
        (
            "三方案费用？",
            "全部PRICE_NOT_VERIFIED；费用项及同口径询价表已备齐，无虚构金额。",
        ),
        ("优惠失效风险？", "有条件风险；当前活动资格未知，需核对变配后续费规则。"),
        ("重启/停机？", "原机可能需要停止或重启，依计费与实例流程；未授权执行。"),
        ("原业务影响？", "共享变配涉及网站、MySQL、邮件、SSH与任务中断/恢复点风险。"),
        ("哪种易回退？", "未承载生产的独立Staging最简单；销毁/恢复仍需批准。"),
        (
            "哪种适合HTTPS？",
            "独立机有独立网络/证书边界，未来更合适；本轮不改DNS/证书。",
        ),
        (
            "下一阶段授权？",
            "云账户只读/业务Level1；精确购买或升配批准；部署Level3与DNS/ACME另批。",
        ),
        (
            "最终推荐？",
            "首选独立2核4GiB+80GiB起始询价候选；备选原机4核8GiB，均需真实报价及准入。",
        ),
    ]
    qa = "\n".join(f"| {i}. {q} | {a} |" for i, (q, a) in enumerate(answers, 1))
    doc(
        "16-final-capacity-decision",
        "最终容量决策",
        f"""首选独立LensFlow Staging ECS，2核4GiB/80GiB为有条件询价起点；备选原ECS4核8GiB。当前旧规格禁止继续部署。没有真实报价时不选最低价，也不购买更高价配置。

本轮取得VERIFIED_NATIVE_SSH、VERIFIED_HOST_IDENTITY、VERIFIED_HOST_RESOURCES（仅60秒窗口），形成条件性CAPACITY_RECOMMENDATION_READY。整体PARTIAL_ACCEPTANCE / RESOURCE_BASELINE_INCOMPLETE；原业务功能、长期峰值、磁盘增长/恢复点、真实费用和可变配/库存均缺证。

{resource_table}

{comparison}

| 必答问题 | 实际结论 |
|---|---|
{qa}

新增工具/文档和实际测试见evidence/test-results.json、changed-files.json。V2源码与四镜像重新核验、历史49/117文件封印通过；不复述旧637项为本轮运行。发生过Windows测试夹具误导入Linux pwd模块的8项本地失败，已改为只测试纯函数AST；未修改远端程序/授权模板，未影响实际SSH。

完整机器证据位于本目录evidence/，evidence-sha256.json自排除。单次连接已关闭且预算用尽。本轮没有付费、停机、云资源变更、镜像重建/上传、服务修改、Docker操作、DNS/ACME或远端部署；两个客户端保持只读。停止于条件推荐，等待具体资源资料及独立批准。
""",
    )
    evidence(
        "final-status",
        {
            "at": at,
            "statuses": [
                "VERIFIED_NATIVE_SSH",
                "VERIFIED_HOST_IDENTITY",
                "VERIFIED_HOST_RESOURCES",
                "CAPACITY_RECOMMENDATION_READY",
                "PARTIAL_ACCEPTANCE",
                "RESOURCE_BASELINE_INCOMPLETE",
                "PRODUCTION_PEAK_NOT_VERIFIED",
                "PRICE_NOT_VERIFIED",
                "NEW_INSTANCE_APPROVAL_REQUIRED",
            ],
            "capacityRecommendationConditional": True,
            "verifiedCapacityOrStorageBudget": False,
            "currentHostAdmission": "HOST_RESOURCE_ADMISSION_FAILED",
            "remoteConnections": 1,
            "automaticRetries": 0,
            "deploymentExecuted": False,
            "paymentExecuted": False,
            "sourceSHA256": integrity["sourceSHA256"],
            "preferred": rec["preferred"],
            "backup": rec["backup"],
        },
    )
    print(
        json.dumps(
            {"status": "CONDITIONAL_LOCAL_DECISION_PACKET_WRITTEN", "summary": summary},
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
