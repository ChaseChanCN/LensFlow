# V3 工作区与构建前基线

当前分支 `design-system`，HEAD `02eeb17bf3e7c35be9486bf84e0d854098450e81`。本轮开始前保存707个文件的SHA、原Git dirty状态；不对原有改动做reset/clean/checkout/commit/push。两个客户端和远端生产配置不属于本轮可写范围。

开始时按既有 `LENSFLOW_SOURCE_MANIFEST_V2` 算法得到159文件、source `a06d0efb9e92e95bc8ddc831996023132779f737d11544c803d6376578a8c647`。这是本轮合成登录补充之前的工作树身份，不是即将交付镜像的最终身份。历史 `318960...` 仅为旧版本。

当前唯一Alembic head为 `d0f2a4b6c878`，共10迁移，已通过ScriptDirectory检查，未连接或修改数据库。

本轮本地Docker启动前Linux Engine pipe不存在。启动已有Docker Desktop后实际Server 29.9.2、linux/x86_64、8CPU、8233021440字节Engine内存；未改Docker配置、镜像源或WSL预算。已有Python/PG16/Nginx固定镜像存在，当前无运行容器。官方registry mirror列表为空。

依赖继续复用已有49个冻结wheel加4个补充wheel，53个SHA/标签/闭包核验通过；build requirements lock SHA `a377220bb9bd969f36ee1008525831e0bd0b780027de674303f5fae911a700bb`。未更新依赖版本。Dockerfile SHA `b26b3d06fa44369b2b77f5610f885c289832ed6569c403be7ebd27cf5101ff4f`。

源码快照将在获批的默认关闭合成登录实现和测试完成后重新生成，构建只消费核验后的不可变归档。V3运行配置及操作员工具不属于旧镜像source roots，另行记录SHA；不会暗改旧工具的历史身份常量。

证据：`evidence/workspace-before.json`、`workspace-status-before.txt`、`migrations-before.json`、`dependency-lock-verification.json`、`local-build-prerequisites.json`。

当前远端授权：用户已批准本轮一次有界只读预检，以及说明B的受限合成登录。**远端镜像上传、目录/卷创建、迁移与服务启动仍未批准或执行。**
