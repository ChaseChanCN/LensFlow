# M2-R1 管理员入口阻断与待批准方案

2026-11-02。本文件为本地变更建议，不授予远端写入许可，也不改变封存镜像/发布包。

## 已核实的阻断

本次单次只读SSH已完成并关闭，预算已消耗。证据 `docs/handoff/m2-r1-evidence/remote-preflight-01/result.json`。

- Engine ID及现有Project符合预期。
- PG/API/proxy均running、healthy，OOM=false、RestartCount=0。
- API仍为旧Source `0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6`。
- PostgreSQL16.15，旧revision `d0f2a4b6c878`。
- `active_admin_with_password=0`。计数条件为role=admin、is_active、email非空、password_hash以bcrypt前缀开头。这不证明users表为空，也不证明完全没有admin角色行；没有读取客户行或密码哈希值。

新发布配置关闭SMS、WeChat、普通密码兼容及旧临时合成登录，仅保留既有管理员密码入口。当前计数不满足该入口的前置条件，不能跳过门禁直接替换API。

## 已确认的账号方案（远端执行尚未获批）

用户已通过 call_bddc2d09ce36462b92583133e97e342e 确认以下方案：仅在现有独立Staging数据库 `lensflow_s1_de6826c95049bd23_app` 创建1个专属管理员。确认的是账号方案，尚未批准数据库写入或部署：

- 拟用登录邮箱：`staging-admin@lensflow.icu`；显示名：`LensFlow Staging Administrator`。该邮箱仅为拟议登录标识，尚未创建或验证邮箱收件能力；用户可指定替代邮箱。
- 新账号role=admin、is_active=true。不修改、提权、合并或重置任何已有用户，不关联PhoneIdentity/WechatIdentity，不赋予宿主MySQL或PostgreSQL管理权限，不复制真实客户资料。
- 使用既有受控管理员创建逻辑 `backend/scripts/create_admin.py::provision_admin` 的校验/哈希语义；若邮箱已存在则拒绝，不覆盖密码、不改变该行角色。明确核对现有数据库身份和批准的账号标识后，才允许单行INSERT。
- 管理员使用独立强随机密码；不得复用SSH密码。密码不进入Git、部署归档、参数列表、证据或聊天。正式执行前应选定仅本机当前用户可读取的凭据交付方式，并单独告知保存位置；不能只有服务端生成而无人能取得。
- 必须先完成经批准的私有备份和独立恢复验证，再进行账号创建；管理员成功登录需在受控认证范围内核验，不把“存在bcrypt哈希”写成实际登录通过。

## 授权边界

用户当前“自己跑”的指示允许自主完成已授权操作，不能把已完成的单次只读预算转换为数据库写权限；原M2-R1任务明确要求远端迁移、镜像替换及认证开关调整另行批准。

账号策略已确认，账号创建纳入新的精确升级审批：固定新API镜像/源码/归档SHA、当前Compose SHA、独立目录、备份/恢复库、一个管理员INSERT、一次d0→e1迁移、仅API替换、有限登录/注销与原服务检查、时间窗/连接次数/止损权限。批准账号策略本身不等于批准部署。

本地执行辅助程序为 `deploy/m2-r1/provision_staging_admin.py`，不进入已封存API源码。运行时要求精确Source/namespace/APP_ENV/profile、非超级用户应用角色、e1版本、单次事务锁、明确账号开关和私密stdin密码；输出仅状态与新User ID。隔离专项及既有注册权限测试18项通过，未在远端执行。

如不允许创建新管理员，保持现有Staging和旧API不变，等待用户提供已存在的获准账号策略或单独批准真实Provider启用。禁止为绕过阻断重新开放公开注册、自选admin、普通密码全放行或Mock验证码。
