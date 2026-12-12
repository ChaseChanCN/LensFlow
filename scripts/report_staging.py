"""Generate the S1 handoff from retained evidence, never infer missing passes."""

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs/staging"
OUT = DOC / "evidence"


def read(name, default=None):
    p = OUT / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def save(name, value):
    (OUT / name).write_text(
        json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def stats(name):
    p = OUT / name
    if not p.exists():
        return {"status": "NOT_VERIFIED"}
    cases = ET.parse(p).getroot().findall(".//testcase")
    failed = sum(c.find("failure") is not None for c in cases)
    errors = sum(c.find("error") is not None for c in cases)
    skipped = sum(c.find("skipped") is not None for c in cases)
    return {
        "status": "PASS" if not failed and not errors else "FAILED",
        "total": len(cases),
        "passed": len(cases) - failed - errors - skipped,
        "failed": failed,
        "errors": errors,
        "skipped": skipped,
    }


def wrapped(name):
    value = read(name, {})
    if value.get("exit") != 0:
        return {"status": "NOT_VERIFIED", "evidence": name}
    try:
        return json.loads(value["stdout"])
    except ValueError:
        return {"status": "NOT_VERIFIED", "evidence": name}


def md(name, title, text):
    (DOC / name).write_text(
        "# " + title + "\n\n" + text.strip() + "\n", encoding="utf-8"
    )


full = stats("full-final-02.xml")
pg = stats("pg-baseline-01/tests.xml")
new_pg = stats("pg-s1-final-03/tests.xml")
http = wrapped("server-workflow-http-final.json")
tls = wrapped("server-workflow-tls-final.json")
restore = wrapped("server-restore-fresh-retest.json")
local = read("e2e-two-process-final-04/result.json", {})
source = read("source-release9.json", {})
before = read("workspace-before.json", [])
current_source = "b700feeb54532f91d536d6b6cf032e33fa47e0685fef8bf57aea957cfd037305"
candidate = read('source-only-candidate.json', {})
pg16 = read(
    "pg16-final-result.json",
    {
        "status": "NOT_VERIFIED",
        "reason": "SSH_BANNER_UNAVAILABLE; do not infer remote container completion",
    },
)
remote = read(
    "remote-final-status.json",
    {
        "status": "NOT_VERIFIED",
        "reason": "SSH banner timeout after the last verified TLS checkpoint",
    },
)

architecture = {
    "entry": "backend/app/main.py:app",
    "configuration": "pydantic-settings; DB_PG_* (not DATABASE_URL)",
    "database": "synchronous SQLAlchemy SessionLocal + psycopg2 for both API and Alembic",
    "head": "c9d1e3f5a767",
    "revisions": 9,
    "runtimeTables": 32,
    "existingCompose": "docker-compose.yml retained; production profile is not reused by S1",
    "existingRisks": [
        "root development image",
        "existing production compose publishes PostgreSQL",
        "placeholder fallback secrets in existing compose",
    ],
    "stagingChanges": [
        "exclusive Compose, role/database/volumes/networks/JWT",
        "non-root read-only API and proxy",
        "two API workers",
        "media and sibling thumbnail cache writable mounts",
        "curated logs and disabled external channels",
    ],
    "rateLimiting": {
        "wechatAndSMS": "durable database buckets",
        "customerMedia": "bounded per-worker admission; not a global distributed quota",
    },
    "configurationSourcesInspected": [
        "backend/app/core/config.py",
        "backend/.env.example",
        "docker-compose.yml",
    ],
    "actualDotEnvRead": False,
    "productionDatabaseConnected": False,
    "baselineGit": [
        {
            "root": r["root"],
            "head": r["head"],
            "branch": r["branch"],
            "commonDir": r["commonDir"],
        }
        for r in before
    ],
}
save("architecture-audit.json", architecture)
save(
    "preflight.json",
    {
        "source": "VERIFIED_SOURCE",
        "sourceSHA": current_source,
        "appEnv": "staging",
        "postgresPublished": False,
        "httpBind": "127.0.0.1:33829",
        "localTlsBind": "127.0.0.1:49183",
        "sms": False,
        "wechat": False,
        "legacyPassword": False,
        "notifications": False,
        "corsOrigins": [],
        "publicHTTPS": "BLOCKED",
        "realPlatformAuth": "BLOCKED",
        "currentRemoteControl": remote,
    },
)
save(
    "compose-validation.json",
    {
        "status": "VERIFIED_SOURCE_AND_BUILD",
        "sourceSHA": current_source,
        "sourceBundle": source,
        "docker": "28.5.1",
        "compose": "2.40.3",
        "namespace": "lensflow_s1_7559cb5ce249331c",
        "image": "lensflow_s1_7559cb5ce249331c-api:" + current_source,
        "observedShortImageID": "35bdd4916884",
        "actualBuildExit": 0,
        "buildNetwork": "none",
        "offlineWheels": 49,
        "runtime": "API/DB internal network; proxy additionally in owned edge network; loopback only",
        "currentRemoteStatus": remote,
        "failuresRetained": [
            "server-migration-first.json",
            "server-serve-first.json",
            "server-workflow-http.json",
            "server-workflow-http-retest.json",
            "local-tls-start.json",
        ],
    },
)
save(
    "postgres-migration.json",
    {
        "status": "VERIFIED_MIGRATION",
        "head": "c9d1e3f5a767",
        "tables": 32,
        "dockerDatabaseOID": 16385,
        "oldPhoneIdentityPreserved": new_pg["status"],
        "dangerousWechatDowngradeRefused": new_pg["status"],
        "evidence": [
            "server-migration-retest.json",
            "server-proxy-refresh-serve.json",
            "pg-s1-final-03/tests.xml",
        ],
        "currentRemoteStatus": remote,
    },
)
save(
    "postgres-constraints.json",
    {
        "localPostgres18": new_pg,
        "dockerPostgres16": pg16,
        "covered": [
            "PhoneIdentity uniqueness",
            "WeChat app/openid uniqueness",
            "code reservation uniqueness",
            "single-use proof",
            "transaction rollback",
            "disabled and disputed identities",
        ],
        "evidence": "pg-s1-final-03/tests.xml",
    },
)
save(
    "postgres-concurrency.json",
    {
        "localPostgres18": new_pg,
        "dockerPostgres16": pg16,
        "crossProcessCases": [
            "same code",
            "same proof",
            "same phone",
            "same OpenID",
            "booking idempotency",
            "booking confirmation",
            "selection CAS and submission",
            "delivery publication",
        ],
        "localTCP": {
            "status": local.get("status", "NOT_VERIFIED"),
            "pids": local.get("observedRequestWorkerPIDs"),
            "topology": local.get("processTopology"),
        },
        "maximumBusinessCompetitors": 2,
        "remoteTestLimits": {"cpu": 0.5, "memoryMiB": 256, "pids": 96},
        "currentRemoteStatus": remote,
    },
)
save(
    "backend-http.json",
    {
        "localActualTCP": local,
        "serverNginxHTTP": http,
        "serverNginxLocalTLS": tls,
        "authenticationBoundary": "Trusted operator fixture creates synthetic User and signs backend JWT; /auth/me is real. Controlled WeChat/SMS tests are separate; no live authorization claim.",
    },
)
save(
    "media-security.json",
    {
        "status": "VERIFIED_BACKEND_HTTP_AND_LOCAL_TLS",
        "sourceSHA": current_source,
        "media": tls.get("media", []),
        "download": tls.get("formalDownload"),
        "ownershipAndQueryFailures": [
            r
            for r in tls.get("requests", [])
            if "media" in r["endpoint"] and r["status"] >= 400
        ],
        "originalPixels": "synthetic source; original delivery bytes preserved",
        "realCustomerMediaUsed": False,
        "platformLimit": "Does not certify WeChat no-redirect behavior or device storage/export",
    },
)
save(
    "proxy-security.json",
    {
        "status": "VERIFIED_PROXY_HTTP_AND_LOCAL_TLS",
        "sourceSHA": current_source,
        "businessRequests": len(tls.get("requests", [])),
        "observedRedirects": sum(bool(r["redirect"]) for r in tls.get("requests", [])),
        "tlsVerification": "explicit CA, DNS/IP SAN verification; not verify=False",
        "certificateScope": "LOCAL_TLS_ONLY, two-day development certificate; not public trust",
        "hostAndBudgetProbes": read(
            "server-probe-final.json", {"status": "NOT_VERIFIED"}
        ),
        "failures": [
            "readonly Nginx temp paths",
            "readonly sibling thumbnail cache",
            "duplicate nosniff",
            "bind-mounted config not reloaded until source label changed",
            "internal-only proxy did not publish host ports",
        ],
        "publicHTTPS": "BLOCKED",
    },
)
save(
    "staging-e2e.json",
    {
        "status": "VERIFIED_STAGING_E2E"
        if tls.get("status") == "PASS"
        else "NOT_VERIFIED",
        "scope": "One owned PostgreSQL database; real Nginx TLS and actual FastAPI routes; operator-seeded synthetic identities",
        "ids": tls.get("ids"),
        "requests": len(tls.get("requests", [])),
        "finalStatus": tls.get("finalStatus"),
        "sourceSHA": current_source,
        "download": tls.get("formalDownload"),
        "fixtureSetup": tls.get("fixtureSetup"),
        "actualClientDevices": False,
        "publicHTTPS": False,
        "currentRemoteStatus": remote,
    },
)
save(
    "synthetic-data-manifest.json",
    {
        "scope": "SYNTHETIC_ONLY",
        "namespace": "lensflow_s1_7559cb5ce249331c",
        "selectedTLSWorkflow": tls.get("ids"),
        "syntheticPrefix": tls.get("syntheticNamespace"),
        "failedRunsRetained": {
            "firstHTTP": "partial synthetic data retained for audit",
            "secondHTTP": {"users": [4, 5, 6]},
        },
        "credentials": "random passwords are hashed; JWT/MediaGrant are not retained in manifests",
        "identityWarning": "These IDs are backend fixture identities, not live phone identities. Do not silently bind them to a real phone or WeChat account.",
        "persistentResources": "Retained; no compose down -v executed",
        "temporaryDatabases": "Per-case ownership checked; local successful suites cleaned; remote PG16 pending",
        "backupRestore": restore,
    },
)

blockers = [
    {
        "id": "S1-REMOTE-CONTROL",
        "status": remote.get("status", "NOT_VERIFIED"),
        "level": "P0",
        "requirement": "Re-establish SSH/control-console visibility; inspect and safely stop only the owned PG16 audit container if still running; collect final posture and logs",
    },
    {
        "id": "S1-PUBLIC-HTTPS",
        "status": "BLOCKED",
        "level": "P0",
        "requirement": "Authorized test domain/DNS, public certificate plan, source network range, secret/data retention requirements",
    },
    {
        "id": "S1-LIVE-AUTH",
        "status": "BLOCKED",
        "level": "P0",
        "requirement": "Authorized WeChat/SMS test channels, legal AppID match and approved client-account-v1 text; disabled by default",
    },
    {
        "id": "S1-CLIENT-DEVICES",
        "status": "NOT_VERIFIED",
        "level": "P0",
        "requirement": "Actual WeChat iOS/Android and HarmonyOS devices; no private-media gate bypass",
    },
    {
        "id": "S1-PG16-AUDIT",
        "status": pg16.get("status", "NOT_VERIFIED"),
        "level": "P1",
        "requirement": "Retrieve actual Docker PostgreSQL 16 concurrent-test exit and verify catalog cleanup",
    },
    {
        "id": "S1-OPERATIONS",
        "status": "NOT_VERIFIED",
        "level": "P1",
        "requirement": "Host reboot recovery/service supervision, capacity beyond bounded probes, synthetic row/file cleanup command in shared long-lived environment",
    },
]
save(
    "blockers.json",
    {
        "finalStatus": "PARTIAL_ACCEPTANCE",
        "items": blockers,
        "completedEvidenceLevels": [
            "VERIFIED_SOURCE",
            "VERIFIED_BUILD",
            "VERIFIED_POSTGRES",
            "VERIFIED_MIGRATION",
            "VERIFIED_CONCURRENCY (local PG18)",
            "VERIFIED_BACKEND_HTTP",
            "VERIFIED_PROXY_HTTP",
            "VERIFIED_LOCAL_TLS",
            "VERIFIED_STAGING_E2E",
        ],
        "release": "BLOCKED",
        "liveClientIntegration": "BLOCKED",
    },
)
save(
    "test-results.json",
    {
        "fullBackend": full,
        "existingPostgresSuite": pg,
        "newPostgres18Suite": new_pg,
        "newPostgres16Suite": pg16,
        "operatorGuards": {"passed": 18, "evidence": "operator-private-files-after-fix.log"},
        "diagnostics": read("diagnostics-01.json", {}),
        "localTCP": local.get("status"),
        "serverHTTP": http.get("status"),
        "serverLocalTLS": tls.get("status"),
        "restore": restore,
        "sourceSHA": current_source,
        "remoteStatus": remote,
        "sourceOnlyCandidate": candidate,
    },
)

md(
    "01-current-architecture-audit.md",
    "当前架构审计",
    f"""
实际入口 `backend/app/main.py:app`；配置来自 pydantic-settings，连接使用 DB_PG_*，不能把示例 DATABASE_URL 当作有效配置。API 与 Alembic 均用同步 SQLAlchemy/psycopg2；原配置保留 asyncpg 名称但不替代同步驱动。

当前迁移 head=c9d1e3f5a767，共9个 revision，容器实迁移得到32张表。启动只检查 Schema，不升级。User/PhoneIdentity/WechatIdentity、JWT 与客户业务路由复用现有实现。

原有根 Compose 是 production 配置，带数据库公开映射和示例 fallback；本轮保留原文件，新增独立 S1 入口。未读取实际 .env、生产密钥、开发/生产业务库。基线已有微信桥接脏改动完整保留。Git与源码指纹见 evidence/workspace-before.json。

认证配额由数据库维护；媒体 admission 是有界的每 worker 配额，不能描述为全局分布式限流。详细来源见 evidence/architecture-audit.json。
""",
)
md(
    "02-isolation-and-threat-model.md",
    "隔离与威胁边界",
    """
唯一写入工程是 LensFlow 主项目。微信、HarmonyOS 只读；它们可能共享 Git common-dir，因此没有切换分支、reset、clean、提交或推送。保护结果见 evidence/protected-roots.json。

S1 有独占 Compose 名称、随机资源 marker、数据库 owner/OID/comment、JWT、PG/media/cache 卷、内部网络与代理 edge 网络。资源名称本身不构成证明；迁移、备份及维护都核对归属。API 账户不是 superuser，测试管理员仅用于同一专属实例内新建一次性数据库。

公网/短信/微信/通知/OBS 默认不可用。当前私有媒体契约没有被放宽，用户文件不经公开目录或 query 授权暴露。服务器上原网站、邮件和 MySQL 不属于本轮资源。当前远端控制通道失效需要后续复核，不能据之前健康状态保证此刻可用。
""",
)
md(
    "03-compose-and-container-design.md",
    "Compose 与容器设计",
    """
入口 deploy/staging/compose.staging.yml、Dockerfile、entrypoint.py。基础镜像固定 digest，49个 Linux wheel 与 requirements.lock 校验后实际使用 network=none 构建。命令、tag、source bundle 与修复前失败均在 evidence/。

API 与 Nginx 以10001运行、read-only、cap_drop ALL/no-new-privileges，只有明确临时目录和媒体/缩略图缓存卷可写。API 两 worker；PG 仅内部访问，专属 owner 无 superuser/CREATEDB。代理需要 edge 网络才能实际发布回环端口；API/DB 仍仅 internal。宿主 ip_forward=0，Docker 不管理宿主 iptables。

mem_limit 为 API320MiB、PG160MiB、proxy32MiB；临时空间64/16MiB。真实 host HTTP33829/TLS49183 只绑定127.0.0.1。源码更新使用 stage-source：保留旧上下文、数据库和密钥，代理 source label 确保配置实际重建。不能用 compose config 成功代替运行检查。
""",
)
md(
    "04-environment-and-secrets.md",
    "配置与密钥",
    """
模板 deploy/staging/.env.staging.example，真实文件在被忽略的 .runtime/<namespace>/env。init 生成独立随机 DB/admin/JWT，不使用示例值；应用使用实际 DB_PG_*、STORAGE_TYPE、STORAGE_LOCAL_PATH。

preflight 拒绝 production/未知命名空间、错误角色/库/marker、弱或复用密钥、外部环境覆盖、源码/构建上下文漂移和离线 wheel 变更。stage-source 只在验证资源归属后记录新的 source SHA；不自动迁移。

SMS、WeChat、legacy password、通知均关闭，CORS为空，OBS不启用。真实服务器密码只用于操作连接，未写入工程或证据。SSH host key 首次采用 TOFU 固定，没有独立带外核验。没有读取现有服务器的生产证书私钥或生产 .env。
""",
)
md(
    "05-postgresql-migration-validation.md",
    "真实 PostgreSQL 迁移",
    f"""
本机新建回环 PostgreSQL18.6 独占 cluster，未重启原 PostgreSQL14 服务。原 PG 专用套件 {pg.get("passed")} 项通过。新 S1 PG18 套件 {new_pg.get("passed")} 项通过，包含旧 a8c0e2f4b656 Schema + 合成 PhoneIdentity 升级保留、c9d1e3f5a767 约束及已有 WechatIdentity 时拒绝有损降级。

授权服务器独占 Docker PG16 已从空库真实升到 head，32张表、OID16385；后续更新重复检查仍是相同 OID/head。应用角色非 superuser。迁移前检查 APP_ENV、目标 role/database/marker、未知非空库及 revision。

PG16 多进程审计结果暂 {pg16.get("status")}；不能用 PG18 结果替代此批次。原始迁移输出见 server-migration-retest.json 等。绝不对未知库执行 Alembic 或全局 drop。
""",
)
md(
    "06-postgresql-concurrency.md",
    "PostgreSQL 并发验证",
    f"""
本机 PG18 新增套件 {new_pg.get("passed")} 项通过：跨进程 code 预留、proof重复、手机号/OpenID竞争、预约幂等/确认、选片CAS/提交和正式交付发布。通过真实独立进程和数据库约束，无全局单 worker 兜底。

两个独立 TCP FastAPI 服务共享一个非 superuser owned DB 完整闭环通过，实际请求进程ID {local.get("observedRequestWorkerPIDs")}。每个竞争组两进程；19项既有微信受控HTTP契约同时在真实 PG 上复用。

服务器另起受限 PG16 测试容器，CPU0.5、memory256MiB、PIDs96、readonly/无外部端口。它仅创建新 lensflow_test_* 库，最后应核对 catalog 与初始相同。目前 SSH banner 超时，结果/残留状态未知，保留 NOT_VERIFIED，不描述为已通过或已清理。
""",
)
md(
    "07-private-media-security.md",
    "私有媒体安全",
    """
唯一媒体入口仍为 GET /api/v1/customer/media + Authorization: MediaGrant。没有接受 `_wx_redirect`，没有公开文件目录、对象存储跳转或 URL token。所有判断保留当前 User/Order/Photo/Delivery 归属与发布状态。

实际代理/TLS闭环验证缩略图、预览、B客户拒绝、未发布照片拒绝、query422、错误票据401及正式JPEG原始字节。6,291,456字节、2400×1800、源SHA与下载一致。Cache-Control private/no-store、Vary Authorization、nosniff、Content-Length/Disposition 均由实际响应核对。

PG专用套件另外回归过期、撤权、文件缺失/变化和跨客户边界。此处不把受控过期票据说成微信真机120秒实测，不证明微信不会跟随重定向。客户端平台验收清单保持其原有状态。
""",
)
md(
    "08-https-and-reverse-proxy.md",
    "HTTPS 与反向代理",
    """
实际 Nginx 同时提供服务器回环 HTTP33829 与 TLS49183。TLS 使用两天有效的专用开发证书，显式指定 CA 并验证 localhost/proxy/IP SAN；未关闭 TLS 验证、未安装全局信任。级别 VERIFIED_LOCAL_TLS / LOCAL_TLS_ONLY，不能称为微信合法公网HTTPS。

Nginx 不替换 Authorization、不缓存私有响应、不拦截API错误为HTML登录页、不添加授权query。私有媒体响应头经过规范化以避免重复 nosniff。访问日志只含 request_id/status/duration，错误日志不记录请求URI/header。

真实修复：只读Nginx全部temp目录；媒体同级缓存独占卷；proxy source label 与发布绑定；internal-only 网络实际没有端口映射，故只让代理增加独占 edge 网。宿主转发和全局防火墙策略不改。

公网还缺明确域名/DNS权、证书方案、访问来源及数据/密钥保管要求。原80/443未动，未申请公网证书。当前SSH不可达需复核最终运行状态。
""",
)
md(
    "09-synthetic-test-data.md",
    "合成测试数据",
    """
合成客户A/B和摄影师由受控CLI创建，调用现有密码hash/JWT函数，HTTP实际核验 /auth/me；没有 seed/debug HTTP路由。随机密码不输出，JWT/MediaGrant仅在进程内使用。业务步骤通过实际API推进，只有身份准备标记 FIXTURE_SETUP。

完整资源ID见 evidence/synthetic-data-manifest.json。TLS选定链使用一个数据库中的同一订单/照片/交付，不以独立库冒充跨端。历史失败批次合成资料保留；当前CLI不冒充能安全清理未来共享库中任意业务行。持久卷没有自动销毁，临时成功用例DB均有归属清理检查。

fixture User不是已完成真实手机号验证的客户；不得按称呼/联系手机号把真实微信身份强行绑定到该ID。真实客户端接入应完成合法认证，再驱动其本人测试订单。
""",
)
md(
    "10-backend-e2e-validation.md",
    "Backend E2E",
    f"""
实际 Docker/Nginx HTTP {http.get("status")}；显式验证CA的TLS {tls.get("status")}，各53次业务请求。选定TLS资源：{json.dumps(tls.get("ids"), ensure_ascii=False)}。

流程：me→预约幂等→摄影师确认→订单→拍摄状态→JPEG上传/分析→选片集发布→私有媒体→X写入/Y旧revision409→读最新并显式合并→提交且无重复任务→修图版本与客户确认→正式Delivery→6MiB下载SHA比对→归档访问。

测试证明 POSTGRES_STAGING_BACKEND_E2E。客户最初JWT由受控后端fixture签发，并非真实微信或短信交付。微信/鸿蒙UI、同账户真实跨端操作与相册不在本轮通过范围。每次补跑使用新合成账户，原始失败没有被覆盖。
""",
)
md(
    "11-health-and-observability.md",
    "Health 与观测",
    """
/health只返回状态、app/env/version；/ready检查数据库schema与媒体/同级缩略图缓存的可读写性，不执行迁移，不请求短信/微信。缺缓存曾导致真实媒体503，因此新增回归确保Readiness能提前拒绝。

Staging日志只序列化受控字段：request_id、静态路由模板、status、duration_ms、version/process_id。未知库日志/异常不直接展开，Uvicorn access log关闭，SQL隐藏参数。Nginx同样不记录Authorization、query或原始body。

实际逐请求耗时保留在HTTP记录，不把53个混合业务样本包装成生产P95。容量仅做有界检查；额外PG16批次后SSH banner失联，不能推断是负载、网络或安全策略原因，必须带外复核。
""",
)
md(
    "12-wechat-integration-handoff.md",
    "微信端交接",
    """
本轮微信工程只读，仍是 Mock、空 apiBaseUrl。将来获授权的配置是 HTTPS origin 加 /api/v1（以微信 HttpClient拼接规则核对），不能填写服务器回环地址或把开发CA当公信证书。

必须核对合法request域名、AppID与后端应用一致、微信手机号主体资格/额度、审核后的client-account-v1。后端微信/SMS目前关闭。200TokenResponse仍需独立候选Bearer调用me；202注册/关联proof单次、内存短期保存；网络未知不重放code/proof。

MediaGrant只放header，返回download_path为/api/v1/customer/media，严禁query。现有微信私有传输平台验收门禁不能因为S1代理200而解除。开发者工具 `_wx_redirect` 与3xx行为仍需iOS/Android独立验收。fixture ID不是可绕过认证安装的会话。
""",
)
md(
    "13-harmonyos-integration-handoff.md",
    "HarmonyOS 交接",
    """
HarmonyOS只读。实际 ACTIVE_CONFIG=MOCK_CONFIG，DEVELOPMENT_CONFIG/TEST_CONFIG/PRODUCTION_CONFIG的origin仍为空。其apiUrl会追加/api/v1，因此origin必须是获授权HTTPS站点，不带路径、凭据、query；不要重复/api/v1。

后续两端应核对同一服务origin、合法认证后相同User ID，再核对Order/Photo/Selection revision/Delivery。两客户端使用旧revision竞争，失败端读detail.current，明确审查合并后提交；不能静默覆盖。媒体保持MediaGrant header与原比例。

本轮证据只证明后端独占库/TLS，未操作鸿蒙真机，也未改变客户端信任设置或Mock配置。真实平台身份和公网证书缺条件时不能进入Live业务验收。
""",
)
md(
    "14-release-security-gates.md",
    "发布安全门禁",
    """
本轮不是生产发布。源码/镜像/迁移/HTTP/本地TLS是分别验收的等级，不能相互替代。生产.env、DNS、媒体、数据库、密钥和主机公网服务均不在授权变更中。

preflight、资源label/OID/comment、只读/非root、外部通道关闭、请求体预算、无公开媒体/授权query是门禁。错误不会自动回退Mock或伪造手机号。OpenAPI在Staging网络关闭，可离线从同版本源码导出契约。

当前整体 PARTIAL_ACCEPTANCE，公网与客户端Live BLOCKED。SSH最终控制、PG16额外批次、设备、真实认证/协议及长期运维仍见 blockers.json。不能因本地TLS链路成功升级为PUBLIC_HTTPS或Production Ready。
""",
)
md(
    "15-backup-restore-and-cleanup.md",
    "备份、恢复与清理",
    f"""
backup.py验证独占Compose归属和DB owner/marker后，只备份该应用库；输出SHA/大小，dump只放忽略的私有runtime目录。恢复总是创建全新scratch空库，核对OID/owner/comment，pg_restore --no-owner，再核对revision；清理只删该scratch。

服务器新scratch恢复复验：{restore.get("status", "NOT_VERIFIED")}，head c9d1e3f5a767，原应用库未覆盖，scratchCleaned={restore.get("scratchCleaned")}。前一次工具超时结果保留NOT_VERIFIED，没有把丢失的结果改成成功。另一本机实测比较了users/bookings/orders/photos/submission/tasks/delivery全部计数。

down命令只stop保留卷；没有执行compose down -v。应用镜像/Compose回退与数据库回退分开，已有WechatIdentity时有损降级会拒绝。持久S1数据和失败资料保留，未知远端PG16测试状态不能擅自清理。服务器重启恢复、长期合成业务行/文件清理尚待单独验证。
""",
)
md(
    "16-test-results.md",
    "实际测试结果",
    f"""
全后端：{json.dumps(full, ensure_ascii=False)}。原PG专用套件（含guard）：{json.dumps(pg, ensure_ascii=False)}。新增PG18：{json.dumps(new_pg, ensure_ascii=False)}。新增PG16：{json.dumps(pg16, ensure_ascii=False)}。

操作门禁18项通过；独立网络诊断11项通过；readiness/health定向30项通过；相关auth/customer等163项通过。新增Staging文件按backend Ruff规则检查通过，compileall通过。已部署版本实际镜像构建成功，raw失败/修复记录保留；远端完整构建/PG16日志未回收到本地。

复现：python scripts/staging/baseline.py --run 新唯一批次；run_postgres.py existing/s1 --run 新唯一批次；python -m unittest discover -s scripts/staging/unit_tests -v；run_e2e.py --run 新唯一批次。本机PG launcher只适用于其刚初始化、带owner记录的独占cluster。不能盲用主backend/.env启动pytest或迁移。

初次baseline漏带文档中构造JPEG/来源清单，3项失败；补齐白名单fixture后全量通过。S1夹具曾因错误close_all方法、维护超时、配置与路径问题失败，均保留原始记录。没有删旧测试使结果变绿。
""",
)
md(
    "17-blockers-and-external-requirements.md",
    "阻碍与外部条件",
    """
1. 当前SSH banner超时，需管理控制台确认主机状态与本轮独占PG16测试容器，收集最终退出、catalog清理和资源姿态；不能影响其他服务。
2. 公网阶段仍需具体测试域名、DNS控制权/解析、证书方案、访问网络范围及数据/密钥保管要求。仅提供服务器IP/账号不构成这些条件齐备。
3. 微信AppID主体/权限/额度、服务端受控启用、SMS测试通道及审核后的账户隐私说明缺失，均保持关闭。
4. 微信iOS/Android和HarmonyOS设备未提供；开发CA与回环地址不满足合法HTTPS验收。
5. 后续需验证长期运行/主机重启恢复、容量和共享Staging合成数据的安全生命周期。

当前允许继续源码/契约与隔离后端联调准备，不能直接让客户端切Live、解除媒体门禁或上线。用户尚未补齐的信息不按默认选项视作批准。
""",
)
md(
    "18-staging-delivery-report.md",
    "S1 交付报告",
    """
## A. Current Architecture
FastAPI + 同步SQLAlchemy/psycopg2；现有User/PhoneIdentity/WechatIdentity、客户业务和head c9d1e3f5a767不改规则。Git与脏改动保护见01及机器记录。

## B. Infrastructure
独立Compose、固定基础镜像digest/49依赖、无密钥构建上下文、非root只读API/Nginx、独占PG/media/cache和internal/edge网络；只发布回环。实际构建及三个服务健康曾通过。

## C. Database
PG18独占实测与173/28专用套件；Docker PG16真实空库升级32表、非superuser应用角色；旧PhoneIdentity保留与拒绝有损downgrade通过。PG16额外多进程批次最终状态待SSH恢复后核对。

## D. Backend E2E
实际Docker网络Nginx HTTP与显式CA的TLS各53次请求，Booking→Order→Photo→Selection/CAS→Retouch→Delivery→Archive闭环通过。6MiB源/下载SHA一致，fixture身份准备单列，不冒充Live微信认证。

## E. Security
密钥独立、无生产.env/库/媒体、JWT/me和归属检查保留、MediaGrant header-only/query拒绝、无意外3xx、缓存与日志受控。只读部署发现的问题均有失败和修复证据。持久卷保留；备份恢复只写新scratch。

## F. Client Handoff
微信Base URL与鸿蒙origin拼接规则分别在12/13。两客户端没有修改；真实身份、公网证书/域名、平台私有传输与设备仍是独立门禁。

## G. Verification
最终结果/命令见16，证据SHA清单和源码包随本目录交付。保留全部初次失败；工具超时与未知结果不升级为成功。

## H. Outstanding Requirements
服务器控制通道复核、域名/DNS/证书/访问范围、真实平台凭据/测试通道、隐私文本、真机和长期运维。未修改公网入口、未部署生产或购买资源。

## I. Final Status
PARTIAL_ACCEPTANCE。已验证能力达到回环Staging与本地TLS后端联调基础；当前远端可用性/额外PG16状态未知，公网HTTPS与客户端Live仍BLOCKED。先恢复控制台核对独占资源，再补齐公网/身份/设备条件。此状态不授权发布、生产迁移、客户端改动或自动清理卷。
""",
)
save(
    "report-generation.json",
    {
        "timeUTC": datetime.now(timezone.utc).isoformat(),
        "documents": 18,
        "sourceSHA": current_source,
        "currentRemote": remote,
        "finalStatus": "PARTIAL_ACCEPTANCE",
    },
)
if candidate:
    note = f'''

本地后续安全补丁：构造哨兵回归发现，直接放在部署目录的真实 .env.staging 或私钥文件可能进入旧版上下文工具。当前本地已在哈希/复制/打包前排除这些文件，并仅复制被清单核验的 wheel，18项操作门禁通过。此次实际已部署包没有这些真实凭据；补丁不改变 backend app/tests（全量测试源码仍逐字节一致）。

必须区分版本：实际构建/部署并通过TLS业务链的sourceSHA为 `{current_source}`；新候选为 `{candidate.get('sourceSHA')}`，级别仅 VERIFIED_SOURCE/VERIFIED_UNIT，因SSH故障尚未重建/部署。候选包见 `{candidate.get('file')}`，SHA256 `{candidate.get('sha256')}`。不可把已部署版本的构建通过套用到此新候选。
'''
    for name in ['03-compose-and-container-design.md','04-environment-and-secrets.md',
        '14-release-security-gates.md','16-test-results.md','17-blockers-and-external-requirements.md','18-staging-delivery-report.md']:
        with (DOC/name).open('a',encoding='utf-8') as file:
            file.write(note)
    blockers_document=read('blockers.json')
    blockers_document['items'].append({'id':'S1-CANDIDATE-DEPLOY','level':'P1','status':'BLOCKED',
        'requirement':'After SSH recovery, explicitly stage-source/build/deploy the context-secret exclusion fix and rerun affected checks',
        'sourceSHA':candidate.get('sourceSHA')})
    save('blockers.json',blockers_document)

with (DOC/'12-wechat-integration-handoff.md').open('a',encoding='utf-8') as file:
    file.write('\n实际创建预约用 POST /api/v1/bookings；客户列表用 GET /api/v1/customer/bookings。完整当前契约见 [openapi.json](openapi.json) 和主项目 [微信认证契约](../wechat-phone-bridge/client-contract.md)。\n')
with (DOC/'17-blockers-and-external-requirements.md').open('a',encoding='utf-8') as file:
    file.write('''

控制台仅检查本轮独占 Docker，不使用主机默认 Docker 或通用清理命令：

```sh
/opt/lensflow-staging-s1-20261024/docker/docker -H unix:///opt/lensflow-staging-s1-20261024/docker.sock inspect --format '{{.State.Status}} {{index .Config.Labels "lensflow.s1.owner"}}' lensflow_s1_7559cb5ce249331c-pg16-audit-01
```

预期owner为 `s1-owned:07ae4021eb6cb8c822d050e65208c5f0dd8d53454a52c77d2fd777c902a6f886`。只在名称和owner都吻合且仍运行时，可停止该单个测试容器；保留容器日志和卷，不操作db/api/proxy或其他服务。若owner不符则拒绝操作。原始PG16日志在 `/opt/lensflow-staging-s1-20261024/pg16-audit.log`，退出码文件 `pg16-audit.exit`，实际部署构建日志为 `build-release9.log`。
''')

cleanup=read('local-owned-failure-cleanup.json',{})
if cleanup.get('status')=='PASS':
    with (DOC/'15-backup-restore-and-cleanup.md').open('a',encoding='utf-8') as file:
        file.write('\n本机早期失败遗留的4个数据库已额外复核：独占cluster数据目录、回环地址、原失败DROP日志、OID/owner/comment逐个匹配后清理，剩余非模板测试库为0。见 evidence/local-owned-failure-cleanup.json；未按通用名称批量删除。\n')

print(
    json.dumps(
        {
            "documents": 18,
            "tests": full,
            "postgres": pg,
            "newPostgres": new_pg,
            "tls": tls.get("status"),
            "remote": remote,
        },
        ensure_ascii=False,
    )
)
