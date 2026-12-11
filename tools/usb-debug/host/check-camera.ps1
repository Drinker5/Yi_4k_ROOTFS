# One read-only pass. Never assume a COM name means a serial transport.
[CmdletBinding()]
param([switch]$IncludeLive)
$ErrorActionPreference = 'Stop'
$station = '192.168.0.20'
$usb = '192.168.100.1'
function Get-Live {
    @(Get-NetTCPConnection -RemoteAddress $station,$usb -LocalPort 1935 -State Established `
        -ErrorAction SilentlyContinue).Count -gt 0
}
function Read-Settings([string]$Address) {
    & py -3 -B "$PSScriptRoot\yi_control.py" --address $Address
    if ($LASTEXITCODE -ne 0) { Write-Warning "Incomplete API batch on $Address" }
    return
}
$live = Get-Live
"Live TCP before: $live"
$devices = @(Get-PnpDevice -PresentOnly | Where-Object InstanceId -like 'USB\VID_0525&PID_A4A2\*')
$usbReady = $false
if ($devices.Count -eq 1) {
    $device = $devices[0]
    $info = Get-PnpDeviceProperty -InstanceId $device.InstanceId `
        -KeyName DEVPKEY_Device_Service,DEVPKEY_Device_BusReportedDeviceDesc
    $service = ($info | Where-Object KeyName -eq DEVPKEY_Device_Service).Data
    $desc = ($info | Where-Object KeyName -eq DEVPKEY_Device_BusReportedDeviceDesc).Data
    "USB: $desc / $service / $($device.Class) / $($device.Status)"
    if ($device.Class -eq 'Net' -and $desc -eq 'RNDIS/Ethernet Gadget') {
        $nic = @(Get-NetAdapter | Where-Object PnPDeviceID -eq $device.InstanceId)
        if ($nic.Count -eq 1 -and $nic[0].Status -eq 'Up') {
            $route = @(Find-NetRoute -RemoteIPAddress $usb -ErrorAction SilentlyContinue)
            $usbReady = @($route | Where-Object {
                $_.InterfaceIndex -eq $nic[0].ifIndex -and $_.NextHop -eq '0.0.0.0' -and
                $_.DestinationPrefix -eq '192.168.100.0/24'
            }).Count -eq 1
        }
    }
}
"USB direct route: $usbReady"
if ($live -and !$IncludeLive) {
    'API skipped during Live'
} elseif ($usbReady) {
    Read-Settings $usb
} elseif (Test-Connection -ComputerName $station -Count 1 -Quiet) {
    Read-Settings $station
} else {
    Write-Warning 'No confirmed camera link'
}
"Live TCP after: $(Get-Live)"
