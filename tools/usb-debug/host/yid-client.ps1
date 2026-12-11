[CmdletBinding(DefaultParameterSetName='COM')]
param(
    [Parameter(Mandatory,ParameterSetName='COM')]
    [ValidatePattern('(?i)^COM[1-9][0-9]*\z')][string]$Port,
    [Parameter(Mandatory,ParameterSetName='Bench')]
    [ValidatePattern('^yid-test-[a-zA-Z0-9-]{1,80}\z')][string]$TestPipe,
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
$endpoint = if ($bench) { $TestPipe } else { $Port.ToUpperInvariant() }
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
        Record attempt @{}
        $clock = [Diagnostics.Stopwatch]::StartNew()
        try {
            if ($null -eq $t) { $t = [YiDebug.Transport]::Open($endpoint,$bench,(Remaining)) }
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
                    } else { Record ok @{responseId=$rid;payload=$value} }
                    break frames
                }
            }
        } catch {
            $e = $_.Exception.GetBaseException()
            if ($e -is [TimeoutException]) { Record timeout @{detail=$e.Message}; $rc=3 }
            else { Record transport-error @{detail=$e.Message}; $rc=4 }
        }
        if ($rc) { break }
    }
} finally {
    try { if ($null -ne $t) { $t.Dispose() } } finally { $log.Dispose() }
}
exit $rc
