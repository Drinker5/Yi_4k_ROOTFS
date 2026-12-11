[CmdletBinding(DefaultParameterSetName='COM')]
param(
    [Parameter(Mandatory,ParameterSetName='COM')]
    [ValidatePattern('(?i)^COM[1-9][0-9]*\z')][string]$Port,
    [Parameter(Mandatory,ParameterSetName='Bench')]
    [ValidatePattern('^yid-test-[a-zA-Z0-9-]{1,80}\z')][string]$TestPipe,
    [Parameter(Mandatory,ParameterSetName='SSH')][string]$SshAddress,
    [Parameter(ParameterSetName='SSH')][ValidateRange(1,65535)][int]$SshPort = 22222,
    [Parameter(Mandatory,ParameterSetName='SSH')][string]$IdentityFile,
    [Parameter(Mandatory,ParameterSetName='SSH')][string]$KnownHostsFile,
    [Parameter(Mandatory)][string[]]$Command,
    [Parameter(Mandatory)][string]$OutFile,
    [ValidateRange(1,60000)][int]$TimeoutMs = 3000
)
$ErrorActionPreference = 'Stop'
foreach ($cmd in $Command) {
    if ($cmd -cnotmatch '\A[a-z]{1,32}\z') { throw "Invalid YID1 command" }
}
if (-not ('YiDebug.Transport' -as [type])) {
    $src = Join-Path $PSScriptRoot 'Transport.cs'
    if ($PSVersionTable.PSEdition -eq 'Core') {
        $refs = @(Get-ChildItem (Join-Path $PSHOME 'ref/*.dll') | ForEach-Object FullName)
        Add-Type -Path $src -ReferencedAssemblies ($refs + [IO.Ports.SerialPort].Assembly.Location)
    } else { Add-Type -Path $src }
}
$bench = $PSCmdlet.ParameterSetName -eq 'Bench'
$ssh = $PSCmdlet.ParameterSetName -eq 'SSH'
$endpoint = if ($bench) { $TestPipe } elseif ($ssh) {
    $addr = [ipaddress]::None
    if (![ipaddress]::TryParse($SshAddress,[ref]$addr) -or
        $addr.AddressFamily -ne 'InterNetwork' -or $addr.ToString() -cne $SshAddress) {
        throw 'Expected a canonical dotted-decimal IPv4 address'
    }
    function LocalFile([string]$name) {
        # No UNC credentials, ssh_config substitution, tilde or glob expansion.
        $path = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($name)
        if ($path -notmatch '\A[A-Za-z]:\\' -or $path -match '[\x00-\x1f"%$*?\[\]`]') {
            throw 'Expected a local literal SSH file path'
        }
        $f = Get-Item -LiteralPath $path
        if ($f -isnot [IO.FileInfo]) { throw 'Expected a regular SSH file' }
        $f.FullName.Replace('\','/')
    }
    $key = LocalFile $IdentityFile
    $pins = LocalFile $KnownHostsFile
    if ($key -eq $pins) { throw 'SSH identity and host pin must be separate files' }
    $target = if ($SshPort -eq 22) { $SshAddress } else { "[${SshAddress}]:$SshPort" }
    # A dedicated pin file, not a CA, wildcard or a trust-on-first-use cache.
    $pattern = '\A' + [regex]::Escape($target) + '[ \t]+(?:ssh-ed25519|ecdsa-sha2-nistp(?:256|384|521)|ssh-rsa)[ \t]+[A-Za-z0-9+/]+=*(?:[ \t]+.*)?\z'
    $entries = @(Get-Content -LiteralPath $pins | Where-Object { $_ -notmatch '^\s*(#|$)' })
    if (!$entries.Count -or @($entries | Where-Object { $_ -cnotmatch $pattern }).Count) {
        throw "Expected dedicated literal public host key pin(s) for $target"
    }
    "ssh://root@${SshAddress}:$SshPort"
} else { $Port.ToUpperInvariant() }
$stream = [IO.File]::Open($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutFile),
    'CreateNew','Write','Read')
