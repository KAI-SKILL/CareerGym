"""Docker D01 lesson content. Expected observations are not execution evidence."""


def _step(id, title, group, kind, goal, explanation, instructions, action,
          command, changes, expected):
    return dict(id=id, title=title, group=group, kind=kind, goal=goal,
                explanation=explanation, instructions=instructions,
                action=action, command=command, changes=changes, expected=expected)


STEPS = [
    _step('prepare', '准备自己的双服务实验', '1 先认清位置与环境', 'preparation',
          '把实验文件放到一个独立目录，知道这次会用到哪些文件。',
          '你要修的是一个已提供的小服务。API负责接收请求，PostgreSQL负责保存记录；'
          '本课不把提供的API代码算成你已经会写API。准备器只生成这个实验的文件和随机项目名，不启动容器。'
          '主样例只有一个故意的配置错误，后面用真实观察来找它。',
          ['选择一个尚未存放其他项目的目录，记住页面显示的实际位置。Windows示例是D:\\CareerGymLabs\\docker-pilot。',
           '准备后打开compose.yaml，找到services、api和environment；再找数据库服务所在的位置。',
           '看一眼文件清单：api是已提供程序，db/init.sql只建空表，.env保留本实验项目名、端口和凭据。不要把.env贴进公共聊天。'],
          None, 'Set-Location "{path}"\nGet-Location',
          '新建实验目录、配置、清单和本实验凭据；不会连接已有数据库，不会启动服务。',
          '页面显示真实目录及新项目名；compose.yaml可读。此时还没有Docker实作通过记录。'),

    _step('check_environment', '先确认Docker真的能工作', '1 先认清位置与环境', 'environment',
          '分清命令已安装、服务端能连接和实验已启动这三件事。',
          'Docker客户端像遥控器，Docker服务端才负责创建容器。只看见客户端版本不表示引擎可用。'
          'Compose插件读取一份配置，协调这次实验中的两个服务。当前需要Linux容器模式。',
          ['在实验目录执行页面列出的环境检查。',
           '核对Docker服务端、Compose版本、Linux模式，以及api和{service}两个服务名。',
           '若引擎没运行，先处理Docker Desktop或当前context；学习记录仍保留，不把环境阻塞当成答题错误。'],
          'check_environment', "docker version\ndocker compose version\ndocker info --format '{{.OSType}}'\ndocker compose config --services",
          '只读取工具和配置，不创建或删除容器。',
          '服务端可达、Compose可用、OSType为linux，配置列出api与{service}。缺任何一项都继续显示环境未就绪。'),

    _step('start', '启动两个服务，先看它们在做什么', '2 用证据找到故障', 'command',
          '真实创建API和数据库容器，区分启动状态与业务就绪。',
          '镜像是启动程序的材料，容器是由它运行起来的实例。第一次可能要下载镜像和构建API。'
          '本实验已提供数据库健康检查和service_healthy依赖，集中观察地址配置问题。数据库本身健康，不保证API一定连得上它。',
          ['确认终端所在目录为{path}。',
           '执行启动命令，保留返回码和原始输出；下载或构建失败时先处理对应错误。',
           '用ps查看两个服务。不要因为api显示running就把整个实验标为成功。'],
          'start', 'docker compose up -d --build\ndocker compose ps',
          '下载或构建镜像，创建本项目网络、容器和命名卷。只对当前实验项目生效。',
          '数据库最终健康，API进程运行。首次下载时长不作为学习速度；若数据库不健康，先处理环境或实验包问题。'),

    _step('observe', '把“还活着”和“能做事”分开看', '2 用证据找到故障', 'observe',
          '收集HTTP、API日志、直接SQL和容器状态，不凭一个绿点猜故障。',
          'live回答API进程能否接收请求；ready会真正连接数据库并查询。'
          '本步先等待live=200，再观察ready；一开始就等ready=200会把故意设置的故障藏成启动超时。'
          '数据库内的SELECT 1与API的连接请求来自不同位置，应把两份证据放在一起看。',
          ['先有限等待live；工具只在收到指定状态时成功，超时会保留最后一次真实观察。',
           '查看ready、API日志、直接SQL和ps，按时间核对它们属于当前项目。',
           '从真实记录里挑两条支持你判断的证据：例如数据库查询成功，与API连接目标或失败响应。不要只挑同一现象的两张截图。'],
          'observe', '. .\\tools\\LabTools.ps1\n$lab = Get-LabContext\nWait-LabHttp -Uri "$($lab.BaseUri)/health/live" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30\ncurl.exe --max-time 10 -i "$($lab.BaseUri)/health/ready"\ndocker compose logs --tail 60 api\ndocker compose exec -T {service} psql -U learner -d lab -c "SELECT 1;"\ndocker compose ps',
          '只读服务状态、日志和数据库；不会修复配置。',
          '主样例应观察到live=200、ready=503、API目标localhost:5432，而直接SQL成功；新条件则核对它日志里的错误旧服务名。期望不是页面预造的日志。'),

    _step('infer', '先说清请求从哪里发出', '2 用证据找到故障', 'diagnosis',
          '用两条实际证据形成一个可以被后续操作检验的推断。',
          'localhost的意思是“发出请求的这个地方”。你在Windows浏览器访问localhost，指向电脑；'
          'API容器里的程序访问localhost，指向API容器自己。数据库在另一个容器中。'
          '先写出请求起点和你认为应该查找的位置，再修改配置，避免盲目改到偶然能连通。新条件若目标是一个旧服务名，还要检查该名字是否存在于当前项目。',
          ['在证据列表选择当前故障观察中的两条记录。',
           '在预测中写：请求由谁发出、当前地址指向谁、你预计改哪个配置后会发生什么。',
           '如果证据还不支持判断，回到观察步骤补一条真实记录；填写文本不会自动获得Docker实作通过。'],
          None, '', '只保存你的推断和证据选择，不更改服务。',
          '预测和两条证据关联到本项目；因果解释仍需要理解核对。'),

    _step('edit', '修改文件里的数据库地址', '3 让修改真正生效', 'config',
          '沿正确的配置层级修改目标字段，保留其他实验条件。',
          '打开compose.yaml，沿services → api → environment找到DB_HOST。'
          'DB_HOST只装主机名，DB_PORT已经单独装了5432；不要把主机名与端口粘在同一个字段里。'
          '这一步保存的是文件，正在运行的容器不会因此立即采用新值。',
          ['先看本项目的数据库服务名，再按自己的推断编辑DB_HOST。',
           '保留DB_PORT、用户名、数据库名和凭据；不要切到电脑上已有的数据库。',
           '保存草稿，留意“文件已保存，容器尚未更新”。若想采用不同连接方案，先单列人工审查，不用本实验自动执行未知配置。'],
          None, '', '保存compose.yaml的编辑；容器环境仍可能是旧值。',
          '新配置保留在文件中，旧通过记录成为待重查；尚不能仅凭文件写对就确认修复。'),

    _step('validate_config', '先让Compose检查配置', '3 让修改真正生效', 'command',
          '在更新容器前发现YAML语法或配置范围问题。',
          'YAML通过缩进表达层级。配置检查能发现解析问题，但不能证明API已连通数据库。'
          '程序还会核对当前目录与项目身份，避免把实验操作送到其他项目。',
          ['运行配置检查，读取真实错误位置和原文。',
           '若缩进错误，回到文件修复，保留失败记录，再重试本步。',
           '配置超出本实验允许位置时进入人工审查；这不等于所有其他技术方案都错误。'],
          'validate_config', 'docker compose config --quiet', '只解析并核对配置，不重建容器。',
          '解析成功且仍满足隔离实验合同。无Docker/Compose时只能保留草稿，不能声称真实配置检查通过。'),

    _step('apply', '让API采用保存后的配置', '3 让修改真正生效', 'command',
          '把文件中的修改应用到API容器，并保留数据库。',
          '这里只改变环境配置，不需要重建API镜像。up会比较配置并按需重新创建API容器；'
          'restart只是重启既有容器，不会把修改后的环境变量装进去。观察差异，别把两条命令当成同义词。',
          ['执行本步命令，只更新api服务。',
           '如果之前尝试过restart，保留那次记录；下一步读容器实际DB_HOST，核对它是否仍为旧值。',
           '本步命令结束后还要检查ready，不把返回码0当成业务修复完成。'],
          'apply', 'docker compose up -d --no-deps api',
          '按保存的配置更新API容器；不删除数据库命名卷。',
          'API容器采用新配置；真正的连接状态由下一步查询。'),

    _step('check_ready', '读容器里的值，再请求一次', '3 让修改真正生效', 'observe',
          '把保存的文件、正在运行的容器环境和实际HTTP结果连起来。',
          '修复要同时经得住三次核对：文件写了什么、容器正在用什么、API请求能否查询数据库。'
          '如果容器仍是旧地址，就继续处理配置生效；未知名称、认证失败与连接超时应沿各自证据排查。',
          ['重新读取Get-LabContext，尤其是在端口曾改变时。',
           '有限等待ready=200，再查看容器里的DB_HOST和实际响应。',
           '若仍是旧主机名，核对更新命令；若名称不存在，核对服务名；不要把所有失败都叫“再试一次”。'],
          'check_ready', '$lab = Get-LabContext\nWait-LabHttp -Uri "$($lab.BaseUri)/health/ready" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30\ndocker compose exec -T api printenv DB_HOST\ncurl.exe --max-time 10 -i "$($lab.BaseUri)/health/ready"',
          '只读当前容器环境并发送真实就绪请求。',
          '实际连接目标与本项目数据库服务一致，ready=200；这只证明当前连接可用，尚未证明重建后数据保留。'),

    _step('write_note', '存入一条本轮才生成的记录', '4 证明数据不随容器消失', 'command',
          '写入新的随机ID和内容，并用API与直接SQL交叉确认。',
          '如果每次都返回同一个固定答案，就看不出程序是否真的保存数据。'
          '本轮使用新生成的ID与内容，写到.lab/attempt.json；中断后继续读同一份，不换ID假装连续验证。'
          '相同ID和内容再次POST应可重试，不同内容则应冲突。',
          ['第一次进入本轮时生成记录；已经生成过就读取原记录。',
           '确认显示的ID与内容，再真实POST。接口成功后直接查询数据库，核对两者完全一致。',
           '后续重建和恢复都沿用这个ID；缺失attempt.json时停下来核对，不能临时生成新ID补成通过。'],
          'write_note', '$lab = Get-LabContext\n$attempt = New-LabAttempt\n$noteId = $attempt.NoteId\n$payload = @{id=$noteId; text=$attempt.NoteText} | ConvertTo-Json\nInvoke-RestMethod -Method Post -Uri "$($lab.BaseUri)/api/notes" -ContentType "application/json" -Body $payload\ndocker compose exec -T {service} psql -U learner -d lab -c "SELECT id,text FROM notes WHERE id=\'$noteId\';"',
          '仅向本实验数据库写入一条本轮合成记录，并保存本轮ID；不会使用预置种子答案。',
          '新记录返回201，重复同内容可返回200；API写入与直接SQL读到相同ID和内容。'),

    _step('recreate_api', '重新创建API容器', '4 证明数据不随容器消失', 'command',
          '改变API运行实例，给“数据是否还在”创造真实检验条件。',
          '重启同一进程与重新创建容器不是一回事。这里强制替换API容器，数据库和命名卷保留。'
          '记录旧的容器ID和instance_id，后面不能只凭返回内容没变就声称发生过重建。',
          ['确认本轮记录已写入并有直接SQL证据。',
           '执行强制重新创建API的命令。',
           '保留重建前后的容器身份；本步不重新插入记录。'],
          'recreate_api', 'docker compose up -d --no-deps --force-recreate api',
          '替换API容器，不删除数据库或命名卷。',
          'API容器或进程实例身份发生变化；是否仍可读同一记录由下一步实际检查。'),

    _step('check_api_persistence', '新API还能读到刚才的记录吗', '4 证明数据不随容器消失', 'observe',
          '用同一ID验证API重新创建后的实际读回。',
          '先等待API能够查询数据库，再读取本轮ID。短暂未就绪不等于记录丢失；'
          '拿另一个ID或者重新POST再读，都无法证明原数据在重建后仍保留。',
          ['有限等待ready=200。',
           '读取原ID，逐项核对ID、内容及新的API实例。',
           '查看直接SQL与容器身份记录；遇到503先处理连接，遇到404再核对数据与项目。'],
          'check_api_persistence', 'Wait-LabHttp -Uri "$($lab.BaseUri)/health/ready" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30\ncurl.exe --max-time 10 -i "$($lab.BaseUri)/api/notes/$noteId"',
          '只发送实际读取请求和必要的身份检查，不再次写入记录。',
          '新API实例读到与重建前相同的ID及内容。'),

    _step('down', '移除本项目容器，保留命名卷', '4 证明数据不随容器消失', 'command',
          '让API和数据库容器都离开，保留它们之外的数据存储。',
          '命名卷像留在容器外的实验抽屉。普通down移除本项目容器和网络，默认保留命名卷；'
          '加上-v会改变这件事。本课不会清卷或执行prune，也不通过重新插入种子冒充数据保留。',
          ['核对当前项目名和目录。',
           '只执行下面不带-v的命令。',
           '保留原记录ID和卷身份；此时服务不可访问是预期状态，不删除历史通过证据。'],
          'down', 'docker compose down', '停止并移除本实验容器与网络，保留本项目命名卷。',
          '容器被移除，原命名卷仍存在；尚未证明新容器能读回，下一步重新启动。'),

    _step('up', '从原卷启动新一套容器', '4 证明数据不随容器消失', 'command',
          '让新数据库容器重新挂载原来的项目卷。',
          '同一个项目名和卷名让新容器找到原数据。不要重生成.env里的项目名或凭据，'
          '也不要准备第二个目录后把它当成同一轮恢复。',
          ['仍在同一目录、同一项目中执行启动。',
           '等待命令结果，保留容器与卷标识。',
           '本步不调用New-LabAttempt，不再次POST原记录。'],
          'up', 'docker compose up -d', '创建新的项目容器和网络，重新使用原命名卷。',
          '新容器被创建；数据是否连续保留还需HTTP与SQL共同检查。'),

    _step('check_stack_persistence', '同时用HTTP和SQL核对旧数据', '4 证明数据不随容器消失', 'observe',
          '证明整套重新创建后，同一条数据与同一个卷仍相互对应。',
          '只看API截图不能证明数据库真正保留了数据。把同一ID的HTTP正文、直接SQL结果、'
          '新容器ID和原卷身份放在一起，才有完整的本轮证据。',
          ['有限等待ready后，再读取原ID。',
           '直接SQL查询同一ID，核对内容一致。',
           '核对命名卷身份和容器变化；出现不一致时保留实际结果，不通过重新插入相同文本掩盖。'],
          'check_stack_persistence', 'Wait-LabHttp -Uri "$($lab.BaseUri)/health/ready" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30\ncurl.exe --max-time 10 -i "$($lab.BaseUri)/api/notes/$noteId"\ndocker compose exec -T {service} psql -U learner -d lab -c "SELECT id,text FROM notes WHERE id=\'$noteId\';"',
          '只读HTTP、SQL与容器/卷身份，不补写数据。',
          '新容器下的API与SQL都返回原ID和原内容，原命名卷持续存在。'),

    _step('stop_db', '让运行中的数据库暂停', '5 区分启动等待与断线恢复', 'command',
          '主动制造运行期间依赖不可用，观察它与启动顺序的区别。',
          'service_healthy帮助Compose安排启动时机，并不会持续替API处理每次断线。'
          '本实验API已提供每次请求重连与有限超时；这是提供者实现，不能算成学习者编写了容错代码。',
          ['确认要停止的是当前实验的{service}服务。',
           '执行停止数据库命令，API仍保持运行。',
           '保留当前记录ID，下一步观察实际接口行为。'],
          'stop_db', 'docker compose stop {service}', '只暂停当前实验数据库，不删除容器或卷。',
          '数据库停止，API进程仍存在；接口如何表现需要下一步真实请求。'),

    _step('check_outage', '数据库停了，API分别怎样回答', '5 区分启动等待与断线恢复', 'observe',
          '确认进程存活不等于数据功能可用，并看到有限时间内的失败。',
          '如果API还活着，live仍可返回200；需要数据库的ready和数据接口则应明确返回503。'
          '不能因为live是200就说业务正常，也不能把所有503都解释为数据被删除。',
          ['分别请求live、ready和本轮记录。',
           '记录真实HTTP状态、错误类别、耗时和日志。',
           '若请求一直不返回，保留超时证据；当前功能未完成，不伪造503。'],
          'check_outage', 'curl.exe --max-time 10 -i "$($lab.BaseUri)/health/live"\ncurl.exe --max-time 10 -i "$($lab.BaseUri)/health/ready"\ncurl.exe --max-time 10 -i "$($lab.BaseUri)/api/notes/$noteId"',
          '发送实际只读请求，不改数据或重启服务。',
          'live=200，ready与数据读取为503；容器内请求预算应不超过五秒。实际结果不符合时保留为待诊断。'),

    _step('start_db', '只恢复数据库服务', '5 区分启动等待与断线恢复', 'command',
          '恢复已经存在的数据库容器，观察后续请求能否重连。',
          '这里只启动停止的数据库，不修改API配置，也不需要先删除数据。'
          '如果文件曾改过，start不会重新应用配置，应另行用up；本步假定配置保持已修复版本。',
          ['执行数据库start。',
           '保留启动结果，不用固定睡眠代替健康判断。',
           '下一步有限等待ready，再读取原记录。'],
          'start_db', 'docker compose start {service}', '启动当前实验已停止的数据库容器，保留原卷。',
          '数据库开始恢复；命令返回不等于业务立即就绪。'),

    _step('check_recovery', '不用换记录，确认请求恢复', '5 区分启动等待与断线恢复', 'observe',
          '证明数据库恢复后，API新请求能重新连接并读取原数据。',
          '等待工具每次都真实查询。达到总时限或最大轮数仍未得到指定状态，就停止本步并显示最后观察。'
          '这与“睡几秒后假设好了”不同。恢复后仍用同一记录检验，不能换一个更容易成功的请求。',
          ['有限等待ready=200。',
           '读取原ID，并核对直接SQL和日志。',
           '若恢复失败，分别看服务状态、连接目标和错误类别，保留失败后再尝试。'],
          'check_recovery', 'Wait-LabHttp -Uri "$($lab.BaseUri)/health/ready" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30\ncurl.exe --max-time 10 -i "$($lab.BaseUri)/api/notes/$noteId"',
          '只读就绪、原记录与必要日志，不重新写入数据。',
          'ready恢复200，同一记录读回成功；停止数据库和恢复数据库的证据分别保留。'),

    _step('explain', '把观察串成一条因果说明', '6 核对证据，换条件再做', 'explanation',
          '解释你修复了什么、怎样证明它生效，以及数据为什么没有随容器消失。',
          '请使用自己的两条具体记录来讲，不必堆术语。'
          '启动时等数据库健康，与运行中断线后的重新连接，是两种不同机制；'
          'depends_on的restart选项也不等于容器崩溃或健康改变时会自动重启所有依赖方。',
          ['说明最初请求从哪里发出、错误地址指向哪里，以及两条证据怎样支持你的判断。',
           '说明保存文件后为什么还要应用配置，怎样核对容器实际值。',
           '说明API重建和整套重启后核对了哪个ID、哪些结果与哪个卷；再解释live与ready在数据库暂停时为何不同。'],
          None, '', '保存你的因果解释，不改变服务。',
          '解释与本项目证据关联。非空文本只表示已记录，不能自动认证你理解正确。'),

    _step('verify', '核对本轮完整操作证据', '6 核对证据，换条件再做', 'verify',
          '检查整条故障、修复、重建和恢复链是否真实完成且属于同一项目。',
          '本检查核对已有真实记录和当前事实，并额外生成一条新的随机验收记录，通过POST、GET和直接SQL交叉核对，避免固定返回值蒙混通过。'
          '这条验收记录不会替换你的主记录或本轮attempt_note，也不替你补做重建、停库与恢复。'
          '缺一步就显示缺哪一步；环境不可用保持未完成。当前ready正常不能替代之前的故障观察、随机写入和重建证明。',
          ['保存预测、解释和两条诊断证据选择。',
           '确认本步会向本实验数据库新增一条随机验收记录，再执行核对；查看该记录的POST、GET与直接SQL结果，以及缺失、过期或不一致的主流程证据。',
           '只回到需要补充的步骤；原失败和帮助记录仍保留。通过只描述本轮覆盖行为，解释仍待人工理解核对。'],
          'verify', '', '核对本项目证据和当前状态，并新增一条随机验收记录后读取核对；保留主记录与attempt_note，不自动补做重建或恢复。',
          '完整主流程证据与新增随机记录的交叉检查均满足才记录本轮验证通过；环境、帮助和人工评阅状态分别显示。'),

    _step('new_condition', '换一套服务名和端口，再诊断一次', '6 核对证据，换条件再做', 'new_condition',
          '在另一个隔离项目中重新读取配置和日志，避免机械照抄上次修改。',
          '新条件会更换数据库服务名与API宿主机端口，并保留一个错误旧地址。'
          '主样例的草稿、随机记录和帮助不会消失；新项目有自己的推断和证据。'
          '不要把新项目字段直接填成上次答案，要从这份配置中查找真实服务名。',
          ['明确点击另开新任务，核对新目录、项目名、数据库服务名和页面URL。',
           '从空白预测开始，重复观察、解释、配置应用和真实读写重建验证。',
           '新任务未调用提示只描述本任务记录，不代表没有外部帮助，更不代表长期掌握。'],
          None, '', '生成另一套隔离实验文件与项目身份，不自动启动、修复或完成任务。',
          '新项目默认为store服务和18081端口，错误旧名仍需学习者诊断；原项目完整保留。'),
]


