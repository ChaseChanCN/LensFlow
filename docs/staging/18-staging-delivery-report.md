# S1 交付报告

## A. Current Architecture
FastAPI + 同步SQLAlchemy/psycopg2；现有User/PhoneIdentity/WechatIdentity、客户业务和head c9d1e3f5a767不改规则。Git与脏改动保护见01及机器记录。

## B. Infrastructure
独立Compose、固定基础镜像digest/49依赖、无密钥构建上下文、非root只读API/Nginx、独占PG/media/cache和internal/edge网络；只发布回环。实际构建及三个服务健康曾通过。

## C. Database
PG18独占实测与173/28专用套件；Docker PG16真实空库升级32表、非superuser应用角色；旧PhoneIdentity保留与拒绝有损downgrade通过。PG16额外多进程批次最终状态待SSH恢复后核对。

## D. Backend E2E
实际Docker网络Nginx HTTP与显式CA的TLS各53次请求，Booking→Order→Photo→Selection/CAS→Retouch→Delivery→Archive闭环通过。6MiB源/下载SHA一致，fixture身份准备单列，不冒充Live微信认证。

## E. Security
密钥独立、无生产.env/库/媒体、JWT/me和归属检查保留、MediaGrant header-only/query拒绝、无意外3xx、缓存与日志受控。只读部署发现的问题均有失败和修复证据。持久卷保留；备份恢复只写新scratch。

## F. Client Handoff
微信Base URL与鸿蒙origin拼接规则分别在12/13。两客户端没有修改；真实身份、公网证书/域名、平台私有传输与设备仍是独立门禁。

## G. Verification
最终结果/命令见16，证据SHA清单和源码包随本目录交付。保留全部初次失败；工具超时与未知结果不升级为成功。

## H. Outstanding Requirements
服务器控制通道复核、域名/DNS/证书/访问范围、真实平台凭据/测试通道、隐私文本、真机和长期运维。未修改公网入口、未部署生产或购买资源。

## I. Final Status
PARTIAL_ACCEPTANCE。已验证能力达到回环Staging与本地TLS后端联调基础；当前远端可用性/额外PG16状态未知，公网HTTPS与客户端Live仍BLOCKED。先恢复控制台核对独占资源，再补齐公网/身份/设备条件。此状态不授权发布、生产迁移、客户端改动或自动清理卷。


本地后续安全补丁：构造哨兵回归发现，直接放在部署目录的真实 .env.staging 或私钥文件可能进入旧版上下文工具。当前本地已在哈希/复制/打包前排除这些文件，并仅复制被清单核验的 wheel，18项操作门禁通过。此次实际已部署包没有这些真实凭据；补丁不改变 backend app/tests（全量测试源码仍逐字节一致）。

必须区分版本：实际构建/部署并通过TLS业务链的sourceSHA为 `b700feeb54532f91d536d6b6cf032e33fa47e0685fef8bf57aea957cfd037305`；新候选为 `97d8bbc3b45cafa1ae0c109805b7bf77454d0c5de512e2f9e8f369352aee03e5`，级别仅 VERIFIED_SOURCE/VERIFIED_UNIT，因SSH故障尚未重建/部署。候选包见 `artifacts/staging/lensflow-staging-candidate-97d8bbc3b45c.tar.gz`，SHA256 `a5baf5bd85c155301064dda858e6bd5edf0aeee2767166f06b743ed8447249b4`。不可把已部署版本的构建通过套用到此新候选。
