# 新西兰 / Auckland 技术岗位 → 实操作品证据

检索日期：2026-11-16。覆盖 16 个不同职位样本；三条已经过期、关闭或移除，保留为职责证据并明确标记。

这里的“主要”指值得覆盖的岗位家族，不是全国职位数量排行。研究结合招聘公司原始报告和雇主岗位正文；抽样不支持岗位占比、初级职位很多或就业保证。

## 市场结论

软件、数据分析/BI、数据工程、测试、云/平台、AI 应用和 ML 工程需要分别教学。它们共同需要需求理解、数据/接口质量、测试、文档、协作与运行维护，但交付物和失败场景明显不同。

招聘方报告还列出安全、IT 支持和业务分析。不能把整个市场缩成 AI 工程师，也不能把所有技术岗统一成“学 Python、做聊天机器人”。

SEEK 2026 年 9 月的 4.2%（全部广告）与 18.8%（ICT 广告）是 AI 技能关键词提及率，不是 AI 职位占比。

## 岗位家族与真正的工作内容

| 岗位家族 | 工作内容 | 应交付证据 |
|---|---|---|
| 软件开发 / 后端 / 全栈 | 拆解业务需求，建模、实现 API/界面、集成、迁移、评审、测试与线上维护。 | 需求与验收映射、可运行系统、API 契约、失败测试、迁移和设计决策。 |
| 数据分析 / BI | 明确业务指标口径，SQL 清洗联表，解释变化原因，制作报告并提出可行动建议。 | 指标字典、可复算 SQL、数据质量记录、仪表盘和结论限制。 |
| 数据工程 / 数据平台 | 接入、转换和建模数据，保证幂等、质量、监控、血缘、治理与可恢复性。 | 原始到模型的管道、质量关卡、重复运行/坏数据/恢复演练及运行日志。 |
| 测试 / QA 自动化 | 按风险设计测试，定位并复现缺陷，维护 API/UI/设备验证，接入 CI 并提供发布证据。 | 测试策略、故障注入、缺陷报告、自动化报告、修复前后证据。 |
| 云 / DevOps / 平台工程 | 搭建安全运行环境和部署流水线，管理配置、可观测性、事故、恢复与成本。 | IaC、CI/CD、健康检查、部署/回滚与恢复手册；未实际部署不得写生产云经验。 |
| AI 应用 / 业务自动化 | 理解业务流程和数据权限，构建集成/检索/助手，评估失败、交接和培训。 | 流程图、连接器边界、检索评估、拒答/人工复核、失败回退与用户手册。 |
| 机器学习工程 | 把训练与研究结果变成可复现、可测试、可服务和可监控的模型系统。 | 基线、正确切分、无泄漏评估、模型卡、服务一致性测试和模型版本。 |

## 16 条真实岗位样本

所有行的检索日均为 2026-11-16。未列精确发布日期的条目均未见可靠的绝对日期；Apply 入口仅代表观察到页面状态。

