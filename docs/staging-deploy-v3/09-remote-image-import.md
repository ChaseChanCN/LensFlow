# V3 远端镜像导入

状态 **NOT_VERIFIED — NOT_EXECUTED**。尚无H部署批准，未上传归档、未安装或启动Engine、未运行docker load。实际远端上传0字节。

最新本地归档的格式、大小、SHA、config及manifest证据见[06](06-image-export-validation.md)。Docker Desktop的Image ID为平台manifest摘要；经典Engine导入后的Image ID可能是config摘要。远端必须依据实际Engine存储格式检查config、平台、diff_ids、source标签和运行时源码，不能仅比较两个不同种类的摘要字符串。

不得复用旧 `297cb95c…` 镜像或历史 `318960…` 源码；不得在服务器build、pip install、隐式pull或prune。
