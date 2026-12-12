# S1-Build — 本地运行

仅--runtime显式本地验收：新随机namespace/owner、独占PG卷，确认无碰撞；PG健康→空库归属迁移→API ready→loopback proxy→合成CLI fixture。1张640×360JPEG，业务26请求+安全9请求+额外1次grant；无并发压测。原业务接口未改。最终仅按owner+project精确停止本轮容器，保存数据卷，不prune。未运行则不复用RD的SQLite/旧PG成果冒充。

时间：2026-10-24T11:56:58.439325+00:00。V2 source SHA256：`f1864d0818fda300cd2a5479fddd59b4fbeec359d541128d1b27c2071491ad5e`。