$log = [IO.StreamWriter]::new($stream,[Text.UTF8Encoding]::new($false))
$log.AutoFlush = $true
function Record($kind,$fields) {
    $r = [ordered]@{utc=[datetime]::UtcNow.ToString('o');endpoint=$endpoint;event=$kind;id=$id;command=$cmd}
    foreach ($k in $fields.Keys) { $r[$k] = $fields[$k] }
    $log.WriteLine(($r | ConvertTo-Json -Compress))
}
function Remaining {
    $ms = $TimeoutMs - $clock.ElapsedMilliseconds
    if ($ms -le 0) { throw [TimeoutException]::new('Request deadline') }
    return [int]$ms
}
$t = $null
$rc = 0
try {
    $buf = [byte[]]::new(1024)
    $line = [byte[]]::new(4096)
    foreach ($cmd in $Command) {
        $id = [guid]::NewGuid().ToString('N')
        $stopAck = $false
        $exitStatus = $null
        Record attempt @{}
        $clock = [Diagnostics.Stopwatch]::StartNew()
        try {
            if ($null -eq $t) {
                if ($ssh) { $t = [YiDebug.Transport]::OpenSsh($SshAddress,$SshPort,$key,$pins) }
                else { $t = [YiDebug.Transport]::Open($endpoint,$bench,(Remaining)) }
            }
            $t.Write([Text.Encoding]::ASCII.GetBytes("$([char]0x18)`nYID1 REQ $id $cmd`n"),(Remaining))
            $used = 0
            $overflow = $false
            :frames while ($true) {
                $n = $t.Read($buf,(Remaining))
                if ($n -eq 0) { throw [IO.EndOfStreamException]::new('Peer closed') }
                for ($i=0; $i -lt $n; $i++) {
                    $b = $buf[$i]
                    if ($b -ne 10) {
                        if ($used -lt $line.Length) { $line[$used++] = $b }
                        else { $overflow = $true }
                        continue
                    }
                    $len = $used
                    $used = 0
                    if ($overflow) { $overflow=$false; continue }
                    if ($len -and $line[$len-1] -eq 13) { $len-- }
                    # Latin-1 is one-to-one (ASCII decoder would turn 0xff into '?').
                    $s = [Text.Encoding]::GetEncoding(28591).GetString($line,0,$len)
                    if ($s -cnotmatch '\AYID1 (OK|ERR) ([a-f0-9]{32}) ([ -~]+)\z') { continue }
                    $type,$rid,$value = $Matches[1],$Matches[2],$Matches[3]
                    if ($type -ceq 'ERR' -and $value -cnotmatch '\A[a-z0-9-]+\z') { continue }
                    $null = Remaining
                    if ($rid -cne $id) {
                        Record stale @{responseId=$rid;type=$type}
                        continue
                    }
                    if ($type -ceq 'ERR') {
                        $kind = if ($value -ceq 'unknown-command') { 'unknown-command' } else { 'device-error' }
                        Record $kind @{responseId=$rid;code=$value}
                        $rc = 2
                    } elseif ($ssh -and $cmd -ceq 'stop') {
                        if ($value -cne 'stopping') { throw [IO.InvalidDataException]::new('Unexpected SSH stop reply') }
                        $stopAck = $true
                        Record stop-ack @{responseId=$rid;payload=$value}
                        $exitStatus = $t.WaitForSshExit((Remaining))
                        $null = Remaining
                        if ($exitStatus -ne 0) { throw [IO.IOException]::new("SSH exited with status $exitStatus after stop ACK") }
                        Record ok @{responseId=$rid;payload=$value;sshExitCode=$exitStatus;stopConfirmed=$true}
                    } else { Record ok @{responseId=$rid;payload=$value} }
                    break frames
                }
            }
        } catch {
            $e = $_.Exception.GetBaseException()
            $fields = @{detail=$e.Message}
            if ($stopAck) {
                $fields.responseId=$rid
                $fields.stopAck=$true
                $fields.stopConfirmed=$false
                if ($null -ne $exitStatus) { $fields.sshExitCode=$exitStatus }
            }
            if ($e -is [TimeoutException]) { Record timeout $fields; $rc=3 }
            else { Record transport-error $fields; $rc=4 }
        }
        if ($rc) { break }
    }
} finally {
    try { if ($null -ne $t) { $t.Dispose() } } finally { $log.Dispose() }
}
exit $rc
