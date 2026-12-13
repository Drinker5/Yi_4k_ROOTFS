# Synthetic adapter only. These functions replace every Storage/CIM entry point.
$ErrorActionPreference = 'Stop'
$global:yiSdMock = @{ scenario='fat'; calls=0; round=0 }

function Get-Partition {
    [CmdletBinding()] param($DriveLetter)
    $global:yiSdMock.calls++
    if ($DriveLetter -cne 'X') { throw 'unexpected adapter call' }
    $global:yiSdMock.round++
    if ($global:yiSdMock.scenario -eq 'unavailable') { throw 'private synthetic error' }
    [pscustomobject]@{
        DriveLetter='X'; DiskNumber=77; PartitionNumber=1; Offset=[uint64]1048576
        Size=[uint64]15000000000; IsBoot=($global:yiSdMock.scenario -eq 'boot')
        IsSystem=$false; MbrType='FAT32'; GptType=''
    }
}
function Get-Disk {
    [CmdletBinding()] param($Number)
    $global:yiSdMock.calls++
    if ($Number -ne 77) { throw 'unexpected adapter call' }
    $id = if ($global:yiSdMock.scenario -eq 'changed' -and $global:yiSdMock.round -eq 2) { 'synthetic-new' } else { 'synthetic-id' }
    [pscustomobject]@{
        Number=77; BusType='USB'; IsBoot=$false; IsSystem=$false; IsOffline=$false
        UniqueId=$id; Size=[uint64]16000000000; LogicalSectorSize=512; PhysicalSectorSize=512
        PartitionStyle='MBR'; HealthStatus='Healthy'
    }
}
function Get-Volume {
    [CmdletBinding()] param($DriveLetter)
    $global:yiSdMock.calls++
    if ($DriveLetter -cne 'X') { throw 'unexpected adapter call' }
    $fs = if ($global:yiSdMock.scenario -eq 'exfat') { 'exFAT' } else { 'FAT32' }
    $cluster = if ($global:yiSdMock.scenario -eq 'exfat' -or
        ($global:yiSdMock.scenario -eq 'changed-data' -and $global:yiSdMock.round -eq 2)) { 32768 } else { 8192 }
    [pscustomobject]@{
        DriveLetter='X'; UniqueId='synthetic-volume'; Size=[uint64]14000000000
        SizeRemaining=[uint64]12000000000; AllocationUnitSize=$cluster
        FileSystem=$fs; HealthStatus='Healthy'
    }
}
function Get-CimInstance {
    [CmdletBinding()] param($ClassName, $Filter)
    $global:yiSdMock.calls++
    if ($ClassName -eq 'Win32_DiskDrive' -and $Filter -ceq 'Index = 77') {
        $type = if ($global:yiSdMock.scenario -eq 'fixed') { 'Fixed hard disk media' } else { 'Removable Media' }
        $value = [pscustomobject]@{ Index=77; InterfaceType='USB'; MediaType=$type; PNPDeviceID='synthetic-pnp' }
        $value
        if ($global:yiSdMock.scenario -eq 'conflict') { $value }
    } elseif ($ClassName -eq 'Win32_Volume' -and $Filter -ceq "DriveLetter = 'X:'") {
        $driveType = if ($global:yiSdMock.scenario -eq 'fixed-volume') { 3 } else { 2 }
        if ($global:yiSdMock.scenario -eq 'no-dirty') {
            [pscustomobject]@{ DriveType=$driveType; DriveLetter='X:'; DeviceID='synthetic-device' }
        } else {
            [pscustomobject]@{ DriveType=$driveType; DriveLetter='X:'; DeviceID='synthetic-device'; DirtyBitSet=($global:yiSdMock.scenario -eq 'dirty') }
        }
    } else { throw 'unexpected adapter call' }
}

$report = Join-Path $PSScriptRoot 'yi-sd-report.ps1'
function Run-Case([string]$name, [string]$letter) {
    $global:yiSdMock.scenario = $name; $global:yiSdMock.calls = 0; $global:yiSdMock.round = 0
    $rows = @(& $report -DriveLetter $letter)
    if ($rows.Count -ne 1) { throw 'unexpected output count' }
    return $rows[0]
}
foreach ($scenario in @('fat','exfat')) {
    $row = Run-Case $scenario 'x:'
    $cluster = if ($scenario -eq 'fat') { 8192 } else { 32768 }
    $fs = if ($scenario -eq 'fat') { 'FAT32' } else { 'exFAT' }
    if ($row.Status -cne 'ok' -or $row.FileSystem -cne $fs -or $row.ClusterBytes -ne $cluster -or
        $row.DiskBytes -ne 16000000000 -or $row.SD -cne 'unverified' -or $row.DirtyBit -cne 'false' -or
        $global:yiSdMock.calls -ne 10) { throw "synthetic success failed: $scenario" }
    $json = $row | ConvertTo-Json -Compress
    if ($json -match 'synthetic|X:|private') { throw 'private metadata leaked' }
}
$row = Run-Case 'no-dirty' 'X'
if ($row.Status -cne 'ok' -or $row.DirtyBit -cne 'unknown') { throw 'unknown dirty bit failed' }
$row = Run-Case 'dirty' 'X'
if ($row.Status -cne 'ok' -or $row.DirtyBit -cne 'true') { throw 'set dirty bit failed' }
foreach ($scenario in @('fixed','fixed-volume','boot','unavailable','conflict','changed','changed-data')) {
    $row = Run-Case $scenario 'X'
    if ($row.Status -cne 'unverifiable' -or @($row.PSObject.Properties).Count -ne 1) {
        throw "synthetic refusal failed: $scenario"
    }
}
foreach ($bad in @('', 'XX', 'X:\', '\\host\share', 'X:extra', ' X', "X:`n")) {
    $row = Run-Case 'fat' $bad
    if ($row.Status -cne 'unverifiable' -or $global:yiSdMock.calls -ne 0) { throw 'invalid input reached adapter' }
}
$row = & $report -DriveLetter X Y
if ($row.Status -cne 'unverifiable' -or $global:yiSdMock.calls -ne 0) { throw 'extra argument reached adapter' }
'PASS: offline synthetic adapter'
