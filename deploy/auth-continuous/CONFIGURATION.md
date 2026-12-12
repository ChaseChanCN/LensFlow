# 持续认证配置说明

持续认证保留现有自有Staging部署保护，使用同一PostgreSQL、JWT及身份模型，不通过改环境名称解除限制。所有新增字段在代码中的默认值仍为关闭。**2026-11-13北京时间18:11:59已在本项目云端启用持续模式**，实际回执为[auth-continuous-02/result.json](C:/Users/Chase/Desktop/LensFlow/docs/handoff/cloud-release-evidence/auth-continuous-02/result.json)，source为`5caeea6145d2bcb8b993dc443558e459d835d28002d0297474f293e2cbb1a673`。原试点到期时间不再限制持续模式。

| 字段 | 默认 | 持续开放发布值 |
| --- | --- | --- |
| `AUTH_CONTINUOUS_ENABLED` | false | true |
| `AUTH_CONTINUOUS_SOURCE_SHA256` | 空 | 与镜像真实source及另外两个source绑定一致 |
| `AUTH_CONTINUOUS_AUDIENCE` | closed | public-cn |
| `AUTH_CONTINUOUS_DAILY_BUDGET` | bounded | unlimited（用户明确要求不设费用型全站日上限） |
| `AUTH_CONTINUOUS_ADMIN_USER_IDS` | 空 | 本次仅现有UID5；不创建或提权 |

启用必须同时满足 `APP_ENV=staging`、`STAGING_PROFILE=auth-m2-r1`、新模式完整配置及准确source。仍检查独立PG、owner标记、本地存储、真实Aliyun/WeChat配置、强密钥和无关外部渠道禁用。旧试点保持原来的4小时/白名单/累计保护，未被删除；连续模式关闭后重新执行原政策，不自动延长旧窗口或退还额度。

持续模式允许所有有效中国大陆+86号码注册/登录，微信主体由官方服务端code交换确认。费用型全站每日预算和旧试点累计预算不再关停认证；全站分钟和每号码/IP/设备/账号反滥用频率、重发冷却、OTP尝试上限、一用平台凭据及身份校验继续执行。旧配置中的global-day数字在此模式下不再充当费用上限。没有自动充值逻辑。

密码登录、企业申请/审批、公司成员权限和预约资格不因持续模式自动变化。公开注册不能选择admin；现有管理员短信登录需精确ID、active角色、匹配可信PhoneIdentity和fresh真实登录OTP。UID5微信投影继续只签发客户范围身份，需保留原绑定、Pepper和JWT密钥，并将投影source绑定更新到同一新镜像source。

发布或止损不应回滚到旧Auth镜像或恢复活库。若日后需要关闭公开认证，应在新的精确变更范围内关闭持续模式/供应商准入，保留新镜像与数据；旧试点不会因关闭开关自动续期。持续模式没有运行截止日期，远端发布操作本身仍需短时、单连接的准确授权。

此配置只接通API认证。小程序正式隐私说明、审核和发布状态继续单独记录。