# Each step retains its own decision, observation and recovery route. These
# prompts are guidance, never an alternative grading or execution protocol.
STEP_GUIDANCE = {
    'prepare': ('目录是否独立？这一步会创建文件，还是运行容器？',
                '核对实际路径、项目名、文件清单；尚未启动是正常的。',
                '已有文件时选另一个空目录；不覆盖原实验。', 'prepare'),
    'check_environment': ('客户端、服务端、Compose、Linux模式分别要从哪条输出确认？',
                          '版本命令要有服务端信息；服务列表应与这份配置一致。',
                          '先处理对应的工具或服务端问题，再检查环境；不要先改DB_HOST。', 'check_environment'),
    'start': ('预计数据库健康以后，API是进程运行还是已能查询数据？',
              '分开看构建返回码、容器状态和数据库health；HTTP留到下一步。',
              '下载失败先看网络原文；数据库不健康先看数据库日志，不引入第二个地址猜测。', 'check_environment'),
    'observe': ('直接SQL与API请求从同一个位置发出吗？两者不同会支持什么推断？',
                '同时保留live、ready、API日志、直接SQL；这一步预期ready为503。',
                'live不通先查API进程；SQL也失败则先查数据库，不能用缺失证据确认地址故障。', 'observe'),
    'infer': ('哪两条不同来源的记录，能支持“数据库在工作，但API找错地方”？',
              '把请求起点、地址所指位置和预期变化写在预测中。',
              '没有初始故障记录时先回观察；已经修复后不要把成功记录冒充原始故障。', 'observe'),
    'edit': ('DB_HOST需要主机名还是主机名加端口？这次只改变哪个字段？',
             '对照保存后的字段及文件版本；此时容器仍可能使用旧值。',
             '先修复文件缩进和字段范围，保留DB_PORT与原凭据。', 'edit'),
    'validate_config': ('配置能解析，能否直接推出API已连上数据库？',
                        '读取返回码与报错行；解析成功后仍需应用和HTTP检查。',
                        '回文件定位报错行，只修这次配置问题，然后重跑配置检查。', 'edit'),
    'apply': ('文件已经保存时，restart与up对容器环境变量有什么不同？',
              '记录实际更新命令；下一步读取容器DB_HOST及ready。',
              '配置解析失败先修文件；仍是旧环境时不要继续写数据。', 'validate_config'),
    'check_ready': ('文件中的地址、容器里的地址、HTTP结果要怎样相互印证？',
                    '先看printenv DB_HOST，再有限等待ready；记录状态、正文与耗时。',
                    '旧地址回应用；未知名称回文件；认证或超时按原错误排查，不统一归为地址错。', 'apply'),
    'write_note': ('这是首次生成，还是继续同一轮？这条ID将在哪几次重建后再读？',
                   '确认POST状态与正文，再看SQL中的同一ID、同一内容。',
                   '网络中断可能发生在提交之后：先读原ID，必要时用续做命令重试同内容；409不换ID掩盖。', 'write_note'),
    'recreate_api': ('这次应变化的是API实例，还是保存记录的数据库与卷？',
                     '比较API重建前后身份；本步不补写记录。',
                     '若尚未写入或缺少原ID，先核对原写入记录；不要边重建边生成新ID。', 'write_note'),
    'check_api_persistence': ('读到相同文本就够了吗？还需要证明哪一项身份已经变化？',
                              '新API实例下读取原ID和原内容，结合SQL核对。',
                              '503先查连接；404先核对ID、项目和SQL，不重新POST补成成功。', 'check_ready'),
    'down': ('哪类资源会消失，哪类资源必须保留？命令里是否带了-v？',
             '容器消失与HTTP暂不可达符合本步预期；核对卷仍存在。',
             '返回异常先看ps及卷记录确认实际状态，不直接重复或清卷。', 'down'),
    'up': ('仍在同一项目吗？新数据库容器应该挂载哪个原卷？',
           '记录新容器与卷身份；不调用New-LabAttempt或重新插入记录。',
           '若项目名、凭据或目录变了，先恢复原实验身份，不准备新项目冒充恢复。', 'up'),
    'check_stack_persistence': ('HTTP、SQL、新容器和原卷分别补足哪一段证据？',
                                '在ready成功后同时核对原ID、原内容、新容器和原卷。',
                                '任一项不一致都保留真实输出；回查项目与卷，不补写相同文本。', 'check_stack_persistence'),
    'stop_db': ('只停止数据库时，live、ready和数据请求分别可能怎样变化？',
                '确认停止的是{service}，API仍在；把响应留到下一步实测。',
                '目标服务或项目不符时先停下核对，不操作其他数据库。', 'stop_db'),
    'check_outage': ('503能证明数据被删除吗？怎样区分进程存活与数据库可用？',
                     '并排核对三次状态、正文、耗时；curl返回码0不等于HTTP200。',
                     '连接拒绝不是503；超时也不是503。保留实际类型，再查API及数据库状态。', 'check_outage'),
    'start_db': ('要恢复的是停止的容器，还是重新应用一份改过的配置？',
                 '记录start返回；业务是否恢复要由新请求确认。',
                 '容器不存在或配置已改时先核对原因，不把start当作通用修复。', 'start_db'),
    'check_recovery': ('不重启API，新请求能否读回同一记录？这与启动依赖有什么不同？',
                       '有限等待ready，再读取原ID并查SQL；不换记录或补写。',
                       '等待失败保留最后响应和耗时；分别核对数据库状态、地址与错误类别。', 'check_ready'),
    'explain': ('哪条具体记录支撑你的每一句结论？有没有把期待写成事实？',
                '讲清地址、配置生效、数据保留和断线恢复四段因果关系。',
                '缺证据就回对应记录核对；非空文字只代表已保存，不代表理解已评阅。', 'explain'),
    'verify': ('主链记录完整吗？额外随机验收写入能不能替代之前的重建证据？',
               '逐项看缺失、过期和不一致项；额外验收记录不替换主ID。',
               '按检查指出的缺项回看原记录；不要为补绿勾盲目重复已完成的环境变更。', 'verify'),
    'new_condition': ('新项目的实际服务名和端口是什么？上次答案还能直接沿用吗？',
                      '核对独立目录和新身份；预测、帮助与完整操作链重新记录。',
                      '端口冲突选择可用宿主机端口；不改内部5432，也不清理主样例卷。', 'new_condition'),
}

