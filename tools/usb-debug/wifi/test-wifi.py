#!/usr/bin/env python3
"""Run the camera bundle with real SSH on a veth pair in private namespaces."""

import argparse
import hashlib
import os
from pathlib import Path
import select
import shlex
import shutil
import socket
import subprocess
import time
import uuid


ADDR = "192.168.244.17"
PEER = "192.168.244.18"
REPORT_TOKEN = "001122334455aaff"
RAM = Path("/tmp")
BUNDLE = RAM / "SD0/yi-wifi-debug"
LOCK = RAM / "yi-wifi-debug.lock"


def run(*args, **kwargs):
    kwargs.setdefault("check", True)
    kwargs.setdefault("timeout", 10)
    return subprocess.run(args, **kwargs)


def until(condition, message, seconds=8):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.05)
    raise AssertionError(message)


def install(source, name, prefix):
    target = BUNDLE / name
    if prefix:
        # Test-only entry point to emulate exec of an ARM binary inside the
        # running stack without registering binfmt on the host.
        command = shlex.join([*prefix, source])
        target.write_text(f'#!/bin/sh\nexec {command} "$@"\n', encoding="ascii")
    else:
        shutil.copyfile(source, target)


def capture_files():
    return {f.name: hashlib.sha256(f.read_bytes()).digest() for f in BUNDLE.iterdir()}


def exchange(client, command):
    request_id = uuid.uuid4().hex
    client.stdin.write(f"\x18\nYID1 REQ {request_id} {command}\n".encode("ascii"))
    client.stdin.flush()
    line = bytearray()
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if not select.select([client.stdout], [], [], max(0, deadline - time.monotonic()))[0]:
            break
        byte = os.read(client.stdout.fileno(), 1)
        if not byte:
            break
        if byte == b"\n":
            prefix = f"YID1 OK {request_id} ".encode("ascii")
            if line.startswith(prefix):
                reply = line[len(prefix):].decode("ascii")
                print(f"{command} {request_id} {reply}", flush=True)
                return reply
            line.clear()
        else:
            line.extend(byte)
    raise AssertionError(f"no response to {command} (exit={client.poll()})")


def verify_ingress(peer_cmd, peer_pid):
    # Route packets for the same destination address over another link.
    run("ip", "link", "add", "other0", "type", "veth", "peer", "name", "client1")
    run("ip", "link", "set", "client1", "netns", str(peer_pid))
    run("ip", "addr", "add", "192.168.245.17/24", "dev", "other0")
    run("ip", "link", "set", "other0", "up")
    run(*peer_cmd, "ip", "addr", "add", "192.168.245.18/24", "dev", "client1")
    run(*peer_cmd, "ip", "link", "set", "client1", "up")
    route = [*peer_cmd, "ip", "route", "add", f"{ADDR}/32", "via", "192.168.245.17", "dev", "client1"]
    run(*route)
    try:
        # An unfiltered listener on the same address confirms this route works.
        with socket.socket() as control:
            control.bind((ADDR, 0))
            control.listen()
            run(*peer_cmd, "python3", "-c", (
                "import socket, sys\n"
                "with socket.create_connection((sys.argv[1], int(sys.argv[2])), 2):\n"
                "    pass"
            ), ADDR, str(control.getsockname()[1]))
            run(*peer_cmd, "python3", "-c", (
                "import socket, sys\n"
                "try:\n"
                "    socket.create_connection((sys.argv[1], 22222), 1).close()\n"
                "except TimeoutError:\n"
                "    pass\n"
                "else:\n"
                "    raise SystemExit('Dropbear accepted traffic from the wrong interface')"
            ), ADDR)
    finally:
        run(*peer_cmd, "ip", "route", "del", f"{ADDR}/32", "via", "192.168.245.17", "dev", "client1")
    print("PASS: alternate link reaches unfiltered control; SSH drops traffic not arriving on", LINK)


