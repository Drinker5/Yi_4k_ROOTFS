# No real devices or requests. Simulate an existing RNDIS connection and reconnect.
$ErrorActionPreference = 'Stop'
function Get-PnpDevice {
    $id = if ($case -eq 'files') { 'USB\VID_070A&PID_4026\test' } else { 'USB\VID_0525&PID_A4A2\test' }
    [pscustomobject]@{InstanceId=$id;Class='Net';Status='OK'}
}
function Get-PnpDeviceProperty {
    param($InstanceId, $KeyName)
    if ($KeyName -contains 'DEVPKEY_Device_LastArrivalDate') {
        $calls.arrivals++
        $seconds = if ($calls.arrivals -eq 1) { -30 } else { 1 }
        return [pscustomobject]@{Data=(Get-Date).AddSeconds($seconds)}
    }
    [pscustomobject]@{KeyName='DEVPKEY_Device_BusReportedDeviceDesc';Data='RNDIS/Ethernet Gadget'}
}
function Get-NetAdapter { [pscustomobject]@{ifIndex=77;PnPDeviceID='USB\VID_0525&PID_A4A2\test'} }
function Get-NetTCPConnection { if ($case -eq 'live') { 'Established' } }
function Find-NetRoute {
    param($RemoteIPAddress)
    if ($RemoteIPAddress -eq '1.1.1.1') {
        return [pscustomobject]@{InterfaceIndex=22;DestinationPrefix='0.0.0.0/0'}
    }
    [pscustomobject]@{InterfaceIndex=77;IPAddress='192.168.100.7';AddressState='Preferred'}
    [pscustomobject]@{InterfaceIndex=77;NextHop='0.0.0.0';DestinationPrefix='192.168.100.0/24'}
}
function Start-Sleep { if ($calls.arrivals -gt 2) { throw 'Unexpected additional wait' } }
function Test-Path {
    param($LiteralPath,$PathType)
    if ($LiteralPath -like '*sent.json') { return $case -eq 'spent' }
    return $true
}
function py {
    if ($args[4] -ne 'send' -or $args[6] -ne '--snapshot' -or $calls.arrivals -ne 2) {
        throw 'Unexpected client invocation'
    }
    $calls.requests++
    $global:LASTEXITCODE = [int]($case -eq 'lost')
}
foreach ($case in 'direct','lost','spent','files','live') {
    $calls = @{requests=0;arrivals=0}
    $failure = $null
    try {
        $null = & "$PSScriptRoot/yi.ps1" reboot -Trial $PSScriptRoot -Snapshot $PSScriptRoot
    } catch { $failure = $_.Exception.Message }
    $expected = @{direct='';lost='YI reboot failed';spent='Trial already';files='YI returned';live='Existing Live'}
    if ($calls.requests -ne [int]($case -in 'direct','lost') -or
        ($case -eq 'direct' -and $failure) -or "$failure" -notlike "$($expected[$case])*") {
        throw "Failed ${case}: $failure, calls=$($calls.requests)"
    }
    "PASS: $case"
}
