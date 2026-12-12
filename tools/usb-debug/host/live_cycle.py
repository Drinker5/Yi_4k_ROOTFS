"""One supervised Windows USB Live trial. Use only with a reviewed private bundle."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

import usb_live


HOST = Path(__file__).resolve().parent
PWSH = ["pwsh", "-NoProfile", "-NonInteractive", "-File"]
CONFIG_SHA256 = "49dc4a1a3f0b5f9dca4175e796c452fc94dc539338fa91db8f8d5724f83b02cb"


def route(wait):
    subprocess.run([*PWSH, HOST / "check-camera.ps1", "-RequireLiveRoute",
                    "-WaitUsbSeconds", str(wait)], check=True, timeout=wait + 20)


def diagnostic(keys, action):
    log = keys / f"cycle-{action}.jsonl"
    subprocess.run([*PWSH, HOST / "yid-client.ps1", "-SshAddress", usb_live.USB,
                    "-SshPort", "22222", "-IdentityFile", keys / "operator-ed25519",
                    "-KnownHostsFile", keys / "known_hosts", "-Command", action,
                    "-TimeoutMs", "5000", "-OutFile", log], check=True, timeout=15)
    last = json.loads(log.read_text(encoding="utf-8-sig").splitlines()[-1])
    reply = last.get("payload", "")
    valid = (reply.startswith("kernel=3.10.71;modules=") if action == "status"
             else reply == {"ping": "pong", "stop": "stopping"}[action])
    if (last.get("event") != "ok" or last.get("command") != action or
            not valid or
            (action == "stop" and last.get("stopConfirmed") is not True)):
        raise RuntimeError(f"unconfirmed YID1 {action}")
    print(f"YID1 {action}: {reply}", flush=True)


def publisher(pid):
    # Track one incoming TCP connection across two distinct local RTSP readers.
    command = f"""
$ErrorActionPreference = 'Stop'
$c = @(Get-NetTCPConnection -LocalPort 1935 -State Established -OwningProcess {int(pid)})
if ($c.Count -ne 1 -or $c[0].RemoteAddress -ne '{usb_live.USB}' -or
    $c[0].LocalAddress -ne '{usb_live.LOCAL}' -or !$c[0].CreationTime) {{ throw 'Missing USB publisher' }}
"$($c[0].RemotePort):$($c[0].CreationTime.Ticks)"
"""
    return subprocess.check_output(["pwsh", "-NoProfile", "-NonInteractive", "-Command", command],
                                   text=True, timeout=8).strip()


def check_closed():
    # A timeout or lost route is not proof of a clean shutdown.
    try:
        with socket.create_connection((usb_live.USB, 22222), 3, (usb_live.LOCAL, 0)):
            raise RuntimeError("SSH listener still open")
    except ConnectionRefusedError:
        print("SSH listener closed")


def cycle(keys, server):
    if usb_live.connected(server.pid):
        raise RuntimeError("existing stream")
    diagnostic(keys, "ping")
    diagnostic(keys, "status")
    usb_live.control("start", keys, server.pid)
    original = publisher(server.pid)
    print("Reopening local RTSP viewer without restarting Live", flush=True)
    viewer_error = None
    try:
        subprocess.run([sys.executable, "-B", HOST / "check-live.py", "--expect-1080p", "--seconds", "2"],
                       check=True, timeout=15)
    except (OSError, subprocess.SubprocessError) as error:
        # A local viewer failure must not strand an already confirmed broadcast.
        viewer_error = error
    if not original or publisher(server.pid) != original:
        raise RuntimeError("RTMP publisher changed during viewer reconnect")
    usb_live.control("stop", keys, server.pid)
    diagnostic(keys, "stop")
    route(0)
    check_closed()
    if viewer_error:
        raise RuntimeError("Live stopped; second viewer failed") from viewer_error
    print("Viewer reconnected; same USB RTMP publisher, Live stopped, API idle/off")


def run(keys, mediamtx):
    config = HOST / "live16.yml"
    if hashlib.sha256(config.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != CONFIG_SHA256:
        raise RuntimeError("unexpected MediaMTX configuration")
    if any(name.upper().startswith("MTX_") for name in os.environ):
        raise RuntimeError("MediaMTX environment override")
    for name in ("operator-ed25519", "known_hosts"):
        if not (keys / name).is_file():
            raise RuntimeError(f"missing {name}")
    if (keys / "cycle.attempt").exists() or any(keys.glob("cycle-*.jsonl")):
        raise RuntimeError("this trial was already attempted")
    subprocess.run([sys.executable, "-B", HOST / "check-live.py", "--help"],
                   stdout=subprocess.DEVNULL, check=True, timeout=10)
    subprocess.run([mediamtx, f"--validate-conf={config}"], check=True, timeout=10)
    # Consume this PC-side trial even on a DHCP timeout or lost acknowledgement.
    with (keys / "cycle.attempt").open("x", encoding="ascii") as marker:
        marker.write("USB Live trial attempted\n")
    # The server binds to the USB address, so it must start after DHCP.
    route(60)
    with subprocess.Popen([mediamtx, config], cwd=keys) as server:
        try:
            cycle(keys, server)
        finally:
            if server.poll() is None:
                server.terminate()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keys", type=Path, required=True)
    parser.add_argument("--mediamtx", type=Path, required=True)
    parser.add_argument("--wifi-active", action="store_true", required=True,
                        help="operator has confirmed active camera Wi-Fi")
    args = parser.parse_args()
    try:
        run(args.keys.resolve(strict=True), args.mediamtx.resolve(strict=True))
    except (OSError, RuntimeError, ValueError, IndexError, subprocess.SubprocessError) as error:
        sys.exit(f"USB Live aborted: {error}. Do not replay. Power off the camera.")
