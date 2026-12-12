# H审批前最终工具验证

本文件记录H01之前的验证检查点。H01后续实际获批、初检停止及解析器修正见[23](23-h01-attempt-and-unit-parser-fix.md)；当前新H02范围见[24](24-remote-deployment-approval-02.md)。以下原验证记录保留，不覆盖失败证据。

2026-10-31。当前仅完成本地验证与封存准备，**未批准或执行远端部署**。正式范围见[08](08-remote-deployment-approval.md)，机器计划位于 `evidence/remote-deploy-01/plan.json`。

## 实际执行结果

| 验证 | 结果与证据 |
|---|---|
| 本机资源重新准入 | 用户释放资源后，可用RAM3540.24MiB、项目盘13.63GiB，超过2GiB/10GiB本地门槛；没有终止其他项目或删除历史证据 |
| 新operator的真实PG闭环 | `artifacts/staging-deploy-v3/remote-operator-local-02/result.json`，VERIFIED_REAL_LOCAL_REMOTE_OPERATOR_DRIVER；PG16.15、UTF8/C/C、d0f2a4b6c878、非超级用户、owner marker、3订单/3原图 |
| 驱动的业务链路 | 四账号真实登录、79条序列化HTTP请求记录，另有受限并发/恢复；JPEG像素处理/导出、草稿CAS、成片列表/缩略图、原图SHA、Delivery/MediaGrant与越权；真实API+PG+Nginx，不是mock |
| 本轮停止 | 新测试namespace lensflow_s1_7944481a0833217a；三容器停止前复核归属，卷未删除；见result.cleanup/owned-stop.log |
| 全部V3工具测试 | `python -m pytest scripts/staging_deploy_v3/tests -ra`：**444 passed in8.70s**，日志 `artifacts/staging-deploy-v3/remote-tools-tests-final.log` |
| 静态检查 | `python -m ruff check scripts/staging_deploy_v3`：All checks passed；日志 `artifacts/staging-deploy-v3/remote-tools-ruff-final.log` |
| 工作区保护 | 707个开始前文件重新指纹核对，无缺失；仅本阶段既定5个后端文件改变，前端未变；`evidence/workspace-integrity-before-h.json` |
| 版本身份 | 产品SHA仍0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6；无需重建产品镜像 |

第一次新operator验证被本地资源门槛拒绝，未启动任何服务；失败记录保留在remote-operator-local-01和real-operator-local-01.log。第二次才是真实通过，不覆盖失败证据。

## 独立复核及修正

独立只读复核发现：原观察循环每轮发送完整保护快照和健康两帧，可能先耗尽512帧/2MiB上限，早于承诺的一小时。已修正为每15秒一轮完整保护检查、仅一条摘要，单条完整wire帧上限6144字节。完整snapshot仍采集/比较，摘要包含其SHA，未放宽宿主或输出门槛。

新增即时假时钟测试实际走完3600秒逻辑：240次完整snapshot比较，240条摘要，加ready/result共242帧，每帧及总字节数在现有上限内，正常期限结束。另测超大摘要在输出前拒绝、异常stdin按归属止损。**这是时间预算模拟，不是远端或本地实际等待一小时的稳定性测试。**

同时保留/增加：全部容器检查不按project过滤，以免隐藏外来对象；健康检测拒绝OOM/重启，止损允许停止已确认归属的OOM容器；遇外来project/owner/image/cgroup拒绝停止daemon；失败持久marker阻止自动重启。

## 封存与未验证边界

最终namespace为 `lensflow_s1_7a9895ac53aab131`。12文件操作tar163840字节，SHA `8f5931d0d35b3a8676f259745f97608bbc5723e5a2f4a7a74dfd8f209c65d326`；产品候选tar428165120字节、SHA1f32d4ea...未变，两tar共428328960字节。各文件SHA、入口/Python/OpenSSH/known_hosts、本文件范围及候选身份由最终plan绑定。

两份较早的**本地未授权草稿**完整保留在 `evidence/remote-deploy-preparation-superseded-01`（统一launcher实际Python前）和 `-02`（观察输出修正前）。它们没有grant或SSH start，不能当成连接尝试。唯一当前计划在 `evidence/remote-deploy-01`；不接受旧草稿批准。

尚未执行：ECS独立dockerd/systemd实际启动、导入后ID映射、真实防火墙不变性、回环发布、远端PG迁移/业务/浏览器及部署后原服务对比。这些必须在准确H获批后执行；纯测试不替代它们。

共享MySQL成功SQL、公网CDN、长期容量、整机重启、真实SMS/客户端联调仍NOT_VERIFIED。没有读取共享凭据、修改原服务或其他项目；没有远端上传、创建PG、启动Docker或消耗新的SSH预算。
