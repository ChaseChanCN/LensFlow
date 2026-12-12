# LensFlow 持续开放认证 · 增量发布 02

状态：代码与本地验证完成，发布包已封存；远端尚未执行。此文件不是已批准授权。用户已明确选择“所有 +86 用户：短信注册/登录及微信授权”，并明确要求“不采取上限”，据此不设费用型全站每日总量上限。


## 01 已停止及本次修复

01唯一SSH已经消耗并关闭。远端在纯计划校验第一步以 `CONTINUOUS_EXACT_EIGHT_LAYER_LINEAGE_REQUIRED` 停止，耗时0.0秒；代码路径尚未调用主机查询或文件操作。未创建发布目录、上传、构建镜像、停止API、迁移、建号或修改配置。失败的plan/grant/connection-start/initialize-result/result/frozen全部保留。随后独立只读HTTPS确认health/ready200、匿名me401，仅证明原服务可用。

已确认根因是01本地生成器在Windows中把第7/8层Linux路径经原生Path转成反斜杠，旧本地测试与同平台常量比较，未暴露Linux接收差异。本次不删除或放宽远端门禁：

- 使用独立 `release_02.py` 和 `remote_operator_02.py`，01原文件保持原SHA。
- 第1～7层路径直接来自已在Linux成功的wechat-window-01收据，第8层使用明确POSIX字符串。
- producer的prepare/load先检查8条规范绝对Linux路径，再直接调用接收端同一个纯validator及完整结构validator。反斜杠、父目录、重复分隔符等在连接前拒绝。
- 实际01坏计划已作为回归样本，正确计划对Windows加载和POSIX投影均通过；本次本地release套件148 passed，Ruff复核通过。

业务源码、Dockerfile、发布包和费用/公开范围均未变化。新source仍为5caeea…a673，不重新进行445项无变更业务回归。申请1次全新的SSH/认证，绝不复用01预算；使用新的nonce发布目录和独立auth-continuous-02证据目录。

## 本次效果

在现有 `APP_ENV=staging`、`STAGING_PROFILE=auth-m2-r1` 和自有资源保护下新增默认关闭、源码绑定的持续模式。启用后，短信注册/登录、企业入驻认证及微信登录/原生手机号授权不再受旧4小时试点、3个手机号或旧微信主体白名单限制，不再受旧试点累计额度或全站按日费用计数限制。仅接受中国大陆 +86 身份；不改为 Mock，不改运行环境名称。

保留全站分钟限流及每手机号、IP、设备、账号的既有反滥用限制，包括每主体小时/日频次、重发冷却、OTP尝试上限、一用微信凭据、服务端核验和JWT撤销。无自动充值或购买套餐。短信/微信实际费用会随真实使用产生，**没有本轮费用型每日全站硬上限**。

公开注册仍创建普通身份；企业申请、成员审批、预约资格和订单权限保持原业务规则。连续模式的管理员短信准入仅显式允许已有UID5，并要求其现有active管理员、同一可信PhoneIdentity及本人新鲜真实登录OTP；不建号、不提权。原UID5的微信客户投影、绑定和客户范围JWT保持独立，不把管理员权限给微信。

## 固定主机与现有运行目标

- `root@8.138.5.87:22`；主机 `iZ7xvc6kgcbss4vkj304raZ`。
- ED25519：`SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw`，认证前匹配。
- Engine：`12711407-d20e-43a0-817e-81d4f2a255e7`，固定 `/run/docker.sock`。
- Project：`lensflow_s1_de6826c95049bd23`，根 `/opt/lensflow-staging-v3`。
- 当前API容器：`df95db1bf6d6bd4b105d1ebca47c5ace4229d058b79f8e7add26fead862d0ba3`。
- 当前API/构建唯一基底：`sha256:61dc2d95d0d3c682855bcc19687ee061065153d19088186cd0fff1231fc2e2d0`。
- 当前source：`0727129dfe1b0f6d3e44506bc23aa4ccf4aec56b0c7af0b9065ff15fdd493d93`；PG revision仍须 `f3c4a7b9d10e`。
- PG和proxy固定容器/镜像、原服务/端口、站点配置及原8层Compose的路径与SHA全部列在本轮plan，并由forward-02和wechat-window-01实际收据推导。任何冲突/未知资源/不健康原服务在写入前停止。
- API不新开宿主端口，保持回环 `127.0.0.1:47115`、公网 `https://lensflow.icu`。

## 新发布身份与上传

- 新source SHA256：`5caeea6145d2bcb8b993dc443558e459d835d28002d0297474f293e2cbb1a673`。
- release SHA256：`ab26c3ffa8f14a566fdb3b7d16777dfcd788693a9a174cb77a0d55f965f15a83`。
- context SHA256：`b970dea55e1494d40150fa7f0626da0655b9320543a42bec14e5a3e8882cf2fe`，1,013,760字节。
- Dockerfile SHA256：`ceac565f5dce3480b254db58e9c6498e27f903594458050288fc78bed31a6662`。
- 现有create_admin模块SHA不变：`9b78ae1b55b3ffa3ccd1fbed452b18bdb4efccdebbc96e669049172859bd2551`；本轮仅校验该模块，不执行建号。
- 上传仅本轮 `context.tar` 和 `build-inputs.json`，逐文件exclusive create，远端核对字节数/SHA/tar每成员，不上传.env或本机凭据。
- 新目录 `/opt/lensflow-staging-v3/releases/cloud-continuous-5caeea6145d2-<本轮nonce前8位>`，具体全路径封存在plan；0700，文件0600，不覆盖旧目录。

