# One read-only pass. Never assume a COM name means a serial transport.
[CmdletBinding()]
param(
    [switch]$IncludeLive,
    [switch]$RequireLiveRoute,
    [ref]$StatusSource,
    [ValidateRange(0,180)][int]$WaitUsbSeconds = 60
)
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
function Wait-UsbRoute([int]$Index) {
    # RNDIS can report Up with a link-local address while DHCP is still pending.
    $elapsed = [Diagnostics.Stopwatch]::StartNew()
    $announced = $false
    do {
        $route = @(Find-NetRoute -RemoteIPAddress $usb -ErrorAction SilentlyContinue)
        $source = @($route | Where-Object {
            $_.InterfaceIndex -eq $Index -and $_.IPAddress -match '^192\.168\.100\.\d+$' -and
            $_.AddressState -eq 'Preferred'
        })
        $direct = @($route | Where-Object {
            $_.InterfaceIndex -eq $Index -and $_.NextHop -eq '0.0.0.0' -and
            $_.DestinationPrefix -eq '192.168.100.0/24'
        })
        if ($source.Count -eq 1 -and $direct.Count -eq 1 -and
            (!$StatusSource -or ($source[0].PrefixOrigin -eq 'Dhcp' -and
                $source[0].IPAddress -notin '192.168.100.0',$usb,'192.168.100.255'))) {
            return $source[0].IPAddress
        }
        if ($elapsed.Elapsed.TotalSeconds -ge $WaitUsbSeconds) { return }
        if (!$announced) {
            Write-Information "Waiting up to $WaitUsbSeconds s for RNDIS IPv4 and direct route" -InformationAction Continue
            $announced = $true
        }
        Start-Sleep -Milliseconds 500
    } while ($true)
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
    if ($device.Class -eq 'Net' -and $desc -eq 'RNDIS/Ethernet Gadget' -and
        (!$StatusSource -or $device.Status -eq 'OK')) {
        $nic = @(Get-NetAdapter | Where-Object PnPDeviceID -eq $device.InstanceId)
        if ($nic.Count -eq 1) {
            $source = Wait-UsbRoute $nic[0].ifIndex
            $usbReady = [bool]$source
            if ($usbReady) { "USB IPv4: $source -> $usb" }
        }
    }
}
"USB direct route: $usbReady"
if ($StatusSource) {
    # Read-only status has no dependency on Internet or a particular DHCP lease.
    if (!$usbReady) { throw 'Expected a direct YI USB DHCP route' }
    if ($live -or (Get-Live)) { throw 'Existing Live connection' }
    $StatusSource.Value = $source
    return
}
if ($RequireLiveRoute) {
    # Preflight for one USB Live cycle. Never fall back to Station or open the API.
    if (!$usbReady -or $source -ne '192.168.100.7') { throw 'Expected YI USB IPv4 192.168.100.7' }
    if ($live -or (Get-Live)) { throw 'Existing Live connection' }
    $internet = @(Find-NetRoute -RemoteIPAddress 1.1.1.1 | Where-Object DestinationPrefix -eq '0.0.0.0/0')
    if ($internet.Count -ne 1 -or $internet[0].InterfaceIndex -eq $nic[0].ifIndex) {
        throw 'Missing independent internet route'
    }
    "Internet: $($internet[0].InterfaceAlias) via $($internet[0].NextHop)"
    return
}
if (($live -or (Get-Live)) -and !$IncludeLive) {
    'API skipped during Live'
} elseif ($usbReady) {
    Read-Settings $usb
} elseif (!$devices.Count -and (Test-Connection -ComputerName $station -Count 1 -Quiet)) {
    Read-Settings $station
} else {
    Write-Warning 'No confirmed camera link'
}
"Live TCP after: $(Get-Live)"
