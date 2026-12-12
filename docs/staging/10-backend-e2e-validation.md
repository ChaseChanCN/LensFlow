# Backend E2E

实际 Docker/Nginx HTTP PASS；显式验证CA的TLS PASS，各53次业务请求。选定TLS资源：{"users": [10, 11, 12], "booking": 4, "order": 4, "photos": [10, 11, 12], "delivery": 2, "selectionRevision": 3}。

流程：me→预约幂等→摄影师确认→订单→拍摄状态→JPEG上传/分析→选片集发布→私有媒体→X写入/Y旧revision409→读最新并显式合并→提交且无重复任务→修图版本与客户确认→正式Delivery→6MiB下载SHA比对→归档访问。

测试证明 POSTGRES_STAGING_BACKEND_E2E。客户最初JWT由受控后端fixture签发，并非真实微信或短信交付。微信/鸿蒙UI、同账户真实跨端操作与相册不在本轮通过范围。每次补跑使用新合成账户，原始失败没有被覆盖。
