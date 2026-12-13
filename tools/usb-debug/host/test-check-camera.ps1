# No physical adapters, API requests or Station probes.
$ErrorActionPreference = 'Stop'
function Get-PnpDevice {
    [pscustomobject]@{InstanceId='USB\VID_0525&PID_A4A2\test';Class='Net';Status='OK'}
}
function Get-PnpDeviceProperty {
    [pscustomobject]@{KeyName='DEVPKEY_Device_BusReportedDeviceDesc';Data='RNDIS/Ethernet Gadget'}
}
function Get-NetAdapter { [pscustomobject]@{ifIndex=77;PnPDeviceID='USB\VID_0525&PID_A4A2\test'} }
function Test-Connection { throw 'Unexpected Station fallback' }
function Get-NetTCPConnection {
    $calls.checks++
    if ($case -eq 'live' -and $calls.checks -gt 1) { 'Established' }
}
function Find-NetRoute {
    param($RemoteIPAddress)
    if ($RemoteIPAddress -eq '1.1.1.1') {
        $gatewayIndex = if ($case -eq 'wrong-gateway') { 77 } else { 22 }
        return [pscustomobject]@{InterfaceIndex=$gatewayIndex;DestinationPrefix='0.0.0.0/0'}
    }
    $calls.routes++
    $pending = $case -eq 'timeout' -or ($case -eq 'late' -and $calls.routes -eq 1)
    $index = if ($case -eq 'other') { 22 } else { 77 }
    $ip = if ($pending) { '169.254.39.100' } else { '192.168.100.7' }
    if ($case -eq 'other-lease') { $ip='192.168.100.8' }
    $origin = if ($case -eq 'static') { 'Manual' } else { 'Dhcp' }
    [pscustomobject]@{InterfaceIndex=$index;IPAddress=$ip;AddressState='Preferred';PrefixOrigin=$origin}
    [pscustomobject]@{InterfaceIndex=$index;NextHop='0.0.0.0';DestinationPrefix='192.168.100.0/24'}
}
function py {
    if ($args[-1] -ne '192.168.100.1') { throw 'Wrong API destination' }
    $calls.requests++
    $script:LASTEXITCODE = 0
}
foreach ($case in 'late','other','timeout','live') {
    $calls = @{requests=0;routes=0;checks=0}
    $wait = if ($case -eq 'late') { 3 } else { 0 }
    $result = & "$PSScriptRoot/check-camera.ps1" -WaitUsbSeconds $wait 3>$null
    $ready = $case -in 'late','live'
    if ("USB direct route: $ready" -notin $result -or $calls.requests -ne [int]($case -eq 'late') -or
        ($case -eq 'late' -and $calls.routes -ne 2)) { throw "Failed: $case, $result" }
    "PASS: $case"
}
foreach ($case in 'other-lease','static','other','timeout','live') {
    $calls = @{requests=0;routes=0;checks=0}
    $addr = $null
    $ok = $false
    try {
        $null = & "$PSScriptRoot/check-camera.ps1" -StatusSource ([ref]$addr) -WaitUsbSeconds 0
        $ok = $true
    } catch {
        if ($_.Exception.Message -notmatch '^(Expected a direct YI USB DHCP route|Existing Live connection)') { throw }
    }
    if ($ok -ne ($case -eq 'other-lease') -or $calls.requests -or
        ($ok -and $addr -ne '192.168.100.8') -or (!$ok -and $addr)) { throw "Status: $case" }
    "PASS status preflight: $case"
}
foreach ($case in 'direct','other-lease','wrong-gateway','live') {
    $calls = @{requests=0;routes=0;checks=0}
    $ok = $false
    try {
        $null = & "$PSScriptRoot/check-camera.ps1" -RequireLiveRoute -WaitUsbSeconds 0
        $ok = $true
    } catch {
        if ($_.Exception.Message -notmatch '^(Expected YI USB IPv4|Missing independent internet route|Existing Live connection)') { throw }
    }
    if ($ok -ne ($case -eq 'direct') -or $calls.requests) { throw "Failed Live preflight: $case" }
    "PASS Live preflight: $case"
}
