# Local YI controller. Route all operations through the USB adapter, never Station.
[CmdletBinding()]
param(
    [ValidateSet('status','settings','files','capture','video','photo','record','reboot')]
    [string]$Action = 'status',
    [ValidateRange(1,10)][int]$Seconds = 3,
    [string]$Trial,
    [string]$Snapshot,
    [ValidateRange(1,1800)][int]$WaitSeconds = 600
)
$ErrorActionPreference = 'Stop'
function Invoke-Yi([string]$ScriptName, [string[]]$Arguments) {
    & py -3 -B -u (Join-Path $PSScriptRoot $ScriptName) @Arguments
    if ($LASTEXITCODE -ne 0) { throw "YI $Action failed; no automatic retry" }
}
if ($Action -eq 'reboot') {
    if (!$Trial -or !$Snapshot) { throw 'Reboot requires -Trial and -Snapshot' }
    $Trial = (Resolve-Path -LiteralPath $Trial).Path
    $Snapshot = (Resolve-Path -LiteralPath $Snapshot).Path
    if (Test-Path -LiteralPath "$Trial\sent.json") { throw 'Trial already attempted' }
    if (!(Test-Path -LiteralPath "$Trial\ticket" -PathType Leaf) -or
        !(Test-Path -LiteralPath "$Snapshot\manifest.json" -PathType Leaf)) { throw 'Missing local trial data' }
    # Never submit to the old USB connection that provisioned the card.
    $since = Get-Date
    $clock = [Diagnostics.Stopwatch]::StartNew()
    Write-Output "Waiting for a new YI USB arrival after $($since.ToString('o'))"
    while ($true) {
        $devices = @(Get-PnpDevice -PresentOnly | Where-Object {
            $_.InstanceId -like 'USB\VID_0525&PID_A4A2\*' -or
            $_.InstanceId -like 'USB\VID_070A&PID_4026\*'
        })
        if ($devices.Count -gt 1) { throw 'Ambiguous USB device' }
        if ($devices.Count -eq 1) {
            $id = $devices[0].InstanceId
            $arrival = (Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_LastArrivalDate).Data
            if ($arrival -gt $since) {
                if ($id -notlike 'USB\VID_0525&PID_A4A2\*') { throw 'YI returned in Files; nothing sent' }
                if ($devices[0].Status -eq 'OK') { break }
            }
        }
        if ($clock.Elapsed.TotalSeconds -ge $WaitSeconds) { throw 'No new YI RNDIS arrival; nothing sent' }
        Start-Sleep -Milliseconds 500
    }
}
& "$PSScriptRoot/check-camera.ps1" -RequireLiveRoute -WaitUsbSeconds 60
switch ($Action) {
    status   { Invoke-Yi usb_batch.py }
    settings { Invoke-Yi yi_control.py @('--address','192.168.100.1') }
    files    { Invoke-Yi usb_card.py }
    capture  { Invoke-Yi yi_control.py @('--address','192.168.100.1','--mode','capture') }
    video    { Invoke-Yi yi_control.py @('--address','192.168.100.1','--mode','record') }
    photo    { Invoke-Yi usb_batch.py @('--photo') }
    record   { Invoke-Yi usb_batch.py @('--record',"$Seconds") }
    reboot   { Invoke-Yi usb_reboot.py @('send',$Trial,'--snapshot',$Snapshot) }
}
