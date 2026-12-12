# Offline contract test. Pin newline-normalized text, then replace only the
# Stopwatch constructor with a virtual clock. py never runs its input.
$ErrorActionPreference = 'Stop'
$target = Join-Path $PSScriptRoot 'restore-camera-files.ps1'
$text = [IO.File]::ReadAllText($target).Replace("`r`n", "`n")
$expectedHash = '904FA8D838DAE7375D106903AD6F60940E8BA3E9ACDB939A9F373152F1FF0D1F'
$sha = [Security.Cryptography.SHA256]::Create()
try {
    $actualHash = ([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($text)))).Replace('-', '')
} finally { $sha.Dispose() }
if ($actualHash -cne $expectedHash) {
    throw 'Target changed: review all operations and update the isolation before running'
}
$clockExpression = '[Diagnostics.Stopwatch]::StartNew()'
if (($text.Split(@($clockExpression), [StringSplitOptions]::None)).Count -ne 2) { throw 'Unexpected clock constructor' }
$program = [scriptblock]::Create($text.Replace($clockExpression, '(New-FakeStopwatch)'))

function Get-Disk {
    $state.diskCalls++
    if ($case -eq 'ambiguous') {
        return (New-FakeDisk 7 0 'No Media' 'A' 'S'), (New-FakeDisk 8 0 'No Media' 'B' 'T')
    }
    if ($case -eq 'disconnected' -and $state.diskCalls -gt 1) { return }
    $number = if ($case -eq 'changed-number' -and $state.diskCalls -gt 1) { 8 } else { 7 }
    $id = 'A'
    $serial = 'S'
    if ($case -in 'id-late','id-late-change','id-late-loss','no-identifiers' -and $state.diskCalls -eq 1) { $id = '' }
    if ($case -eq 'no-identifiers') { $id = ''; $serial = '' }
    if ($case -in 'serial-late','serial-late-change','serial-late-loss' -and $state.diskCalls -eq 1) { $serial = '' }
    # A change in case alone also changes an opaque device identifier.
    if ($case -eq 'changed-same-number' -and $state.diskCalls -gt 1) { $id = 'a' }
    if ($case -eq 'id-loss' -and $state.diskCalls -gt 1) { $id = '' }
    if ($case -eq 'serial-change' -and $state.diskCalls -gt 1) { $serial = 's' }
    if ($case -eq 'serial-loss' -and $state.diskCalls -gt 1) { $serial = '' }
    if ($case -eq 'serial-only-change') { $id = ''; if ($state.diskCalls -gt 1) { $serial = 'T' } }
    if ($case -eq 'id-late-change' -and $state.diskCalls -gt 2) { $id = 'B' }
    if ($case -eq 'id-late-loss' -and $state.diskCalls -gt 2) { $id = '' }
    if ($case -eq 'serial-late-change' -and $state.diskCalls -gt 2) { $serial = 'T' }
    if ($case -eq 'serial-late-loss' -and $state.diskCalls -gt 2) { $serial = '' }
    $missing = $case -in 'load-success','load-fail','changed-number','changed-same-number','disconnected',
        'id-late','id-late-change','id-late-loss','serial-late','serial-late-change','serial-late-loss' -and $state.diskCalls -eq 1
    if ($case -eq 'timeout') { $missing = $true }
    if ($case -in 'id-late-change','id-late-loss','serial-late-change','serial-late-loss' -and $state.diskCalls -eq 2) { $missing = $true }
    if ($missing) { return New-FakeDisk $number 0 'No Media' $id $serial }
    return New-FakeDisk $number 32000 'Online' $id $serial
}
function New-FakeDisk($number, $size, $status, $id, $serial) {
    [pscustomobject]@{ BusType='USB'; FriendlyName='XiaoYi SportCamera 2'; Number=$number
        Size=$size; OperationalStatus=$status; IsOffline=$false; UniqueId=$id; SerialNumber=$serial }
}
function py {
    begin { $state.loads++; $inputLines = 0 }
    process { $inputLines++ }
    end {
        if (($args -join ' ') -cne '-3 -B - 7' -or $inputLines -ne 1) { throw 'Unexpected py invocation' }
        $global:LASTEXITCODE = if ($case -eq 'load-fail') { 1 } else { 0 }
    }
}
function Get-Partition {
    param($DiskNumber)
    if ($DiskNumber -ne 7) { throw 'Unexpected disk number' }
    $state.partitions++
    if ($case -eq 'two-partitions') {
        return [pscustomobject]@{DriveLetter='X'}, [pscustomobject]@{DriveLetter='Y'}
    }
    [pscustomobject]@{DriveLetter='X'}
}
function Get-Volume {
    process {
        $state.volumes++
        [pscustomobject]@{DriveLetter='X'; HealthStatus='Healthy'
            FileSystem=$(if ($case -eq 'bad-format') {'NTFS'} else {'exFAT'}); Size=32000}
    }
}
function Get-ChildItem {
    param($LiteralPath, [switch]$Force)
    if ($LiteralPath -cne 'X:\' -or !$Force) { throw 'Unexpected root listing' }
    $state.listings++
    if ($case -eq 'busy') { throw 'simulated volume busy' }
    'one','two'
}
function Start-Sleep {
    param($Milliseconds)
    $state.sleeps++
    if ($Milliseconds -ne 500) { throw 'Unexpected sleep' }
    $state.clock.Elapsed = $state.clock.Elapsed.Add([timespan]::FromMilliseconds($Milliseconds))
}
function New-FakeStopwatch {
    $state.clock = [pscustomobject]@{Elapsed=[timespan]::Zero}
    $state.clock
}
function Assert($condition, $message) {
    if (!$condition) { throw "$case : $message" }
    $script:checks++
}
function Run-Case($name, $expectedError, $loads, $listings) {
    $script:case = $name
    $script:state = @{diskCalls=0; loads=0; partitions=0; volumes=0; listings=0; sleeps=0}
    $output = @()
    $errorText = ''
    try { $output = @(& $program) } catch { $errorText = $_.Exception.Message }
    Assert ($errorText -ceq $expectedError) "error '$errorText', expected '$expectedError'"
    Assert ($state.loads -eq $loads) "loads $($state.loads)"
    Assert ($state.listings -eq $listings) "listings $($state.listings)"
    if ($expectedError) {
        Assert ($output.Count -eq 0) "unexpected success output: $output"
    } else {
        Assert (($output -join '') -ceq 'YI Files: X:\ exFAT, 32000 bytes, 2 root entries') "output $output"
    }
    if ($name -in 'ambiguous','load-fail','changed-number','disconnected','changed-same-number','id-loss',
        'serial-change','serial-loss','serial-only-change','id-late-change','id-late-loss','serial-late-change','serial-late-loss') {
        Assert ($state.partitions -eq 0 -and $state.volumes -eq 0) 'unexpected volume access'
    }
    if ($name -in 'timeout','two-partitions') {
        Assert ($state.sleeps -eq 20 -and $state.listings -eq 0) 'deadline or listing invariant'
    }
    "PASS $name (load=$($state.loads), partition=$($state.partitions), list=$($state.listings), sleeps=$($state.sleeps))"
}

$checks = 0
Run-Case 'ready' '' 0 1
Run-Case 'ready' '' 0 1 # repeated start must not issue a load
Run-Case 'load-success' '' 1 1
Run-Case 'load-fail' 'YI media load failed' 1 0
Run-Case 'busy' 'simulated volume busy' 0 1
Run-Case 'ambiguous' 'Expected exactly one YI 4K in Files mode' 0 0
Run-Case 'disconnected' 'Expected exactly one YI 4K in Files mode' 1 0
Run-Case 'changed-number' 'YI disk changed' 1 0
Run-Case 'bad-format' 'Unexpected YI volume' 0 0
Run-Case 'timeout' 'YI Files volume did not become readable' 1 0
Run-Case 'two-partitions' 'YI Files volume did not become readable' 0 0
Run-Case 'changed-same-number' 'YI disk identity changed or disappeared' 1 0
Run-Case 'id-loss' 'YI disk identity changed or disappeared' 0 0
Run-Case 'serial-change' 'YI disk identity changed or disappeared' 0 0
Run-Case 'serial-loss' 'YI disk identity changed or disappeared' 0 0
Run-Case 'serial-only-change' 'YI disk identity changed or disappeared' 0 0
Run-Case 'id-late' '' 1 1
Run-Case 'serial-late' '' 1 1
Run-Case 'id-late-change' 'YI disk identity changed or disappeared' 1 0
Run-Case 'id-late-loss' 'YI disk identity changed or disappeared' 1 0
Run-Case 'serial-late-change' 'YI disk identity changed or disappeared' 1 0
Run-Case 'serial-late-loss' 'YI disk identity changed or disappeared' 1 0
Run-Case 'no-identifiers' '' 0 1 # Explicitly documents number-only fallback.
"Checks: $checks"