def exercise(args):
    run("mount", "-t", "tmpfs", "-o", "mode=1777", "tmpfs", RAM)
    if args.live:
        # A private overlay shadows the notifier, never executing the real one.
        upper = RAM / "mock-bin"
        work = RAM / "overlay-work"
        upper.mkdir()
        work.mkdir()
        notifier = upper / "SendToRTOS"
        notifier.write_text('#!/bin/sh\nset -eu\n[ "$#" = 2 ] && [ "$1" = rtmp ] || exit 9\n'
                            'echo "$2" >> /tmp/events\n'
                            'if [ -f "/tmp/refuse-$2" ]; then exit 42; fi\n'
                            'if [ -f "/tmp/zero-$2" ]; then exit 0; fi\n'
                            'if [ -f "/tmp/delay-$2" ]; then sleep 3; fi\n'
                            'case "$2" in\n'
                            '1) touch /tmp/network.active ;;\n'
                            '7) rm /tmp/network.active ;;\n'
                            '*) exit 10 ;;\nesac\nexit 4\n')
        notifier.chmod(0o755)
        run("mount", "-t", "overlay", "overlay", "-o",
            f"lowerdir=/usr/bin,upperdir={upper},workdir={work}", "/usr/bin")
    run("ip", "link", "set", "lo", "up")
    with subprocess.Popen(["unshare", "--net", "--", "sleep", "180"]) as peer:
        try:
            peer_ns = Path(f"/proc/{peer.pid}/ns/net")
            own_ns = os.readlink("/proc/self/ns/net")
            until(lambda: os.readlink(peer_ns) != own_ns, "client namespace missing")
            peer_cmd = ["nsenter", "-t", str(peer.pid), "-n", "--"]
            run("ip", "link", "add", LINK, "type", "veth", "peer", "name", "client0")
            run("ip", "link", "set", "client0", "netns", str(peer.pid))
            run("ip", "addr", "add", f"{ADDR}/24", "dev", LINK)
            run("ip", "link", "set", LINK, "up")
            run(*peer_cmd, "ip", "link", "set", "lo", "up")
            run(*peer_cmd, "ip", "addr", "add", f"{PEER}/24", "dev", "client0")
            run(*peer_cmd, "ip", "link", "set", "client0", "up")
            if args.live_card:
                test_live_card(args, peer_cmd)
                return
            report_log = RAM / "startup.log"
            reporter = Path(__file__).with_name("read-start-report.py")
            with subprocess.Popen(
                [*peer_cmd, "python3", reporter, "--bind", PEER, "--camera", ADDR,
                 "--token", REPORT_TOKEN, "--seconds", "60", "--out", report_log],
                stdout=subprocess.PIPE,
            ) as receiver:
                try:
                    until(report_log.is_file, "report receiver did not start")
                    test_bundle(args, peer_cmd, peer.pid, report_log)
                finally:
                    if receiver.poll() is None:
                        receiver.kill()
        finally:
                peer.kill()


