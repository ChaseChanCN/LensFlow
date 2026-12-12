# S1-Build — Compose

增加真实Compose JSON结构适配：映射mount对象、回环端口、环境/命令/镜像源、资源限制，复用原V2策略。纯JSON输入只返回POLICY_PASSED，不冒充真实CLI。actual Compose config须在本地以进程内一次性密钥解析，输出只投影变量名和安全参数，不保存解析后的密钥值。真实结果见compose-validation.json。

时间：2026-10-24T11:56:58.439325+00:00。V2 source SHA256：`f1864d0818fda300cd2a5479fddd59b4fbeec359d541128d1b27c2071491ad5e`。
