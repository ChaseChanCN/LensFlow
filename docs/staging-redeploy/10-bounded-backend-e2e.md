# S1-RD — 有界业务验收

生成于 2026-10-24T10:00:32.204651+00:00。

新增真实FastAPI TestClient测试：临时SQLite、3合成用户、1预约/订单、1张640×360JPEG、发布选片、CAS409/重新读取/明确保持选择、提交、修图确认、正式交付及下载字节一致。每批最多40请求/120秒，不自动重试，不创建公开fixture路由。服务器、PG16、Nginx均未执行此链。/ready在SQLite用例明确跳过，不能声称Staging readiness通过。

本轮 V2 source SHA256：`bd72fb343b0be1458a92ffcb186c3f6532352f01173f90ba57e449e2d9855a6f`。

证据目录：`evidence/`；旧S1/S1-R/S1-R2/S1-RB仅为历史，不证明当前远端状态。
