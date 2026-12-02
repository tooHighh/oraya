# Private process-only Gemini entry; no key is written to a file or command history.
[CmdletBinding()]
param(
    [switch]$SmokeTest,
    [switch]$HistorySmokeTest,
    [switch]$CheckConfiguration,
    [switch]$ConfirmFreeTier,
    [switch]$EnableLiveMemory,
    [switch]$VerifyBeforeStart,
    [string]$DbUser = 'oraya_app',
    [string]$Model = 'gemini-3.5-flash-lite',
    [ValidateRange(1,100)][int]$MaxRequests = 12,
    [ValidateRange(1,6)][int]$RequestsPerMinute = 1,
    [string]$LanIP,
    [string]$CertDir,
    [string]$RoomTokenFile
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$projectPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not $ConfirmFreeTier) { throw 'First verify AI Studio shows Free tier, no billing upgrade, and available quota for the selected model. Read GEMINI.md, then use -ConfirmFreeTier.' }
if (-not (Test-Path -LiteralPath $projectPython)) { throw 'Project interpreter is missing.' }
if ($Model -notin @('gemini-3.5-flash-lite','gemini-2.5-flash-lite')) { throw 'Model is not in the reviewed free-tier list; stop and inspect, do not try alternatives automatically.' }
if (([int]$SmokeTest.IsPresent + [int]$HistorySmokeTest.IsPresent + [int]$CheckConfiguration.IsPresent) -gt 1) { throw 'Choose one smoke/configuration mode.' }
if (-not $SmokeTest -and -not $HistorySmokeTest -and -not $CheckConfiguration -and (-not $LanIP -or -not $CertDir)) { throw 'Server launch requires -LanIP and -CertDir with the current verified IP and existing certificate directory.' }
$serverScript = $null
$roomFilePath = $null
$serverArguments = @()
$serverLaunch = -not $SmokeTest -and -not $HistorySmokeTest -and -not $CheckConfiguration
if ($VerifyBeforeStart -and -not $serverLaunch) { throw 'Use -VerifyBeforeStart only when launching the server.' }
function Get-OrayaServerArgument {
    param([string]$CommandLine, [string]$Name)
    $argument = [regex]::Match($CommandLine, ('(?:^|\s)--' + [regex]::Escape($Name) + '\s+(?:"([^"]+)"|(\S+))'))
    if ($argument.Success) { return $argument.Groups[1].Value + $argument.Groups[2].Value }
    return ''
}
function Test-OrayaServerProcess {
    param($ProcessInfo)
    if (-not $ProcessInfo) { return $false }
    $commandLine = [string]$ProcessInfo.CommandLine
    $entry = [regex]::Match($commandLine, '^\s*(?:"([^"]+)"|(\S+))\s+(?:-B\s+)?(?:"([^"]+)"|(\S+))(?=\s|$)')
    if (-not $entry.Success) { return $false }
    $interpreter = $entry.Groups[1].Value + $entry.Groups[2].Value
    $script = $entry.Groups[3].Value + $entry.Groups[4].Value
    if ($interpreter -ne $projectPython) { return $false }
    if ($script -ne $serverScript -and $script.Replace('/','\') -notin @('.\live-demo\server.py','live-demo\server.py')) { return $false }
    $activePort = Get-OrayaServerArgument $commandLine 'port'
    if ($activePort -and $activePort -ne '8443') { return $false }
    return ((Get-OrayaServerArgument $commandLine 'lan-ip') -eq $LanIP -and
            (Get-OrayaServerArgument $commandLine 'cert-dir') -eq [IO.Path]::GetFullPath($CertDir))
}
if ($serverLaunch) {
    $serverScript = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot 'server.py'))
    $serverArguments = @('-B', $serverScript, '--lan-ip', $LanIP, '--cert-dir', $CertDir)
    if ($RoomTokenFile -and (Test-Path -LiteralPath $RoomTokenFile -PathType Leaf)) {
        $roomFilePath = [IO.Path]::GetFullPath($RoomTokenFile)
    } else {
        $serverRoomFiles = @()
        $currentListeners = @(Get-NetTCPConnection -State Listen -LocalPort 8443 -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique)
        foreach ($processId in $currentListeners) {
            $currentProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $processId"
            if (-not (Test-OrayaServerProcess $currentProcess)) { continue }
            $candidatePath = Get-OrayaServerArgument ([string]$currentProcess.CommandLine) 'room-file'
            if ($candidatePath -and (Test-Path -LiteralPath $candidatePath -PathType Leaf)) {
                $serverRoomFiles += [IO.Path]::GetFullPath($candidatePath)
            }
        }
        $serverRoomFiles = @($serverRoomFiles | Select-Object -Unique)
        if ($serverRoomFiles.Count -eq 1) {
            $roomFilePath = $serverRoomFiles[0]
            Write-Host 'Using the pairing-token file configured by the verified Oraya server already on port 8443.'
        } else {
            $connectionDirectory = Join-Path $env:LOCALAPPDATA 'Oraya\connection'
            $availableRoomFiles = @(Get-ChildItem -LiteralPath $connectionDirectory -Filter 'room-*.token' -File -ErrorAction SilentlyContinue)
        }
        if (-not $roomFilePath -and $availableRoomFiles.Count -eq 1) {
            $roomFilePath = [IO.Path]::GetFullPath($availableRoomFiles[0].FullName)
            Write-Host 'Using the only Oraya pairing-token file in the private local connection folder.'
        } elseif (-not $roomFilePath -and $RoomTokenFile) {
            throw 'The supplied pairing-token path is missing and Oraya has zero or multiple local pairing files. No key was requested; check the path without opening or sharing the token.'
        } elseif (-not $roomFilePath) {
            throw 'No unique Oraya pairing-token file was found. No key was requested; create or locate the private connection file first.'
        }
    }
    $serverArguments += @('--room-file', $roomFilePath)
    if ($EnableLiveMemory) { $serverArguments += @('--enable-live-memory', '--preserve-expired-memory', '--db-user', $DbUser) }
}
$privateKey = $null
$keyPointer = [IntPtr]::Zero
$dbPointer = [IntPtr]::Zero
$privateDbPassword = $null
$oldGeminiKey = [Environment]::GetEnvironmentVariable('GEMINI_API_KEY','Process')
$oldGeminiKeyFile = [Environment]::GetEnvironmentVariable('ORAYA_GEMINI_API_KEY_FILE','Process')
$oldDbPassword = [Environment]::GetEnvironmentVariable('ORAYA_DB_PASSWORD','Process')
$oldDbPasswordFile = [Environment]::GetEnvironmentVariable('ORAYA_DB_PASSWORD_FILE','Process')
try {
    if ($serverLaunch -and $EnableLiveMemory) {
        $dbHost = if ($env:ORAYA_DB_HOST) { $env:ORAYA_DB_HOST } else { '127.0.0.1' }
        $dbPort = if ($env:ORAYA_DB_PORT) { $env:ORAYA_DB_PORT } else { '3306' }
        $dbName = if ($env:ORAYA_DB_NAME) { $env:ORAYA_DB_NAME } else { 'oraya' }
        if ($dbHost -eq 'localhost') { $dbHost = '127.0.0.1' }
        if ($dbHost -ne '127.0.0.1' -or $DbUser -cnotmatch '^[a-z][a-z0-9_]{0,31}$' -or
            $dbName -notmatch '^[A-Za-z0-9_]{1,64}$' -or $dbPort -notmatch '^\d{1,5}$' -or
            [int]$dbPort -lt 1 -or [int]$dbPort -gt 65535) {
            throw 'Use a valid local MySQL host, port, database, and lowercase account name.'
        }
        $dbPort = [int]$dbPort
        $serverArguments += @('--db-host', $dbHost, '--db-port', [string]$dbPort, '--db-name', $dbName)
        $privateDbPassword = Read-Host "Enter the MySQL password for $DbUser (masked)" -AsSecureString
        # Both the preflight and the server receive this exact credential.
        [Environment]::SetEnvironmentVariable('ORAYA_DB_PASSWORD_FILE',$null,'Process')
        $dbPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($privateDbPassword)
        $env:ORAYA_DB_PASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($dbPointer)
        & $projectPython -B (Join-Path $PSScriptRoot 'prepare_live_mysql.py') --inspect-only --host $dbHost --port $dbPort --user $DbUser --database $dbName
        if ($LASTEXITCODE -ne 0) { throw 'MySQL preflight failed. The existing server was left in place.' }
    }
    Write-Host 'Google/Gemini unpaid services may use inputs/responses to improve products; human review is possible. Only use non-sensitive content. No billing upgrade or retry is automatic.'
    $purpose = $(if ($HistorySmokeTest) { 'at most two text-only synthetic-history requests (separate selected-text consent)' } elseif ($CheckConfiguration) { 'a local configuration check ONLY (no network requests)' } elseif ($SmokeTest) { 'the single synthetic-image smoke test' } elseif ($VerifyBeforeStart) { 'one synthetic-image smoke test and explicit phone-opt-in server use' } else { 'explicit phone-opt-in server use' })
    $approval = Read-Host ('Type YES to permit ' + $purpose)
    if ($approval -cne 'YES') { throw 'Cancelled before reading any key or making a Gemini request.' }
    $privateKey = Read-Host 'Enter Gemini API key privately (masked; never paste it into chat)' -AsSecureString
    $keyPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($privateKey)
    $env:GEMINI_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($keyPointer)
    [Environment]::SetEnvironmentVariable('ORAYA_GEMINI_API_KEY_FILE',$null,'Process')
    $env:ORAYA_OPENAI_ENABLED = '0'
    $env:ORAYA_GEMINI_ENABLED = '1'
    $env:ORAYA_GEMINI_MODEL = $Model
    $env:ORAYA_GEMINI_MAX_OUTPUT_TOKENS = '512'
    $env:ORAYA_GEMINI_REQUESTS_PER_MINUTE = $(if ($HistorySmokeTest) { '2' } elseif ($SmokeTest) { '1' } else { [string]$RequestsPerMinute })
    $env:ORAYA_GEMINI_MAX_REQUESTS = $(if ($HistorySmokeTest) { '2' } elseif ($SmokeTest) { '1' } else { [string]$MaxRequests })
    $env:ORAYA_GEMINI_TIMEOUT_SECONDS = '20'
    if ($HistorySmokeTest) {
        & $projectPython -B (Join-Path $PSScriptRoot 'smoke_history_gemini.py') --confirm-free-tier
    } elseif ($CheckConfiguration) {
        & $projectPython -B (Join-Path $PSScriptRoot 'smoke_gemini.py') --confirm-free-tier --check-configuration
    } elseif ($SmokeTest) {
        & $projectPython -B (Join-Path $PSScriptRoot 'smoke_gemini.py') --confirm-free-tier
    } else {
        $geminiCheck = @('--confirm-free-tier')
        if (-not $VerifyBeforeStart) { $geminiCheck += '--check-configuration' }
        & $projectPython -B (Join-Path $PSScriptRoot 'smoke_gemini.py') @geminiCheck
        if ($LASTEXITCODE -ne 0) { throw 'Gemini verification failed. The existing server was left in place.' }
        $listeners = @(Get-NetTCPConnection -State Listen -LocalPort 8443 -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique)
        if ($listeners.Count -gt 0) {
            if (-not $roomFilePath) { throw 'Port 8443 is occupied. Supply -RoomTokenFile to verify the Oraya server before any restart; no process was stopped.' }
            $owner = Get-CimInstance Win32_Process -Filter "ProcessId = $($listeners[0])"
            if ($listeners.Count -ne 1 -or -not (Test-OrayaServerProcess $owner) -or
                (Get-OrayaServerArgument ([string]$owner.CommandLine) 'room-file') -ne $roomFilePath) {
                throw 'Port 8443 belongs to a different or unverified process. It was not stopped.'
            }
            & $projectPython -B (Join-Path $PSScriptRoot 'verify_local_listener.py') --host $LanIP --cert-dir $CertDir --room-file $roomFilePath
            if ($LASTEXITCODE -ne 0) { throw 'The listener did not pass the authenticated TLS check. It was not stopped.' }
            $restart = Read-Host 'The current Oraya server is using this same private pairing file. Type YES to restart it with Gemini enabled; anything else cancels'
            if ($restart -cne 'YES') { throw 'Cancelled. The existing server was left in place.' }
            $confirmedListeners = @(Get-NetTCPConnection -State Listen -LocalPort 8443 -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique)
            $confirmedOwner = Get-CimInstance Win32_Process -Filter "ProcessId = $($owner.ProcessId)"
            if ($confirmedListeners.Count -ne 1 -or $confirmedListeners[0] -ne $owner.ProcessId -or
                -not $confirmedOwner -or $confirmedOwner.CreationDate -ne $owner.CreationDate) {
                throw 'Port 8443 changed during confirmation. No process was stopped.'
            }
            Stop-Process -Id $owner.ProcessId -Force
            for ($attempt = 0; $attempt -lt 30 -and (Get-NetTCPConnection -State Listen -LocalPort 8443 -ErrorAction SilentlyContinue); $attempt++) { Start-Sleep -Milliseconds 200 }
            if (Get-NetTCPConnection -State Listen -LocalPort 8443 -ErrorAction SilentlyContinue) { throw 'The verified Oraya server did not release port 8443; no replacement was started.' }
        }
        & $projectPython @serverArguments
    }
    if ($LASTEXITCODE -ne 0) { Write-Host 'Stopped. Share only the sanitized JSON/error code, never the key or environment.' }
} finally {
    [Environment]::SetEnvironmentVariable('GEMINI_API_KEY',$oldGeminiKey,'Process')
    [Environment]::SetEnvironmentVariable('ORAYA_GEMINI_API_KEY_FILE',$oldGeminiKeyFile,'Process')
    [Environment]::SetEnvironmentVariable('ORAYA_DB_PASSWORD',$oldDbPassword,'Process')
    [Environment]::SetEnvironmentVariable('ORAYA_DB_PASSWORD_FILE',$oldDbPasswordFile,'Process')
    $env:ORAYA_GEMINI_ENABLED = '0'
    if ($keyPointer -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($keyPointer) }
    if ($dbPointer -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($dbPointer) }
    if ($privateDbPassword) { $privateDbPassword.Dispose() }
    if ($privateKey) { $privateKey.Dispose() }
}
