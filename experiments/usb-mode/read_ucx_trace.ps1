param(
    [Parameter(Mandatory)]
    [string] $Etl
)

$ErrorActionPreference = 'Stop'
$file = Get-Item -LiteralPath $Etl
if ($file.PSIsContainer -or $file.Extension -ne '.etl') {
    throw 'Expected a saved ETL file.'
}

$counts = @{}
$devices = [System.Collections.Generic.HashSet[string]]::new()
Get-WinEvent -Path $file.FullName -Oldest | ForEach-Object {
    if ($_.ProviderName -eq 'Microsoft-Windows-USB-UCX') {
        $id = [int]$_.Id
        $counts[$id] = 1 + [int]$counts[$id]
        if ($id -eq 5) {
            [xml] $xml = $_.ToXml()
            $field = $xml.Event.EventData.Data |
                Where-Object Name -eq 'fid_UsbDevice' | Select-Object -First 1
            if ($field -and $field.'#text') {
                [void]$devices.Add([string]$field.'#text')
            }
        }
    }
}

[pscustomobject]@{
    UcxEvents = ($counts.Values | Measure-Object -Sum).Sum
    DeviceRundownIds = $devices.Count
    BulkDispatch = [int]$counts[26]
    BulkComplete = [int]$counts[27]
    EventCounts = @($counts.GetEnumerator() | Sort-Object Name |
        ForEach-Object { @{ Id = $_.Key; Count = $_.Value } })
    DeviceAttribution = 'UNKNOWN'
    EventLoss = 'UNKNOWN'
} | ConvertTo-Json -Depth 4
