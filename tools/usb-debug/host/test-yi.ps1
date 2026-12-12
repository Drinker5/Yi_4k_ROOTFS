# No real devices or requests. Simulate an existing RNDIS connection and reconnect.
$ErrorActionPreference = 'Stop'
function Get-PnpDevice {
    if ($case -eq 'absent') { return }
    if ($case -eq 'ambiguous') { [pscustomobject]@{InstanceId='USB\VID_070A&PID_4026\second'} }
    $id = if ($case -in 'files','empty','wrong-disk') { 'USB\VID_070A&PID_4026\test' } else { 'USB\VID_0525&PID_A4A2\test' }
    [pscustomobject]@{InstanceId=$id;Class='Net';Status='OK'}
}
function Get-Disk {
    $name = if ($case -eq 'wrong-disk') { 'Other USB' } else { 'XiaoYi SportCamera 2' }
    $size = if ($case -eq 'empty') { 0 } else { 62537072640 }
    $state = if ($size) { 'Online' } else { 'No Media' }
    [pscustomobject]@{BusType='USB';FriendlyName=$name;Size=$size;OperationalStatus=$state;Number=77}
}
function Get-Partition {
    param($DiskNumber)
    if ($DiskNumber -ne 77) { throw 'Wrong disk' }
    [pscustomobject]@{DriveLetter='Z'}
}
function Get-Volume {
    param($DriveLetter)
    if ($DriveLetter -ne 'Z') { throw 'Wrong volume' }
    [pscustomobject]@{DriveLetter='Z';FileSystem='exFAT';HealthStatus='Healthy'}
}
function Get-ChildItem {
    param($LiteralPath)
    if ($LiteralPath -ne 'Z:\') { throw 'Wrong root' }
    [pscustomobject]@{Name='DCIM';Attributes='Directory'}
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
        if ($case -eq 'offline') { throw 'Unexpected Internet requirement' }
        return [pscustomobject]@{InterfaceIndex=22;DestinationPrefix='0.0.0.0/0'}
    }
    $addr = if ($case -eq 'offline') { '192.168.100.8' } else { '192.168.100.7' }
    [pscustomobject]@{InterfaceIndex=77;IPAddress=$addr;AddressState='Preferred';PrefixOrigin='Dhcp'}
    [pscustomobject]@{InterfaceIndex=77;NextHop='0.0.0.0';DestinationPrefix='192.168.100.0/24'}
}
function Start-Sleep { if ($calls.arrivals -gt 2) { throw 'Unexpected additional wait' } }
function Test-Path {
    param($LiteralPath,$PathType)
    if ($LiteralPath -like '*sent.json') { return $case -eq 'spent' }
    return $true
}
function py {
    if ($case -eq 'offline') {
        if ($args[3] -notlike '*usb_batch.py' -or
            ($args[4..6] -join ',') -ne '--status-source,192.168.100.8,--require-idle') {
            throw 'Unexpected status invocation'
        }
        $calls.requests++
        $global:LASTEXITCODE = 0
        return
    }
    if ($args[4] -ne 'send' -or $args[6] -ne '--snapshot' -or $calls.arrivals -ne 2) {
        throw 'Unexpected client invocation'
    }
    $calls.requests++
    $global:LASTEXITCODE = [int]($case -eq 'lost')
}
$case = 'offline'
$calls = @{requests=0;arrivals=0}
$null = & "$PSScriptRoot/yi.ps1" status -RequireIdle
if ($calls.requests -ne 1) { throw 'Expected one status invocation' }
'PASS: offline DHCP status'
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
foreach ($case in 'files','empty','wrong-disk','absent','ambiguous') {
    $failure = $null
    try { $result = & "$PSScriptRoot/yi.ps1" status } catch { $failure = $_.Exception.Message }
    if ($case -eq 'files') {
        try { & "$PSScriptRoot/yi.ps1" status -RequireIdle; throw 'Unexpected idle confirmation' }
        catch { if ($_.Exception.Message -notlike '*idle/off requires RNDIS') { throw } }
        if ($failure -or $result -notlike 'USB mode: Files; Z:\ exFAT Healthy*') { throw "Files: $failure $result" }
        if ((& "$PSScriptRoot/yi.ps1" files).Name -ne 'DCIM') { throw 'Missing directory' }
        try { & "$PSScriptRoot/yi.ps1" photo; throw 'Unexpected capture' }
        catch { if ($_.Exception.Message -notlike '*photo requires RNDIS') { throw } }
    } elseif ($case -eq 'empty') {
        if ($failure -or $result -notlike '*No Media*') { throw 'No Media not reported' }
    } elseif (!$failure) { throw "Expected refusal: $case" }
    "PASS storage: $case"
}
