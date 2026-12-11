# Capture raw CDC ACM bytes. Run with PowerShell 7 on Windows.
[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidatePattern('^COM[1-9][0-9]*$')]
    [string] $Port,

    [Parameter(Mandatory)]
    [string] $OutputPath,

    [ValidateRange(1, 120)]
    [int] $Seconds = 10
)

$ErrorActionPreference = 'Stop'
$path = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputPath)
if ($Port -notin [System.IO.Ports.SerialPort]::GetPortNames()) {
    throw "Port $Port is not present. Check the Windows Ports device class."
}
if (Test-Path -LiteralPath $path) {
    throw "Output path already exists: $path"
}

$serial = [System.IO.Ports.SerialPort]::new($Port, 115200)
$serial.DtrEnable = $true
$serial.ReadTimeout = 200
$buffer = [byte[]]::new(4096)
$saved = 0L

try {
    $serial.Open()
    $capture = [System.IO.File]::Open($path, 'CreateNew', 'Write', 'Read')
    try {
        $clock = [System.Diagnostics.Stopwatch]::StartNew()
        while ($clock.Elapsed.TotalSeconds -lt $Seconds) {
            try {
                $length = $serial.Read($buffer, 0, $buffer.Length)
            } catch [System.TimeoutException] {
                continue
            }
            $capture.Write($buffer, 0, $length)
            $saved += $length
        }
    } finally {
        $capture.Dispose()
    }
} finally {
    $serial.Dispose()
}

if ($saved -eq 0) {
    throw "No bytes received from $Port in $Seconds seconds. Capture: $path"
}
"Captured $saved byte(s) from $Port to $path"
