# 持续开放认证 02：本地修正与验证记录

本记录只说明 01 停止原因、02 本地修正及本地验证证据。02 使用新的明确授权，根任务派发本记录工作时，其唯一 SSH 正在执行。现已补充引用根任务完成后的实际 `result.json`；本记录没有独立执行或验收远端。服务器证据和业务验收由根任务单独维护。

## 01 已停止并保留原证据

01 唯一 SSH 已实际消耗并关闭，不可复用。其 `initialize-result.json` 记录纯计划校验以 `CONTINUOUS_EXACT_EIGHT_LAYER_LINEAGE_REQUIRED` 拒绝，耗时 0.0 秒；`result.json` 记录 `CONTINUOUS_RELEASE_STOPPED`、`CONTINUOUS_INITIALIZATION_REFUSED`、`connectionClosed=true` 与 `automaticRetry=false`。

停止发生在主机查询及文件操作之前。01 未创建远端发布目录、未上传、未构建镜像、未停止或替换 API，未迁移、建号或修改配置。原 plan、grant、连接起始、初始化及最终收据、原工具和 frozen 文件均保留，不覆写失败历史。

根因是 01 本地生成器在 Windows 中把第 7、8 层 Linux Compose 路径经原生 `Path` 转为反斜杠；旧本地测试与同平台生成的常量比较，未暴露 Linux 接收端差异。远端按原精确八层路径门禁停止是有效保护，02 保留此门禁。

## 02 本地修正

02 独立使用 `scripts/auth_continuous_release/release_02.py` 和 `deploy/auth-continuous/remote_operator_02.py`。前 7 层路径直接复制实际在 Linux 成功的 `wechat-window-01` 收据，第 8 层使用明确 POSIX 绝对路径字符串；所有线上路径均按与准备主机操作系统无关的 Linux 路径契约校验。

producer 的 `prepare()` 与 `load()` 在连接前检查 8 条规范绝对 Linux 路径，并直接调用实际 operation02 receiver 的纯 `validate_linux_paths()` 和 `validate_plan()`。反斜杠、父目录、重复分隔符等会在连接前拒绝；接收端没有放宽精确路径、SHA、身份及授权检查。

| 本地工具 | SHA256 |
| --- | --- |
| 01 原 producer 与其 frozen 版本 | `77622f6b9db1a33b376069500b414c1ab5d0bf7d5c99116f966456eb45daa91a` |
| 01 原 receiver 与其 frozen 版本 | `7d1f114ef396d9642a092e537e60b878b09449d38610b01985d93f7d2c5df0d2` |
| 02 producer | `334e2482e424f0c92131433d9bf255410806565faff7c97ed905d17d44bb70b3` |
| 02 receiver | `d84fe11e86828bfd07fc85046c80644477757b2871f0070c195dc9a9aed17b33` |

## 本地验证证据

根任务已实际完成当前发布工具套件 **148 passed**，Ruff **All checks passed!**。148 是修正后的完整工具套件总数，不与 01 的 73 再次相加；本记录编写子任务没有重跑测试。

本次回归包括实际 01 坏计划包在 producer 连接前被拒绝、实际 frozen 01 两条反斜杠值分别在 receiver 首个纯校验门禁被拒绝、整份 frozen 01 包在时间/主机准入前被拒绝，以及正确收据路径同时通过 Windows 原生投影和显式 POSIX 投影。回归也覆盖非规范路径，并检查 01 原 producer/receiver 与其 frozen SHA 相等。对应新增回归文件为 `test_release_client_02.py` 和 `test_linux_contract_02.py`。

业务源及发布 artifact 未变化，继续引用 [01 local-validation.json](../auth-continuous-01/local-validation.json) 的 **445** 项隔离业务测试：持续 policy 105、持续 services 31、原 SMS/WeChat/pilot/cloud 172、原 Staging/统一认证/双身份/初始设密/邮箱 137。引用文件 SHA256 为 `2629bb3335e594539b73f46674b03d58229a679682e9c15e8202a64ce19cb2a6`。本次修正没有重跑这 445 项，也未将合成供应商/临时数据库结果写成真实供应商或线上业务验收。

| 不变发布身份 | 值 |
| --- | --- |
| source SHA256 | `5caeea6145d2bcb8b993dc443558e459d835d28002d0297474f293e2cbb1a673` |
| release SHA256 | `ab26c3ffa8f14a566fdb3b7d16777dfcd788693a9a174cb77a0d55f965f15a83` |
| context SHA256 | `b970dea55e1494d40150fa7f0626da0655b9320543a42bec14e5a3e8882cf2fe` |
| context 字节数 | 1,013,760 |

## 授权与结果边界

02 plan SHA256 为 `7bf3d510235a82dc2cdabf179198817f41a800c1ecda9dd322d9b3f338a37a7a`。新的明确批准执行窗为 **2026-11-13 10:10:05Z 至 14:10:05Z**（北京时间 18:10:05 至 22:10:05），最多 1 次新 SSH、1 次认证，不自动重试，不挪用 01 预算。这是部署执行窗，不能解释为持续认证运行时的四小时截止时间。

本记录没有新增远端动作、测试、供应商调用或代码变更。仅新增本文件及 `local-validation.json`，核对 JSON 可解析，并对 01 目录原有 27 个文件做写前/写后 SHA256 比较；原 SHA 保持一致。main handoff、acceptance 矩阵、任何 `result.json`、plan 及 grant 均由根任务维护，本记录没有修改。

根任务的实际 02 收据现记录 `CONTINUOUS_AUTH_API_DEPLOYED`，完成时间为 **2026-11-13 10:11:59.890280Z**，`connectionClosed=true`、`automaticRetry=false`、操作器供应商调用 0。收据中的 ImageID 为 `sha256:bec45d3a4bdfa770cc55be324b41d8e87d27143d894f318d178731a39c60e4c8`，API 容器为 `ee60d9bbe999b2df59b14716b0880656497c805bfc80d59174bd3a0f62bfb530`。所引用 `result.json` 的文件 SHA256 为 `63ae1257a30ee906964fa6e464d6765f1420b8b7e7cb78a6c9ab337b6d41a762`。这些字段是实际收据的本地引用，本文件的状态仍为本地修正记录；没有把本记录子任务写成远端执行者，也没有将部署收据扩展为真实短信或微信业务验收。

