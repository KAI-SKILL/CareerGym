# CareerGym

CareerGym 是一套在本地运行的编程练习。你可以在浏览器里写 Python、查 SQLite，也可以用本机的 Git 和 Docker 做实验。

[Python](docs/learning_guide.md) · [SQL](docs/sql_learning_guide.md) · [Git](docs/git_learning_guide.md) · [Docker](docs/docker_learning_guide.md) · [项目练习](START_PROJECTS.md)

## 启动

需要 Python 3.11 或更高版本。在项目根目录运行下面的命令。

```sh
python run.py
```

Windows 下也可以双击 `Start_CareerGym.bat`。macOS 和 Linux 下可以运行 `sh start.sh`。

浏览器会自动打开课程地图。如果没打开，复制终端里 `Course map` 后面的地址。按 `Ctrl+C` 停止服务。

Python 和 SQL 练习只用标准库。做 Git 练习需要安装 Git，做 Docker 实验需要 Docker 和 Compose。

## 只有 3 笔已付款订单，为什么一连表就有 6 行？

打开 **SQL → 先看看数据**，点一下订单 `103`。这笔订单买了茶叶、杯子和勺子，在 `orders` 里占一行，在 `order_items` 里占三行。

点 **从筛选已支付订单开始**，把下面的 SQL 粘到编辑器里，点 **运行这条查询**。这条查询用来观察连表结果，做第一题时记得换回自己的答案。

```sql
SELECT COUNT(*) AS item_rows,
       COUNT(DISTINCT o.order_id) AS paid_orders
FROM orders AS o
JOIN order_items AS i ON i.order_id = o.order_id
WHERE o.status = 'paid';
```

| item_rows | paid_orders |
| --------: | ----------: |
| 6 | 3 |

在「原查询换一份数据，还成立吗」这一步，选「拆分同额明细」。订单 `103` 里的两个杯子现在分成了两行，每行一个。再跑一次上面的查询，哪一列会变？

## 项目练习

在课程地图里打开 **项目实操**，可以按步骤搭建项目。下面的链接直接打开各项目的参考实现。

| 项目 | 练习内容 |
| --- | --- |
| [订单数据管道](github_ready/ops-data-pipeline/README.zh-CN.md) | 把 CSV 导入 SQLite，重复导入同一批订单，检查销售额会不会翻倍。 |
| [工单 API](github_ready/support-ticket-api/README.zh-CN.md) | 创建一张工单，重启服务后用原来的编号读回来。 |
| [配送延迟预测](github_ready/delivery-risk-ml/README.zh-CN.md) | 只用下单时已知的信息预测延迟，按时间切分数据，看看模型漏掉了哪些订单。 |
| [排班规则测试](github_ready/shift-quality-lab/README.zh-CN.md) | 用 pytest 检查同一班次出现两次时，工时是否只算一次。 |
| [班次分配 API](github_ready/shift-allocation-pg/README.zh-CN.md) | 让两个请求同时争抢最后一个名额，检查 PostgreSQL 里留下了几条记录。 |
| [排班优化](github_ready/roster-optimizer/README.md) | 用 OR-Tools 排班，再用小规模枚举检查有没有成本更低的方案。 |

## 本地文件

练习记录默认保存在 `user_data/`。按项目手册创建的代码在 `my_projects/`。换电脑时记得把这两个目录一起备份，提交到 GitHub 时把它们排除。

Python 练习会直接在本机执行代码。只运行你信任的代码，别把服务开放到公网。

[Windows 启动排查](docs/windows_startup.md) · [项目指南](docs/projects_guide.md) · [开发与测试](docs/development_validation.md)
