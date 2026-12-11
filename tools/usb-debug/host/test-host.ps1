param([Parameter(Mandatory)][string]$Results)
$ErrorActionPreference='Stop'
$dest = (New-Item -ItemType Directory -Path $Results).FullName
$client = Join-Path $PSScriptRoot 'yid-client.ps1'
function Check($condition,$why) { if (!$condition) { throw $why } }

$name='yid-test-'+[guid]::NewGuid().ToString('N')
$job = Start-Job -ArgumentList $name,$dest -ScriptBlock {
    param($name,$dest)
    $ErrorActionPreference='Stop'
    foreach ($mode in 'session','unknown','timeout','cut','reconnect') {
        $p=[IO.Pipes.NamedPipeServerStream]::new($name,[IO.Pipes.PipeDirection]::InOut)
        try {
            # Separate readiness from the request deadline (job cold start).
            [IO.File]::WriteAllText((Join-Path $dest "$mode.ready"),'')
            $p.WaitForConnection()
            $r=[IO.StreamReader]::new($p,[Text.Encoding]::ASCII)
            $sync="$([char]0x18)`n"
            function Send($s) {
                $bytes=[Text.Encoding]::ASCII.GetBytes($s)
                $p.Write($bytes,0,$bytes.Length)
                $p.Flush()
            }
            $expected=if ($mode -eq 'session') { 'ping','status','stop' } elseif ($mode -eq 'unknown') { 'bogus' } else { 'ping' }
            foreach ($c in $expected) {
                if ($r.Read() -ne 0x18 -or $r.Read() -ne 0x0a) { throw 'Missing CAN LF' }
                if ($r.ReadLine() -cnotmatch "\AYID1 REQ ([a-f0-9]{32}) $c\z") { throw "Bad request for $mode/$c" }
                $id=$Matches[1]
                switch ($mode) {
                    'session' {
                        $v=@{ping='pong'; status='kernel=bench;modules=none'; stop='stopping'}[$c]
                        Send "${sync}YID1 OK ffffffffffffffffffffffffffffffff stale`n"
                        Send ("${sync}YID1 OK $id " + ('A'*4097) + "`n")
                        Send "${sync}YID1 OK $id bad"
                        $p.WriteByte(255)
                        Send "`n${sync}YID1 OK $id cancelled"
                        # The sync prefix must invalidate even an otherwise complete OK.
                        Send "${sync}YID1 OK $id "
                        Send "$v`r`n"
                    }
                    'unknown' { Send "${sync}YID1 ERR $id unknown-command`n" }
                    'timeout' {
                        # More stale frames than fit in the request budget.
                        try {
                            1..30 | ForEach-Object {
                                Send "${sync}YID1 OK ffffffffffffffffffffffffffffffff old`n"
                                Start-Sleep -Milliseconds 70
                            }
                        } catch [IO.IOException] { }
                    }
                    'cut' { Send "${sync}YID1 OK $id po" }
                    'reconnect' { Send "${sync}YID1 OK $id pong`n" }
                }
            }
        } finally { $p.Dispose() }
    }
}
try {
    $ids=@()
    foreach ($mode in 'session','unknown','timeout','cut','reconnect') {
        $clock=[Diagnostics.Stopwatch]::StartNew()
        while (!(Test-Path -LiteralPath (Join-Path $dest "$mode.ready"))) {
            if ($clock.ElapsedMilliseconds -gt 10000 -or $job.State -eq 'Failed') {
                Receive-Job $job; throw "Fixture not ready for $mode"
            }
            Start-Sleep -Milliseconds 30
        }
        $c=if ($mode -eq 'session') { 'ping','status','stop' } elseif ($mode -eq 'unknown') { 'bogus' } else { 'ping' }
        $ms=if ($mode -eq 'timeout') { 450 } else { 3000 }
        $f=Join-Path $dest "$mode.jsonl"
        $clock.Restart()
        & $client -TestPipe $name -Command $c -OutFile $f -TimeoutMs $ms
        $rc=$LASTEXITCODE
        $elapsed=$clock.ElapsedMilliseconds
        Check ($rc -eq @{session=0;unknown=2;timeout=3;cut=4;reconnect=0}[$mode]) "$mode exit $rc"
        $rows=@(Get-Content $f | ForEach-Object { ConvertFrom-Json $_ })
        $ids+=@($rows | Where-Object event -eq attempt | ForEach-Object id)
        Check (!@($rows | Where-Object { $_.event -eq 'ok' -and $_.id -cne $_.responseId }).Count) 'Bad correlation'
        switch ($mode) {
            session {
                Check ((($rows | ForEach-Object event) -join ',') -ceq (('attempt,stale,ok,')*3).TrimEnd(',')) 'Unexpected transcript'
                Check ((($rows | Where-Object event -eq ok | ForEach-Object payload) -join ',') -ceq 'pong,kernel=bench;modules=none,stopping') 'Wrong transcript'
            }
            unknown { Check ($rows[-1].event -ceq 'unknown-command') 'Wrong device error' }
            timeout {
                Check ($rows[-1].event -ceq 'timeout' -and $elapsed -lt 1600 -and @($rows | Where-Object event -eq stale).Count -gt 1) 'Stale data changed deadline'
            }
            cut { Check ($rows[-1].event -ceq 'transport-error') 'Mid-frame EOF not detected' }
            reconnect { Check ($rows[-1].payload -ceq 'pong') 'Reconnect failed' }
        }
        "$mode exit=$rc elapsedMs=$elapsed"
    }
    Check (($ids | Sort-Object -Unique).Count -eq 7) 'Request ID reuse'
    if (!(Wait-Job $job -Timeout 5)) { throw 'Fixture did not exit' }
    Receive-Job $job
    Check ($job.State -eq 'Completed') 'Fixture failed'
} finally {
    Remove-Job $job -Force
}
