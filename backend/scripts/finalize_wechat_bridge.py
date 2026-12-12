"""Aggregate real test/workspace evidence. Never connects to any application database."""
# ruff: noqa: E501
# Embedded Markdown intentionally keeps human-readable paragraphs intact.

import hashlib
import json
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs/wechat-phone-bridge"
EVIDENCE = DOCS / "evidence"


def load(name):
    return json.loads((EVIDENCE / name).read_text(encoding="utf8"))


def save(name, value):
    (EVIDENCE / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf8")


def changes(before, after):
    old = {file["file"]: file["sha256"] for file in before["files"]}
    new = {file["file"]: file["sha256"] for file in after["files"]}
    return [
        {
            "file": name,
            "kind": "added" if name not in old else "modified" if name in new else "deleted",
            "sha256": new.get(name),
        }
        for name in sorted(old.keys() | new.keys())
        if old.get(name) != new.get(name)
    ]


def reconcile_results():
    """Use actual successful non-PG cases and the actual fixture-correct PG rerun.

    Failed raw runs remain immutable. This is a case-level aggregation, not a
    claim that one pytest invocation completed green.
    """
    selected, provenance = {}, []
    sources = [(f"full-shard-{index}.xml", False) for index in range(3)]
    sources.append(("postgres-fixtures-rerun.xml", True))
    for filename, postgres in sources:
        for case in ET.parse(EVIDENCE / filename).getroot().findall(".//testcase"):
            is_postgres = case.attrib.get("classname", "").startswith("tests.postgres.")
            if is_postgres != postgres:
                continue
            key = (case.attrib["classname"], case.attrib["name"])
            assert key not in selected
            assert case.find("error") is None and case.find("failure") is None
            selected[key] = case
            provenance.append(
                {
                    "classname": key[0],
                    "name": key[1],
                    "source_junit": filename,
                    "outcome": "skipped" if case.find("skipped") is not None else "passed",
                }
            )
    initial = ET.parse(EVIDENCE / "full-tests-initial-failure.xml").getroot()
    expected = Counter(
        (case.attrib["classname"], case.attrib["name"]) for case in initial.findall(".//testcase")
    )
    assert Counter(selected.keys()) == expected, "A prior case is missing, duplicated or renamed"
    root = ET.Element("testsuites")
    suite = ET.SubElement(
        root,
        "testsuite",
        {
            "name": "verified-case-level-aggregate",
            "tests": str(len(selected)),
            "errors": "0",
            "failures": "0",
            "skipped": str(sum(case.find("skipped") is not None for case in selected.values())),
        },
    )
    suite.extend(selected.values())
    ET.ElementTree(root).write(EVIDENCE / "full-tests.xml", encoding="utf-8", xml_declaration=True)
    save(
        "final-test-provenance.json",
        {
            "scope": "Case-level aggregate; not a single green pytest invocation",
            "raw_initial_failure": "full-tests-initial-failure.xml",
            "raw_fixture_discovery_failure": "full-tests-parallel-fixture-failure.xml",
            "cases": provenance,
        },
    )
    (EVIDENCE / "full-tests.log").write_text(
        "Verified case-level aggregation; not fabricated single-run stdout.\n"
        "Non-PostgreSQL cases: full-shard-0/1/2.xml and raw .log files.\n"
        "PostgreSQL cases: postgres-fixtures-rerun.xml and raw .log file.\n"
        "The earlier nested-fixture setup errors are superseded only by those actual rerun cases.\n"
        f"All {len(selected)} unique original case names are present exactly once.\n",
        encoding="utf8",
    )


def main():
    reconcile_results()
    before, after = load("workspace-before.json"), load("workspace-after.json")
    protected = []
    for prior, current in zip(before["roots"][1:], after["roots"][1:], strict=True):
        result = {
            "root": current["root"],
            "source_changes": changes(prior, current),
            "head_unchanged": prior["head"] == current["head"],
            "status_unchanged": prior["status"] == current["status"],
        }
        assert (
            not result["source_changes"] and result["head_unchanged"] and result["status_unchanged"]
        )
        protected.append(result)
    save("protected-workspaces.json", protected)
    cases = ET.parse(EVIDENCE / "full-tests.xml").getroot().findall(".//testcase")
    failures = [
        case.attrib["name"]
        for case in cases
        if case.find("failure") is not None or case.find("error") is not None
    ]
    skipped = [case for case in cases if case.find("skipped") is not None]
    bridge = [
        case for case in cases if case.attrib.get("classname", "").endswith("test_wechat_auth")
    ]
    assert cases and bridge and not failures
    summary = {
        "status": "PASS",
        "tests": len(cases),
        "passed": len(cases) - len(skipped),
        "skipped": len(skipped),
        "failures": failures,
        "bridge_tests": len(bridge),
        "skip_reasons": dict(
            Counter(case.find("skipped").attrib.get("message", "") for case in skipped)
        ),
        "scope": "Actual SQLite FastAPI/JWT tests and controlled WeChat HTTP; no live paid API",
        "real_wechat": "NOT_VERIFIED",
        "postgres_execution": "NOT_VERIFIED",
        "business_database_migrated": False,
    }
    save("test-summary.json", summary)
    changed = changes(before["roots"][0], after["roots"][0])
    extra = [
        "backend/.env.example",
        "backend/scripts/audit_wechat_bridge.py",
        "backend/scripts/export_wechat_contract.py",
        "backend/scripts/finalize_wechat_bridge.py",
    ]
    save(
        "changed-files.json",
        {
            "sources": changed,
            "support": [
                {
                    "file": name,
                    "sha256": hashlib.sha256((ROOT / name).read_bytes()).hexdigest(),
                }
                for name in extra
            ],
            "documentation": [
                str(file.relative_to(ROOT)).replace("\\", "/")
                for file in sorted(set(DOCS.glob("*")) | {DOCS / "delivery-report.md"})
                if file.is_file() or file.name == "delivery-report.md"
            ],
        },
    )
    report = f"""# 微信手机号桥接交付

已在主项目实现原生手机号 code → 微信可信手机号 → 现有 client User/JWT 桥接。默认禁用，真实凭据、平台权限、额度、微信/真机和部署 HTTPS 均 NOT_VERIFIED；没有上线或迁移业务数据库。微信与 HarmonyOS 源码、Git HEAD 和状态均与起始快照一致，见 evidence/protected-workspaces.json。

## 客户端交接

- `POST /api/v1/auth/wechat/phone-login`：独立 phone_code + login_code，200 返回 TokenResponse，202 返回 registration_required / link_required 和短期证明。
- `POST /api/v1/auth/wechat/register`：证明、称呼、明确 accept_terms 和 consent_version，201 返回固定 client 身份。
- `POST /api/v1/auth/wechat/link`：证明 + 旧邮箱密码 + 明确 accept_link，200 保留原 User ID。短信和微信使用同一 PhoneIdentity。
- 成功后仍调用 `/api/v1/auth/me` 核对 id/role/is_active；预约、订单、照片等规则没有改动。

准确 DTO、响应、错误及 retry 语义见 [client-contract.md](client-contract.md)，实际 [OpenAPI](openapi.json) 已生成，200/202 和私密 422 的模型分别描述。配置在 backend/.env.example，真实 .env 未修改。

## 身份边界

不会按旧 User.phone 自动匹配；新用户明确同意后注册。已有 PhoneIdentity 遇到未绑定微信身份，需要独立旧账户证明；纯手机号旧账户没有该证明时要求支持恢复，不接受刚由同号获得的短信 JWT 绕过。号码回收/争议策略及现有短信通道的边界在 [security-and-recovery.md](security-and-recovery.md)。

微信身份是既有 User 的绑定，不是第二套客户。Code/proof 摘要、跨进程占用和限流、一次性确认、数据库唯一约束及短期有效期均已实现。稳定平台 token 在进程内安全缓存，同进程合并刷新，TLS 验证开启，不跟随重定向，不重放未知消费 code。原始 code、session_key、平台 token、密钥不落库；SQL 参数和认证错误脱敏。

## 已执行验证

- 全量后端：**{summary["passed"]} passed / {summary["skipped"]} skipped / 0 failed**，共 {summary["tests"]} 项，其中新增桥接 **{summary["bridge_tests"]}** 项。
- 实际 FastAPI TCP HTTP 在临时数据库中验证微信注册/JWT/me、短信复用同一客户、预约 pending、本人列表和他人详情 403；没有真实微信或短信调用。
- 临时 SQLite 迁移升降级、旧 PhoneIdentity 保留、并发单消费/单建号、禁用/角色、回收隔离、确认/重放/超时/应用不匹配、恶意输入和日志脱敏通过。
- 新增认证实现、测试、迁移和证据脚本 Ruff 通过。少量已有文件的旧导入/长行格式诊断未作为业务改动清理。
- PostgreSQL 新迁移离线 DDL 生成通过，**实际 PostgreSQL 执行未验证**；跳过原因按原样保存于 evidence/test-summary.json。

最终 JUnit 在 evidence/full-tests.xml，是按唯一用例名核对的真实执行结果聚合，**不是单次全绿运行声明**；每个用例的来源见 final-test-provenance.json。原始分组输出在 full-shard-0/1/2.log，正确加载 PostgreSQL fixtures 的目录重跑在 postgres-fixtures-rerun.log。首次串行全量有一项测试在收集时生成未来时间，约 14 分钟后执行时已变成合法时间，因而失败；只修复了测试构造时机，产品代码未因此改变，原始失败保留于 full-tests-initial-failure.*。随后分组入口未加载嵌套 PG fixtures，产生 158 项设置错误，原始记录也保留；这部分已用明确 pyproject 配置和目录入口实际重跑，得到正确的跳过结果。临时分组驱动归档为 evidence/parallel-runner-initial.py.txt，不作为正式测试入口交付；标准复验入口仍为 backend 下的 `python -B -m pytest`。所有测试使用主项目 .agentwork 下独占临时目录，已有测试隔离护栏确认业务数据库和上传文件指纹不变，退出清理测试沙箱。

## 实际文件与剩余事项

逐文件 SHA 和新增/修改状态见 evidence/changed-files.json。实现位于 backend/app/api/v1/wechat_auth.py、schemas/wechat_auth.py、services/wechat_api.py、services/wechat_auth.py、models/wechat_auth.py；集成配置、模型导出、路由、SQL 参数脱敏、readiness 和测试隔离支持也列入清单。

新增迁移 c9d1e3f5a767 只创建认证支持表；部署方必须审核后单独迁移，存在微信绑定时降级会拒绝。没有修改 User/PhoneIdentity 的现有唯一约束，没有修改预约 DTO 或业务状态规则。

仍需真实授权测试环境：服务端 AppID/AppSecret、主体资格/权限/额度、隐私说明、实际 HTTPS 和可信代理；真实 code 消费、跨方式同一客户、微信前端接入及 iOS/Android 真机；独占 PostgreSQL 运行与多进程压力测试。账号恢复人工流程尚无公共实现，不能把技术同意版本当成已完成法务审核。任务到此停止，不修改两个客户端。
"""
    (DOCS / "delivery-report.md").write_text(report, encoding="utf8")
    manifest = [
        {
            "file": file.relative_to(DOCS).as_posix(),
            "bytes": file.stat().st_size,
            "sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
        }
        for file in sorted(DOCS.rglob("*"))
        if file.is_file() and file.name != "file-manifest.json"
    ]
    save(
        "file-manifest.json",
        {"captured_at": datetime.now(timezone.utc).isoformat(), "files": manifest},
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