STEP_RECOVERY_CODES = {
    'check_environment': ['docker_missing', 'daemon_unavailable', 'wrong_mode'],
    'start': ['download_failed', 'port_busy', 'daemon_unavailable'],
    'observe': ['unknown_host', 'timeout'],
    'edit': ['invalid_yaml'], 'validate_config': ['invalid_yaml'],
    'apply': ['invalid_yaml', 'port_busy', 'stale_environment'],
    'check_ready': ['stale_environment', 'unknown_host', 'authentication', 'timeout'],
    'write_note': ['attempt_missing', 'note_conflict', 'timeout'],
    'recreate_api': ['attempt_missing'],
    'check_api_persistence': ['note_missing', 'timeout'],
    'down': ['daemon_unavailable'],
    'up': ['port_busy', 'authentication'],
    'check_stack_persistence': ['note_missing', 'authentication', 'timeout'],
    'check_outage': ['timeout'],
    'start_db': ['daemon_unavailable'],
    'check_recovery': ['note_missing', 'authentication', 'timeout'],
    'new_condition': ['port_busy'],
}


def _terminal_command(step_id, command):
    """Self-contained PowerShell commands with native-command failure stops."""
    if not command:
        return command
    prefix = ["$ErrorActionPreference = 'Stop'", "Set-Location -LiteralPath '{path}'", 'Get-Location']
    if step_id != 'prepare':
        prefix += ['. .\\tools\\LabTools.ps1', '$lab = Get-LabContext']
    if step_id in {'recreate_api', 'check_api_persistence', 'down', 'up', 'check_stack_persistence',
                   'stop_db', 'check_outage', 'start_db', 'check_recovery'}:
        prefix += ['$attempt = Get-LabAttempt -Required', '$noteId = $attempt.NoteId']
    lines = []
    for line in command.splitlines():
        if line in prefix or line.startswith('Set-Location '):
            continue
        if line.startswith('curl.exe '):
            line = line.replace(' --max-time 10 ', ' --max-time 10 -w "`nHTTP %{http_code}; total %{time_total}s`n" ')
        lines.append(line)
        if line.startswith(('docker ', 'curl.exe ')):
            lines.append('if ($LASTEXITCODE -ne 0) { throw "命令返回非零退出码 $LASTEXITCODE；保留上方输出，先处理本步错误。" }')
    # One block prevents a native-command failure from falling through to a
    # later line even when the learner pastes this step into an interactive shell.
    return '& {\n' + '\n'.join('    ' + line for line in prefix + lines) + '\n}'


