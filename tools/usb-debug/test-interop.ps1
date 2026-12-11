#Requires -PSEdition Core
# Windows client against the ARM device process in a WSL PTY.
[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [string[]] $DeviceCommand,

    [Parameter(Mandatory)]
    [string] $OutputPath
)

$ErrorActionPreference = 'Stop'
if ('{tty}' -cnotin $DeviceCommand) {
    throw 'DeviceCommand must include {tty} as a separate argument.'
}

function Join-Bridge {
    param([System.IO.Stream] $Pipe, [System.Diagnostics.Process] $Process)

    $toDevice = $Process.StandardInput.BaseStream
    $fromDevice = $Process.StandardOutput.BaseStream
    $request = [byte[]]::new(4096)
    $response = [byte[]]::new(4096)
    $responseRead = $fromDevice.ReadAsync($response, 0, $response.Length)
    $requestRead = $Pipe.ReadAsync($request, 0, $request.Length)
    $clock = [Diagnostics.Stopwatch]::StartNew()
    while ($clock.ElapsedMilliseconds -lt 20000) {
        switch ([Threading.Tasks.Task]::WaitAny(@($responseRead, $requestRead), 5000)) {
            0 {
                $length = $responseRead.GetAwaiter().GetResult()
                if ($length -eq 0) { return }
                $Pipe.Write($response, 0, $length)
                $responseRead = $fromDevice.ReadAsync($response, 0, $response.Length)
            }
            1 {
                $length = $requestRead.GetAwaiter().GetResult()
                if ($length -eq 0) { return }
                $toDevice.Write($request, 0, $length)
                $toDevice.Flush()
                $requestRead = $Pipe.ReadAsync($request, 0, $request.Length)
            }
        }
    }
    throw 'Timed out relaying the Windows client to the WSL PTY.'
}

$wsl = (Get-Command wsl.exe).Source
$bridgePath = & $wsl --exec wslpath -a -u "$PSScriptRoot/pty-stdio.py"
if ($LASTEXITCODE -ne 0 -or !$bridgePath) {
    throw 'Could not resolve the PTY bridge path in WSL.'
}

$start = [System.Diagnostics.ProcessStartInfo]::new($wsl)
$start.UseShellExecute = $false
$start.RedirectStandardInput = $true
$start.RedirectStandardOutput = $true
$start.RedirectStandardError = $true
foreach ($argument in (@('--exec', 'python3', $bridgePath.Trim()) + $DeviceCommand)) {
    $start.ArgumentList.Add($argument)
}

$path = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputPath)
$client = Join-Path $PSScriptRoot 'host/yid-client.ps1'
$name = 'yid-test-arm-' + [guid]::NewGuid().ToString('N')
$options = [IO.Pipes.PipeOptions]::Asynchronous -bor [IO.Pipes.PipeOptions]::CurrentUserOnly
$pipe = [IO.Pipes.NamedPipeServerStream]::new(
    $name, [IO.Pipes.PipeDirection]::InOut, 1, [IO.Pipes.PipeTransmissionMode]::Byte, $options
)
$process = $null
$job = $null
try {
    $process = [System.Diagnostics.Process]::Start($start)
    # The responder clears the initial TTY input queue as it sets raw mode.
    # Do not let the client send ping until that has completed.
    $diagnostics = $process.StandardError
    $clock = [Diagnostics.Stopwatch]::StartNew()
    do {
        $ready = $diagnostics.ReadLineAsync()
        $remaining = 8000 - $clock.ElapsedMilliseconds
        if ($remaining -le 0 -or !$ready.Wait([int]$remaining)) {
            throw 'The ARM responder did not become ready.'
        }
        $line = $ready.GetAwaiter().GetResult()
        if ($null -eq $line) { throw 'The ARM responder exited before it was ready.' }
        Write-Verbose $line
    } until ($line -ceq 'yi-usb-debug: ready')
    $remainingDiagnostics = $diagnostics.ReadToEndAsync()
    $job = Start-Job -ArgumentList $client, $name, $path -ScriptBlock {
        param($clientPath, $pipeName, $logPath)
        & $clientPath -TestPipe $pipeName -Command ping,status,stop -TimeoutMs 4000 -OutFile $logPath
        $LASTEXITCODE
    }
    if (!$pipe.WaitForConnectionAsync().Wait(20000)) {
        Receive-Job $job
        throw 'The Windows client did not connect to the test pipe.'
    }
    Join-Bridge $pipe $process
    if (!(Wait-Job $job -Timeout 8)) { throw 'The Windows client did not exit.' }
    $clientExit = Receive-Job $job
    if ($job.State -ne 'Completed' -or $clientExit -ne 0) {
        throw "The client failed (exit $clientExit; see $path)."
    }
    if (!$process.WaitForExit(5000) -or $process.ExitCode -ne 0) {
        throw 'The ARM responder did not exit successfully after stop.'
    }
    Write-Verbose $remainingDiagnostics.GetAwaiter().GetResult()
    $rows = @(Get-Content -LiteralPath $path | ConvertFrom-Json | Where-Object event -eq ok)
    if (($rows.command -join ',') -cne 'ping,status,stop' -or
        $rows[0].payload -cne 'pong' -or $rows[1].payload -cnotmatch '^kernel=[^;]+;modules=[^;]+' -or
        $rows[2].payload -cne 'stopping' -or
        @($rows | Where-Object { $_.id -cne $_.responseId }).Count -ne 0 -or
        @($rows.id | Sort-Object -Unique).Count -ne 3) {
        throw "Unexpected YID1 transcript: $path"
    }
    $rows | Select-Object command, id, responseId, payload
} finally {
    $pipe.Dispose()
    if ($process) {
        if (!$process.HasExited) {
            $process.StandardInput.Close()
            if (!$process.WaitForExit(3000)) { $process.Kill() }
        }
        $process.Dispose()
    }
    if ($job) { Remove-Job $job -Force }
}
