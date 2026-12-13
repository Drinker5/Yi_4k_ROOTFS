"""One-shot YI 4K reboot trial. Stage on the PC; send once over direct USB RNDIS."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import time

import files_snapshot as files
import usb_card as api


HELPER = Path(__file__).resolve().parents[1] / "reboot" / "observe.sh"
REQUEST = "yi18/request.txt"
BEFORE = "yi18/before.txt"
AFTER = "yi18/after.txt"
HASH = "yi18/request.sha"
SCRIPT = "yi18/observe.sh"
START = "autoexec.ash"
# Leave 15 s after the observer's 90 iterations for its settling delay and I/O.
TRIGGER_TICKS = 105000
RETURN_SECONDS = 150


def autoexec():
    # AmbaShell only parses compound commands at the top level, one per line.
    # $? is the result of the last dispatched command, including across lines.
    invoke = "t ipc rpc clnt exec2 'sh /tmp/fuse_d/yi18/observe.sh"
    # The only possible trigger is inside the directory just proven empty and
    # removed. A stale nonempty tree can never select the armed branch.
    lines = [
        # RNDIS PUT cannot provision an empty directory. Only a fresh tree
        # without evidence of a previous boot may create it on the camera.
        f"{invoke} prepare &'",
        "sleep 5000",
        r"rmdir c:\yi18\once",
        f"if $?; then {invoke} before &'; sleep {TRIGGER_TICKS}; rmdir c:\\yi18\\once\\go; "
        f"else {invoke} after &'; false; fi",
        r"if $?; then rmdir c:\yi18\once; else false; fi",
        "if $?; then sleep 2000; reboot yes; fi",
    ]
    return ("\n".join(lines) + "\n").encode("ascii")


def stage(dest):
    dest.mkdir()
    card = dest / "card"
    (card / "yi18").mkdir(parents=True)
    ticket = secrets.token_hex(16).encode("ascii") + b"\n"
    (dest / "ticket").write_bytes(ticket)
    (card / HASH).write_bytes(checksum(ticket))
    (card / SCRIPT).write_bytes(HELPER.read_bytes())
    (card / START).write_bytes(autoexec())
    for name in (HASH, SCRIPT, START):
        print(files.digest(card / name), name)


def checksum(ticket):
    return hashlib.sha256(ticket).hexdigest().encode("ascii") + b"  request.txt\n"


def bundle(dest):
    ticket = (dest / "ticket").read_bytes()
    if not re.fullmatch(rb"[0-9a-f]{32}\n", ticket):
        raise ValueError("invalid ticket")
    expected = {START: autoexec(), SCRIPT: HELPER.read_bytes(), HASH: checksum(ticket)}
    for name, content in expected.items():
        if (dest / "card" / name).read_bytes() != content:
            raise ValueError("staged candidate changed")
    return expected, ticket


def uptime(data):
    if not re.fullmatch(rb"[0-9]+\.[0-9]{2} [0-9]+\.[0-9]{2}\n", data):
        raise ValueError("invalid Linux uptime")
    return float(data.split()[0])


def readback(cam, names, expected, *markers):
    ip = cam.sock.getsockname()[0]
    with socket.create_connection((api.USB, 8787), 5, (ip, 0)) as data:
        for name, content in expected.items():
            if names.get(name) != len(content) or api.transfer(
                    cam, data, name, len(content)) != hashlib.sha256(content).hexdigest():
                raise ValueError(f"unexpected card file: {name}")
        samples = []
        for marker in markers:
            size = names.get(marker, 0)
            if not size or size > 64:
                raise ValueError(f"missing boot evidence: {marker}")
            buf = io.BytesIO()
            api.transfer(cam, data, marker, size, buf)
            samples.append(uptime(buf.getvalue()))
        return samples


def preflight():
    script = r"""
    $ErrorActionPreference = 'Stop'
    if (Get-Disk | Where-Object { $_.FriendlyName.Trim() -eq 'XiaoYi SportCamera 2' }) {
        throw 'Files still attached'
    }
    $peers = @(Get-NetTCPConnection -State Established | Where-Object {
        $_.RemoteAddress -eq '192.168.100.1' -or $_.LocalPort -eq 1935
    })
    if ($peers.Count -ne 1 -or $peers[0].RemotePort -ne 7878) {
        throw 'Active transfer, preview or Live'
    }
    """
    subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-Command", script],
                   check=True, timeout=12)


def send(cam, ticket):
    ip = cam.sock.getsockname()[0]
    with socket.create_connection((api.USB, 8787), 5, (ip, 0)) as data:
        cam.events.clear()
        api.checked(cam, 1286, param=api.ROOT + REQUEST, offset=0, size=len(ticket),
                    md5sum=hashlib.md5(ticket, usedforsecurity=False).hexdigest())
        data.sendall(ticket)
        api.wait_complete(cam, "put_file")


def request(dest):
    # Refuse a spent trial before opening another camera session. Keep the
    # exclusive create below as the final guard against concurrent clients.
    receipt_path = dest / "sent.json"
    if receipt_path.exists():
        raise FileExistsError("request already attempted; do not resend")
    expected, ticket = bundle(dest)
    with api.card() as cam:
        names = api.inventory(cam, required_dirs=("yi18",))
        # Empty directories can be invisible over 7878. The observer separately
        # checks the local filesystem before both the marker and the trigger.
        forbidden = {"bootcmd.sh", "firmware.bin", "firmware_force.bin", "yi-wifi-debug/",
                     REQUEST, AFTER, "yi18/once/", "yi18/go/", "yi18/wake/"}
        if forbidden.intersection(k.casefold() for k in names):
            raise RuntimeError("startup, update or stale trial path present")
        first, = readback(cam, names, expected, BEFORE)
        preflight()
        if api.source_ip() != cam.sock.getsockname()[0]:
            raise RuntimeError("RNDIS changed")
        api.idle(cam)
        # Exclusive PC-side receipt survives a dropped reply or a second invocation.
        with receipt_path.open("x", encoding="ascii") as receipt:
            json.dump({"before": first, "ticket_sha256": files.digest(dest / "ticket")}, receipt)
        print("Sending one request; never retry after loss of acknowledgement", flush=True)
        since = time.time()
        send(cam, ticket)
    print("Upload complete; waiting for fresh RTOS and Linux evidence", flush=True)
    return first, since


def wait_return(since):
    # A new PnP arrival can be missed by polling for a brief disconnect.
    # A new link alone is insufficient: require the two camera markers as well.
    probe = r"""
    $ErrorActionPreference = 'Stop'
    $clock = [Diagnostics.Stopwatch]::StartNew()
    do {
        $d = @(Get-Disk | Where-Object {
            $_.BusType -eq 'USB' -and $_.FriendlyName.Trim() -eq 'XiaoYi SportCamera 2' -and
            $_.OperationalStatus -eq 'Online'
        })
        if ($d.Count -eq 1) { 'Files'; return }
        $nic = @(Get-NetAdapter | Where-Object {
            $_.PnPDeviceID -like 'USB\VID_0525&PID_A4A2\*' -and $_.Status -eq 'Up'
        })
        if ($nic.Count -eq 1) {
            $arrival = (Get-PnpDeviceProperty -InstanceId $nic[0].PnPDeviceID `
                -KeyName DEVPKEY_Device_LastArrivalDate).Data
            $ip = @(Get-NetIPAddress -InterfaceIndex $nic[0].ifIndex -AddressFamily IPv4 `
                -ErrorAction SilentlyContinue | Where-Object {
                    $_.IPAddress -like '192.168.100.*' -and $_.AddressState -eq 'Preferred'
                })
            if ($ip.Count -eq 1 -and $arrival -gt $since) { 'RNDIS'; return }
        }
        Start-Sleep -Milliseconds 500
    } while ($clock.Elapsed.TotalSeconds -lt $limit)
    throw 'No new YI USB arrival before timeout'
    """
    command = (f"$limit = {RETURN_SECONDS}\n"
               f"$since = [DateTimeOffset]::FromUnixTimeMilliseconds({int(since * 1000)}).LocalDateTime\n")
    try:
        mode = subprocess.check_output(["pwsh", "-NoProfile", "-NonInteractive", "-Command",
                                        command + probe], text=True, timeout=RETURN_SECONDS + 10).strip()
    except subprocess.CalledProcessError as error:
        raise RuntimeError(f"USB return check failed (exit {error.returncode}); do not resend") from error
    if mode not in ("Files", "RNDIS"):
        raise RuntimeError("unknown USB mode")
    return mode


def verify_return(dest, snapshot, mode, first):
    expected, ticket = bundle(dest)
    expected[REQUEST] = ticket
    if mode == "Files":
        root = files.volume(snapshot)
        manifest = json.loads((snapshot / "manifest.json").read_bytes())
        files.compare(manifest, files.scan(snapshot / "card"))
        files.compare(manifest, files.scan(root, trial=True))
        if files.volume(snapshot) != root:
            raise RuntimeError("Files volume changed")
        print(f"Files: {len(manifest)} original paths verified", flush=True)
        actual = {p.relative_to(root).as_posix() for p in (root / "yi18").iterdir()}
        required = {SCRIPT, HASH, REQUEST, BEFORE}
        extra = actual - required - {AFTER}
        if extra:
            raise ValueError(f"Files: {len(extra)} unexpected trial paths")
        if required - actual:
            raise ValueError(f"Files: missing trial files: {sorted(required - actual)}")
        for name, data in expected.items():
            if (root / name).read_bytes() != data:
                raise ValueError(f"mismatch after reboot: {name}")
        if uptime((root / BEFORE).read_bytes()) != first:
            raise ValueError("before marker changed")
        if AFTER not in actual:
            delay = (root / REQUEST).stat().st_mtime - (root / BEFORE).stat().st_mtime
            raise ValueError(f"Files: request verified (file time delta {delay:.1f}s); "
                             f"missing boot evidence: {AFTER}; do not resend")
        second = uptime((root / AFTER).read_bytes())
        if files.volume(snapshot) != root:
            raise RuntimeError("Files volume changed")
    else:
        with api.card() as cam:
            names = api.inventory(cam, required_dirs=("yi18",))
            previous, second = readback(cam, names, expected, BEFORE, AFTER)
            if previous != first:
                raise ValueError("before marker changed")
            api.idle(cam)
        print("RNDIS: idle/off; full data verification pending in Files")
    print(f"RTOS after marker, fresh Linux /tmp; uptime samples: {first:.2f}s, {second:.2f}s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("stage", "send"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--snapshot", type=Path, help="pre-trial Files backup")
    args = parser.parse_args()
    try:
        dest = args.directory.resolve()
        if args.action == "stage":
            files.volume(dest)
            stage(dest)
        else:
            if not args.snapshot:
                parser.error("send requires --snapshot")
            snapshot = args.snapshot.resolve()
            files.compare(json.loads((snapshot / "manifest.json").read_bytes()),
                          files.scan(snapshot / "card"))
            first, since = request(dest)
            verify_return(dest, snapshot, wait_return(since), first)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"USB reboot unconfirmed: {error}")