def test_live_card(args, peer_cmd):
    """Replay the provisioned USB bundle; each invocation gets a fresh tmpfs."""
    prep = args.live_card
    card = prep / "camera-card"
    run("sha256sum", "-c", prep / "camera-card.sha256", cwd=card)
    shutil.copytree(card, BUNDLE.parent)
    shutil.copyfile(prep / "wifi.conf", BUNDLE.parent / "wifi.conf")
    before = capture_files()
    arm = [args.qemu, "-cpu", "cortex-a9", "-r", "3.10.71"]
    # Keep the actual ELF bytes in RAM, with exec wrappers in the model only.
    for name in ("dropbear", "yi-wifi-session", "yi-wifi-supervise"):
        binary = RAM / (name + ".arm")
        (BUNDLE / name).rename(binary)
        binary.chmod(0o700)
        install(str(binary), name, arm)
    modeled = capture_files()
    client_key = RAM / "operator"
    shutil.copyfile(prep / "operator-ed25519", client_key)
    client_key.chmod(0o600)
    base = Path(args.rootfs)
    busybox = [*arm, "-L", str(base), str(base / "bin/busybox")]
    for applet in ("sh", "dos2unix"):
        wrapper = RAM / applet
        wrapper.write_text(f'#!/bin/sh\nexec {shlex.join([*busybox, applet])} "$@"\n')
        wrapper.chmod(0o700)
    env = dict(os.environ, PATH=f"{RAM}:{os.environ['PATH']}")
    scripts = base / "usr/local/share/script"
    sync = (scripts / "wifi_start.sh").read_text().split("enable_wifi ()")[0]
    assert sync.rstrip().endswith("}")
    run(*busybox, "sh", "-c", sync + "\nSCRIPT_PATH=" + shlex.quote(str(scripts)) +
        "\nSYNC_CONFIG\nSYNC_CONFIG\n", env=env)
    expected = (scripts / "wifi.conf").read_text().replace("ETHER_MODE=no", "ETHER_MODE=yes")
    assert (RAM / "wifi.conf").read_text() == expected

    def listening():
        return run("ss", "-Hltn", "sport", "=", ":22222", capture_output=True, text=True).stdout

    run(*busybox, "sh", base / "etc/init.d/S99postboot", env=env)
    until(lambda: f"{ADDR}:22222" in listening(), "no USB listener")
    assert (RAM / "bootcmd.sh").read_bytes() == (card / "bootcmd.sh").read_bytes()
    ssh = [*peer_cmd, "ssh", "-F", "/dev/null", "-T", "-p", "22222", "-i", client_key,
           "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-o", "StrictHostKeyChecking=yes",
           "-o", "GlobalKnownHostsFile=/dev/null", "-o", f"UserKnownHostsFile={prep / 'known_hosts'}",
           f"root@{ADDR}"]

    def action(command, code):
        result = run(*ssh, "live-" + command, input=b"", check=False)
        assert result.returncode == code, (command, result.returncode)

    config = RAM / "rtmp_info.conf"
    marker = RAM / "network.active"
    events = RAM / "events"
    config.write_text("manual")
    marker.touch()
    action("start", 3)
    action("stop", 3)
    assert config.read_text() == "manual" and marker.exists() and not events.exists()
    config.unlink()
    marker.unlink()
    fault = args.live_fault
    if fault == "ssh-loss":
        # Lose the client after delivery but before acknowledgement.
        (RAM / "delay-1").touch()
        with subprocess.Popen([*ssh, "live-start"], stdin=subprocess.DEVNULL) as client:
            try:
                until(lambda: events.exists() and events.read_text() == "1\n", "no start event")
                assert client.poll() is None
            finally:
                client.kill()
            assert client.wait(timeout=5) != 0
        time.sleep(4)
    else:
        if fault:
            (RAM / fault).touch()
        action("start", {"refuse-1": 42, "zero-1": 5}.get(fault, 0))
        assert marker.exists() == (fault not in ("refuse-1", "zero-1"))
    action("start", 3)
    assert events.read_text() == "1\n"
    if fault != "ssh-loss":
        action("stop", {None: 0, "refuse-1": 3, "zero-1": 3, "refuse-7": 42}[fault])
        action("stop", 3)
        assert marker.exists() == (fault == "refuse-7")
    expected_events = "1\n" if fault in ("ssh-loss", "refuse-1", "zero-1") else "1\n7\n"
    with subprocess.Popen([*ssh, "yid1"], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as client:
        try:
            assert exchange(client, "ping") == "pong"
            assert exchange(client, "stop") == "stopping"
            assert client.wait(timeout=8) == 0
        finally:
            if client.poll() is None:
                client.kill()
    until(lambda: not LOCK.exists(), "runtime did not clean up")
    assert not listening() and not list(RAM.glob("yi-wifi-debug.????????"))
    assert events.read_text() == expected_events
    assert capture_files() == modeled
    for name in ("dropbear", "yi-wifi-session", "yi-wifi-supervise"):
        (RAM / (name + ".arm")).replace(BUNDLE / name)
    assert capture_files() == before
    assert (BUNDLE.parent / "wifi.conf").read_bytes() == (prep / "wifi.conf").read_bytes()
    print("PASS: stock boot, manual Live preserved,", fault or "cycle", repr(expected_events),
          "listener closed; simulated Live marker:", marker.exists())


def test_bundle(args, peer_cmd, peer_pid, report_log):
    BUNDLE.mkdir(parents=True)
    client_key = RAM / "client-key"
    wrong_key = RAM / "wrong-key"
    for key in (client_key, wrong_key):
        run("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key)
    host_key = BUNDLE / "host-key"
    run(args.dropbearkey, "-t", "ed25519", "-f", host_key, capture_output=True)
    public = run(args.dropbearkey, "-y", "-f", host_key, capture_output=True, text=True)
    public = next(line for line in public.stdout.splitlines() if line.startswith("ssh-ed25519 "))
    known_hosts = RAM / "known_hosts"
    known_hosts.write_text(f"[{ADDR}]:22222 {public}\n", encoding="ascii")
    wrong_hosts = RAM / "wrong_hosts"
    wrong_public = wrong_key.with_suffix(".pub").read_text(encoding="ascii")
    wrong_hosts.write_text(f"[{ADDR}]:22222 {wrong_public}", encoding="ascii")
    (BUNDLE / "listen-ip").write_text(f"{ADDR}\n", encoding="ascii")
    (BUNDLE / "report-to").write_text(f"{PEER} {REPORT_TOKEN}\n", encoding="ascii")
    (BUNDLE / "client.pub").write_bytes(client_key.with_suffix(".pub").read_bytes())

    qemu = [args.qemu, "-cpu", "cortex-a9", "-r", "3.10.71"] if args.qemu else []
    for name in ("dropbear", "yi-wifi-session", "yi-wifi-supervise"):
        install(getattr(args, name.removeprefix("yi-wifi-")), name, qemu)
    shell = [*qemu, "-L", args.rootfs, str(Path(args.rootfs) / "bin/busybox"), "sh"] if qemu else ["sh"]
    boot = ["-c", (
        'if [ -e /tmp/SD0/bootcmd.sh ]; then '
        'cp /tmp/SD0/bootcmd.sh /tmp/bootcmd.sh && chmod +x /tmp/bootcmd.sh && sh /tmp/bootcmd.sh; fi'
    )]
    shutil.copyfile(Path(__file__).with_name("bootcmd.sh"), RAM / "SD0/bootcmd.sh")

    ssh = [*peer_cmd, "ssh", "-F", "/dev/null", "-T", "-p", "22222",
           "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none",
           "-o", "StrictHostKeyChecking=yes", "-o", "GlobalKnownHostsFile=/dev/null",
           "-o", f"UserKnownHostsFile={known_hosts}", "-o", "ConnectTimeout=2",
           "-o", "ServerAliveInterval=1", "-o", "ServerAliveCountMax=2"]

    def rejected(options, key=client_key, command="yid1", user="root"):
        result = run(*ssh, "-i", key, *options, f"{user}@{ADDR}", command,
                     input=b"", capture_output=True, check=False)
        assert result.returncode != 0 and not result.stdout, result
        return result.stderr

    def listeners():
        return run("ss", "-Hltn", "sport", "=", ":22222", capture_output=True, text=True).stdout

    run(*shell, *boot)
    time.sleep(0.2)
    assert not LOCK.exists() and not listeners(), "started without opt-in"
    assert not report_log.read_bytes(), "reported without opt-in"
    (BUNDLE / "enable").touch()
    before = capture_files()
    run(*shell, *boot)
    until(lambda: f"{ADDR}:22222" in listeners(),
          "Dropbear did not listen on the exact IPv4")
    assert len(listeners().splitlines()) == 1, "unexpected listener on another address"
    verify_ingress(peer_cmd, peer_pid)
    runtime = list(RAM.glob("yi-wifi-debug.????????"))
    assert len(runtime) == 1
    run(*shell, *boot)
    time.sleep(0.1)
    assert list(RAM.glob("yi-wifi-debug.????????")) == runtime, "duplicate listener"

    denied = rejected([], key=wrong_key)
    assert b"Permission denied (publickey)" in denied, denied
    denied = rejected(["-o", "PreferredAuthentications=password"])
    assert b"Permission denied (publickey)" in denied, denied
    denied = rejected([], user="nobody")
    assert b"Permission denied (publickey)" in denied, denied
    bad_ssh = [item.replace(str(known_hosts), str(wrong_hosts)) for item in ssh]
    mismatch = run(*bad_ssh, "-i", client_key, f"root@{ADDR}", "yid1",
                   input=b"", capture_output=True, check=False)
    assert mismatch.returncode != 0 and not mismatch.stdout
    assert b"Host key verification failed" in mismatch.stderr
    rejected([], command="id")
    rejected([], command="")
    rejected(["-tt", "-o", "ExitOnForwardFailure=yes"])
    rejected(["-R", "23000:127.0.0.1:22", "-o", "ExitOnForwardFailure=yes"])
    rejected(["-s"], command="sftp")

    if args.live:
        def action(command, expected):
            result = run(*ssh, "-i", client_key, f"root@{ADDR}", command,
                         input=b"", capture_output=True, check=False)
            assert result.returncode == expected, (command, result)

        config = RAM / "rtmp_info.conf"
        marker = RAM / "network.active"
        events = RAM / "events"
        action("live-stop", 3)
        rejected([], command="live-start extra")
        marker.touch()
        action("live-start", 3)
        marker.unlink()
        config.write_text("foreign")
        action("live-start", 3)
        assert config.read_text() == "foreign" and not events.exists()
        config.unlink()
        action("live-start", 0)
        assert events.read_text() == "1\n" and marker.exists()
        assert "<rtmpurl>rtmp://192.168.100.7:1935/live/camera</rtmpurl>" in config.read_text()
        assert "<resolution>1080p</resolution>" in config.read_text()
        action("live-start", 3)
        config.rename(RAM / "original")
        config.write_bytes((RAM / "original").read_bytes())
        action("live-stop", 3)
        (RAM / "original").replace(config)
        action("live-stop", 0)
        action("live-stop", 3)
        assert events.read_text() == "1\n7\n" and not marker.exists()
        print("PASS: fixed live-start/stop via SSH, mock events 1,7 once; foreign Live preserved")
    else:
        rejected([], command="live-start")
        rejected([], command="live-stop")

    argv = [*ssh, "-i", client_key, f"root@{ADDR}", "yid1"]
    with subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as client:
        assert exchange(client, "ping") == "pong"
        run(*peer_cmd, "ip", "link", "set", "client0", "down")
        try:
            assert client.wait(timeout=8) != 0, "client survived link loss"
        finally:
            run(*peer_cmd, "ip", "link", "set", "client0", "up")
            if client.poll() is None:
                client.kill()

    # The server may not yet have seen the peer's disconnect; the sole
    # responder exits when SSH delivers EOF or the 20-second idle timer fires.
    def session_available():
        status = run("flock", "-n", runtime[0], "true", check=False)
        return status.returncode == 0

    until(session_available, "disconnected session kept its lock", seconds=25)
    with subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as client:
        try:
            assert exchange(client, "ping") == "pong"
            status = exchange(client, "status")
            assert status.startswith("kernel=")
            if LINK == "usb0":
                fields = dict(item.split("=", 1) for item in status.split(";"))
                assert int(fields["tasks"]) > 0 and int(fields["uptime_s"]) >= 0
                assert "tasks=" not in exchange(client, "usb")
            assert exchange(client, "stop") == "stopping"
            assert client.wait(timeout=8) == 0
        finally:
            if client.poll() is None:
                client.kill()
    until(lambda: not LOCK.exists(), "runtime did not clean up after stop")
    assert not listeners() and not runtime[0].exists(), "listener or key directory left over"
    assert capture_files() == before, "SD fixture changed"

    def report_stages():
        return {line.split()[-1] for line in report_log.read_text().splitlines()}

    expected = {"bootcmd-entered", "invoking-supervisor", "lock-failed", "listener-exit-0"}
    until(lambda: expected <= report_stages(), "missing startup or stop report")
    invalid = "192.168.0.20" if LINK == "usb0" else "0.0.0.0"
    (BUNDLE / "listen-ip").write_text(invalid + "\n", encoding="ascii")
    run(*shell, *boot)
    until(lambda: "supervisor-config-rejected" in report_stages(), "missing rejected config report")
    assert not listeners() and not LOCK.exists(), "invalid configuration left a listener or lock"

    (BUNDLE / "listen-ip").write_text(f"{ADDR}\n", encoding="ascii")
    valid_key = host_key.read_bytes()
    host_key.write_bytes(b"invalid test host key\n")
    run(*shell, *boot)
    until(lambda: "dropbear-host-key-failed" in report_stages(), "missing host key failure report")
    assert not listeners() and not LOCK.exists(), "invalid host key left a listener or lock"
    host_key.write_bytes(valid_key)

    with socket.socket() as occupied:
        occupied.bind((ADDR, 22222))
        occupied.listen()
        run(*shell, *boot)
        until(lambda: "dropbear-listen-failed" in report_stages(), "missing bind failure report")
        assert not LOCK.exists() and len(listeners().splitlines()) == 1, "failed bind left state"
    assert not listeners(), "unexpected listener after bind failure"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("dropbear", "dropbearkey", "session", "supervise"):
        parser.add_argument(f"--{arg}", type=lambda path: str(Path(path).resolve()))
    parser.add_argument("--qemu", type=lambda path: str(Path(path).resolve()))
    parser.add_argument("--rootfs", type=lambda path: str(Path(path).resolve()))
    parser.add_argument("--rndis", action="store_true")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--live-card", type=Path, help="private directory with exact staged bundle and keys")
    parser.add_argument("--live-fault", choices=("refuse-1", "refuse-7", "ssh-loss", "zero-1"))
    config = parser.parse_args()
    if config.live_card:
        if not config.live or not config.live_card.is_absolute() or not __debug__:
            parser.error("--live-card requires --live, an absolute path and Python assertions")
    elif config.live_fault or not all((config.dropbear, config.dropbearkey, config.session, config.supervise)):
        parser.error("provide all four binaries or use --live-card for a provisioned bundle")
    if config.live and (not config.rndis or not config.qemu):
        parser.error("--live requires --rndis and ARM QEMU")
    LINK = "usb0" if config.rndis else "wlan0"
    if config.rndis:
        ADDR, PEER = "192.168.100.1", "192.168.100.7"
    if os.getuid() != 0 or os.getpid() != 1 or bool(config.qemu) != bool(config.rootfs):
        parser.error("run as PID 1 via root unshare --mount --net --pid --fork --mount-proc; use both --qemu and --rootfs for ARM")
    exercise(config)
    if not config.live_card:
        print("PASS:", LINK, "only bind, key-only forced command, reconnect, stop, and startup reports")
