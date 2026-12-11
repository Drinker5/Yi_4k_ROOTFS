# Snapshot only: no open, driver install, rescan, registry write or state change.
$ErrorActionPreference = 'Stop'
$nodes = @(Get-PnpDevice -PresentOnly | Where-Object {
    $_.Class -eq 'Ports' -or $_.InstanceId -like 'USB\*'
})
$rows = @(foreach ($node in $nodes) {
    $id = $node.InstanceId
    $props = @{}
    foreach ($p in (Get-PnpDeviceProperty -InstanceId $id)) { $props[$p.KeyName] = $p.Data }
    $reg = "HKLM:\SYSTEM\CurrentControlSet\Enum\$id\Device Parameters"
    [pscustomobject]@{
        instanceId=$id; hardwareIds=$props['DEVPKEY_Device_HardwareIds']
        compatibleIds=$props['DEVPKEY_Device_CompatibleIds']
        class=$node.Class; name=$node.FriendlyName; status=$node.Status
        problemCode=$props['DEVPKEY_Device_ProblemCode']
        portName=(Get-ItemProperty -LiteralPath $reg -ErrorAction SilentlyContinue).PortName
        service=$props['DEVPKEY_Device_Service']; inf=$props['DEVPKEY_Device_DriverInfPath']
        provider=$props['DEVPKEY_Device_DriverProvider']; version=$props['DEVPKEY_Device_DriverVersion']
    }
})
[pscustomobject]@{
    utc=[datetime]::UtcNow.ToString('o'); serialPorts=@([IO.Ports.SerialPort]::GetPortNames())
    devices=$rows
} | ConvertTo-Json -Depth 6
