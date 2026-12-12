# V3 API与Nginx运行

本地最新API、PG16、独立Nginx三容器真实运行且health通过。唯一发布入口 `127.0.0.1:55917`；PG/API无主机发布端口。API UID10001、代理UID10001、PG UID70，根文件系统只读，cap_drop ALL、no-new-privileges、临时目录tmpfs。镜像不可变，pull_policy never。

| 服务 | 内存/内存加Swap上限 | CPU上限 | PID上限 | 重启策略 |
|---|---:|---:|---:|---|
| API | 768MiB | 1.0 | 96 | unless-stopped |
| PG | 512MiB | 0.5 | 96 | unless-stopped |
| Nginx | 64MiB | 0.25 | 48 | unless-stopped |
| 独立迁移容器 | 768MiB | 1.0 | 96 | no |

稳态容器内存上限合计1344MiB。API worker1、昂贵图像处理slot1、SQLAlchemy pool2/overflow0；PG max_connections20、shared_buffers128MB、work_mem2MB。日志每服务5MiB×3。此为已测的小规模候选，不是4C16G所有资源或峰值的证明。

远端服务尚未启动，远端资源约束、日志轮转实际生效和系统启动恢复 **NOT_VERIFIED**。不占用原80/443，不改原Nginx配置。
