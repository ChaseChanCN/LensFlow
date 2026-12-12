# LensFlow Roadshow B2B2C 验收

日期：2026-11-03。范围：主项目、微信、HarmonyOS 的增量公司化改造。前半轮完成本地验收；用户后续独立批准Roadshow-L3-01后，已执行两次固定指纹SSH并完成ECS升级。升级过程未发送短信或消费微信手机号能力；真实用户操作验收单独记录。

## 结果边界

| 层次 | 状态 | 实际证据 |
|---|---|---|
| 后端 Company/Membership/审批/租户隔离 | CODE_COMPLETE / TEST_VERIFIED | 下列隔离 SQLAlchemy/FastAPI 测试 |
| PostgreSQL16 迁移 | REAL_POSTGRES_VERIFIED | `docs/handoff/roadshow-evidence/postgres-migration.json` |
| B端 Web | CODE_COMPLETE / TEST_VERIFIED | 77套494项，全量0失败0跳过 |
| Web实际浏览器 | BROWSER_VERIFIED_ISOLATED_MOCK_SMS | Edge真实渲染 + 独立FastAPI；非DOM截图、非真实短信 |
| 微信公司预约请求层 | VERIFIED_LOOPBACK_REPOSITORY_HTTP_ONLY | 实际生成JS Repository/HttpClient，对真实隔离API读写 |
| Harmony公司预约请求层 | VERIFIED_LOOPBACK_ETS_HTTP_ONLY | 实际ETS Repository/HttpClient，对真实隔离API读写 |
| 本轮微信手机公司预约 | USER_CONFIRMED_REAL_PLATFORM_FLOW | 用户确认微信预约成功、企业Web可见；未独立核对新Booking ID |
| Harmony真机 | NOT_VERIFIED | hdc无设备，unsigned HAP未安装 |
| ECS公司迁移/API替换/新路演认证窗口 | DEPLOYED / VERIFIED | `deployment-01/execute-result.json`、`deploy/roadshow/DEPLOYMENT_STATUS.json` |
| B端真实短信注册与公司审批 | REAL_B_SMS_REGISTRATION_AND_COMPANY_APPROVAL_VERIFIED | 用户实际收码提交＋真实Web审批，公司1/创始人6 |
| 微信公司预约→企业接收 | USER_CONFIRMED_REAL_PLATFORM_FLOW | 用户实际扫码/预约并确认企业端显示；完整照片处理交付仍NOT_VERIFIED |
| 管理员可预约补丁 | DEPLOYED / SERVER_VERIFIED / PLATFORM_INTEGRATION_VERIFIED | 35后端＋16前端＋8本地浏览器检查；真实User6自行保存，用户确认B/微信可见，公开API独立读回包含6 |
| Web公网静态发布 | NOT_VERIFIED | 已封装静态包，尚未审核当前站点静态根目录 |

旧M2-R2的真实客户与微信登录证据属于上一轮；本轮微信公司预约证据来自用户后来实际操作的明确确认。本地测试数据库的合成客户ID5/预约ID2也不等于服务器的真实记录。ECS升级中的实际身份/业务保留由本轮真实备份、独立恢复和迁移前后指纹证明。新Booking编号尚未独立读取，未猜测为3。

## 真实联调续时与可预约补丁

首次窗口过期后，用户单独批准一次同pilot续时；该连接已关闭，截止时间为2026-11-03 22:58:53北京时间，同累计限额未重置。真实B账号User6/公司1已注册并批准；用户确认其已进入企业工作区、微信预约成功并出现在企业端。证据见 `deployment-01/real-business-registration.json`、`real-company-approval.json` 和 `real-company-booking-user-confirmation.json`。没有修改原C User5、Booking2，未新增第二B账号或摄影师。

管理员可预约补丁本地验收：`python -m pytest tests/test_company_tenancy.py -q --disable-warnings --tb=short` 最终35 passed/1 warning/56.80秒；`npx vitest run src/pages/business/CompanyManagement.test.tsx src/components/business/BookingConfirmation.test.tsx` 16 passed；TypeScript/Vite构建退出0；Ruff通过；Lint退出0/4项既有警告。第一次后端运行33通过2失败，原因为新测试误用已有Order的预约和错误预期停用账号403，修正为新建预约与401后再跑通过，没有放宽实现。

