# S1-Deploy-V3 阶段验收报告

更新时间：2026-11-01（北京时间）。本报告是当前实施检查点，**不是服务器部署完成证明**。

最新用户澄清见[20](20-project-boundary-and-database-clarification.md)：本项目域名lensflow.icu，HTTPS由CDN；其他项目内容禁止修改。LensFlow无共享MySQL依赖，独立PG账号初始化已有实现；MySQL新建账号请求因缺少管理认证未执行。不能继续把其他域名回环TLS当成本项目CDN故障或默认发起生产修复。

## 结论

最新源码、Linux镜像、三份Docker Archive、真实本地PG16闭环、浏览器联调和容器重启持久化均已完成。更早远端观察确认4CPU、约14.72GiB内存及后续根盘约78.37GiB/可用44.64GiB，均非今日实时容量。H01、H02均获明确批准并实际认证连接，在根目录创建前分别因GUARD_UNIT_FORMAT、GUARD_FOREIGN_DOCKER_UNIT停止。发布归档未接收、尚未部署。H02具体Docker unit状态未保留，不能断言存在运行中daemon。当前652项本地工具测试与Ruff通过，新单次只读核查范围及plan已封存，见[26](26-h02-foreign-unit-stop.md)、[27](27-docker-inventory-scope.md)，状态 **DOCKER_INVENTORY_AUTHORIZATION_REQUIRED**。共享MySQL成功SQL、公网CDN及其他未测项仍NOT_VERIFIED；不修改其他项目，不复用已消费连接。

## 版本身份

- 最新Source SHA256：`0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6`（160个镜像源码文件）。
- 本地Engine Image ID / 平台manifest：`sha256:8df4b957d20cfcc47ccd240c9fdeb958bcc3f10aeaf8ce9e14f7bac6a0f229d0`。
- OCI config：`sha256:68f0cfd2e011373603b26d35869e975e451c4052e387b2cbbea5984b793d1840`。
- 批次：`v3-20261031-003440-pool-fix`；Linux/amd64，Python3.12.15，UID10001，53个固定依赖。
- 三份Docker Archive共309030912字节；实际SHA见[06](06-image-export-validation.md)。未推送registry。

## 测试与故障处理

1. 本轮发现请求refresh持有连接直至BackgroundTasks运行，首轮真实PG Catalog出现503。保留失败证据，并用单槽连接池测试修复前复现TimeoutError。上传commit及响应复制后释放读事务，未扩大连接池。
2. 修复后定向76项通过；完整隔离SQLite回归 **778 passed、1 skipped、34 warnings、675.61秒**。跳过仅Windows不能创建测试symlink；`tests/postgres`此次未执行，不能将778项称为PG专项套件。
3. 实际使用隔离目录 `C:/Users/Chase/AppData/Local/Temp/lensflow-pytest-_xf277z5`，退出后已不存在。未将开发数据库作为pytest引擎。
4. 最新镜像独占PG16/API/Nginx完成80项有界HTTP观察，含真实登录、JPEG像素处理、草稿CAS、保存/缩略图/state筛选、Delivery/MediaGrant和越权拒绝。
5. 两个并发小预览得到200/429，稍后重试200；未取消限流。没有进行高像素峰值或大规模压力测试。
6. `npm run build` exit0；`npm run lint` exit0且4条既有warning。前端源码未变，没有重复执行以前453项组件测试。
7. 实际浏览器覆盖登录到成品预览、切图草稿保留、全局交付库和跨账户拒绝；未用组件测试冒充浏览器。逐个重启PG/API/代理后，数据库和文件SHA保留，无OOM或异常重启。
8. 新部署operator驱动又在全新隔离环境完成真实HTTP/PG验收（`artifacts/staging-deploy-v3/remote-operator-local-02/result.json`）：PG16.15、UTF8/C/C、当前迁移、3个合成订单与3张原图，容器按归属停止并保留卷。该轮未重新做浏览器验收，也不是远端Engine/systemd实测。

## 22项交付答复

