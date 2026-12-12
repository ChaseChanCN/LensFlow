# S1-Host-Capacity — 原ECS升配

A=2核4GiB：不作为默认选项。共享模型高端约 5.24 GiB，且当前2核资源窗口繁忙；增加RAM不能证明CPU/I/O安全。

B=4核8GiB：作为备选询价目标，有更宽的共享CPU/RAM候选预算，但仍共享磁盘、故障和维护窗口。当前实例ID/规格族、地域/可用区、计费方式、剩余期限、可变配目标、库存和配额全UNKNOWN。

官方目录列有 ecs.u1-c1m2.large（2核4GiB）与 ecs.u1-c1m2.xlarge（4核8GiB）；这只说明目录存在，不证明本实例可升级。来源：[官方规格表](https://help.aliyun.com/zh/ecs/user-guide/general-work-force)。实际可变配以控制台/只读DescribeResourcesModification结果为准。