`python -m scripts.roadshow.verify_bookability` 在真实Edge和独立FastAPI完成8项交互/读回检查，桌面浅色/390px深色截图见 `bookability-01/`。曾误用根节点主题属性而截图仍为深色，已改为点击实际主题按钮并重新执行、目视检查最终截图；同一隔离数据库重复注册触发过409，随后停止清理并新建隔离实例重验。未将这些失败尝试计为通过。独立测试库/上传/控制文件均随后清理；不影响5188真实联调服务。

新API source32e5191f538f、实际amd64 config bdeee6cf6000，归档及镜像内源码验证通过。用户另行批准scope a8a992e89c6d后，单SSH完成上传SHA、镜像核对、API替换、proxy检查/reload及保护检查并关闭；无迁移、认证配置变更或供应商调用，部署程序未修改成员开关。公网额外GET健康/ready200、新PATCH匿名401通过。用户随后在真实成员界面自行开启保存，明确确认B端与手机微信均可见；独立GET公司1目录返回摄影师User6。此为实际用户平台交互确认＋服务器读回，没有冒充手机截图，未追加预约或供应商调用。证据 `bookability-patch-01/real-user-bookability-verification.json`。

## 后端实际命令

在 `C:\Users\Chase\Desktop\LensFlow\backend` 执行，pytest入口在应用导入前建立 `lensflow-pytest-*` 独立SQLite及上传目录，结束后销毁；开发存储指纹保持一致。以下有重合，不相加为总测试数。

| 命令 | 结果 |
|---|---|
| `python -m pytest tests/test_auth.py tests/test_sms_auth.py tests/test_customer_bridge.py tests/test_photo_access.py tests/test_photo_annotation.py tests/test_company_tenancy.py -q --disable-warnings --tb=short` | 103 passed，10 warnings，139.31秒 |
| `python -m pytest tests/test_company_tenancy.py tests/test_auth_pilot.py tests/test_sms_auth.py tests/test_wechat_auth.py -q --disable-warnings --tb=short --maxfail=3` | 116 passed，12 warnings，215.92秒 |
| `python -m pytest tests/test_orders.py tests/test_photos.py tests/test_selections.py tests/test_deliveries.py tests/test_photo_renditions.py -q --disable-warnings --tb=short --maxfail=3` | 79 passed，1 warning，204.33秒 |
| `python -m pytest tests/test_auth_pilot.py tests/test_auth_staging_profile.py -q --disable-warnings --tb=short`（最后零手机号预算补验） | 34 passed，1 warning，46.34秒 |
| 新模型、schema、服务、路由、迁移、新租户测试的定点 Ruff | All checks passed |

首次回归暴露的旧测试缺少必填company_id已修为显式公司fixture；不是放宽服务端校验。批量授权查询上限从2调整为3，表示用户刷新、实时成员查询、一次批量归属JOIN；50张照片保持常数查询，不按照片逐个查询。原有警告未当作通过数，也未为其扩大重构。

新增租户测试覆盖：

- 真实数据库中的B短信注册、公司待审、平台审批、员工加入/激活、目录公开、C预约、公司分配并生成Order。
- 真实JPEG上传、管理员读取员工订单预览、实际像素导出。
- 跨企业Booking、Order、Photo、预览、缩略图、上传、导出、批量标记、PhotoRendition列表/详情/内容、Delivery下载及MediaGrant申请拒绝。
- 待审核成员、暂停公司、员工只读、停用后同一JWT立刻失去租户访问权。
- C不能转为B；company_admin不能审批平台公司或操作其他公司成员；公共注册不能指定平台/公司管理员。
- 拒绝/重新申请的审核历史、重复审批CAS、数据库部分唯一索引、历史NULL归属保留。
- 新公司必选、跨公司/无效摄影师拒绝、幂等读回，以及原有私有交付/选片权限。

## PostgreSQL16

主目录执行 `python scripts/roadshow/verify_postgres.py`：17项真实检查通过。只创建随机前缀的本地PG容器、网络、卷；使用现有PG16镜像和旧API依赖层作为解释器，当前backend以只读方式挂载，没有重建S1或PG/Nginx镜像。

