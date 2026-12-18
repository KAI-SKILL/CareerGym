# 解压后从这里开始

1. 把压缩包完整解压到可写目录，主工作台需要Python 3.11以上；本批项目建议使用Python 3.12，并核对各手册支持版本。
2. Windows双击Start_CareerGym.bat；macOS/Linux运行sh start.sh。进入“项目实操”。
3. 先在下面的入口表选一个项目。按照第1阶段打开终端、创建my_projects下的项目文件夹。不要直接在reference里改。
4. 每步先看“为什么”、当前目录和应复制文件，再运行对应平台命令，最后对照预期输出。命令失败先看本步排错；不要跳到下一步假定完成。
5. 各项目独立变更任务没有完整答案：自己写需求、代码、反例测试，并记下自己的贡献。
6. 在网页“GitHub交付手册”完成verify、publish-check、export，初始化Git、创建仓库、核对CI与新目录克隆。

目录说明：

| 目录/文件 | 用途 |
|---|---|
| portfolio/templates/<项目>/starter | 课程起始材料 |
| portfolio/templates/<项目>/reference | 明确标注来源的完整参考实现 |
| portfolio/templates/<项目>/handbook.json | 逐阶段文件、双平台命令、预期结果、排错与验收 |
| my_projects/<项目> | 你创建后实际编辑的项目，不随课程提供个人完成记录 |
| github_ready/<项目> | 本次提供的已验证参考源码交付副本；尚非你的独立成果 |
| docs/github_delivery.md | 从学习项目到GitHub与简历的完整交付手册 |
| docs/job_market_research.md | 岗位工作、工具、来源、有效性和限制 |
| RELEASE.txt | 本版本实际完成项、测试结果、未验证环境 |

课程网页不自动替你在电脑终端执行命令。GitHub上传以实际远端仓库与CI结果为准；只有配置文件不能称为已经上传或已通过CI。


## 选哪份手册、先准备什么

| 你的目标 | 项目 | 开始前 | 第一次要亲眼看到的结果 |
|---|---|---|---|
| 把Python规则写对并会查错 | shift-quality-lab | Python、基本函数/列表；项目环境安装pytest | 手算断言与故障版失败，修复后同一测试通过 |
| 做数据清洗与可复算报告 | ops-data-pipeline | Python、CSV、基础SQL | 有效/隔离数据与重复导入的真实结果 |
| 学HTTP与持久化接口 | support-ticket-api | Python、基础SQL、HTTP请求概念 | 返回真实HTTP状态，重启后数据仍在 |
| 学数据库事务与并发 | shift-allocation-pg | Python/SQL/HTTP；独立PostgreSQL 17测试数据库 | 分配与事件一起提交，两个请求争抢最后名额只有一个成功 |
| 做预测模型与评估 | delivery-risk-ml | Python、表格数据、训练/验证/测试概念 | 合成数据的基线、时间切分与重载预测结果 |
| 做排班约束优化 | roster-optimizer | Python、规则表达、基础测试；安装OR-Tools | 独立检查可行性、枚举与CP-SAT比较成本，贪心反例失败 |

“开始前”是能力说明。不会某项时先回到完整地图查看对应阶段；不要把六份项目全部当成入门先修。PostgreSQL项目不连接已有learning_db，按手册另建测试数据库；数据库连接失败时先排环境，不能改用SQLite后仍叫PostgreSQL验收。

主工作台使用Python标准库。每个项目自己的requirements.txt在逐步复制材料后出现，虚拟环境、安装和运行都在该项目目录。不需要本地NVIDIA GPU；OR-Tools和本批模型示例使用CPU。
