# 系统Docker只读核查：实际发现与用途确认

2026-11-01。本次核查已完成，不能重用该连接授权。

## 已执行证据

计划SHA：22e0af28d8e412e0f6b269cd057f1a64f3fe928ac32447479044d664ad636912。

批准引用：current-chat:user-reply:call_1c02c106829b4a0db328c926d7f355b1:question0。

实际结果：evidence/docker-inventory-01/diagnostic-result.json，VERIFIED_NATIVE_DIAGNOSTIC_CONNECTION；11.5秒，exitCode0，主机指纹/认证均通过，连接关闭。远端完整收集状态VERIFIED_BOUNDED_DOCKER_INVENTORY，观察时间2026-11-01 11:21:36.863343 UTC，即19:21:36北京时间。主机名/UID0/x86_64及boot ID符合目标。

| unit | LoadState | ActiveState/SubState | UnitFileState | MainPID |
|---|---|---|---|---:|
| docker.service | loaded | active/running | enabled | 20731 |
| docker.socket | loaded | active/running | enabled | 未提供（不伪造0） |
| containerd.service | loaded | active/running | enabled | 20682 |

docker.socket未提供NRestarts/MainPID；其余两个service的NRestarts均0。三个FragmentPath均为/usr/lib/systemd/system内相应unit，未读取文件内容。

实际/proc元数据对应/usr/bin/dockerd PID20731、/usr/bin/containerd PID20682，分别位于system.slice/docker.service与containerd.service，cgroup v2。没有读取cmdline/environ；UID/GID仅为/proc目录所有权元数据。

/run/docker.sock和/var/run/docker.sock均为root所有、0660、同一device/inode，属于同一个socket的路径别名。containerd两个/run、/var/run路径也对应同一socket。V3专属及历史S1 socket均缺失。本次socketConnectionsAttempted=false，未调用Docker客户端或API。

## 用途由用户确认

用户明确答复“为LensFlow新装，未用于其他项目”，引用current-chat:user-reply:call_bed03a90323f48d5a90bfdb0f200d38d:question0。

该答复确认用途，尚不等同实际容器/网络/卷为空的机器证据，也不自动扩大此次只读连接为Docker API访问或部署写入授权。已有Engine版本、API、存储驱动、cgroup driver、容器/镜像/网络/卷清单未查询，均保留NOT_VERIFIED。

## 架构决定

后续按原任务Phase F允许的“使用系统已有Docker Engine”方向适配。保留当前系统docker/containerd服务及socket，不停止、disable、重装或修改全局配置；取消重复部署另一套daemon的方案。H01/H02原工具门禁与此前“全局Docker不存在”的假设保持为历史版本，不直接删除门禁绕过。

新执行方案需先实际只读验证Engine身份及资源归属，再使用全新Compose project、PG库/角色、卷/网络、owner标识、私有媒体、回环端口和固定镜像。未知或有冲突的资源不清理；成品业务、迁移和合成数据边界仍按既有验证结果复用。

该调整尚未执行：没有接管Engine、创建任何Docker对象、导入镜像、创建PG或启动LensFlow。后续准确变更范围和新连接仍需单独批准，不能复用本次已关闭连接或H02观察名额。
