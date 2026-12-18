# CareerGym D01 helpers. Compatible syntax: Windows PowerShell 5.1 and PowerShell 7.
# Dot-source this file from the prepared lab directory. Nothing runs on import.

function Get-LabEnvironmentData {
    [CmdletBinding()]
    param([string]$Root = (Get-Location).Path)
    $resolvedRoot = [System.IO.Path]::GetFullPath($Root)
    $envPath = Join-Path $resolvedRoot '.env'
    if (-not (Test-Path -LiteralPath $envPath -PathType Leaf)) {
        throw 'Lab .env was not found. Return to the prepared lab directory; do not generate new credentials.'
    }
    if (-not (Test-Path -LiteralPath (Join-Path $resolvedRoot 'compose.yaml') -PathType Leaf)) {
        throw 'Lab compose.yaml was not found. Return to the prepared lab directory.'
    }
    $values = @{}
    foreach ($line in [System.IO.File]::ReadAllLines($envPath, [System.Text.Encoding]::UTF8)) {
        $clean = $line.Trim()
        if ($clean.Length -eq 0 -or $clean.StartsWith('#')) { continue }
        if ($clean -notmatch '^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$') {
            throw 'A line in .env is invalid. Keep KEY=value syntax; no shell commands are evaluated.'
        }
        $key = $Matches[1]
        $value = $Matches[2].Trim()
        if ($value.Length -ge 2) {
            if (($value.StartsWith('"') -and $value.EndsWith('"')) -or ($value.StartsWith("'") -and $value.EndsWith("'"))) {
                $value = $value.Substring(1, $value.Length - 2)
            }
        }
        if ($values.ContainsKey($key)) { throw ('Duplicate .env key: ' + $key) }
        $values[$key] = $value
    }
    foreach ($required in @('COMPOSE_PROJECT_NAME', 'APP_PORT', 'LAB_DB_PASSWORD')) {
        if (-not $values.ContainsKey($required) -or [string]::IsNullOrWhiteSpace($values[$required])) {
            throw ('Missing required .env key: ' + $required)
        }
    }
    if ($values['COMPOSE_PROJECT_NAME'] -notmatch '^cg-[a-z0-9][a-z0-9_-]{4,62}$') {
        throw 'Unexpected Compose project name. Use the prepared isolated CareerGym project.'
    }
    $parsedPort = 0
    if (-not [int]::TryParse($values['APP_PORT'], [ref]$parsedPort) -or $parsedPort -lt 1024 -or $parsedPort -gt 65535) {
        throw 'APP_PORT must be a number from 1024 through 65535.'
    }
    return [pscustomobject]@{ Root = $resolvedRoot; Values = $values; Port = $parsedPort }
}

function Get-LabContext {
    [CmdletBinding()]
    param([string]$Root = (Get-Location).Path)
    $environment = Get-LabEnvironmentData -Root $Root
    return [pscustomobject]@{
        Root = $environment.Root
        BaseUri = ('http://127.0.0.1:' + $environment.Port)
        Port = $environment.Port
        ProjectName = $environment.Values['COMPOSE_PROJECT_NAME']
    }
}

function Write-LabJsonAtomic {
    [CmdletBinding()]
    param([Parameter(Mandatory=$true)][string]$Path, [Parameter(Mandatory=$true)]$Value)
    $directory = [System.IO.Path]::GetDirectoryName($Path)
    [void][System.IO.Directory]::CreateDirectory($directory)
    $temporary = Join-Path $directory ('.cg-' + [guid]::NewGuid().ToString('N') + '.tmp')
    $backup = $temporary + '.previous'
    $replaceCompleted = $false
    try {
        $json = $Value | ConvertTo-Json -Depth 20
        $utf8 = New-Object -TypeName System.Text.UTF8Encoding -ArgumentList $false
        [System.IO.File]::WriteAllText($temporary, $json, $utf8)
        if ([System.IO.File]::Exists($Path)) {
            # PowerShell can bind $null to an empty string for this overload.
            # A real same-directory backup path works on .NET Framework and .NET.
            [System.IO.File]::Replace($temporary, $Path, $backup)
            $replaceCompleted = $true
        } else {
            [System.IO.File]::Move($temporary, $Path)
        }
    } finally {
        if ([System.IO.File]::Exists($temporary)) { [System.IO.File]::Delete($temporary) }
        if ($replaceCompleted -and [System.IO.File]::Exists($backup)) { [System.IO.File]::Delete($backup) }
    }
}

