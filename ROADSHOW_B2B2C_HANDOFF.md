# LensFlow Roadshow B2B2C 交接

日期：2026-11-03。本地三端公司化核心已实现，并完成真实数据库/API/浏览器闭环。用户随后批准了Roadshow-L3-01；现已完成ECS真实备份/独立恢复检查、e1→f2迁移、单API替换与受限认证配置。用户已通过真实短信注册新B身份User6，公司1已在真实Web界面获批；用户随后明确确认微信公司预约成功、企业端能看到。手机部分为用户实际操作确认，尚未独立核对新Booking ID，不与本地合成记录混用。

当前发布状态见 `deploy/roadshow/DEPLOYMENT_STATUS.json`。首次升级两个SSH、独立获批的续时一次SSH和可预约补丁一次SSH均已使用并关闭，不可重连或挪作其他操作。续时后的认证窗口截止北京时间2026-11-03 22:58:53；同一pilot累计最多2条短信、20次已有微信身份请求、0次手机号交换，没有清零额度。Web仅本机5188可用，未公网发布。

用户在真实联调中指出创始管理员不可进入摄影师目录，已完成补丁：管理员身份与可预约开关分离，允许公司管理员设置自身是否可预约。35项后端、16项前端测试及实际Edge/独立API闭环通过；用户另行精确批准后，单连接已成功部署source32e5191f538f/amd64 config bdeee6cf6000并关闭。该补丁不迁移数据库、不自动开启User6、不改变认证窗口；回环/公网健康和新接口匿名401通过。用户随后自行开启保存并确认B端与手机微信均可见，公开目录独立读回包含User6。详见 `ROADSHOW_BOOKABILITY_FIX.md`。

配套文件：`ROADSHOW_API_CONTRACT.md`、`ROADSHOW_ACCEPTANCE.md`、`deploy/roadshow/APPROVAL_REQUEST.md`、`deploy/roadshow/RELEASE_MANIFEST.json`。各客户端详细文件清单见主项目 `docs/handoff/ROADSHOW_WEB_HANDOFF.md`，微信和Harmony各自 `docs/handoff/ROADSHOW_*_HANDOFF.md`。

## 已实现的最小业务链

1. B端短信注册时强制选择创建或加入公司，不能提交全局角色。创建公司与待生效创始成员在验证码消费事务中落库。
2. 平台管理员审批公司。pending→approved与创始company_admin激活是同一事务，重复/并发审批返回冲突。
3. 新员工申请加入已审核公司，默认pending/staff/unbookable。该公司管理员审核后设为摄影师并允许客户预约。
4. 微信、Harmony搜索已审核工作室，查看介绍，选择该公司摄影师或跳过，携带company_id提交原有Booking接口。
5. 对应公司Web收到预约；company_admin选择本公司可预约摄影师确认，摄影师只能接受本人。原有CAS与Order创建保留，Order继承Booking.company_id。
6. 原有照片上传、分析、图库、选片、修图、成品库、正式交付工作流保留，授权统一从真实Order归属追溯。

## 数据模型与历史兼容

新增 `Company`、`CompanyMembership`、追加式 `CompanyReview`。公司名NFKC/空白规范化后casefold唯一；数据库外键、状态检查约束、公司用户唯一约束和pending/active用户部分唯一索引共同约束并发。

公司状态pending/approved/rejected/suspended；成员状态pending/active/rejected/disabled。拒绝不删除公司或历史审核，创始人可重新提交；员工被拒绝/停用后需重新申请。员工接口不能授予company_admin或降权创始管理员。

迁移 `f2b4c6d8e090`，前置 `e1a3b5c7d989`。仅给Booking/Order增加可空company_id，照片/成品/交付沿既有Order关系继承租户。没有自动把历史数据分给第一家公司，没有改Photo/RetouchVersion的业务结构，也没有改JWT、手机号/微信Identity或Pepper。

历史NULL-company订单仅原摄影师、原客户及既有授权平台元数据规则可访问。未分配历史预约不再公开给所有摄影师；由原客户保留读取和平台后续明确归属处理。公司管理员不能认领这类预约。已有B账号可通过原显式“密码+短信”关联证明后进入公司绑定；不会仅凭历史phone字段自动合并身份。

真实ECS User5、Booking2与既有身份已在批准的只读指纹及升级备份/恢复核对中检查；e1→f2后原业务行、身份与撤销记录保持一致，历史Booking/Order的company_id均为NULL，没有自动归属或角色转换。

## 权限矩阵

| 身份 | 公司业务 | 写入/导出 | 审核权限 |
|---|---|---|---|
| 平台admin | 保留既有全局订单元数据权限；不新增私有像素读取权 | 不因审批权限获得摄影师媒体接口 | 公司入驻/拒绝/暂停/恢复 |
| 有效company_admin | 本公司全部预约/订单 | 本公司上传、分配、修图、交付 | 本公司员工与摄影师，不能审批平台公司 |
| 有效photographer | 本公司本人订单、本人/未分配待确认预约 | 本人授权工作；确认只能分配自己 | 无成员/平台审批权 |
| 有效staff | 本公司只读订单与预览 | 不允许租户写入或导出 | 无 |
| 待审/停用成员或暂停公司 | 只读本人申请状态；保留显式历史订单例外 | 无租户权限 | 无 |
| C端client | 本人预约、订单、已发布选片与获授权交付 | 保留现有C端确认/选片操作 | 不可升级B身份 |

权限由数据库当前状态决定，不信任JWT角色声明、请求company_id、order_id或storage_key作为归属证明。订单列表、详情、照片媒体、上传、导出、批量标记、成品、交付下载与MediaGrant链路均有校验。员工停用不必等待旧JWT过期即失去租户访问权。

