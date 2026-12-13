# Local YI controller. Use only USB storage or the direct USB adapter, never Station.
[CmdletBinding()]
param(
    [ValidateSet('status','settings','files','capture','video','photo','record','reboot')]
    [string]$Action = 'status',
    [ValidateRange(1,10)][int]$Seconds = 3,
    [string]$Trial,
    [string]$Snapshot,
    [switch]$RequireIdle,
    [ValidateRange(1,1800)][int]$WaitSeconds = 600
)
$ErrorActionPreference = 'Stop'
if ($RequireIdle -and $Action -ne 'status') { throw '-RequireIdle only applies to status' }
$rndis = 'USB\VID_0525&PID_A4A2\*'
$storage = 'USB\VID_070A&PID_4026\*'
function Get-YiDevice {
    $devices = @(Get-PnpDevice -PresentOnly | Where-Object {
        $_.InstanceId -like $rndis -or $_.InstanceId -like $storage
    })
    if ($devices.Count -gt 1) { throw 'Ambiguous USB device' }
    $devices
}
function Show-YiStorage {
    $disks = @(Get-Disk | Where-Object {
        $_.BusType -eq 'USB' -and $_.FriendlyName.Trim() -eq 'XiaoYi SportCamera 2'
    })
    if ($disks.Count -ne 1) { throw 'Expected one YI Files disk' }
    $disk = $disks[0]
    if ($disk.Size -eq 0 -and $disk.OperationalStatus -eq 'No Media' -and $Action -eq 'status') {
        'USB mode: Files; No Media; camera API unavailable'
        return
    }
    if ($disk.Size -eq 0 -or $disk.OperationalStatus -ne 'Online') { throw 'YI card is not online' }
    $parts = @(Get-Partition -DiskNumber $disk.Number | Where-Object { $_.DriveLetter -match '^[A-Z]$' })
    if ($parts.Count -ne 1) { throw 'Expected one mounted YI partition' }
    $volume = Get-Volume -DriveLetter $parts[0].DriveLetter
    if ($volume.HealthStatus -ne 'Healthy' -or $volume.FileSystem -notin 'exFAT','FAT32') {
        throw 'Unexpected YI volume'
    }
    $root = "$($volume.DriveLetter):\"
    $entries = @(Get-ChildItem -LiteralPath $root -Force)
    if ($Action -eq 'files') {
        $entries | Select-Object Name,Length,Attributes
    } else {
        "USB mode: Files; $root $($volume.FileSystem) Healthy; $($entries.Count) root entries; camera API unavailable"
    }
}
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
        $device = Get-YiDevice
        if ($device) {
            $id = $device.InstanceId
            $arrival = (Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_LastArrivalDate).Data
            if ($arrival -gt $since) {
                if ($id -notlike $rndis) { throw 'YI returned in Files; nothing sent' }
                if ($device.Status -eq 'OK') { break }
            }
        }
        if ($clock.Elapsed.TotalSeconds -ge $WaitSeconds) { throw 'No new YI RNDIS arrival; nothing sent' }
        Start-Sleep -Milliseconds 500
    }
} else {
    $device = Get-YiDevice
    if (!$device) { throw 'YI USB device not detected' }
    if ($device.InstanceId -like $storage) {
        if ($RequireIdle) { throw 'USB mode: Files; idle/off requires RNDIS' }
        if ($Action -notin 'status','files') { throw "USB mode: Files; $Action requires RNDIS" }
        Show-YiStorage
        return
    }
}
if ($Action -eq 'status') {
    $source = $null
    & "$PSScriptRoot/check-camera.ps1" -StatusSource ([ref]$source) -WaitUsbSeconds 60
    $options = @('--status-source', $source)
    if ($RequireIdle) { $options += '--require-idle' }
    Invoke-Yi usb_batch.py $options
    return
}
& "$PSScriptRoot/check-camera.ps1" -RequireLiveRoute -WaitUsbSeconds 60
switch ($Action) {
    settings { Invoke-Yi yi_control.py @('--address','192.168.100.1') }
    files    { Invoke-Yi usb_card.py }
    capture  { Invoke-Yi yi_control.py @('--address','192.168.100.1','--mode','capture') }
    video    { Invoke-Yi yi_control.py @('--address','192.168.100.1','--mode','record') }
    photo    { Invoke-Yi usb_batch.py @('--photo') }
    record   { Invoke-Yi usb_batch.py @('--record',"$Seconds") }
    reboot   { Invoke-Yi usb_reboot.py @('send',$Trial,'--snapshot',$Snapshot) }
}