构建仅在现有缓存API基底上替换已审查的应用源码层，源码对比仅8个认证文件新增/修改；不重建依赖、PG、proxy或旧S1系统。新ImageID在受控构建后产生，必须同时满足新source/模块标签、manifest/runtime验证、用户10001:10001和前后Python依赖集合完全相同，才允许替换API；不能用任意镜像替代。

## 连接及时间授权

申请 **1次新的SSH、1次密码认证、最多2个执行channel（initialize/apply）及1个SFTP channel**。客户端总限1800秒，远端从同一 `operationStartedAt` 起总限1200秒（包含初始化、上传、构建、切换、收尾；预留60秒唯一归属新API止损）。从新批准起最多4小时，不自动重连。旧试点及其SSH预算均不复用。

密码使用已由用户提供并允许使用的凭据，经本机原生终端无回显输入，仅驻留内存，不写入argv/env/文件/收据。连接断开、门禁失败、上传失败或执行失败后停止，不挪用预算或自动再连。

**部署授权有截止时间；应用的持续认证模式没有4小时截止时间。** 二者不能混同。准备阶段只生成未批准grant模板，收到对本轮plan的明确批准后才记录绝对UTC授权。

## 操作与保护

1. 核对主机/Engine/现有3个健康容器及owner、8层配置SHA、当前API source、私密配置与运行时全环境聚合一致、站点配置、宿主原服务和监听端口。可用RAM至少2GiB、磁盘至少10GiB。不读取其他项目内容、业务行、容器日志或卷内容。
2. 仅只读查询PG revision；无DDL、迁移、恢复库、客户行编辑或账号操作。当前模型足够，不新增表。
3. 新目录0700，保存原Compose展开配置的私密备份及容器/文件SHA元数据0600；不导出密钥正文。原8层、`.env`和其实际引用的自有私密文件只做校验，原文件不改。
4. 现有Engine内应用层构建：`--network=none --pull=false`、1GiB内存/1GiB内存加交换总限、单核；最多360秒。仅清理Docker本轮构建中间容器（`--rm=true --force-rm=true`），不prune全局资源。新增两条本轮唯一镜像tag，冲突则停止；保留所有旧镜像。
5. 最多4个顺序短暂校验容器（旧/新依赖集合、新source、静态设置）：固定本轮名称/标签，network none、只读rootfs、256MiB、0.5CPU、32PIDs。敏感静态验证env文件仅服务器私密目录0600，按inode校验后清理；短暂容器仅确认本轮归属才清理。
6. 新增第9层 `compose.continuous-auth.json`，完整Compose精确比较：只允许API image及下列8个环境键变更；其余全部一致。

```text
AUTH_CONTINUOUS_ENABLED=true
AUTH_CONTINUOUS_SOURCE_SHA256=<上述新source>
AUTH_CONTINUOUS_AUDIENCE=public-cn
AUTH_CONTINUOUS_DAILY_BUDGET=unlimited
AUTH_CONTINUOUS_ADMIN_USER_IDS=5
LENSFLOW_SOURCE_SHA256=<上述新source>
STAGING_AUTH_SOURCE_SHA256=<上述新source>
AUTH_DUAL_CUSTOMER_SOURCE_SHA256=<上述新source>
```

7. 构建前、切换前核对旧API运行环境与展开配置的全环境聚合摘要，仅返回通过/失败，不输出单手机号摘要或密钥。原JWT密钥、Pepper、AppSecret、AccessKey、签名/模板、DB凭据、UID5、白名单和历史计数均保留；旧试点字段不删除，新模式生效时才按明确政策独立准入。
8. 同一Project/网络/资源限制仅执行一次 `up -d --no-deps --pull never api`；PG和proxy容器、卷、媒体及权限不变。仅本Project proxy一次 `nginx -t` 与一次 `nginx -s reload` 更新上游，不重启proxy或宿主服务。
9. 等待API/proxy真实healthy，核对新ImageID/source/runtime、持续模式开关、8字段精确环境、原配置SHA、PG revision、容器边界、宿主原服务与端口。只做有限回环/公网health/ready/匿名me检查；操作器不发短信、不调用微信供应商、不造业务数据。
10. 失败只允许停止image/project/owner/第9层lineage完全匹配的唯一新API；遇到多个/未知候选不操作。保留目录、镜像、卷、原数据和失败证据；不自动降级旧Auth、不覆盖活库、不全局删除或重试。

## 验证与结束边界

本地已实际完成：新policy105、新services31、原SMS/WeChat/pilot/cloud172、原Staging/统一认证/双身份/初始设密/邮箱137，共445个隔离业务测试通过；新发布工具148个本地边界测试通过，Ruff通过。使用临时数据库/媒体及合成provider；未将这些结果写成线上或真实供应商验收。

部署成功后可在现有Web/微信客户端核对同一真实身份的正常登录；真实SMS或手机号动作应由持有人操作，不能收集OTP/code/Token。既有密码会话和客户投影不旋转密钥、不清空账号数据。收费调用按上述公开持续政策运行，没有本轮费用型每日全站上限。

本次不发布Web、不上传审核/发布小程序、不改CDN/DNS/安全组、宿主MySQL/邮件/Nginx/Docker服务或其他项目，不实施首页/工作台改造或HarmonyOS开发。正式小程序文案/隐私合规与上架仍另行处理，不能用持续API配置冒充已完成平台发布。
