"""List, back up or test data transfer via the stock YI USB API."""
import argparse
from contextlib import contextmanager
import hashlib
import http.client
import json
from pathlib import Path, PureWindowsPath
import re
import secrets
import socket
import subprocess
import sys
import time
from urllib.parse import unquote

from usb_batch import USB
from yi_control import Camera


ROOT = "/tmp/fuse_d/"


def source_ip():
    script = r"""
    $ErrorActionPreference = 'Stop'
    $nic = @(Get-NetAdapter | Where-Object {
        $_.Status -eq 'Up' -and $_.PnPDeviceID -like 'USB\VID_0525&PID_A4A2\*'
    })
    $route = @(Find-NetRoute -RemoteIPAddress 192.168.100.1)
    if ($nic.Count -ne 1 -or @($route | Where-Object {
        $_.InterfaceIndex -eq $nic[0].ifIndex -and $_.NextHop -eq '0.0.0.0' -and
        $_.DestinationPrefix -eq '192.168.100.0/24'
    }).Count -ne 1) { throw 'No direct RNDIS route' }
    if (Get-NetTCPConnection -LocalPort 1935 -State Established -ErrorAction SilentlyContinue) {
        throw 'Stop Live first'
    }
    ($route | Where-Object InterfaceIndex -eq $nic[0].ifIndex).IPAddress
    """
    ip = subprocess.check_output(["pwsh", "-NoProfile", "-NonInteractive", "-Command", script],
                                 text=True, timeout=15).strip()
    if not re.fullmatch(r"192\.168\.100\.\d{1,3}", ip):
        raise RuntimeError("unexpected source address")
    return ip


def checked(cam, command, **params):
    reply = cam.request(command, **params)
    if reply["rval"]:
        raise RuntimeError(f"API {command}: {reply['rval']}")
    return reply


def idle(cam):
    for field, expected in (("app_status", "idle"), ("streaming_status", "off"),
                            ("sd_card_status", "insert")):
        if checked(cam, 1, type=field).get("param") != expected:
            raise RuntimeError(f"unexpected {field}")


@contextmanager
def card():
    ip = source_ip()
    with socket.create_connection((USB, 7878), 5, (ip, 0)) as sock:
        cam = Camera(sock)
        cam.login()
        try:
            idle(cam)
            checked(cam, 261, type="TCP", param=ip)
            yield cam
        finally:
            checked(cam, 258)


def component(name):
    if (not re.fullmatch(r"[a-zA-Z0-9_.-]{1,100}", name) or name.endswith(".")
            or PureWindowsPath(name).is_reserved()):
        raise ValueError(f"unsupported card name: {name!r}")
    return name


def http_names(ip, directory):
    conn = http.client.HTTPConnection(USB, timeout=6, source_address=(ip, 0))
    try:
        conn.request("GET", "/" + directory)
        response = conn.getresponse()
        html = response.read(1024 * 1024).decode("utf-8")
        if response.status != 200 or 'id="dirlist"' not in html or "</html>" not in html:
            raise RuntimeError("incomplete DCIM index")
        return {unquote(name) for name in re.findall(r'<a class="link" href="([^"]+)"', html)}
    finally:
        conn.close()


