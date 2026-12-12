"""Experimental one-cycle USB Live control. Requires a separate Live-enabled build."""
import argparse
from pathlib import Path
import subprocess
import sys
import time

from usb_batch import Session, USB


LOCAL = "192.168.100.7"
ROUTE = r"""
$ErrorActionPreference = 'Stop'
$nic = @(Get-NetAdapter | Where-Object {
    $_.Status -eq 'Up' -and $_.PnPDeviceID -like 'USB\VID_0525&PID_A4A2\*'
})
$route = @(Find-NetRoute -RemoteIPAddress 192.168.100.1)
if ($nic.Count -ne 1 -or
    @($route | Where-Object { $_.InterfaceIndex -eq $nic[0].ifIndex -and
        $_.IPAddress -eq '192.168.100.7' }).Count -ne 1 -or
    @($route | Where-Object { $_.InterfaceIndex -eq $nic[0].ifIndex -and
        $_.NextHop -eq '0.0.0.0' -and $_.DestinationPrefix -eq '192.168.100.0/24' }).Count -ne 1) {
    throw 'Expected direct YI RNDIS route from 192.168.100.7'
}
$tcp = @(Get-NetTCPConnection -LocalPort 1935)
$listener = @($tcp | Where-Object { $_.State -eq 'Listen' -and
    $_.LocalAddress -in '::','0.0.0.0','192.168.100.7' })
if (!$listener -or (Get-Process -Id $listener[0].OwningProcess).Name -ne 'mediamtx') {
    throw 'MediaMTX listener missing'
}
$connections = @($tcp | Where-Object State -eq Established)
if (!$connections) { 'idle' }
elseif ($connections.Count -eq 1 -and $connections[0].LocalAddress -eq '192.168.100.7' -and
    $connections[0].RemoteAddress -eq '192.168.100.1' -and
    $connections[0].OwningProcess -eq $listener[0].OwningProcess) { 'usb' }
else { throw 'Unexpected RTMP peer' }
"""


def connected(server_pid=None):
    command = ROUTE
    if server_pid is not None:
        command += f"""
if ($listener.Count -ne 1 -or $listener[0].OwningProcess -ne {int(server_pid)} -or
    $listener[0].LocalAddress -ne '192.168.100.7' -or
    !(Get-NetTCPConnection -LocalPort 8554 -LocalAddress 127.0.0.1 -State Listen -OwningProcess {int(server_pid)})) {{
    throw 'Unexpected MediaMTX process or listener'
}}
"""
    state = subprocess.check_output(
        ["pwsh", "-NoProfile", "-NonInteractive", "-Command", command],
        text=True, timeout=10).strip()
    if state not in ("usb", "idle"):
        raise RuntimeError("unrecognized network state")
    return state == "usb"


def verify_idle():
    session = Session(reconnect=False)
    try:
        for field, expected in (("app_status", "idle"), ("streaming_status", "off")):
            if session.checked(1, type=field) != expected:
                raise RuntimeError(f"camera not idle: {field}")
    finally:
        session.close()


def send(action, keys):
    key, pins = keys / "operator-ed25519", keys / "known_hosts"
    if not key.is_file() or not pins.is_file() or any(c in str(keys) for c in '%"\r\n'):
        raise RuntimeError("expected local operator key and pinned known_hosts")
    subprocess.run(["ssh.exe", "-F", "none", "-4", "-T", "-a", "-x", "-n",
                    "-b", LOCAL, "-p", "22222", "-i", str(key),
                    "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
                    "-o", "IdentityAgent=none", "-o", "ConnectTimeout=3",
                    "-o", "StrictHostKeyChecking=yes", "-o", "GlobalKnownHostsFile=none",
                    "-o", f'UserKnownHostsFile="{pins.as_posix()}"',
                    f"root@{USB}", f"live-{action}"], timeout=8, check=True)


def control(action, keys, server_pid=None):
    active = connected(server_pid)
    if action == "status":
        print("USB RTMP connected" if active else "USB RTMP absent")
        if not active:
            verify_idle()
            print("API: idle, streaming_status=off")
        return
    starting = action == "start"
    if active == starting:
        raise RuntimeError("unexpected initial RTMP state; nothing sent")
    if starting:
        verify_idle()
    send(action, keys)
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if connected(server_pid) == starting:
            if starting:
                subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("check-live.py")),
                                "--expect-1080p", "--seconds", "3"], timeout=16, check=True)
                if not connected(server_pid):
                    raise RuntimeError("RTMP disconnected during decoding")
            else:
                verify_idle()
            print(f"USB Live {action} confirmed")
            return
        time.sleep(.5)
    raise RuntimeError(f"{action} not confirmed; end the trial without retrying")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "start", "stop"))
    parser.add_argument("--keys", type=Path)
    args = parser.parse_args()
    if args.action != "status" and not args.keys:
        parser.error("--keys required for start and stop")
    try:
        control(args.action, args.keys)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"USB Live: {error}")
