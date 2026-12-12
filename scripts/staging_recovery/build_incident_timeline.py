"""Evidence order is not a causal sequence. Never derive event times from filenames."""

from .common import OLD, cli, load


def build(root):
    rows = [
        (
            "baseline",
            "server-initial-audit.json",
            "既有主机与监听端口快照；不证明所有原业务健康",
            "host/original services",
            True,
            "OBSERVATION",
            "BEFORE_S1",
            True,
            False,
        ),
        (
            "daemon",
            "../03-compose-and-container-design.md",
            "独占 Docker 环境曾建立",
            "/opt/lensflow-staging-s1-20261024",
            True,
            "FACT",
            "BEFORE_INCIDENT",
            True,
            False,
        ),
        (
            "pg16-migration",
            "server-migration-retest.json",
            "PG16 空库迁移到 c9d1e3f5a767，OID16385",
            "owned PG16/application DB",
            True,
            "FACT",
            "BEFORE_INCIDENT",
            True,
            False,
        ),
        (
            "http",
            "server-workflow-http-final.json",
            "HTTP 业务链53请求完成；早期失败仍保留",
            "owned API/proxy/PG16",
            True,
            "FACT",
            "BEFORE_INCIDENT",
            True,
            False,
        ),
        (
            "tls",
            "server-workflow-tls-final.json",
            "显式CA本地TLS业务链完成；不代表公网HTTPS",
            "owned loopback TLS",
            True,
            "FACT",
            "BEFORE_INCIDENT",
            True,
            False,
        ),
        (
            "restore",
            "server-restore-fresh-retest.json",
            "独占新scratch恢复通过，原库未覆盖",
            "owned scratch DB OID17406",
            True,
            "FACT",
            "BEFORE_SSH_FAILURE",
            True,
            True,
        ),
        (
            "pg16-extra",
            "../06-postgresql-concurrency.md",
            "额外受限测试容器启动的历史记载；最终结果未取回",
            "lensflow_s1_7559cb5ce249331c-pg16-audit-01",
            True,
            "OBSERVATION",
            "BEFORE_SSH_FAILURE_REPORTED",
            False,
            False,
        ),
        (
            "ssh-timeout",
            "ssh-banner-retest-02.json",
            "TCP后等待SSH banner超时；未发送凭据",
            "8.138.5.87:22",
            True,
            "OBSERVATION",
            "FAILURE_OBSERVATION",
            False,
            False,
        ),
        (
            "user-report",
            "freeze-20261024-after-user-reboot.json",
            "用户报告服务器卡死",
            "host",
            False,
            "OBSERVATION",
            "REPORTED_AFTER_PRIOR_OPERATIONS",
            False,
            False,
        ),
        (
            "user-reboot",
            "freeze-20261024-after-user-reboot.json",
            "用户报告已强制重启；重启时刻及效果未核验",
            "host",
            False,
            "OBSERVATION",
            "ORDER_VS_SSH_TIMESTAMP_NOT_VERIFIED",
            False,
            False,
        ),
        (
            "freeze",
            "freeze-20261024-after-user-reboot.json",
            "用户要求冻结，远端待后续复核",
            "all remote operations",
            False,
            "FACT",
            "AFTER_USER_REPORT",
            True,
            False,
        ),
        (
            "patch",
            "source-only-candidate.json",
            "本地上下文安全补丁；未构建部署",
            "local source candidate 97d8bbc3b45c",
            False,
            "FACT",
            "AFTER_SSH_FAILURE_RECORDED",
            True,
            False,
        ),
        (
            "seal",
            "freeze-manifest-20261024.json",
            "原证据与两个归档冻结校验",
            "local evidence",
            False,
            "FACT",
            "AFTER_USER_FREEZE",
            True,
            False,
        ),
    ]
    events = []
    for event, filename, action, target, remote, certainty, relation, completed, cleaned in rows:
        json_evidence = filename.endswith(".json")
        payload = load(root, OLD + "/" + filename) if json_evidence else {}
        timestamp = (
            payload.get("timeUTC", "TIME_NOT_VERIFIED")
            if event == "ssh-timeout"
            else (
                payload.get("recordedAt", "TIME_NOT_VERIFIED")
                if event == "seal"
                else "TIME_NOT_VERIFIED"
            )
        )
        events.append(
            {
                "id": event,
                "time": timestamp,
                "source": ("docs/staging/" + filename[3:])
                if filename.startswith("../")
                else OLD + "/" + filename,
                "action": action,
                "target": target,
                "remote": remote,
                "exitCode": payload.get("exit", "NOT_RECORDED"),
                "logEvidence": json_evidence or event in {"daemon", "pg16-extra"},
                "completionEvidence": completed,
                "cleanupEvidence": cleaned,
                "certainty": certainty,
                "incidentRelation": relation,
            }
        )
    # The freeze record has the recording time, not the reboot/report event time.
    recorded = load(root, OLD + "/freeze-20261024-after-user-reboot.json")["recordedAt"]
    return {
        "ok": True,
        "status": "VERIFIED_LOCAL_ANALYSIS",
        "events": events,
        "userFeedbackRecordedAt": recorded,
        "rootCause": "NOT_VERIFIED",
        "order": "DOCUMENTARY_ORDER_ONLY; unknown event times are not inferred",
        "missing": [
            "incident host metrics",
            "kernel/OOM logs",
            "PG16 final exit/log",
            "reboot timestamp",
            "post-reboot service/database verification",
        ],
    }


if __name__ == "__main__":
    raise SystemExit(cli(build))