for _item in STEPS:
    _before, _after, _recovery, _target = STEP_GUIDANCE[_item['id']]
    _item.update(before=_before, after=_after, recovery=_recovery, recovery_step=_target)
    _item['recovery_codes'] = STEP_RECOVERY_CODES.get(_item['id'], [])
    if _item['id'] == 'check_ready':
        _item['command'] = _item['command'].replace('docker compose exec -T api printenv DB_HOST\n', '')
        _item['command'] = 'docker compose exec -T api printenv DB_HOST\n' + _item['command']
    if _item['id'] == 'recreate_api':
        _item['command'] = ('Write-Output "重建前API容器ID"\ndocker compose ps -q api\n' +
                            _item['command'] + '\nWrite-Output "重建后API容器ID"\ndocker compose ps -q api')
    if _item['id'] in {'check_api_persistence', 'check_recovery'}:
        _item['command'] += '\ndocker compose exec -T {service} psql -U learner -d lab -c "SELECT id,text FROM notes WHERE id=\'$noteId\';"'
    if _item['id'] == 'check_recovery':
        _item['command'] += '\ndocker compose logs --tail 60 api'
    if _item['id'] == 'down':
        _volume_read = 'docker volume inspect --format "{{.Name}} {{.CreatedAt}}" "$($lab.ProjectName)_pgdata"'
        _item['command'] = ('Write-Output "移除前容器ID"\ndocker compose ps -q\n' + _volume_read + '\n' +
                            _item['command'] + '\ndocker compose ps --all\n' + _volume_read)
    if _item['id'] == 'check_stack_persistence':
        _item['command'] += ('\nWrite-Output "重新创建后的容器ID"\ndocker compose ps -q\n'
                             'docker volume inspect --format "{{.Name}} {{.CreatedAt}}" "$($lab.ProjectName)_pgdata"')
    if _item['id'] == 'write_note':
        _item['command'] = _item['command'].replace(
            'Invoke-RestMethod -Method Post', '$response = Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 -Method Post')
        _item['command'] = _item['command'].replace(
            '-Body $payload\n', '-Body $payload\n$response.StatusCode\n$response.Content\n')
        _item['command_resume'] = _item['command'].replace(
            '$attempt = New-LabAttempt', '$attempt = Get-LabAttempt -Required')
        _item['command_note'] = '页面会按已知记录选择首次或续做命令；若曾在终端生成过，也应手动选“继续原轮”。原记录缺失必须停止核对。'
        _item['command_resume'] = _terminal_command(_item['id'], _item['command_resume'])
    _item['command'] = _terminal_command(_item['id'], _item['command'])