| 问题 | 当前实测与结论 |
|---|---|
| 1. 是否识别4核16GiB | 4CPU；OS MemTotal15070.648MiB≈14.717GiB。云控制台精确SKU未查询，不能把OS值称为完整16GiB。 |
| 2. CPU/RAM/盘/Swap | 预检30秒CPU忙约2.465%、可用内存最低13806MiB、Swap1025MiB已用0，无换入换出。后续最新根可用47930671104字节，诊断未重新采CPU/RAM；短窗口非长期容量证明。 |
| 3. 原网站/MySQL/邮件 | 历史三站HTTP200及回环TLS异常均属于其他项目，用户确认禁止修改；不能推断本项目CDN故障。MySQL1045说明有响应但SQL未成功，用户已接受按独立PG继续。邮件unit/端口/greeting不代表收发业务已测。lensflow.icu公网CDN健康未技术核验。 |
| 4. 旧S1残留 | 批准检查的旧目录、默认和旧独立socket未发现；没有泛化扫描或删除未知资源。 |
| 5. 最新源码SHA | 本报告上列0e7ea60a…，不是历史318960…或失败运行的297cb95c…。 |
| 6. 新镜像ID | 本地manifest ID8df4b957…，config68f0cfd2…；不能混淆摘要类型。 |
| 7. 新成品缩略图 | 已包含并在本地真实HTTP及浏览器返回JPEG，512约束、私有响应/权限/缓存已验。 |
| 8. 本地PG验收 | 通过。PG16真实容器、独占库/角色、空库迁移至d0f2a4b6c878。 |
| 9. 远端部署授权 | H01、H02均明确批准并各执行一次部署初检后停止、连接关闭；观察阶段均不具备执行条件。新的单次Docker只读核查尚待批准。历史两次只读预算已消费；B合成登录已批准。 |
| 10. 实际上传字节 | 两个发布归档为0；封存预检程序与非秘密scope已通过stdin发送并内存执行。远端没有LensFlow根目录/镜像导入/PG部署写入。 |
| 11. 服务器镜像导入 | NOT_VERIFIED，未执行。 |
| 12. PG启动/迁移 | 本地成功；远端未创建或迁移。 |
| 13. API/Nginx稳定运行 | 本地健康且重启后恢复；远端未启动。 |
| 14. 资源限制 | 本地API768MiB/1CPU、PG512MiB/0.5CPU、代理64MiB/0.25CPU，1worker/1render/pool2+0，PG20连接；迁移单独768MiB。详见11。 |
| 15. HTTP/Thumbnail | 本地真实通过；远端NOT_VERIFIED。 |
| 16. 成品保存/授权预览 | 本地HTTP与浏览器V2通过，真实文件和SHA；远端未验证。 |
| 17. 最新前端对接 | 本地当前前端→同源代理→新镜像→PG16已实测；远端隧道和公网未测试。 |
| 18. 429/503/OOM/restart | 旧尝试503真实记录并修复；新有界并发429及恢复符合限制。新本地无OOM/异常restart，手动重启已另记录。远端无部署数据。 |
| 19. 原业务受影响否 | 两次历史只读及H01/H02各一次部署初检，均分别获批、关闭；两次部署都在根目录创建前停止，无LensFlow部署写入。没有部署前后比较，不能声称部署后完全无影响。 |
| 20. 可持续运行否 | 远端不具备此结论；需健康、磁盘、Engine与H门禁及部署后稳定性。合成登录4h到期不适合永久演示账户。 |
| 21. 可申请公网HTTPS否 | 可以规划，尚不能批准上线；本轮不改DNS/原Nginx/证书/安全组。 |
| 22. NOT_VERIFIED | 远端上传/导入/PG/API/代理/业务/浏览器、部署后原服务健康、长期峰值、整机恢复、公网HTTPS、真实SMS及两客户端联调。 |

## 后续执行门禁

用户已答复活动域名/HTTPS入口，并确认独立PG继续。当前不索取共享MySQL账号、不修复其他项目证书。H01/H02实际初检均失败关闭，不再依据不完整信息直接申请部署重试。先按[27](27-docker-inventory-scope.md)的新只读范围取得三个unit/daemon/socket事实；独立新plan已封存，明确批准后才能连接。不能借“继续”重用已消费预算或观察阶段，不操作生产扩盘/CDN/共享服务。取得元数据后再形成具体部署适配决定，长期容量、公网及未执行验收仍NOT_VERIFIED。

证据目录：`docs/staging-deploy-v3/evidence/`、`artifacts/staging-deploy-v3/`、`artifacts/staging-build/v3-20261031-003440-pool-fix/build/`。实际截图见[浏览器联调记录](14-frontend-backend-integration.md)。