def inventory(cam, *, required_dirs=()):
    result = {}
    seen = set()
    todo = [""]
    while todo:
        directory = todo.pop()
        if directory.count("/") > 8 or len(result) > 10000:
            raise RuntimeError("unexpected tree depth or size")
        # Shorter paths after a long LS can return the previous directory on 1.10.52.
        path = ROOT + directory
        if len(path) > 96:
            raise ValueError("directory path too long")
        reply = checked(cam, 1282, param=path + "./" * ((96 - len(path)) // 2))
        rows = reply.get("listing")
        if not isinstance(rows, list) or len(rows) != reply.get("total"):
            raise RuntimeError("incomplete API listing")
        entries = {}
        for row in rows:
            if not isinstance(row, dict) or len(row) != 1:
                raise ValueError("invalid listing entry")
            name, info = next(iter(row.items()))
            if name in entries:
                raise ValueError("duplicate listing entry")
            entries[name] = info
        if not directory:
            entries.setdefault("DCIM/", None)
            for name in required_dirs:
                entries.setdefault(component(name) + "/", None)
        elif directory.startswith("DCIM/"):
            # HTTP includes empty folders which the camera's LS omits.
            names = http_names(cam.sock.getsockname()[0], directory)
            if set(entries) - names or any(not n.endswith("/") for n in names - entries.keys()):
                raise RuntimeError(f"HTTP/API mismatch: {directory}")
            for name in names:
                entries.setdefault(name, None)
        for name, info in entries.items():
            relative = directory + component(name.removesuffix("/"))
            if relative.casefold() in seen:
                raise ValueError(f"ambiguous name: {relative}")
            seen.add(relative.casefold())
            if name.endswith("/"):
                todo.append(relative + "/")
                result[relative + "/"] = None
            else:
                # v1.10.52 reports an empty RTMP log as "0 byte|<date>".
                size = re.fullmatch(r"([0-9]+) bytes?", info.partition("|")[0]) if isinstance(info, str) else None
                if not size:
                    raise ValueError("missing file size")
                result[relative] = int(size[1])
    return dict(sorted(result.items()))


def wait_complete(cam, operation):
    # Data EOF by byte count can precede command-channel completion (next GET: -21).
    deadline = time.monotonic() + 5
    while operation + "_complete" not in cam.events:
        if operation + "_fail" in cam.events or time.monotonic() >= deadline:
            raise RuntimeError(f"unconfirmed {operation}")
        time.sleep(.15)
        if checked(cam, 1, type="app_status").get("param") != "idle":
            raise RuntimeError("camera became busy")


def transfer(cam, data, name, size, output=None):
    if not 0 < size < 2**31:
        raise ValueError(f"unsupported transfer size: {name}")
    cam.events.clear()
    reply = checked(cam, 1285, param=ROOT + name, offset=0, fetch_size=0)
    if reply.get("size") != size or reply.get("rem_size") != size:
        raise RuntimeError(f"size changed: {name}")
    digest = hashlib.sha256()
    remaining = size
    while remaining:
        chunk = data.recv(min(remaining, 256 * 1024))
        if not chunk:
            raise ConnectionError(f"short transfer: {name}")
        digest.update(chunk)
        if output is not None:
            output.write(chunk)
        remaining -= len(chunk)
    wait_complete(cam, "get_file")
    return digest.hexdigest()


def roundtrip(cam, before):
    name = "yi-data-" + secrets.token_hex(8) + ".txt"
    if name.casefold() in {key.casefold() for key in before}:
        raise FileExistsError(name)
    payload = b"YI USB data round trip " + secrets.token_hex(16).encode() + b"\n"
    print("temporary file:", name, flush=True)
    with socket.create_connection((USB, 8787), 8, (cam.sock.getsockname()[0], 0)) as data:
        idle(cam)
        cam.events.clear()
        checked(cam, 1286, param=ROOT + name, offset=0, size=len(payload),
                md5sum=hashlib.md5(payload, usedforsecurity=False).hexdigest())
        data.sendall(payload)
        wait_complete(cam, "put_file")
        if transfer(cam, data, name, len(payload)) != hashlib.sha256(payload).hexdigest():
            raise RuntimeError("unexpected file content; refusing deletion")
        idle(cam)
        checked(cam, 1281, param=ROOT + name)
    if inventory(cam) != before:
        raise RuntimeError("inventory changed during round trip")
    print("write, SHA-256 readback, deletion and inventory check passed")


def backup(cam, dest, files):
    dest.mkdir(mode=0o700)
    tree = dest / "card"
    tree.mkdir()
    digests = {}
    with socket.create_connection((USB, 8787), 8, (cam.sock.getsockname()[0], 0)) as data:
        for name, size in files.items():
            target = tree / name
            if size is None:
                target.mkdir()
                continue
            with target.open("xb") as out:
                digests[name] = transfer(cam, data, name, size, out)
            print("copied", name, size, flush=True)
        idle(cam)
        if inventory(cam) != files:
            raise RuntimeError("card inventory changed")
        for name, digest in digests.items():
            with (tree / name).open("rb") as saved:
                local = hashlib.file_digest(saved, "sha256").hexdigest()
            if local != digest or transfer(cam, data, name, files[name]) != digest:
                raise RuntimeError(f"verification failed: {name}")
    idle(cam)
    if inventory(cam) != files:
        raise RuntimeError("card inventory changed during verification")
    manifest = {"scope": "API-visible files + HTTP DCIM", "sizes": files, "sha256": digests}
    with (dest / "manifest.json").open("x", encoding="utf-8") as out:
        json.dump(manifest, out, indent=2)
    print(f"verified {len(digests)} files, {sum(v or 0 for v in files.values())} bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--backup", type=Path, help="new private directory outside the repository")
    action.add_argument("--roundtrip", action="store_true", help="write, verify and remove a random test note")
    args = parser.parse_args()
    try:
        with card() as camera:
            files = inventory(camera)
            if args.backup:
                backup(camera, args.backup, files)
            elif args.roundtrip:
                roundtrip(camera, files)
            else:
                print(json.dumps(files, indent=2))
    except (OSError, RuntimeError, ValueError, http.client.HTTPException,
            subprocess.SubprocessError) as error:
        sys.exit(f"USB card: {error}")
