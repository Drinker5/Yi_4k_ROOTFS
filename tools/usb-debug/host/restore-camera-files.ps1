# Reinsert a software-ejected YI Files volume. Never switch camera modes.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'

function Get-YiDisk {
    $disks = @(Get-Disk | Where-Object {
        $_.BusType -eq 'USB' -and $_.FriendlyName.Trim() -eq 'XiaoYi SportCamera 2'
    })
    if ($disks.Count -ne 1) { throw 'Expected exactly one YI 4K in Files mode' }
    return $disks[0]
}

$disk = Get-YiDisk
$number = $disk.Number
# Get-Disk identifiers can be absent while removable media is ejected.
# Anchor each independently when first available; never print either value.
$identity = @{}
function Assert-YiIdentity($candidate) {
    foreach ($property in 'UniqueId','SerialNumber') {
        $value = [string]$candidate.$property
        if ([string]::IsNullOrWhiteSpace($value)) { $value = '' } else { $value = $value.Trim() }
        if ($identity.ContainsKey($property)) {
            if ($value -cne $identity[$property]) { throw 'YI disk identity changed or disappeared' }
        } elseif ($value) {
            $identity[$property] = $value
        }
    }
}
Assert-YiIdentity $disk
if ($disk.Size -eq 0 -and $disk.OperationalStatus -eq 'No Media') {
    # IOCTL_STORAGE_LOAD_MEDIA2: FILE_ANY_ACCESS; no raw data access needed.
    @'
import ctypes as c
from ctypes import wintypes as w
import sys

api = c.WinDLL("kernel32", use_last_error=True)
api.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, c.c_void_p, w.DWORD, w.DWORD, w.HANDLE]
api.CreateFileW.restype = w.HANDLE
api.DeviceIoControl.argtypes = [w.HANDLE, w.DWORD, c.c_void_p, w.DWORD, c.c_void_p, w.DWORD,
                                c.POINTER(w.DWORD), c.c_void_p]
api.CloseHandle.argtypes = [w.HANDLE]
device = r"\\.\PhysicalDrive" + str(int(sys.argv[1]))
handle = api.CreateFileW(device, 0, 3, None, 3, 0, None)
if handle == w.HANDLE(-1).value:
    raise c.WinError(c.get_last_error())
try:
    n = w.DWORD()
    if not api.DeviceIoControl(handle, 0x2d080c, None, 0, None, 0, c.byref(n), None):
        raise c.WinError(c.get_last_error())
finally:
    api.CloseHandle(handle)
'@ | py -3 -B - $number
    if ($LASTEXITCODE -ne 0) { throw 'YI media load failed' }
}

$elapsed = [Diagnostics.Stopwatch]::StartNew()
do {
    $disk = Get-YiDisk
    if ($disk.Number -ne $number) { throw 'YI disk changed' }
    Assert-YiIdentity $disk
    if ($disk.Size -gt 0 -and !$disk.IsOffline) {
        $parts = @(Get-Partition -DiskNumber $number | Where-Object { $_.DriveLetter -match '^[A-Z]$' })
        if ($parts.Count -eq 1) {
            $volume = $parts[0] | Get-Volume
            if ($volume.HealthStatus -ne 'Healthy' -or $volume.FileSystem -notin 'exFAT','FAT32') {
                throw 'Unexpected YI volume'
            }
            $root = "$($volume.DriveLetter):\"
            $count = @(Get-ChildItem -LiteralPath $root -Force).Count
            "YI Files: $root $($volume.FileSystem), $($volume.Size) bytes, $count root entries"
            return
        }
    }
    Start-Sleep -Milliseconds 500
} while ($elapsed.Elapsed.TotalSeconds -lt 10)
throw 'YI Files volume did not become readable'
