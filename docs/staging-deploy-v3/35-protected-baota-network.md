# 宝塔网络保护边界确认

2026-11-01 用户明确回复：“宝塔创建，保留为受保护网络”。答复引用：`current-chat:user-reply:call_2d03837aae554a19b6b1ae1ce94edc93:question0`。

该答复将 34 中唯一未知归属对象确定为既有受保护资源，未授予远端写入或新增连接权限。

| 项目 | 已核实基线 |
|---|---|
| 名称 | baota_net |
| ID | 17e96223c2a87cdac11d7cfbd7bdd3de32c84eb2a2ebd3fbb68abd6bebad1e38 |
| 驱动 | bridge |
| 子网 | 172.19.0.0/16 |
| 原始 owner / Compose Project | null / null |

新适配器必须保护该对象的 ID、名称、驱动、子网和现有归属标签。不得删除、改名、重建、复用、连接本轮容器或补打标签。默认 bridge、host、none 同样保留。新 namespace 使用独立网络，部署前再检查子网及名称冲突。

调查依据仍为 `evidence/engine-resources-02/diagnostic-result.json`。历史调查、授权和失败记录不覆盖。已有单次连接预算均已消耗；当前仅继续本地工具适配和测试。实际远端镜像导入、PostgreSQL、FastAPI、Proxy 与业务闭环仍为 `NOT_VERIFIED`。
