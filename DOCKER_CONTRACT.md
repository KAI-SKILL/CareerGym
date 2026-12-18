# B3 Docker集成合同

本合同连接主界面、真实Docker命令执行和实验包。当前宿主可能没有Docker；环境不可用必须明确阻断实际验收，不得生成模拟通过记录。独立测试中的替身只测试程序逻辑。

## 分工与文件

- lab作者：`docker_lab/`、`tests/test_docker_api.py`。
- 后端作者：`docker_engine.py`、`docker_runner.py`（按需）、`tests/test_docker_engine.py`、`tests/test_docker_runner.py`。
- 内容作者：`docker_lesson.py`、`docs/docker_requirements.md`、`docs/docker_learning_guide.md`。
- 前端作者：`web/docker.html`、`web/docker.js`、`web/docker.css`。
- root：server/run/version/导航集成、独立HTTP测试、发布和验证记录。

## 实验模板

`docker_lab/compose.template.yaml` 仅替换 `__DB_SERVICE__`、`__INITIAL_DB_HOST__`，写为实验目录 `compose.yaml`。复制api/db/tools/images.lock.json/README.md。`.env`由准备器创建且保留：COMPOSE_PROJECT_NAME=cg-d01-随机8位，APP_PORT，LAB_DB_PASSWORD。默认db/localhost/18080，新条件store/db/18081。固定learner/lab/5432，pgdata为项目命名卷，只有API映射loopback。生成lab-manifest.json，所有不可变文件SHA256，配置可变位置DB_HOST与APP_PORT。禁止覆盖非空目录；独立新条件使用新项目目录，不复制历史帮助。

## HTTP与引擎

类 `DockerEngine(data_root)`，内部使用 data_root/docker，`close()`。

| 路由 | 引擎调用 |
|---|---|
| GET /api/docker/bootstrap | bootstrap()，root附token |
| POST /api/docker/prepare | prepare(payload) |
| POST /api/docker/save | save(payload) |
| POST /api/docker/action | action(payload)，立即返回job，不阻塞长命令 |
| GET /api/docker/job?id=... | get_job(id) |
| POST /api/docker/help | help(payload) |
| POST /api/docker/new-task | new_task(payload)，创建独立store变式 |
| GET /api/docker/attempt?id=... | get_attempt(id) |
| GET /api/docker/export | export()（脱敏记录，非凭据备份） |

所有写接口复用主应用origin/token保护。异常使用engine.AppError。

bootstrap返回 `{state,lesson,environment,version}`。环境包括Docker是否安装/服务端可达/Compose可用/Linux模式、原始真实命令结果；无Docker时为blocked和具体说明，不提供假数据。

state `{revision,active_project,stage,diagnostic,projects,history}`。projects为id映射。项目：`{id,title,path,variant,service,port,project_name,compose,config_hash,config_revision,applied_hash,help_level,answer_viewed,prediction,explanation,selected_evidence,stage,validation,environment,last_attempt,attempt_note,created_at}`。path、compose为真实文件内容；凭据绝不返回。validation和environment独立；通过证据保留历史，修改配置后为需重查。selected_evidence为已有真实记录ID列表。

prepare输入 `{expected_revision,path?,port?}`，path省略使用data_root/docker/labs下新目录；Windows界面可提供D:\CareerGymLabs\docker-pilot；已有目录只在manifest身份一致时恢复，绝不覆盖陌生内容。返回 `{state,project}`。

save输入 `{expected_revision,stage?,diagnostic?,project:{id,compose?,port?,prediction?,explanation?,selected_evidence?,stage?}}`，失败原子且保留旧稿，版本冲突409带最新state。compose允许保留错误YAML草稿，但实际执行前必须严格确认实验合同；只有DB_HOST与APP_PORT属于预期修改。其他可行配置标待人工审查，不宣称语义错误，不执行未知挂载/镜像/特权。运行中不更改正在执行的文件；拒绝时前端保留编辑稿。

help输入 `{project_id,level}` 1/2/3，返回 `{state,help:{level,text,code?}}`；不覆盖草稿，帮助单调记录，三级才出现答案。

action输入 `{project_id,action,expected_revision}`；返回 `{job:{id,status,action,project_id}}`。GET job返回 `{job,state?,attempt?}`，status queued/running/completed/failed；错误仍保存真实输出。一次只接受一个执行作业，重复点击不得并行变更同一实验；所有动作固定argv，不执行用户任意shell。

允许动作：`check_environment`、`start`（up -d --build）、`observe`（有限live等待、ready/logs/直接SQL/ps）、`validate_config`、`apply`（up -d --no-deps api）、`restart_api`（故意可尝试的错误更新方式）、`check_ready`、`write_note`（生成或读取本轮唯一随机记录，POST+直接SQL）、`recreate_api`、`check_api_persistence`、`down`（绝无-v）、`up`、`check_stack_persistence`、`stop_db`、`check_outage`、`start_db`、`check_recovery`、`pause`、`resume`、`refresh`、`verify`（核对完整证据链，并按原规格另写一条新的随机验收记录，以POST/GET/直接SQL核对；此探针不替代主记录、不更换attempt_note、不自动替做重建与恢复流程）。前端显示实际命令/目录/影响后由用户明确执行；自动refresh只读，不算学习者完成操作。

每次attempt `{id,project_id,action,status,summary,checks,records,started_at,finished_at,config_hash,config_revision,help_level,answer_viewed}`，records每项包含command/argv/cwd/exit_code/stdout/stderr/http_status/body/timeout等适用字段，脱敏且有长度界限。checks项 `{name,passed,detail}`。status passed/failed/incomplete/observed/manual_review。没有真实Docker不得passed。

证据核验至少关联project labels、container IDs、API instance、卷标识、实时DB_HOST、API HTTP和直接SQL、唯一随机ID和内容。重建前后实例变化与同值读回；整套down/up后的SQL与卷身份；中断恢复同一attempt_note；新变量项目帮助分开。verify需要观察初始故障/两条实际诊断证据/预测解释/生效配置/写入/API重建/整套重启/运行中断线恢复，不能只凭最后ready或一张截图通过。解释存在不等于人工理解认证。

## 内容与前端

`docker_lesson.py` 导出 LESSON(dict)，`HINTS`(三级list或dict，后端作者与内容作者直接协调)。LESSON至少 `{title,intro,steps,diagnostics,glossary,boundaries,sources}`；steps每项 `{id,title,goal,explanation,instructions,action,command,changes,expected,kind}`。步骤可分观察、配置、命令、解释、证据；每步一个主动作。UI必须保留真实命令、目录、配置与日志，不套SQL输入框或solve函数。

UI显示保存冲突、未保存恢复、当前外部环境与历史验证分离。复制命令与浏览器主动执行均可，但不暗中启动服务。没有Docker仍可准备包、看文件、写预测/解释，真实实作显示未完成。新任务默认空白推断并更换service/port，继续保留主任务证据。
