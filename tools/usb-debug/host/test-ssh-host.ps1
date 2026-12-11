param([Parameter(Mandatory)][string]$Results)
$ErrorActionPreference = 'Stop'
$dest = (New-Item -ItemType Directory -Path $Results).FullName
$client = Join-Path $PSScriptRoot 'yid-client.ps1'
function Check($condition,$why) { if (!$condition) { throw $why } }

# The listener only receives the identification string; no sshd, usable
# private key, privilege, Wi-Fi interface or camera involved.
$listener = [Net.Sockets.TcpListener]::new([ipaddress]::Loopback,0)
$listener.Start()
try {
    $port = $listener.LocalEndpoint.Port
    $key = Join-Path $dest 'fixture identity'
    $pins = Join-Path $dest 'fixture known hosts'
    [IO.File]::WriteAllText($key,'fixture only')
    [IO.File]::WriteAllText($pins,"[127.0.0.1]:$port ssh-ed25519 AAAA`n")
    $opts = @{SshAddress='127.0.0.1'; SshPort=$port; IdentityFile=$key; KnownHostsFile=$pins; Command='ping'}
    $log = Join-Path $dest 'deadline.jsonl'
    $clock = [Diagnostics.Stopwatch]::StartNew()
    & $client @opts -TimeoutMs 800 -OutFile $log
    Check ($LASTEXITCODE -eq 3 -and $clock.ElapsedMilliseconds -lt 6000) 'Silent peer did not time out'
    Check (((Get-Content $log | ConvertFrom-Json).event -join ',') -ceq 'attempt,timeout') 'Unexpected protocol events'
    Check $listener.Pending() 'OpenSSH did not connect'
    $tcp = $listener.AcceptTcpClient()
    try {
        $tcp.ReceiveTimeout = 1500
        $reader = [IO.StreamReader]::new($tcp.GetStream())
        try {
            $banner = $reader.ReadToEnd()
            Check ($banner -match '\ASSH-2\.0-OpenSSH_for_Windows_') 'Missing native OpenSSH banner before EOF'
        } catch {
            # Killing the client at its deadline can also close with RST.
            $cause = $_.Exception.GetBaseException()
            if ($cause -isnot [Net.Sockets.SocketException] -or $cause.SocketErrorCode -ne 'ConnectionReset') { throw }
        }
    } finally { $tcp.Dispose() }
} finally { $listener.Stop() }
$log = Join-Path $dest 'closed.jsonl'
& $client @opts -TimeoutMs 5000 -OutFile $log
Check ($LASTEXITCODE -eq 4) 'Connection refusal not distinguished from timeout'
Check (((Get-Content $log | ConvertFrom-Json).event -join ',') -ceq 'attempt,transport-error') 'Unexpected EOF events'

# Let the actual binary parse exactly the production argv, using only -G
# (print effective config and exit). Inspect the fixed exec target separately.
$factory = [YiDebug.Transport].GetMethod('SshStart',[Reflection.BindingFlags]'Static,NonPublic')
$start = $factory.Invoke($null,@('127.0.0.1',[int]$port,$key.Replace('\','/'),$pins.Replace('\','/')))
Check ($start.FileName -match '\\(?:System32|Sysnative)\\OpenSSH\\ssh\.exe\z') 'Unsafe executable selection'
Check (!$start.UseShellExecute -and $start.RedirectStandardError -and $start.RedirectStandardOutput -and $start.RedirectStandardInput) 'Unsafe stdio'
Check ($start.Arguments -match '^-F none ' -and $start.Arguments.EndsWith(" -l root 127.0.0.1 yid1")) 'Unexpected config, user or remote command'
$start.Arguments = '-G ' + $start.Arguments
$proc = [Diagnostics.Process]::Start($start)
try {
    $out = $proc.StandardOutput.ReadToEnd() -split '\r?\n'
    $err = $proc.StandardError.ReadToEnd()
    $proc.WaitForExit()
    Check ($proc.ExitCode -eq 0) "OpenSSH rejected configuration: $err"
} finally { $proc.Dispose() }
foreach ($line in 'user root','hostname 127.0.0.1',"port $port",'requesttty false','batchmode yes',
    'identitiesonly yes','identityagent none','preferredauthentications publickey','passwordauthentication no',
    'kbdinteractiveauthentication no','clearallforwardings yes','forwardagent no','forwardx11 no',
    'stricthostkeychecking true','verifyhostkeydns false','updatehostkeys false',
    "identityfile $($key.Replace('\','/'))","userknownhostsfile $($pins.Replace('\','/'))",
    "globalknownhostsfile $($pins.Replace('\','/'))") {
    Check ($out -ccontains $line) "Missing OpenSSH setting: $line"
}
Check (!@($out | Where-Object { $_ -match '^proxy(command|jump) (?!none$)' }).Count) 'Proxy enabled'
foreach ($case in 'address','wildcard') {
    if ($case -eq 'address') { $opts.SshAddress='127.1' } else {
        $opts.SshAddress='127.0.0.1'
        [IO.File]::WriteAllText($pins,"* ssh-ed25519 AAAA`n")
    }
    $log = Join-Path $dest "$case.jsonl"
    $rejected=$false
    try { & $client @opts -OutFile $log } catch { $rejected=$true }
    Check ($rejected -and !(Test-Path -LiteralPath $log)) "Unsafe $case accepted"
}
'PASS: native Windows OpenSSH argv/config, separate stdio, loopback deadline/EOF, rejection before connect'