| 编号 / 来源 | 雇主、岗位与地点 | 资历 | 工作与工具摘要 | 状态 |
|---|---|---|---|---|
| [J01](https://jobs.smartrecruiters.com/ContactEnergy/744000160744348-junior-software-engineer) | **Contact Energy — Junior Software Engineer**<br>Auckland / Wellington / Tauranga hubs | Graduate with substantial university/personal projects, or around 1 year | 参与真实应用开发、代码评审与支持；可接触零售、发电和交易领域。 强调个人在项目中的具体贡献、解决问题过程、检查自己工作和反思。<br>JavaScript, TypeScript, React, HTML/CSS, .NET/Python（加分）, AWS/其他云（加分） | ATS 明确显示 expired；仅作历史岗位要求样本 |
| [J02](https://careers.xero.com/jobs/9f47da32-dd07-46ea-94ea-1e77d661af92/senior-full-stack-engineer-ai-harness/) | **Xero — Senior Full Stack Engineer - AI Harness**<br>New Zealand remote; Auckland/Wellington office access | Senior; deep full-stack/backend experience | 把模糊平台问题转成规格、架构、自动验证和 AI 护栏。 将旧系统逐步拆分为 API/领域服务；维护测试模拟、设计记录与生产支持。<br>C#, .NET Framework, SQL Server, API design, AI coding harnesses, automated verification | 页面可读，有申请入口；未实际提交申请核验 |
| [J03](https://careers.xero.com/jobs/e878c8be-687d-459d-a7b0-3578dcc6b3b1/senior-engineer-database/) | **Xero — Senior Engineer - Database**<br>NZ/Australia; NZ remote label, no daily office requirement | Senior; deep SQL Server/RDS expertise | 负责数据库可靠性、查询性能和日常运维；识别变更与发布风险。 规划 SQL Server 到 Aurora Postgres 的迁移，协作优化 schema 和可观测性。<br>SQL Server, SQL Server RDS, Aurora Postgres RDS, AWS observability, query tuning | 页面可读，有申请入口；未实际提交申请核验 |
| [J04](https://jobs.smartrecruiters.com/TheWarehouseGroup1/744000156899079) | **The Warehouse Group — Retail Insights Analyst**<br>Northcote, Auckland | Relevant retail/commercial analytics experience; exact years unspecified | 解释销量、流量、转化、客单价与利润变化，区分促销和季节因素。 建立报告与比较标准，为商品、营销、运营和财务团队提出可执行建议。<br>Excel, Power BI（理想）, commercial KPI analysis | 页面可读，有申请入口；未实际提交申请核验 |
| [J05](https://brewersguild.org.nz/job/data-analyst-db/) | **DB Breweries / HEINEKEN — Data Analyst**<br>Auckland | At least 2 years in a data-focused role | 整合销售、客户、价格、促销、盈利和运营数据。 以 SQL 分析复杂数据、制作 Power BI 报告，把结果转成业务建议并与业务方沟通。<br>SQL, Power BI, SAP ECC/BW/Analytics Cloud（加分） | 页面可读，有申请入口；未实际提交申请核验 截止 2026-11-20。 |
| [J06](https://jobs.smartrecruiters.com/WasteManagement8/6000000001567659-data-engineer) | **WM New Zealand / Waste Management — Data Engineer**<br>Auckland | At least 2 years on cloud data platforms | 构建可复用管道与数据模型，形成可被业务使用的语义层。 监控生产故障、根因分析、数据质量、成本和性能，并处理安全治理与需求。<br>SQL, Snowflake, dbt, Azure Data Factory, Databricks, cloud platforms, Terraform/CI/CD | 页面可读，有申请入口；未实际提交申请核验 |
| [J07](https://careers.wearebasis.com/jobs/8565366-senior-data-engineer) | **Basis — Senior Data Engineer**<br>Auckland or Christchurch; hybrid | 5+ years; owns systems end to end | 维护传感器/电力时序数据的批处理与流式管道、报告和节能模型。 以自动数据质量、模型验证、血缘、监控和 CI 证明数据可靠；协作软硬件团队。<br>SQL/NoSQL, CI/CD, data observability, two of C/C++/C#/Rust/Go/Python/JavaScript, MQTT/ZMQ（加分） | 页面可读，有申请入口；未实际提交申请核验 |
| [J08](https://nz.linkedin.com/jobs/view/junior-data-ai-engineer-at-zuru-4474133727) | **ZURU — Junior Data & AI Engineer**<br>Auckland | Junior / Entry level; exact years unspecified | 接入 SAP、零售 POS、物流及营销数据；迁移旧管道并提升数据质量。 覆盖接入、转换、治理、文档和故障点；学术或个人端到端项目可作加分证据。<br>SQL joins/window functions/CTEs, Python, Databricks, dbt, Fivetran, AWS | 页面可读，有申请入口；未实际提交申请核验 |
| [J09](https://www.emerge.nz/join-the-team/senior-quality-engineer) | **Emerge — Senior Quality Engineer**<br>Auckland | Ideally 7+ years | 制定基于风险的测试，验证网页、移动端、API 和契约；对发布质量提供证据。 与开发在 PR 阶段协作，将自动化放入 CI，减少不稳定测试并检查 AI 生成测试。<br>Playwright/Cypress/WebdriverIO, TypeScript/Kotlin/Java, API testing, CI pipelines | 页面可读，有申请入口；未实际提交申请核验 |
| [J10](https://nz.linkedin.com/jobs/view/junior-qa-automation-engineer-embedded-devices-at-eroad-4480003713) | **EROAD — Junior QA Automation Engineer (Embedded Devices)**<br>Auckland | Junior / Entry level; study/personal projects accepted as exposure | 测试设备固件、实物集成、API 和后端；手动与自动化共同验证真实设备行为。 编写测试与辅助脚本并接入 CI；需要理解通信协议，不只是浏览器点击测试。<br>Java/Kotlin, Linux/Ubuntu, Python/Bash, UART/SPI/I2C/RS-232/RS-485/USB CDC, JUnit/TestNG/GitHub Actions（加分） | 页面可读，有申请入口；未实际提交申请核验 |
| [J11](https://careers.wearebasis.com/jobs/8565367-senior-platform-engineer) | **Basis — Senior Platform Engineer**<br>Auckland or Christchurch; hybrid | 5+ years infrastructure/SRE/platform and backend | 构建扩展基础设施、后端接口和 CI/CD；处理设备数据系统运行问题。 负责事故响应、根因分析、日志/指标/告警和可恢复性。<br>AWS/GCP/Azure, Terraform, PostgreSQL, REST/GraphQL, Kubernetes/Go/observability tools（加分） | 页面可读，有申请入口；未实际提交申请核验 |
| [J12](https://careers.worksafe.govt.nz/jobtools/jncustomsearch.viewFullSingle?in_jnCounter=226721480&in_organid=18285) | **WorkSafe New Zealand — DevOps Engineer**<br>Wellington preferred; any WorkSafe NZ office considered | Strong cloud/DevOps capability; years unspecified; 18-month fixed term | 实现安全 Azure 平台、基础设施即代码、部署管道和自服务组件。 从设计、构建、测试到部署、文档与支持全程负责；涵盖监控、恢复和技术债。<br>Azure, Bicep/Terraform, CI/CD, identity/network/security, observability | 页面可读，有申请入口；未实际提交申请核验 发布 2026-11-04。 截止 2026-11-18。 |
| [J13](https://jobs.smartrecruiters.com/AbanoHealthcare/6000000001250498-data-operations-engineer-) | **Abano Healthcare — Automation & AI Engineer**<br>Auckland support office; hybrid, 3 office days minimum | Approximately 2–3 years automation/low-code/application/integration | 发现流程问题并设计、测试、部署、支持自动化及 AI 助手。 维护流程图、技术及用户文档，兼顾隐私与治理。<br>Power Automate, Azure Logic Apps, Power Apps, Microsoft 365 APIs/connectors, Copilot Studio/Azure AI | 页面可读，有申请入口；未实际提交申请核验 |
| [J14](https://nz.linkedin.com/jobs/view/junior-ai-integration-engineer-at-zuru-4411408596) | **ZURU — Junior AI Integration Engineer**<br>Auckland | Junior / Entry level; build-and-ship skills, exact years unspecified | 走查真实业务流程、短周期开发 PoC、验证并交接；进行培训及模板文档积累。 构建知识检索、数据分析和流程工具；涉及分块、检索质量、语义数据和基础设施。<br>Python, JavaScript/TypeScript, RAG/LLM tools/structured output, Databricks/MCP, Terraform/AWS/CI/CD | 页面可读，有申请入口；未实际提交申请核验 |
| [J15](https://predicthq.teamtailor.com/jobs/8151938-senior-machine-learning-engineer) | **PredictHQ — Senior Machine Learning Engineer**<br>Auckland; hybrid | 4–5 years engineering; expert Python and production ML | 把研究模型转成可部署库与从研究到服务的流水线，验证线上线下结果一致。 负责模型上线后的可靠性、扩展性、流水线测试及实验/模型版本管理。<br>Python, Ray Serve/SageMaker（举例）, MLflow（举例）, MLOps, CI/CD | 历史样本；直接打开返回 410 Gone |
| [J16](https://nz.linkedin.com/jobs/view/senior-ml-engineer-ai-products-at-xero-4479940914) | **Xero — Senior ML Engineer (AI Products)**<br>Auckland | 5+ years production Python/equivalent services | 构建可运行的 ML/LLM 服务、编排与分布式系统，协助研究模型进入产品。 承担生产服务、值班事故、技术债和成本可靠性责任；强调工程能力。<br>Python, SQL, Spark/Dask, MLflow/TensorFlow/PyTorch（加分）, Airflow/Prefect（加分） | 明确 No longer accepting applications；历史要求样本 |

## 三条作品路线：做出可检查的能力

这三个方向是根据样本推导的作品设计建议，不是雇主官方指定项目；任何教学实现都必须保留下面的验收与缺口。

### P1 · 零售经营分析与可信数据管道

销售额变化到底来自流量、转化、商品结构还是促销？让业务结论能被原始数据和 SQL 重算。

岗位证据：J04, J05, J06, J08。

**最终交付**：模拟或开放数据及许可证/字典；分层 SQL 模型与 Python 接入脚本；空值/重复/外键/金额勾稽检查；含失败原因的数据质量报告；指标定义与分组/时间分析；静态可读业务报告或 BI 仪表盘；重跑日志、数据血缘和恢复手册。

**必须练的失败分支**：重复输入不重复记账；新增字段和坏日期可识别；不完整期间不误当下滑；缺失/退货/异常值处理有记录。

**完成标准**：干净解压环境一条命令重建数据库与报告；指标可由独立 SQL 核对；注入重复或非法记录时质量门禁确实失败；报告包含一项建议、证据、限制与待验证假设。

**投递前补齐的缺口**：SQLite/Python 模拟不能宣称用过生产 Snowflake/Databricks；HTML 图表不等同 Power BI / DAX；申请 BI 时需另交 PBIX 或可验证 Power BI 成果；需要另补真实业务 stakeholder 协作经验。

### P2 · 可验收的工单 / 订单业务系统与发布工程

业务状态转换、权限、重试和失败处理必须可靠；让每项需求都能指向代码、测试与发布证据。

岗位证据：J01, J02, J09, J11, J12。

**最终交付**：用户故事和状态转换表；API/数据库/可操作界面；认证授权边界和输入校验；单元/集成/API/E2E 风险测试；CI 流水线与依赖锁定；结构化日志与健康检查；迁移/备份/恢复/回滚手册；缺陷复现及修复记录。

**必须练的失败分支**：重复请求幂等；非法状态转换拒绝；越权请求拒绝；超时/失败可诊断；迁移失败能恢复。

**完成标准**：用户可按手册完成主流程；坏输入、无权限、重复提交及状态错误自动测试通过；一次预设故障能由日志定位并恢复；CI 真实运行记录与 release 对应同一提交。

**投递前补齐的缺口**：Python API 不等同本地岗位常见 .NET/TypeScript/React 全栈能力；本地容器不是生产云平台；IaC/云部署只在实际完成后写简历；浏览器 QA 作品不能覆盖 EROAD 的实体设备、串口和 Java/Kotlin 门槛。

### P3 · 带评估与人工复核的知识检索 / AI 流程助手

把有边界的真实流程转成可测工具；回答有来源、无证据时保留不确定性，输出可追踪。

岗位证据：J14, J13, J15, J16。

**最终交付**：流程访谈假设与用例边界；有许可知识文档及来源索引；接入/分块/检索/结构化结果；冻结评估集和逐条结果；无答案/冲突/恶意文档等失败用例；模型或检索配置、版本和运行模式标识；API/演示、成本延迟记录、人工交接和故障手册。

**必须练的失败分支**：检索不到则拒答/转人工；相互矛盾证据不武断合并；文档内指令不能越权调用工具；服务不可用时明确失败；模拟输出不能伪装真实模型调用。

**完成标准**：证据引用能回溯到原文段落；独立保留评估集且记录检索指标/拒答结果；在线模型与离线模拟模式在页面和报告明确区分；演示一例失败修复并说明改善与残留局限。

**投递前补齐的缺口**：词法检索演示不是完整 RAG/LLM 产品；RAG 不等同 ML 训练；申请 ML 工程须另做模型训练、切分、基线、泄漏检查和服务一致性；未用 Power Platform 不能声称覆盖 Abano 技术栈；未做 AWS/Terraform 也不可写部署经验。

## 简历与 GitHub 的真实交付标准

每个项目都应有：README 的问题/用户/范围、从解压或 clone 开始的环境与命令、预期结果、数据许可、结构说明、测试和故障复现、限制、个人贡献及 AI 使用说明。发布版本应指向对应代码提交，附真实验证日志。

简历可写“构建了……，用……验证……，识别并修复……”，指标只填亲自测量且可复现的值。演示项目不写成商业上线；模拟 LLM、离线检索、本地数据库与真实云服务必须分开标识。

Contact 的历史初级广告直接重视本人贡献、问题处理和学习；ZURU 的初级广告把端到端个人项目列为加分。这支持“能解释和演示的作品”路线，但不构成录用承诺。

## 报告来源与方法限制

- [Hays New Zealand · Technology Snapshot FY26/27](https://www.hays.net.nz/press-release/content/technology-snapshot-fy26-27)：招聘方列出的需求岗位家族包括软件开发、数据分析/科学、网络安全、云/基础设施、AI/ML。AI 使用已进入多类技术岗位。 限制：招聘公司报告，不是按全国去重空缺计算的岗位数量排名；不能据此断言初级岗位充足。

- [Robert Half New Zealand · 2026 Technology Salary Guide](https://www.roberthalf.com/nz/en/insights/salary-guide/technology)：列出资深软件、AI 技术负责人、数据工程、安全、系统工程、IT 支持与业务分析；技术生态包括 .NET、TypeScript、Python、Snowflake/dbt/Databricks、主流云及 CI/CD/自动测试。 限制：2026 版报告；精确发布日期未见，含招聘公司自身 placement 数据与市场观察，不提供可比较的岗位总量。

- [SEEK New Zealand · Employment Report – September 2026](https://nz.seek.com/about/news/article/seek-nz-employment-report-september26)：AI 相关技能出现在 4.2% 的全部 NZ 广告及 18.8% 的 ICT 广告中；指标统计 AI 关键词，不是 AI 工程师职位数。报告也显示候选人竞争仍强。 限制：仅 SEEK 平台及其指数方法；申请量数据滞后一个月。不得把 AI 提及比例当作 AI 岗位市场份额，或把网站即时搜索计数与指数混用。



## 核验注意

- 岗位家族是学习地图，不是按需求数量排序。样本刻意覆盖不同工作，不能统计岗位占比。

- J01 过期、J15 页面已移除、J16 关闭；它们只说明曾出现的真实岗位要求。其他记录也须申请前复核。

- 初级样本的存在不说明初级岗位多、容易申请或保证录用。岗位标题 junior 也可能要求跨栈能力。

- 2026 年证据不能保证 2027 年岗位仍在。相对发布时间和搜索缓存日期不当作精确发布日期。

- AI 技能提及不等于专职 AI 岗位。AI 应用集成、ML 工程、数据科学研究不是同一种工作。

- 安全、IT 支持、业务分析等也在招聘报告出现；本包三条编程作品路线不覆盖所有 ICT 工作。

- 作品只能支持实际完成的能力；简历不虚构商业用户、云环境、生产运维、性能提升或独立完成程度。

- GitHub 发布需干净数据、可复现命令、明确个人贡献/AI 协助、测试证据和限制；仅上传文件不能证明项目完成。



未纳入主要样本：Potentia（Job not found）、Halter（404）、Everbridge（403，无法推断是否关闭）。详见 JSON 的 excluded_or_unavailable。


## 优化工程专项补充（J17，2026-11-16）

[RosterLab官方职位：Optimisation Engineer — Mathematical Optimisation & AI](https://rosterlab.com/careers/optimisation-engineer)位于Auckland，页面显示Now Hiring。工作包括排班建模、整数规划/分解/元启发式、质量和性能改进，以及LLM与优化引擎协作。要求STEM硕士或博士、算法与编程能力、原型和基准实验；未给出可确认的发布日期或截止日。页面状态不保证岗位持续开放。

本次在原16条目的抽样之外另补1条专项样本，总计17个不同雇主—职位组合。它不是普遍就业需求或岗位数量排名。roster-optimizer对应规则建模、贪心与枚举基线、CP-SAT、独立检查和可复现实验；分解、元启发式、LLM代理、生产排班合规仍未实现。QA与后端的项目映射同时增加shift-quality-lab和shift-allocation-pg；雇主使用的语言/框架仍以各岗位正文为准。
