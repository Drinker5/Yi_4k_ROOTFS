<#
.SYNOPSIS
Read-only, targeted metadata report for one explicitly selected drive letter.
.DESCRIPTION
For manual use by the owner-selected primary Build agent only. No file access,
raw reads, repair, mounting, enumeration of disks or remote queries. USB
removable classification does not establish that the medium is SD, its identity,
or that it stayed unchanged between observations. Refuses incomplete evidence.
.PARAMETER DriveLetter
One ASCII letter, optionally followed by a colon; no default.
#>
param([string]$DriveLetter)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2

function Read-OneSnapshot([string]$letter) {
    # Address each provider by the supplied letter or the resulting disk number.
    $parts = @(Get-Partition -DriveLetter $letter -ErrorAction Stop -WarningAction SilentlyContinue)
    if ($parts.Count -ne 1) { throw 'unavailable' }
    $p = $parts[0]
    if ($null -eq $p.DiskNumber -or $null -eq $p.PartitionNumber -or
        $null -eq $p.Offset -or $null -eq $p.Size -or
        $p.DiskNumber -isnot [ValueType] -or [int64]$p.DiskNumber -lt 0 -or
        "$($p.DriveLetter)" -cne $letter -or
        $p.IsBoot -isnot [bool] -or $p.IsSystem -isnot [bool] -or
        $p.IsBoot -or $p.IsSystem) { throw 'unavailable' }
    $number = [uint32]$p.DiskNumber
    $disks = @(Get-Disk -Number $number -ErrorAction Stop -WarningAction SilentlyContinue)
    $volumes = @(Get-Volume -DriveLetter $letter -ErrorAction Stop -WarningAction SilentlyContinue)
    $cdisks = @(Get-CimInstance -ClassName Win32_DiskDrive -Filter "Index = $number" -ErrorAction Stop -WarningAction SilentlyContinue)
    $cvolumes = @(Get-CimInstance -ClassName Win32_Volume -Filter "DriveLetter = '$letter`:'" -ErrorAction Stop -WarningAction SilentlyContinue)
    if ($disks.Count -ne 1 -or $volumes.Count -ne 1 -or
        $cdisks.Count -ne 1 -or $cvolumes.Count -ne 1) { throw 'unavailable' }
    $d = $disks[0]; $v = $volumes[0]; $cd = $cdisks[0]; $cv = $cvolumes[0]
    if ($null -eq $d.Number -or [uint32]$d.Number -ne $number -or
        $null -eq $cd.Index -or [uint32]$cd.Index -ne $number -or
        "$($d.BusType)" -cne 'USB' -or "$($cd.InterfaceType)" -cne 'USB' -or
        "$($cd.MediaType)" -cne 'Removable Media' -or $cv.DriveType -ne 2 -or
        "$($cv.DriveLetter)" -cne "${letter}:" -or "$($v.DriveLetter)" -cne $letter -or
        $d.IsBoot -isnot [bool] -or $d.IsSystem -isnot [bool] -or
        $d.IsOffline -isnot [bool] -or $d.IsBoot -or $d.IsSystem -or $d.IsOffline -or
        [string]::IsNullOrWhiteSpace("$($d.UniqueId)") -or
        [string]::IsNullOrWhiteSpace("$($cd.PNPDeviceID)") -or
        [string]::IsNullOrWhiteSpace("$($cv.DeviceID)") -or
        [string]::IsNullOrWhiteSpace("$($v.UniqueId)")) { throw 'unavailable' }
    foreach ($n in @($d.Size, $d.LogicalSectorSize, $d.PhysicalSectorSize,
                      $v.Size, $v.SizeRemaining, $v.AllocationUnitSize, $p.Offset, $p.Size)) {
        if ($null -eq $n -or $n -isnot [ValueType] -or [decimal]$n -lt 0) { throw 'unavailable' }
    }
    if ([uint64]$d.Size -eq 0 -or [uint64]$v.Size -eq 0 -or
        [uint64]$d.LogicalSectorSize -eq 0 -or [uint64]$d.PhysicalSectorSize -eq 0 -or
        [uint64]$v.AllocationUnitSize -eq 0 -or [uint64]$v.SizeRemaining -gt [uint64]$v.Size -or
        [uint64]$v.Size -gt [uint64]$p.Size -or [uint64]$p.Size -gt [uint64]$d.Size -or
        [decimal]$p.Offset + [decimal]$p.Size -gt [decimal]$d.Size) { throw 'unavailable' }
    $style = "$($d.PartitionStyle)"
    if ($style -cnotin @('MBR','GPT')) { throw 'unavailable' }
    $code = 'unknown'
    if ($style -eq 'MBR') {
        $mbr = "$($p.MbrType)"
        if ($mbr -notmatch '^(0|[1-9][0-9]{0,2}|Unknown|FAT12|FAT16|FAT32|IFS|Extended|Huge|Xenix|XenixUsr)$') { throw 'unavailable' }
        if ($mbr -match '^[0-9]+$' -and [int]$mbr -gt 255) { throw 'unavailable' }
        $code = $mbr
    } else {
        $guid = [guid]::Empty
        if (-not [guid]::TryParse("$($p.GptType)", [ref]$guid)) { throw 'unavailable' }
        $code = $guid.ToString()
    }
    $fs = "$($v.FileSystem)"
    if ($fs -cnotin @('FAT','FAT32','exFAT','NTFS','ReFS')) { throw 'unavailable' }
    $health = "$($v.HealthStatus)"
    $diskHealth = "$($d.HealthStatus)"
    if ($health -cnotin @('Healthy','Warning','Unhealthy','Unknown') -or
        $diskHealth -cnotin @('Healthy','Warning','Unhealthy','Unknown')) { throw 'unavailable' }
    $dirty = 'unknown'
    $prop = $cv.PSObject.Properties['DirtyBitSet']
    if ($null -ne $prop -and $prop.Value -is [bool]) {
        if ($prop.Value) { $dirty = 'true' } else { $dirty = 'false' }
    }
    # Private correlation values are never output.
    return [pscustomobject]@{
        Key = @("$($d.UniqueId)", "$($cd.PNPDeviceID)", "$($cv.DeviceID)", "$($v.UniqueId)",
                "$number", "$($p.PartitionNumber)") | ConvertTo-Json -Compress
        Report = [ordered]@{
            Status='ok'; Type='USB removable'; SD='unverified'
            DiskBytes=[uint64]$d.Size; VolumeBytes=[uint64]$v.Size; FreeBytes=[uint64]$v.SizeRemaining
            FileSystem=$fs; ClusterBytes=[uint64]$v.AllocationUnitSize
            PartitionStyle=$style; PartitionCode=$code; PartitionOffsetBytes=[uint64]$p.Offset
            LogicalSectorBytes=[uint64]$d.LogicalSectorSize; PhysicalSectorBytes=[uint64]$d.PhysicalSectorSize
            DiskHealth=$diskHealth; VolumeHealth=$health; DirtyBit=$dirty
        }
    }
}

try {
    if ($args.Count -ne 0 -or $DriveLetter -cnotmatch '\A[A-Za-z]:?\z') { throw 'invalid' }
    $letter = $DriveLetter.Substring(0, 1).ToUpperInvariant()
    $first = Read-OneSnapshot $letter
    $second = Read-OneSnapshot $letter
    if ($first.Key -cne $second.Key -or
        ($first.Report | ConvertTo-Json -Compress) -cne ($second.Report | ConvertTo-Json -Compress)) {
        throw 'changed'
    }
    [pscustomobject]$second.Report
} catch {
    [pscustomobject]@{ Status='unverifiable' }
}
