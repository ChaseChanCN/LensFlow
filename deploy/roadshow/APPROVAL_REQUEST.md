# Roadshow 增量升级申请（尚未批准，尚未执行）

本申请与历史S1、M2-R1、M2-R2全部授权独立。2026-11-03本地代码、真实PG16迁移、真实浏览器、两端请求层及增量包已验证；此文件本身不是执行许可。

## 固定目标

- SSH `root@8.138.5.87:22`；ED25519 `SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw`，不接受新指纹或自动替换known_hosts。
- Engine `/run/docker.sock`，预期ID `12711407-d20e-43a0-817e-81d4f2a255e7`。
- 唯一Compose Project `lensflow_s1_de6826c95049bd23`。
- 唯一业务库/应用角色 `lensflow_s1_de6826c95049bd23_app`；预期当前revision `e1a3b5c7d989`。
- 现有API源码预期为M2-R2 `933d83ab28e1122e7b283b0dc584a5a18f621355a2faffffcc94cdbe19024f1f`，实际平台镜像config `sha256:7fa1c4e3e2e06b7b2cd48462c6ed951f52b278d2ff2b002a4d8190e603882069`。这些是历史已知值，必须在新连接重新核实；不同则停止。
- 不安装或重启Engine，不改变网络/卷/宿主服务归属。保留其他项目、宝塔网络、MySQL、邮件、SSH、宿主Nginx、CDN、DNS与安全组。

## 已冻结交付物

确切source、镜像manifest/config摘要、archive SHA/大小和Web包摘要在同目录 `RELEASE_MANIFEST.json`。API包只写新的 `releases/roadshow-589647a43224-01`，该目录必须不存在；历史R1/R2与第一次候选包保留。

- API source：`589647a432244b48bb89761b57e09271dd2756ad44ef6b7d38b92f2566ea8420`。
- API tag：`lensflow-roadshow:589647a432244b48bb89761b57e09271dd2756ad44ef6b7d38b92f2566ea8420`。
- Linux/amd64 config digest：`sha256:8bf8182188ae89b314f957678610ae27a2a897c6625af82a98a032493d83882f`（远端容器Image应匹配此config，而不是本机多平台manifest摘要）。
- API archive：`520d950fef89884ee00fdf911722980c3a7f64fd0352149f35b770197cdd0201`，165,709,824 bytes。
- 仅导入这一份API镜像，不重建/导入PG或Nginx。
- 新overlay以同目录 `compose.override.template.json` 为精确基底，只在获准后私密填充新grant ID、UTC起止、B/C手机号和既有OpenID摘要；模板缺值时拒绝渲染。没有新端口、网络、卷、资源限额或JWT/Pepper字段。
- B端Web包已备妥但**不包含在本次服务器静态发布范围**。当前静态根目录尚未核实，不得猜测、覆盖原站或擅自接管CDN入口。

## 连接与门禁

拟批准后最长4小时，记录绝对UTC起止，不自动延长。最多两次新SSH，各一次认证：上传与只读门禁900秒；上传校验成功后的执行/观察1800秒。不自动重连、不将第二连接挪作第一次的重试。可使用此前明确提供的SSH凭据自行认证，凭据不入命令、仓库或日志。

第一连接只核验固定主机/Engine/Project和本项目db/api/proxy的image、owner、mount、network、资源限制，三个Compose文件SHA、原服务固定属性/端口、health/ready/匿名me；不读取其他项目配置或日志。只读数据库元数据/revision/大小、当前库归属和User5/Booking2/身份/撤销记录的受控指纹，不导出客户行。读取本项目必要的私密环境仅在后续获准变更时本机/服务器私密内存使用，不输出或更换JWT/Pepper/现有提供商密钥。

沿用R2资源准入：可用RAM至少2GiB；可用磁盘至少3GiB且容纳归档、备份/独立恢复与安全余量。原服务、归属、修订或资源不足均停止写入；过期pilot的认证503为已知边界，不得伪装成已恢复真实认证。

## 第二连接允许的变更

1. 核对上传成员与远端SHA，导入单一API镜像，核对amd64 config/source/非root运行用户。
2. 新目录0700、私密文件0600；新私有备份子目录必须不存在。只停止本Project旧API冻结写入，不停止PG/proxy或其他服务。
3. 对本项目业务库做真实custom格式备份，校验目录和SHA；只在同一独立PG实例内创建新的恢复检查库 `lf_roadshow_restore_589647a43224_01`，恢复并核对Schema/数据摘要。此库必须原先不存在，核验后关闭连接保留，不覆盖活库。
4. 复核原用户/身份/撤销/历史业务摘要；以本项目应用角色仅执行 `e1a3b5c7d989 → f2b4c6d8e090`。禁止重新跑初始化、旧迁移、自动归属或新建平台管理员。
5. 原Compose、R1 override、R2 private override按原顺序保留，最后添加新Roadshow override，仅覆盖api的固定image/source与下述明确获准认证值；保留PG卷/媒体/JWT/所有稳定Pepper/原API资源限额/已有edge与隔离网络。
6. `compose up -d --no-deps api`仅替换API。最多一次本项目proxy `nginx -t`及reload用于解析新上游；不替换其镜像或配置，不改宿主Nginx。
7. 验证health/ready200、匿名me401、公开公司目录、原平台管理员可恢复会话、原C客户授权链保持；有限观察OOM/RestartCount/内存磁盘与原服务状态。失败保留备份/数据，按归属只停止本轮新API。

## 新路演认证授权（需一并明确批准）

- 新独立 `roadshow-*` ID和绝对UTC窗口，最多4小时。默认关闭，不能复用旧m2r2-*或把旧截止改晚。
- 两个经用户同意的自有手机号：原C端 `158****2836`，新企业创始人 `134****2836`。完整号码只在私密配置，不在此文件/证据/URL中。
- B手机号作为严格业务子集；不能把真实User5改为B管理员。只允许该新手机号经真实短信注册一个新的B账号与一份公司申请；审批由现有平台管理员按真实业务界面完成。
- 最多2条单段SMS（注册/登录共享累计限额；供应商失败/不确定也消耗槽位，不自动补发），沿用既有日/分钟/手机号/IP/device/account限流；不购买套餐、不充值。若需要更多短信或第二位B手机号，必须重新明确范围，不能擅自扩大白名单。
- 微信仅原C客户已有OpenID，最多20次原生身份请求，**手机号交换预算0**。不调用getPhoneNumber或新建微信身份，不消耗未确认的免费/付费额度。原C客户可wx.login恢复后选择公司预约。
- 本轮最多一份真实公司申请与一份该客户自有预约，无批量造数据、提权旧账号或导入真实客户照片。
- 手机/页面验证码由用户本人输入；不放聊天、日志或调试接口。真实手机配合不足时如实记NOT_VERIFIED，不用Mock充当真平台验收。

## 止损与回退

迁移前失败且已确认数据库仍为e1，可重启同一旧M2-R2 API恢复原状态；不得复用旧Auth更早镜像。迁移后失败停止新写入并保留f2、备份和证据，不直接启动会忽略租户的旧API。只要Company存在，downgrade主动拒绝。覆盖活库、删除表/卷、数据恢复或改变既有归属需要另外精确批准，不在本范围。

本申请没有授予Web公网发布、微信上传审核、鸿蒙真机安装、无限期认证开放或任何其他项目操作权限。获批后仍须在新窗口内满足全部门禁；任何实际差异或未知归属均停止，不自动重试。
