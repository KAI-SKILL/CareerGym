# 实验包组件验证记录

本记录区分已实际完成的组件检查与仍需Docker引擎的端到端检查。以下结果不是Docker网络、容器、命名卷或Windows实机成功记录。

## API与真实PostgreSQL

在独立临时目录从Debian官方包解出PostgreSQL 17.12 server/client，使用非root用户初始化新数据库目录，仅监听127.0.0.1的临时端口，开启密码认证。没有安装系统服务、连接用户既有数据库或使用API模拟存储。API使用交付源码与按hash安装的psycopg 3.3.9、psycopg-binary 3.3.9、typing-extensions 4.15.0。

七项实际组件集成检查全部通过：

| 检查 | 实际结果 |
|---|---|
| 存活与就绪 | live=200；ready执行真实notes查询并返回200 |
| 事务、幂等与冲突 | 新随机ID写入201；同ID同内容200；同ID不同内容409；独立SQL连接读回原ID和内容 |
| API进程重启 | instance_id变化；同一条PostgreSQL记录仍可通过HTTP读回 |
| 数据库进程停止 | live=200；ready和数据接口503；最长数据库错误响应约0.204秒 |
| 数据库进程重启 | API新请求恢复连接；HTTP和独立SQL读到同一原记录 |
| 错误密码 | 实际密码认证失败，返回安全类别authentication_failed，约0.213秒；未泄漏密码 |
| 缺少notes表 | 真正删除这个临时测试表后，ready返回503/schema_missing，不能把连接成功当就绪 |

实测发现并修正了认证分类问题：libpq在连接阶段可能不把SQLSTATE暴露给异常对象，原实现会把密码失败归为普通不可用。现保留SQLSTATE优先，同时从私有错误信息提取固定认证类别；原始异常仍不进入响应或日志。

这验证了API真实事务、状态码、进程恢复和安全错误输出。宿主机进程的重启不等于Compose容器重建；普通数据目录不等于Docker命名卷，不能替代后续真实容器验收。

## API自动组件检查

`tests/test_docker_api.py` 的6项测试通过，覆盖真实HTTP存活、非法输入拒绝、真实worker失败与脱敏、整个worker四秒期限，以及响应转发和安全分类。响应转发一项明确使用替身，它只核对HTTP合同；不作为真实事务证据。用独立锁定依赖环境重跑时，连接失败来自真实psycopg/libpq。

## Compose与PowerShell

- 官方Compose 5.7.1对主db/localhost/18080和新store/db/18081两套生成配置实际解析通过；服务、端口隔离、健康检查、项目卷和digest分别核对。
- PowerShell 7.7 Linux下，6项真实helper测试通过；并单独验证“已开始标记存在但attempt文件缺失”会阻止读取或新建。测试抓到并修复了原子替换空备份参数和CreatedAt字符串恢复问题。
- PowerShell 5.1仅核对兼容语法，未在Windows实机执行。
- 镜像digest从官方公开manifest元数据核对并写入锁文件；不能据此宣称镜像已在本环境拉取或运行。

完整课程、浏览器、执行器及真实Docker生命周期的最终状态以主程序 `docs/docker_validation.md` 为准。
