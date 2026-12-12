# Roadshow Bookability Patch 01：管理员可预约设置

状态：PREPARED，尚未批准，尚未连接服务器。历史 Roadshow 升级和续时的三次连接已经消耗，不复用任何旧授权。

## 变更成果

新增独立 `PATCH /api/v1/company/members/{membership_id}/bookability`，仅已审核公司的有效管理员可修改本公司已激活摄影师或管理员的 `is_bookable`。严格布尔值，禁止角色、状态和公司字段；身份和审批时间保留。现有公开摄影师目录及预约校验已经包含可预约管理员，不改客户身份、既有订单和租户规则。

成员管理新增管理员自身的“允许客户预约”和“保存预约设置”。普通摄影师沿用既有成员审核/设置。不会自动开启 User6 的预约开关；上线后由公司管理员在界面自行选择。

## 固定目标和包

- `root@8.138.5.87:22`，ED25519 `SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw`。
- Engine `/run/docker.sock`，ID `12711407-d20e-43a0-817e-81d4f2a255e7`；唯一 Project `lensflow_s1_de6826c95049bd23`。
- 当前 API 容器必须为 `c0d94cfda7de02a2c8dd54fbf4abdff35a55111c5d38c5cf23e43d3899edd8a9`，镜像 `sha256:8bf8182188ae89b314f957678610ae27a2a897c6625af82a98a032493d83882f`，source `589647a432244b48bb89761b57e09271dd2756ad44ef6b7d38b92f2566ea8420`。
- 新 source `32e5191f538f06bff24a249acaaee7eea4675db9a0383962665c77898c4b5781`；tag `lensflow-roadshow:32e5191f538f06bff24a249acaaee7eea4675db9a0383962665c77898c4b5781`。
- Linux/amd64 image config `sha256:bdeee6cf60007d1becf5b04131e75430ddc055cb239a11f0498913d9e88ae583`。
- 本地归档 `artifacts/roadshow/20261103-113150-32e5191f538f/lensflow-roadshow-api.docker.tar`，165710336 bytes，SHA256 `1b710619dd5b7b239bd56063fcc9638fa8b3d582b4ea27edd24fb57e07068a88`。
- 新专属目录 `/opt/lensflow-staging-v3/releases/roadshow-bookability-32e5191f538f-01`，必须原先不存在；新目录0700、文件0600。

## 一次连接及操作范围

最多一次新的 SSH、一次认证、客户端900秒/远端870秒。从新批准起最长4小时，记录绝对UTC窗口，不自动重连。允许沿用已明确提供的SSH凭据自行认证，凭据不入仓库、argv、环境变量或日志。

先重新验证固定主机、Engine、Project、db/api/proxy身份、owner、资源限制、端口、网络与挂载；保护原网站、MySQL、邮件、SSH和Docker服务的原状态。读取五层Compose文件和.env的SHA、Compose展开值仅在远端内存比较；不导出秘密。仅在本项目PG执行只读revision查询，必须为f2；不读取客户行。RAM至少2GiB、磁盘至少3GiB，原服务和HTTP健康均通过后才写入。

同一连接内，上传一份API归档，远端核对SHA，导入并验证确切镜像config/source/非root用户，执行无网络的镜像内源码验证。目标image tag已存在或目录冲突时停止，不覆盖。

保留现有五层配置及.env原字节：原Compose、M2-R1 override、M2-R2 private override、Roadshow private override、auth-window-01。仅追加新目录内第六层 `compose.api-patch.json`，只能改变API的image和两个源码身份环境字段 `LENSFLOW_SOURCE_SHA256` / `STAGING_AUTH_SOURCE_SHA256`；完整展开配置比较中任何其他变化均停止。

只以 `compose up -d --no-deps --pull never api` 替换一个API，保留db/proxy容器、卷、媒体、网络、JWT/Pepper、认证白名单/额度/截止时间。允许一次本项目proxy的 `nginx -t` 和reload刷新上游；不修改其配置/镜像及宿主Nginx。

验证回环及公网health/ready200、匿名me401、公司目录200、新PATCH接口匿名401；再比对原服务、容器资源/网络/挂载和五层文件SHA。不会调用真实SMS/微信，不访问验证码或客户Token，不自动注册、建号、审批、创建预约或修改成员设置。

## 数据和认证边界

**不执行任何数据库迁移/恢复/直接业务写入。** 本补丁只使用f2已有字段，数据库备份与恢复点保持原样。现有认证窗口仍截止2026-11-03 22:58:53（北京时间）；同一pilot累计SMS2/微信身份20/手机号交换0，不续时、不清零、不增额。

Web仅本机5188更新，不包含公网静态发布；WeChat/Harmony客户端不需要修改。其他项目、宝塔网络、宿主MySQL/邮件/Nginx、CDN、DNS、安全组均不在范围。

## 失败和回退

任何资源、归属或文件差异都停止。API替换前失败保留旧API；替换后失败仅在确认精确新image、owner和新Compose层均匹配时停止本轮API，保留归档/卷/证据。不自动回滚、删除资源或恢复活库。旧Auth镜像不启动；后续修复/重试须另行授权。

## 已执行本地验证

35项真实隔离SQLite/HTTP公司权限测试通过；16项前端测试通过；TypeScript/Vite构建、Ruff通过；Lint退出0，有4项既有警告。实际Edge＋独立FastAPI验证8项：管理员开关、目录读回、C预约、B分配生成Order、关闭后拒绝新预约且保留已有订单、刷新持久性、桌面浅色/390px深色无横向溢出、无未捕获页面异常。真实短信和微信调用为0。本地API镜像与归档已验证。

精确程序：`scripts/roadshow/bookability_patch.py`、`deploy/roadshow/remote_bookability.py`，复用现有 `scripts/m2_r1_ops/common.py` 的主机保护检查；所有输入在 `bookability-patch-01/bindings.json` 封存。准备和测试不建立远端连接。