next(item for item in STEPS if item['id'] == 'observe')['reading'] = [
    {'record': 'live响应', 'origin': '电脑 → API', 'meaning': '200表示API能响应；不证明数据库可用。'},
    {'record': 'ready响应', 'origin': '电脑 → API → 数据库', 'meaning': '实际数据库查询失败会返回503；要继续看安全错误类别。'},
    {'record': 'API日志', 'origin': 'API容器内的请求', 'meaning': '核对连接目标和错误类别；不要只寻找一段固定英文错误。'},
    {'record': '直接SQL SELECT 1', 'origin': 'psql在数据库容器内运行', 'meaning': '最小查询成功说明该位置能访问数据库；还没有证明API路径或notes数据保留。'},
    {'record': 'compose ps', 'origin': '电脑 → Docker服务端', 'meaning': '查看容器与健康状态；running本身不代表业务就绪。'},
]


# These are served only by the explicit help endpoint, never inside bootstrap.
HINTS = [
    {'level': 1, 'title': '先找请求的起点',
     'text': '先问“这一次连接是谁发出的”。电脑终端、API容器、数据库容器是三个位置。'
             '把live、ready和直接SQL的真实结果放在一起：若目标是localhost，检查它指向谁；若目标是一个旧服务名，检查该名字是否存在于当前项目。'},
    {'level': 2, 'title': '对照配置与两条证据',
     'text': '看compose.yaml中的services → api → environment → DB_HOST，再看同一份配置里的数据库服务名。'
             '本项目数据库服务名是{db_service}。把API日志中的目标与数据库内SELECT 1成功的记录对照；'
             '主机名与DB_PORT是两个字段。文件修改后还需让容器采用它。'},
    {'level': 3, 'title': '查看本项目的参考修复',
     'text': '把API的DB_HOST改为本项目数据库服务名{db_service}，DB_PORT保留5432。'
             '同一Compose网络按服务名查找，不填写临时容器IP，也不把“主机:端口”整串放入DB_HOST。'
             '下面先检查配置，再用up更新API，最后核对容器实际值与ready。restart不会装入修改后的环境变量。'
             '代码框开头DB_HOST与DB_PORT两行是compose.yaml修改示意，不是在PowerShell里执行；下面才是终端命令。'
             '重新打开终端时先回实验目录并加载LabTools.ps1。此帮助不会覆盖你的文件，不会替你运行，查看记录会保留。',
     'code': 'DB_HOST: {db_service}\nDB_PORT: "5432"\n\n# 保存compose.yaml后，在本实验目录运行\ndocker compose config --quiet\ndocker compose up -d --no-deps api\ndocker compose exec -T api printenv DB_HOST\n$lab = Get-LabContext\nWait-LabHttp -Uri "$($lab.BaseUri)/health/ready" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30'},
]