function Get-LabAttempt {
    [CmdletBinding()]
    param([string]$Root = (Get-Location).Path, [switch]$Required)
    $lab = Get-LabContext -Root $Root
    $path = Join-Path $lab.Root '.lab/attempt.json'
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        if (Test-Path -LiteralPath (Join-Path $lab.Root '.lab/attempt-started.json')) {
            throw 'An attempt was already started, but its record is missing. Stop and locate the original attempt; do not generate a replacement ID.'
        }
        if ($Required) { throw 'The current attempt is missing. Stop and locate the original attempt; do not replace it with a new ID.' }
        return $null
    }
    try {
        $attemptJson = [System.IO.File]::ReadAllText($path, [System.Text.Encoding]::UTF8)
        $item = $attemptJson | ConvertFrom-Json -ErrorAction Stop
    } catch {
        throw 'attempt.json could not be read. Keep the file and recover the original attempt before continuing.'
    }
    foreach ($field in @('NoteId', 'NoteText', 'AttemptId', 'CreatedAt')) {
        if ($null -eq $item.PSObject.Properties[$field] -or $null -eq $item.$field) {
            throw ('attempt.json is missing ' + $field + '. Do not create a replacement ID to claim continuity.')
        }
    }
    # Some PowerShell versions turn an ISO JSON string into DateTime and later
    # drop fractional-second digits. Preserve the generated timestamp verbatim.
    $dateMatches = [regex]::Matches($attemptJson, '"CreatedAt"\s*:\s*"(?<stamp>[0-9TtZz:.+ -]+)"')
    if ($dateMatches.Count -ne 1) { throw 'attempt.json must contain one literal ISO CreatedAt string.' }
    $createdAt = $dateMatches[0].Groups['stamp'].Value
    if ($item.NoteId -isnot [string] -or $item.NoteId -notmatch '^[a-z0-9][a-z0-9-]{7,79}$' -or
        $item.AttemptId -isnot [string] -or $item.AttemptId -notmatch '^[a-z0-9][a-z0-9-]{7,79}$' -or
        $item.NoteText -isnot [string] -or [string]::IsNullOrWhiteSpace($item.NoteText) -or $item.NoteText.Length -gt 2000) {
        throw 'attempt.json has an invalid record ID or text. Stop before using this ID in SQL.'
    }
    $parsedDate = [datetime]::MinValue
    if (-not [datetime]::TryParse($createdAt, [ref]$parsedDate)) { throw 'attempt.json has an invalid creation time.' }
    return [pscustomobject]@{ NoteId = $item.NoteId; NoteText = $item.NoteText; AttemptId = $item.AttemptId; CreatedAt = $createdAt }
}

function New-LabRandomHex {
    param([int]$Bytes = 16)
    $buffer = New-Object byte[] $Bytes
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($buffer) } finally { $rng.Dispose() }
    return [System.BitConverter]::ToString($buffer).Replace('-', '').ToLowerInvariant()
}

