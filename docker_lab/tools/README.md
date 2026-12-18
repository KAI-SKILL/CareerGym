# PowerShell辅助函数

在已经准备好的实验目录中运行 `. .\tools\LabTools.ps1`。加载文件只定义函数，不启动服务，也不写入数据库。

| 函数 | 行为 |
|---|---|
| `Get-LabContext` | 重新读取当前 `.env`，返回真实目录、项目名、端口与本机BaseUri；不返回密码。改端口后重新调用。 |
| `New-LabAttempt` | 首次生成随机ID和内容，原子保存到 `.lab/attempt.json`。已有尝试时拒绝覆盖。 |
| `Get-LabAttempt` | 读取原尝试，不生成新值。尚无尝试和开始标记时可返回空；`.lab/attempt-started.json`存在而记录丢失时必须停止。已进入数据步骤请用 `Get-LabAttempt -Required`。损坏记录也会停止。 |
| `New-LabAttempt -NewRound` | 明确开启全新一轮，先将旧尝试存档，再生成新ID；不可用于中途恢复或冒充同一数据仍在。 |
| `Wait-LabHttp` | 真正发送GET，只收到指定状态才成功。每次请求最多5秒，同时受总时限和最多轮数限制；失败抛出终止错误。 |

等待工具仅接受当前 `.env` 端口上的 `http://127.0.0.1`，以及 `/health/live`、`/health/ready`、`/api/notes/<受限ID>` 路径；不跟随重定向，不使用系统代理，不传凭据。每次响应或网络异常都会写入同一轮的 `evidence/http-poll-*.json`。响应体限制32KiB，保存的脱敏正文限制16Ki字符；超大响应不算成功。已知实验密码与常见敏感键会脱敏。

```powershell
$lab = Get-LabContext
Wait-LabHttp -Uri "$($lab.BaseUri)/health/live" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30
```

上一步失败时先诊断，不要继续执行后续数据命令。`Wait-LabHttp`中的短暂间隔只是再次观察前的轮询间隔，不是“等一会就假定成功”的修复方法。

恢复已有数据步骤：

```powershell
. .\tools\LabTools.ps1
$lab = Get-LabContext
$attempt = Get-LabAttempt -Required
$noteId = $attempt.NoteId
Wait-LabHttp -Uri "$($lab.BaseUri)/health/ready" -ExpectedStatus 200 -TimeoutSeconds 60 -MaxAttempts 30
```

实现采用PowerShell 5.1兼容语法与.NET HTTP客户端，不调用仅PowerShell 7提供的`-SkipHttpErrorCheck`。已在独立便携PowerShell 7.7（Linux）实际执行6项组件测试，全部通过：上下文与密码隔离、尝试重开与明确新轮、缺失/损坏停止、真实预期响应与脱敏、错误状态停止、慢正文与总时限。另实际验证了开始标记存在而记录丢失时，读取和新轮创建都会停止。

实测中修复了`.NET File.Replace`的PowerShell空参数绑定问题，以及ISO时间被自动转换后导致原时间字符串变化的问题。Windows PowerShell 5.1和Windows上的PowerShell 7仍待实机验证；这些组件测试也不是Docker容器已经启动的证据。

构造器调用形式对照 [Microsoft PowerShell 5.1 New-Object](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/new-object?view=powershell-5.1)；HTTP请求使用 [HttpRequestMessage](https://learn.microsoft.com/en-us/dotnet/api/system.net.http.httprequestmessage.-ctor?view=netframework-4.8.1) 与 `HttpClient.SendAsync`，避开5.1和7的网页cmdlet错误响应类型差异。文档核对不替代实机运行。
