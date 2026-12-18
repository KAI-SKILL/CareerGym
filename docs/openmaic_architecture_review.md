# OpenMAIC 源码审查与 CareerGym 采用决定

审查日期：2026-11-16。用途：解决课程在创建、续写和局部修改时丢失目标、缩小操作范围、被统一题型替代的问题。本文件是源码研究和设计取舍记录；CareerGym 的具体实现与验证状态以本轮代码、测试和发布说明为准，不能把参考项目的能力算作本产品已实现。

## 1. 固定研究版本与证据范围

| 对象 | 已核实值 | 含义 |
|---|---|---|
| 只读研究 HEAD | `439ad5376683a27f910f69d959549690a1a730ff`，提交日期 2026-11-16 | 以下源码结论固定到此提交，不以会变化的 main 当版本 |
| HEAD 的 package.json | `1.5.0-rc.2` | 包内版本号，不表示 HEAD 等于发布标签 |
| 稳定发布 | [v1.4.2](https://github.com/THU-MAIC/OpenMAIC/releases/tag/v1.4.2)，标签提交 `eb7c1bcccc3d083684c26ae1d5d187d41122cb10` | 不能把 HEAD 中所有 v3 功能说成此稳定版已发布 |
| 候选发布 | [v1.5.0-rc.2](https://github.com/THU-MAIC/OpenMAIC/releases/tag/v1.5.0-rc.2)，标签提交 `a2aeffcec2f40ed3141bdb8fefa67b33d6ac48fb` | Release candidate；与本次 HEAD 也不同 |
| 许可证 | [MIT，Copyright (c) 2026 THU-MAIC](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/LICENSE) | 如复制实质代码须保留版权和许可声明；本轮仅借设计思路，不复制源码 |

仓库使用只读稀疏检出进行检查，没有安装依赖、运行仓库脚本、部署服务或声称完成其集成验收。已读类型合同、实际工具实现、生成流程、持久状态与 PBL 执行相关源码；README 只用作作者说明，实施细节尽量对照代码。测试文件中有断言也不等于本次运行过该测试。

源码浏览入口：[固定 HEAD](https://github.com/THU-MAIC/OpenMAIC/tree/439ad5376683a27f910f69d959549690a1a730ff)。下文的路径都相对此版本仓库根目录。

## 2. 必须保留的限制，防止参考后再次同质化

**PBL v3 不是任意主题完整项目生成器。** [lib/pbl/v3/README.md](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/lib/pbl/v3/README.md) 第 14–16 行明确：打开已安装编程项目，将学习进展存入 PostgreSQL，尚未启用生成 v3 项目。场景只保存 `{projectV3:{id,version}}`，服务端从安装目录解析项目、测试与教学材料。它依赖数据库、模型运行器、共享沙箱和检查点存储，不能当作本地轻量工作台的现成替代。

**v3 强制每个里程碑七步，不能直接移植。** [lib/pbl/v3/domain/project/project-schema.ts](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/lib/pbl/v3/domain/project/project-schema.ts) 第 395–423 行实际校验长度为 7，并固定为教学、决策、Planner 产出计划、Coder 产出代码、测试、测验、回顾。直接套用会使 SQL、Docker、Git、分析与交接任务再次成为同一流程。其角色可以替学习者生成计划和代码，产物存在也不能自动证明学习者独立掌握。

**结构合法与学习目标完整是不同层次。** [packages/@openmaic/dsl/src/validate.ts](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/packages/%40openmaic/dsl/src/validate.ts) 主要验证字段、类型、必填项及内容分支。交互脚本检查也仅覆盖可解析的经典内联 JavaScript，跳过外链和模块脚本，并不运行交互。通过这些检查不能证明事实正确、按钮可用、要求无遗漏或有学习效果。

**持久生成与编辑撤销不是同一种恢复。** Agent 的持久消息可恢复任务；课程编辑时间线则明确是内存状态，最多 100 步。它不能代替 CareerGym 的磁盘记录、备份、未知命令结果核对，也不能用一次界面撤销删除真实执行历史。

## 3. 采用四项机制，具体落实在创建过程

### 采用一：完整课程地图与类型化活动合同

观察到的机制：

- [packages/@openmaic/dsl/src/stage.ts](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/packages/%40openmaic/dsl/src/stage.ts) 定义 `slide / quiz / interactive / pbl` 的区分联合，公共课程骨架与类型专有内容分开。
- [lib/types/generation.ts](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/lib/types/generation.ts) 将需求、大纲、完整场景分层；大纲有稳定 ID、教学目标、关键点、类型配置与顺序。
- [lib/server/agent-runtime/curriculum-tools.ts](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/lib/server/agent-runtime/curriculum-tools.ts) 支持多个课程与目录，不要求把全部学习压进单份场景。

CareerGym 决定：借公共导航、稳定单元 ID、活动类型与专有内容分离的思路，保留完整能力图和要求记录。地图区分计划、可操作、已验证等状态；待建设节点继续存在，不用少数可点击样例替代全课程。Python 文件、SQL 查询、Docker 故障、Git/测试使用各自真实执行器与验收证据；不照抄四种枚举，更不引入所有课程共享的 `solve(input)`。

防缩水检查：要求 ID、课程 ID、先修和路线引用可解析；覆盖检查能发现需求没有去处；语义复核另查“去处是否真的要求该能力”。仅有标题或节点数量不算实现。当前新增 Git 版本交付单元是地图中的一个具体交付；测试与代码审查课程继续待建设，不代表完整课程已经全部完成。

### 采用二：把生成拆成可校验的大纲与有状态的逐单元产出

观察到的机制：

- [lib/server/generation/run/engine.ts](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/lib/server/generation/run/engine.ts) 有分步状态、已确认大纲、逐场景内容与动作、有限重试及失败暂停；步骤检查点、事件和后继状态在租约约束下提交。第 833–866 行规范化大纲并记录 `outlineRevision`。
- [app/api/generation-runs/[id]/confirm-outline/route.ts](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/app/api/generation-runs/%5Bid%5D/confirm-outline/route.ts) 使用调用者所见大纲版本；冲突返回 409；`commandId` 支持同一确认命令的重复调用。
- [lib/generation-run-client/outline-review.ts](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/lib/generation-run-client/outline-review.ts) 实际存在 `wait / countdown / auto` 三种模式，不能宣传为所有生成都强制人工审核。
- [lib/server/generation/steps/outline.ts](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/lib/server/generation/steps/outline.ts) 对失败或空输出进行有边界重试与配置的模型回退，并发出重试事件；不是默默把空内容标成功。
- [packages/@openmaic/generation/src/scene-generator.ts](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/packages/%40openmaic/generation/src/scene-generator.ts) 第 1405–1421 行拒绝缺少 HTML 或经典内联脚本语法错误的交互产物；[interactive-script-validator.ts](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/packages/%40openmaic/generation/src/interactive-script-validator.ts) 明确编译检查而不执行。

CareerGym 决定：借分阶段与显式失败的机制，不引入自动写课服务。每单元先固定目标、原要求 ID、学习者动作、产物、反例与验收，再实施和独立复核。每次续写都带入本单元约束和全局不可删要求，不依赖聊天摘要。失败记录保持待修状态，不删除失败节点，也不把真实 Git 操作改成文字题来绕过执行问题。

特别不照搬：`engine.ts` 第 508–529 行只有首场景接收完整需求，后续场景主要依赖自己的大纲，需求字段只保留 task-engine 标志或为空。这种压缩对 CareerGym 有全局约束丢失风险。需要保留“原要求 → 单元规格 → 真实操作 → 验收证据”链，不把模型读过一次需求当作后续一直记得。

验证边界：重试、JSON 结构校验和语法通过只能控制部分生成错误。仍要核验遗漏、误简化、答案泄露、先修负担和任务真实性；浏览器实际操作、错误实现反例和真人学习观察各有独立作用。审核点可以由既定创建流程自动执行，不要求用户在每个内部步骤反复确认。

### 采用三：局部修订先构造完整候选，再原子接受或拒绝

观察到的机制：[lib/server/agent-runtime/dsl-tools.ts](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/lib/server/agent-runtime/dsl-tools.ts) 第 1080–1208 行的 `patch_stage` 只编辑一个场景，先克隆原值、执行所有操作，最后统一验证；任一操作或最终检查失败则不写入。它拒绝重复动作 ID、只读媒体占位符、把已有交互页面替换为空值或只有 DOCTYPE 的内容。最终检查还以批次起点作比较，避免多次局部操作掩盖整体违规。页面插入、删除、排序、改标题留给 [course-edit/tools.ts](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/lib/server/agent-runtime/course-edit/tools.ts) 的专门操作。

CareerGym 决定：借“局部变更有边界，候选结果整体复核”的规则；不复制其 patch API。修改某页或某单元前后，核对相关要求、活动、验收和必需素材仍在；修补一个问题不能顺便删掉高级路径、真实运行步骤或失败分支。代码修改使用明确差异和相应检查，必要时同时核对完整地图引用；不把每次改动都变成重新生成整个应用。

适用限制：OpenMAIC 这些检查不阻止所有语义缩水。长内容变成较短但字段合法的空泛解释，仍可能通过。其 [document-writes.ts](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/lib/server/agent-runtime/document-writes.ts) 也明确记录旧文档升级回退中的两事务窗口和浏览器整文档 last-writer-wins 限制；不能据“单次 patch 原子”推导“任意多端编辑完全无丢失”。

### 采用四：里程碑证据绑定产物版本，持久任务保留未知结果

观察到的机制：

- [lib/server/pbl-v3/compilation.ts](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/lib/server/pbl-v3/compilation.ts) 保存命令 ID、阶段键和源文件指纹；运行中或未知结果保持待收集。通过需要真实退出码为 0，并匹配当前源码指纹与阶段；旧版本构建不能放行新版本。
- [lib/server/pbl-v3/evaluation.ts](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/lib/server/pbl-v3/evaluation.ts) 将正式选择与源码字节绑定到运行，预期结果由宿主控制；同时明确它是学习反馈机制，父子进程共享沙箱身份，不是对抗恶意代码的隔离评分系统。
- [lib/pbl/v3/domain/orchestration/artifacts.ts](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/lib/pbl/v3/domain/orchestration/artifacts.ts) 按阶段需要投影合同、已选决策、计划或代码；不把所有上下文与私有评分材料一并提供。
- [lib/server/agent-runtime/resume.ts](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/lib/server/agent-runtime/resume.ts) 保存消息/工具边界，修复中断尾部。其执行语义是至少一次：工具已成功但结果未保存时可能重发，因此依赖幂等工具。等待用户回答也有独立终态，不能让代理替用户回答。
- [lib/edit/course-timeline.ts](https://github.com/THU-MAIC/OpenMAIC/blob/439ad5376683a27f910f69d959549690a1a730ff/lib/edit/course-timeline.ts) 是每课内存撤销线，最多 100 步；媒体相关条目按保留期限清理。它不提供跨刷新持久撤销。

CareerGym 决定：借里程碑的目标、当前产物、运行证据和下一动作分离，以及证据版本绑定；不用固定七步。当前 Git 版本交付单元须留下真实文件差异、暂存区、提交和固定提交运行等证据；未来测试与代码审查课程另需自己的测试执行与缺陷审查证据。选择题、代理代写产物或说明文字不能替代这些操作。辅助提示和独立完成分别记录，完成某次练习也不自动推断迁移能力。

恢复边界：沿用已有持久草稿、尝试记录和备份机制。命令结果不明时先核对实际 Git 仓库、文件或容器状态，不因恢复聊天就自动重复 commit、merge、写数据库或重建环境。旧测试不能证明新文件；恢复旧检查点应重新核验证据。学习历史、当前草稿、运行环境、界面撤销各自管理，不把恢复某一项说成全部恢复。

## 4. 本轮结论与完成边界

采用的是四项结构与控制思路，不安装 OpenMAIC，不移植其前后端、模型服务或 PBL 七步协议，不复制其源码。CareerGym 当前交付范围是完整课程地图、一个真实 Git 版本交付单元和作者预检，并保留既有 Python、SQL、Docker 的不同操作和验收方式。测试与代码审查课程继续待建设；地图的完整性与每单元是否可执行分别报告。

对“创建时也会缩水”的解决不是再加一段要求模型认真的提示，而是使缩水留下可检测的差异：原要求有稳定引用，生成前有活动合同，生成后有实际执行与反例，局部修改有影响范围检查，失败与未实现保持显式状态。自动检查不能覆盖全部教学语义，独立复核与真实学习观察仍保留为不同证据来源；本审查不声称这些机制能保证零错误。