function New-LabAttempt {
    [CmdletBinding()]
    param([string]$Root = (Get-Location).Path, [switch]$NewRound)
    $lab = Get-LabContext -Root $Root
    $work = Join-Path $lab.Root '.lab'
    [void][System.IO.Directory]::CreateDirectory($work)
    $lockPath = Join-Path $work 'attempt.lock'
    $lock = $null
    try {
        try { $lock = [System.IO.File]::Open($lockPath, [System.IO.FileMode]::OpenOrCreate, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None) }
        catch { throw 'Another process is preparing an attempt. Finish it, then use Get-LabAttempt.' }
        $existing = Get-LabAttempt -Root $lab.Root
        if ($null -ne $existing -and -not $NewRound) {
            throw 'An attempt already exists. Continue with Get-LabAttempt; use New-LabAttempt -NewRound only for an explicitly new round.'
        }
        if ($null -ne $existing) {
            $archive = Join-Path (Join-Path $work 'attempts') ($existing.AttemptId + '.json')
            if (-not (Test-Path -LiteralPath $archive)) { Write-LabJsonAtomic -Path $archive -Value $existing }
        }
        $item = [pscustomobject]@{
            NoteId = ('note-' + (New-LabRandomHex))
            NoteText = ('Synthetic note ' + (New-LabRandomHex -Bytes 24))
            AttemptId = ('attempt-' + (New-LabRandomHex))
            CreatedAt = [datetime]::UtcNow.ToString('o')
        }
        Write-LabJsonAtomic -Path (Join-Path $work 'attempt-started.json') -Value ([ordered]@{AttemptId=$item.AttemptId; CreatedAt=$item.CreatedAt})
        Write-LabJsonAtomic -Path (Join-Path $work 'attempt.json') -Value $item
        return $item
    } finally {
        if ($null -ne $lock) { $lock.Dispose() }
    }
}

function Protect-LabText {
    param([AllowNull()][string]$Text, [string[]]$Secrets = @(), [int]$Limit = 16384)
    if ($null -eq $Text) { return '' }
    $safe = $Text
    foreach ($secret in $Secrets) {
        if (-not [string]::IsNullOrEmpty($secret)) { $safe = $safe.Replace($secret, '[REDACTED]') }
    }
    $safe = [regex]::Replace($safe, '(?i)("?(?:password|db_password|lab_db_password|token|secret)"?\s*[:=]\s*)("[^"\r\n]*"|[^\s,}\r\n]+)', '$1[REDACTED]')
    if ($safe.Length -gt $Limit) { $safe = $safe.Substring(0, $Limit) + ' [TRUNCATED]' }
    return $safe
}