## Web界面与路由

新增 `/company/status`、`/company/members`、`/platform/companies`、`/bookings`，原摄影业务统一经过BusinessRoute的auth/me和business/session门禁。待审用户进入状态页；平台admin进入公司审批页。

App移除 `/client`、`/booking` 及客户页面导入/导航/注册业务。原 `/orders/:id/selection` 成为B端只读选片状态；交付页迁至photographer模块；B端修图页移除客户反馈提交与“确认全部修图”。后端C端API保留给原生客户端。用户已有未提交的client源文件保留在工作树，未挂路由或发布为页面。

现有设计系统、摄影工作台与人物粒子算法保留。首页只将消费者预约入口改为企业入驻入口。

## 主要修改文件

后端新增：

- `backend/app/models/company.py`、`schemas/company.py`、`services/companies.py`、`services/tenancy.py`、`api/v1/companies.py`。
- `backend/alembic/versions/f2b4c6d8e090_company_tenants.py`。
- `backend/tests/test_company_tenancy.py`、`tests/tenant_fixtures.py`。

后端适配：

- `models/{__init__,booking,order}.py`、`schemas/{booking,order}.py`、`main.py`。
- `api/v1/{bookings,orders,photo_renditions,deliveries,todos}.py`。
- `services/{customer_workflow,photo_access,photo_annotation,schema_readiness,sms_auth}.py`。
- `core/{config,auth_pilot}.py`、`backend/.env.example`。
- 相关历史工作流、短信、微信、批量标记测试：显式补足新预约公司fixture，不放宽接口校验。

工程验收与发布准备：`backend/scripts/roadshow_demo.py`、`frontend/vite.roadshow.config.ts`、`scripts/roadshow/`、`deploy/roadshow/`。旧S1/M2镜像与工具保留，新包位于 `artifacts/roadshow/`。

## 路演操作顺序

通过新精确发布审批并验证后：

1. 企业测试手机号在B端注册，选择创建工作室；验证码只在页面输入。
2. 现有平台管理员在独立浏览器会话打开公司审核，审批该申请。
3. 创始人刷新公司状态后进入企业工作区。
4. 第二位受控B身份申请加入，公司管理员审核为可预约摄影师。当前只提供了一个新的真实B手机号；本地已用两个明确的合成B身份验证此步骤，第二位真实员工的短信身份尚未验收。
5. 原C客户在手机微信恢复已有身份，选择获批公司，可跳过摄影师并提交预约；公司Web刷新即可收到。
6. 有可预约摄影师后由公司管理员分配确认，再展示原有订单、照片、修图与交付工作流。

本机工程复现可启动 `backend/scripts/roadshow_demo.py --control-file <项目.agentwork/roadshow下的新私有路径>`，配合 `frontend/vite.roadshow.config.ts`。它强制临时SQLite、仅回环API、Mock短信、随机合成管理员，30分钟自动停止，不能作为真实供应商或云端路演证明。控制文件含合成测试凭据，仅本机读取，停服自动删除。

本机5188前端现已重新启动，正常TLS校验代理到已升级的ECS API；实际B注册表单和公开公司目录200已补验。没有迁移开发数据库或修改前端生产.env。

## 发布与回退

新的API-only镜像不安装依赖、不重建PG/Nginx；镜像/source/archive身份见RELEASE_MANIFEST。Web静态包仅本地封装，未发布。受限认证增加独立roadshow-* ID、绝对UTC起止、B手机号子集和累计额度；旧m2r2-*不能获得B权限、不能自动延期。新的Roadshow可将微信手机号交换额度设0，仅恢复已绑定客户的原生登录。

首次ECS升级保留原Compose、R1 override、R2 private override，随后另获批追加Roadshow、auth-window与API补丁层；现有PG卷、媒体、JWT及稳定Pepper保持不变。真实私有备份137,688 bytes、SHA256 `e128b3d67f83e5627a316cd784d9d98938e2e62176d4beef822a840835b61c83` 已恢复到独立核验库并比对通过；核验库随后关闭连接并保留。首次升级API config为8bf818，续时保留同一镜像；当前补丁source32e5191f538f、config bdeee6cf6000、容器2178ad04a4f5，完整值见DEPLOYMENT_STATUS。PG/proxy容器、原服务固定属性和端口均未改变，首次升级的平台管理员登录/注销后原Token401已验证，补丁未更换JWT或认证开关。

迁移downgrade在存在Company时主动拒绝。发布失败先停止新增写入、保留新旧镜像和卷、记录现状；不得自动删除公司表、覆盖活库或直接启动忽略租户的旧API。需要恢复时由另行批准的维护流程使用已验证备份，显式处理备份后的新增业务数据。

## 尚未完成

- 第二位B身份真实加入；第一位B User6短信注册及公司1审批已完成。
- 鸿蒙真机验证；微信公司预约与企业接收已有用户实际操作确认，精确新Booking编号独立读取待补。
- 真实云端关闭可预约后的目录变化尚未再次操作；本地真实API/浏览器已验证关闭不影响已有Order，未为补验改动用户刚开启的设置。
- Web公网静态根目录核验及独立发布。
- 完整摄影师分配、真实照片处理至正式交付仍需对应范围的真实业务验收，不把“预约→企业接收”扩写成全摄影流程通过。

服务器增量升级证据在 `docs/handoff/roadshow-evidence/deployment-01/`：两次连接记账、上传/执行结果、24项本地门禁测试、同一新镜像的真实PG备份恢复迁移演练、公网HTTP smoke及实际平台审核UI只读补验。第一次API构建候选、冻结申请与原RELEASE_MANIFEST保留其生成时状态，当前已批准/已部署事实由独立grant、执行回执与DEPLOYMENT_STATUS表示。