LESSON = {
    'title': 'API还活着，为什么连不上数据库？',
    'intro': '亲自启动两个服务，用真实HTTP、日志和SQL找到地址错误；修复后重新创建容器，证明刚写入的数据还在。',
    'version': 'docker-d01-b5',
    'steps': STEPS,
    'diagnostics': [
        {'id': 'terminal', 'kind': 'terminal', 'title': '先找到终端所在的目录',
         'prompt': '在Windows PowerShell中运行Get-Location。输出的是你准备使用的实验目录吗？',
         'task': '先切换到页面显示的实际实验目录，再真实运行Get-Location；记录输出的路径。',
         'command': "Set-Location -LiteralPath '{path}'\nGet-Location", 'response_label': '我实际看到的目录',
         'remediation': '打开Windows PowerShell，在Set-Location后写带引号的实验路径。它只改变当前终端的工作目录；Get-Location再告诉你现在站在哪里。不要在下载文件夹里猜测相对路径。',
         'retry': {'kind': 'terminal', 'prompt': '在同一终端运行Get-ChildItem，能否看到这个目录中的compose.yaml？',
                   'command': 'Get-ChildItem', 'response_label': '我实际找到的配置文件'},
         'assessment': '保存真实操作记录；非空回答不自动证明操作完成，不计Docker实作通过。'},
        {'id': 'file', 'kind': 'file', 'title': '沿缩进找到配置位置',
         'prompt': '打开compose.yaml，指出services与api下面的environment。DB_HOST位于哪个层级？',
         'task': '查看真实文件，记录字段路径，不在这一步猜或修改字段值。',
         'command': 'Get-Content .\\compose.yaml', 'response_label': '我在文件中找到的字段路径',
         'remediation': 'services列出这次运行的服务；缩进在api下面的内容只属于api；environment下面的键会传入该容器。沿services → api → environment向下看。缩进是结构，不是装饰。',
         'retry': {'kind': 'file', 'prompt': '换一个字段：在同一文件里找到数据库服务的healthcheck，并指出它属于哪个服务。',
                   'command': 'Get-Content .\\compose.yaml', 'response_label': 'healthcheck所属服务与字段路径'},
         'assessment': '记录真实文件定位；这里只准备阅读配置，不代替修改与容器实测。'},
        {'id': 'localhost', 'kind': 'concept', 'title': 'localhost是相对谁说的',
         'prompt': 'API容器中的程序连接localhost:5432，localhost首先指向哪里？',
         'options': ['API容器自己', 'Windows电脑中的数据库', '所有叫数据库的服务'], 'answer': 0,
         'task': '先指出请求起点，再选位置；用自己的话补一句原因。',
         'response_label': '我判断的请求起点与地址指向',
         'remediation': '把电脑、API容器、数据库容器想成三个不同房间。localhost就是“我现在这间房”。API程序身处API容器，所以不会因为端口写了5432就自动进入数据库容器。',
         'retry': {'kind': 'concept', 'prompt': '换个起点：在数据库容器内部运行psql -h localhost，localhost指向哪里？',
                   'options': ['API容器', '数据库容器自己', 'Windows浏览器'], 'answer': 1,
                   'response_label': '这次请求起点与localhost指向'},
         'assessment': '确认这一小概念只决定是否补讲，不生成Docker操作通过。'},
    ],
    'locations': [
        {'id': 'host', 'title': '你的电脑', 'description': '浏览器或PowerShell从这里访问127.0.0.1:{port}，经端口映射进入API。'},
        {'id': 'api', 'title': 'API容器', 'description': 'API向数据库发起连接。这里的localhost指向API自己，数据库端口是容器内5432。'},
        {'id': 'database', 'title': '数据库容器', 'description': '本项目数据库服务名为{service}，保存实验合成记录；不映射宿主机数据库端口。'},
    ],
    'glossary': [
        {'term': '镜像 image', 'text': '启动程序的一份材料；它描述容器运行时需要什么。下载到镜像不等于服务已经启动。'},
        {'term': '容器 container', 'text': '由镜像运行起来的一个实例。重新创建会得到新实例；记录容器ID可以核对这件事。'},
        {'term': '服务名 service name', 'text': 'Compose配置中给服务起的名字。同一项目网络中的容器可以按服务名查找对方。'},
        {'term': '宿主机端口 host port', 'text': '电脑访问容器的入口。本课{port}映射到API容器的8000；API连接数据库仍使用数据库容器端口5432。'},
        {'term': '命名卷 named volume', 'text': '容器之外、由Docker管理的存储。本实验每个项目有自己的pgdata，用来在容器重新创建后保留数据库。'},
        {'term': 'live与ready', 'text': 'live说明API进程能接收请求；ready要实际查询数据库。两者回答的问题不同。'},
        {'term': 'HTTP状态码', 'text': '本课200表示这次请求成功，201表示创建记录，404表示记录不存在，409表示同ID内容冲突，503表示依赖暂不可用；仍要一起看正文。'},
    ],
    'environment_branches': [
        {'code': 'docker_missing', 'title': '找不到Docker命令', 'guidance': '先确认Docker Desktop已安装且当前终端能找到命令。保留课程草稿；没有Docker实作结果时不显示通过。'},
        {'code': 'daemon_unavailable', 'title': '有客户端，但服务端不可达', 'guidance': '查看Docker Desktop状态与docker context show。不要把客户端版本当作引擎已运行。'},
        {'code': 'wrong_mode', 'title': '当前不是Linux容器模式', 'guidance': '本实验镜像需要Linux容器；环境准备好后重新检查，不改业务地址来掩盖模式问题。'},
        {'code': 'port_busy', 'title': '当前宿主机端口被占用', 'guidance': '不杀未知进程。在本实验端口设置中选择可用端口，保存.env并用up应用；重新Get-LabContext，所有请求使用更新后的BaseUri。'},
        {'code': 'download_failed', 'title': '镜像或依赖下载失败', 'guidance': '保留registry、DNS、代理或网络原始错误；修复下载条件或使用经校验的预备镜像。不要修改DB_HOST掩盖下载问题。'},
        {'code': 'invalid_yaml', 'title': '配置无法解析', 'guidance': '看Compose提供的行号与原文，修好缩进后只重试配置检查。草稿与失败历史仍保留。'},
        {'code': 'stale_environment', 'title': '容器仍在用旧地址', 'guidance': '比较保存文件与printenv DB_HOST。restart不装入新的环境变量，使用本课更新命令并再次核对。'},
        {'code': 'unknown_host', 'title': '名称无法解析', 'guidance': '从当前compose.yaml寻找真实数据库服务名。新条件中旧样例的名字未必存在；DB_HOST字段不要带端口。'},
        {'code': 'authentication', 'title': '数据库拒绝认证', 'guidance': '核对并恢复本实验准备器生成的凭据关联；不要公开密码或连接个人数据库。已有卷使用原初始化凭据，随意改.env不等于同步改了数据库用户。'},
        {'code': 'timeout', 'title': '请求在期限内没有完成', 'guidance': '保留最后HTTP或连接错误、轮数、耗时，再查当前服务和网络。超时既不能猜成成功，也不能只凭超时判定SQL或地址逻辑错误。'},
        {'code': 'attempt_missing', 'title': '本轮ID记录无法读取', 'guidance': '已进入数据验证却缺失attempt.json时暂停，核对原目录与本轮记录的备份；不调用New-LabAttempt补出一轮连续性。首次尚未生成与生成后丢失是不同情况。'},
        {'code': 'note_missing', 'title': 'ready已成功，但原ID返回404', 'guidance': '先核对同一个项目、原NoteId以及直接SQL结果，再查挂载卷身份。503与404含义不同；不要重新POST相同文本掩盖原记录丢失。'},
        {'code': 'note_conflict', 'title': '相同ID却返回409', 'guidance': '核对attempt.json保存的原内容与已提交记录，保留冲突正文。幂等重试必须同ID同内容，不随意换ID或文本把冲突变成成功。'},
    ],
    'session_commands': {
        'restore': "$ErrorActionPreference = 'Stop'\nSet-Location -LiteralPath '{path}'\n. .\\tools\\LabTools.ps1\n$lab = Get-LabContext\n$attempt = Get-LabAttempt\nif ($null -ne $attempt) { $noteId = $attempt.NoteId }",
        'pause': 'docker compose stop',
        'resume': 'docker compose start',
        'refresh': 'docker compose ps',
        'restart_api': 'docker compose restart api',
    },
    'session_notes': [
        '重新进入先检查当前引擎、项目容器与HTTP，历史通过不代表现在仍在运行。',
        '恢复到初始故障阶段等live=200；恢复到修复后阶段等ready=200，仍使用有限轮询。',
        '暂停不清卷。若暂停后修改过配置，用up应用，不能仅start。',
        '进入数据步骤前允许尚无attempt；已经进入却找不到原记录时，应暂停核对，不生成新ID假装连续。',
    ],
    'boundaries': [
        '本课必须取得真实Docker容器、HTTP、SQL和卷证据。环境阻塞时可准备文件和记录推断，但实作保持未完成。',
        'API、表结构、依赖、健康检查、连接超时与重连机制由提供者给出，不能算作学习者已独立实现这些能力。',
        '状态、验证、环境与帮助分别记录：过去通过、看过答案与当前服务暂停可以同时成立。',
        '已有源码测试、配置静态检查和浏览器检查都不能代替真实Docker故障恢复，更不能代替Windows目标电脑实测。',
        '随机记录和多种真实证据提高核对力度，但有限检查不是对所有伪造方式的数学保证；非空解释也不是理解认证。',
        '新store项目是本次新条件练习，不等于延迟再测或长期掌握。',
        '可选D02“running不等于ready”单独保留在后续范围：用独立项目和受控启动延迟训练健康依赖；本版不因D01通过而自动记为D02通过。',
    ],
    'sources': [
        {'title': 'Compose默认网络、服务名与端口', 'url': 'https://docs.docker.com/compose/how-tos/networking/'},
        {'title': 'up与配置更新', 'url': 'https://docs.docker.com/reference/cli/docker/compose/up/'},
        {'title': 'restart不应用配置变更', 'url': 'https://docs.docker.com/reference/cli/docker/compose/restart/'},
        {'title': 'down与命名卷选项', 'url': 'https://docs.docker.com/reference/cli/docker/compose/down/'},
        {'title': '启动顺序与service_healthy', 'url': 'https://docs.docker.com/compose/how-tos/startup-order/'},
        {'title': 'depends_on长语法', 'url': 'https://docs.docker.com/reference/compose-file/services/#depends_on'},
        {'title': 'PostgreSQL官方镜像与数据目录', 'url': 'https://github.com/docker-library/docs/blob/master/postgres/README.md'},
        {'title': 'PowerShell原生命令退出码', 'url': 'https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_automatic_variables#lastexitcode'},
        {'title': 'Windows PowerShell HTTP响应与基础解析', 'url': 'https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/invoke-webrequest?view=powershell-5.1'},
    ],
}