真实执行e1→f2；比较合成历史User5、Booking2、PhoneIdentity、WechatIdentity与JWT撤销记录前后内容；Booking/Order新company_id均保持NULL。验证PG部分唯一索引、双并发审批仅一次成功、公司管理员不能认领历史未分配预约、真实HTTP预约写入、危险降级拒绝，以及数据库重启后的成员和撤销记录持久性。三个随机资源均按所有者标签核验后清理。

## Web与浏览器

`npm run build`：TypeScript/Vite退出0；最终CSS微调后再次构建通过。`npm run lint`：退出0，4项既有警告。全量Vitest：77文件494通过、0失败、0跳过，186.53秒；相关16套164通过。日志见 `docs/handoff/roadshow-evidence/web/`。

实际Edge CDP连接只创建/关闭本轮页面，没有操作其他标签。`scripts/roadshow/verify_browser.py`完成10项交互，`verify_business_login.py`另完成B短信登录、整页刷新与原生请求层预约读回3项检查。HTTP请求到独立FastAPI，短信为现有仅APP_ENV=test可用的Mock，界面明确显示“未发送真实短信”。

截图位于 `docs/handoff/roadshow-evidence/browser/`：

- `01-company-pending.png`、`02-company-approved.png`。
- `03-photographer-active.png`、`04-company-receives-booking.png`。
- `05-bookings-{1440,390}-{light,dark}.png`。
- `06-live-clients-bookings-390-light.png`、`06-live-clients-bookings-1440-dark.png`。

首轮验收配置继承前端.env的旧localhost:8000导致失败，已在专用Vite配置强制同源隔离代理；未将该失败计为通过。随后又修复合成管理员测试邮箱格式，保留失败结果 `attempt-02-failed.json`。正式生产配置没有为测试修改。

## 原生客户端

微信：typecheck/build/相关8文件ESLint退出0，3套94项通过。实际JS请求层创建预约4（不指定摄影师），同幂等键仍为4，目录/详情/本人列表200，匿名401。证据位于微信项目 `docs/handoff/roadshow-evidence/loopback-http-1793674034442/result.json`。

Harmony：304通过，0失败0跳过；官方Hvigor构建退出0，39.347秒。unsigned HAP：2,103,565 bytes，SHA256 `d33cbfa352ad4e2853ecdf2a1b0de1b685a186b803310b10312bfcc9e884e232`。实际ETS请求层创建预约5（指定本公司摄影师），同键仍为5，读回200，匿名401。证据位于Harmony项目 `docs/handoff/roadshow-evidence/loopback-http-1793674035648/result.json`。

上述Node回环transport不是wx.request官方运行时、手机授权、鸿蒙原生HTTPS或AssetStoreKit真机证明。微信productionenv、Harmony默认Mock配置和已有原生认证实现均保留。

## 清理与失败痕迹

服务器阶段另完成24项新升级器门禁测试，以及同一最终镜像/非超级用户角色的5项真实PG演练：使用实际pg_dump/pg_restore、精确的新升级器指纹算法与迁移字符串。临时容器、网络和卷均已按归属清理。此演练没有重跑完整S1业务栈或重建PG/Nginx。

两个获准SSH均成功关闭。远端真实备份/恢复比对通过，e1→f2后原行、身份、JWT撤销记录不变，历史公司字段均NULL；API/proxy/平台管理员会话及注销401通过。4次有界资源采样约96.3MiB/768MiB，不能当作长期负载或容量测试。原服务/监听端口和PG/proxy容器保持原状态。公网health/ready200、匿名me401、公司目录200已额外只读核验。

本机5188已重新启动并连到新API，实际注册表单/公司目录已验证；官方CLI已生成526,231-byte微信开发预览包，未提审/发布，尚未将其计为手机运行通过。

当前浏览器验收服务已停止，其临时数据库、上传目录和私有控制文件已自动删除；PG演练容器/网络/卷也已核验归属并清理。证据见 `docs/handoff/roadshow-evidence/cleanup.json`。

首次失败启动留下的合成临时目录 `lensflow-roadshow-http-fk1jlk9n` 被保留：自动审批拒绝了其清理命令，返回 `blocked by policy`，没有进一步理由。没有换用其他方式删除，也未因此访问真实开发库或上传目录。该遗留不包含真实用户、真实供应商密钥或真实照片。