function Wait-LabHttp {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory=$true)][string]$Uri,
        [Parameter(Mandatory=$true)][ValidateRange(100,599)][int]$ExpectedStatus,
        [ValidateRange(1,300)][int]$TimeoutSeconds = 60,
        [ValidateRange(1,120)][int]$MaxAttempts = 30,
        [string]$Root = (Get-Location).Path
    )
    $environment = Get-LabEnvironmentData -Root $Root
    $lab = Get-LabContext -Root $environment.Root
    $target = $null
    if (-not [uri]::TryCreate($Uri, [System.UriKind]::Absolute, [ref]$target) -or
        $target.Scheme -ne 'http' -or $target.Host -ne '127.0.0.1' -or $target.Port -ne $lab.Port -or
        $target.UserInfo.Length -gt 0 -or $target.Query.Length -gt 0 -or $target.Fragment.Length -gt 0 -or
        $target.AbsolutePath -notmatch '^/(health/(live|ready)|api/notes/[a-z0-9][a-z0-9-]{7,79})$') {
        throw 'Wait-LabHttp only accepts this lab current loopback port and health/known-note paths. Re-read Get-LabContext after changing APP_PORT.'
    }
    Add-Type -AssemblyName System.Net.Http -ErrorAction Stop
    $handler = New-Object System.Net.Http.HttpClientHandler
    $handler.AllowAutoRedirect = $false
    $handler.UseProxy = $false
    $handler.UseCookies = $false
    $client = New-Object -TypeName System.Net.Http.HttpClient -ArgumentList $handler
    $client.Timeout = [System.Threading.Timeout]::InfiniteTimeSpan
    $client.MaxResponseContentBufferSize = 32768
    $startedAt = [datetime]::UtcNow.ToString('o')
    $watch = [System.Diagnostics.Stopwatch]::StartNew()
    $records = New-Object System.Collections.ArrayList
    $evidencePath = Join-Path (Join-Path $lab.Root 'evidence') ('http-poll-' + [guid]::NewGuid().ToString('N') + '.json')
    $lastStatus = $null
    $lastError = $null
    $lastBody = ''
    $pollNumber = 0
    $matched = $false
    try {
        while ($pollNumber -lt $MaxAttempts) {
            $remaining = [math]::Floor(($TimeoutSeconds * 1000) - $watch.Elapsed.TotalMilliseconds)
            if ($remaining -lt 1) { break }
            $pollNumber++
            $budget = [int][math]::Min(5000, $remaining)
            $cancellation = New-Object System.Threading.CancellationTokenSource
            $cancellation.CancelAfter($budget)
            $response = $null
            $request = New-Object -TypeName System.Net.Http.HttpRequestMessage -ArgumentList @([System.Net.Http.HttpMethod]::Get, $target)
            $request.Headers.Accept.ParseAdd('application/json')
            $lastStatus = $null
            $lastError = $null
            $lastBody = ''
            try {
                # ResponseContentRead makes the cancellation budget cover the bounded response body too.
                $response = $client.SendAsync($request, [System.Net.Http.HttpCompletionOption]::ResponseContentRead, $cancellation.Token).GetAwaiter().GetResult()
                $lastStatus = [int]$response.StatusCode
                $responseText = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
                $lastBody = Protect-LabText -Text $responseText -Secrets @($environment.Values['LAB_DB_PASSWORD'])
            } catch {
                $lastError = Protect-LabText -Text ($_.Exception.GetType().Name + ': ' + $_.Exception.Message) -Secrets @($environment.Values['LAB_DB_PASSWORD']) -Limit 1000
            } finally {
                if ($null -ne $response) { $response.Dispose() }
                $request.Dispose()
                $cancellation.Dispose()
            }
            [void]$records.Add([ordered]@{
                Attempt = $pollNumber; At = [datetime]::UtcNow.ToString('o'); RequestBudgetMs = $budget
                Status = $lastStatus; Body = $lastBody; Error = $lastError
                ElapsedMs = [int][math]::Round($watch.Elapsed.TotalMilliseconds)
            })
            $matched = ($null -ne $lastStatus -and $lastStatus -eq $ExpectedStatus -and $null -eq $lastError)
            $evidence = [ordered]@{
                SchemaVersion = 1; Kind = 'real_http_poll'; Uri = $target.AbsoluteUri
                ProjectName = $lab.ProjectName; StartedAt = $startedAt
                ExpectedStatus = $ExpectedStatus; TimeoutSeconds = $TimeoutSeconds; MaxAttempts = $MaxAttempts
                Matched = $matched; Attempts = $pollNumber; ElapsedMs = [int][math]::Round($watch.Elapsed.TotalMilliseconds)
                LastStatus = $lastStatus; LastError = $lastError; LastBody = $lastBody
                Observations = @($records.ToArray())
            }
            Write-LabJsonAtomic -Path $evidencePath -Value $evidence
            if ($matched) {
                return [pscustomobject]@{
                    Uri = $target.AbsoluteUri; Status = $lastStatus; Body = $lastBody
                    Attempts = $pollNumber; ElapsedMs = [int][math]::Round($watch.Elapsed.TotalMilliseconds)
                    EvidencePath = $evidencePath
                }
            }
            $remaining = [math]::Floor(($TimeoutSeconds * 1000) - $watch.Elapsed.TotalMilliseconds)
            if ($pollNumber -lt $MaxAttempts -and $remaining -gt 0) {
                Start-Sleep -Milliseconds ([int][math]::Min(1000, $remaining))
            }
        }
        $statusLabel = if ($null -eq $lastStatus) { 'no HTTP response' } else { [string]$lastStatus }
        $elapsed = [math]::Round($watch.Elapsed.TotalSeconds, 2)
        throw ('HTTP condition not reached. URI=' + $target.AbsoluteUri + '; expected=' + $ExpectedStatus + '; last=' + $statusLabel + '; attempts=' + $pollNumber + '; elapsed=' + $elapsed + 's; error=' + $lastError + '; evidence=' + $evidencePath + '. Stop here and diagnose before running the next data step.')
    } finally {
        $watch.Stop()
        $client.Dispose()
        $handler.Dispose()
    }
}
