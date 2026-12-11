#!/usr/bin/env python3
"""ARM stdio tests; run in a private mount namespace, without Dropbear."""

import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import pty
import select
import stat
import subprocess
import sys
import tempfile
import time
import unittest


KERNEL = "3.10.71"


def request(n, command):
    return f"\x18\nYID1 REQ {n:032x} {command}\n".encode()


def response(n, payload, kind="OK"):
    return f"\x18\nYID1 {kind} {n:032x} {payload}\n".encode()


def read_frame(fd):
    until = time.monotonic() + 3
    data = b""
    while not (data.startswith(b"\x18\n") and data.count(b"\n") == 2):
        wait = until - time.monotonic()
        if wait <= 0 or not select.select([fd], [], [], wait)[0]:
            raise AssertionError(f"short response: {data!r}")
        chunk = os.read(fd, 1)
        if not chunk:
            raise AssertionError(f"unexpected EOF after {data!r}")
        data += chunk
    return data


def real_modules():
    prefixes = ("usb", "g_", "ehci_", "ohci_", "xhci_", "dwc")
    exact = {"ambarella_udc", "libcomposite", "udc_core", "u_serial", "u_ether"}
    names = []
    try:
        for line in Path("/proc/modules").read_text().splitlines():
            name = line.split()[0]
            if (name.startswith(prefixes) or name in exact) and len(",".join(names + [name])) < 512:
                names.append(name)
    except OSError:
        return "unavailable"
    return ",".join(names) or "none"


class Bench(unittest.TestCase):
    def setUp(self):
        fixture = tempfile.TemporaryDirectory(prefix="yi-wifi-debug.", dir="/tmp")
        self.addCleanup(fixture.cleanup)
        self.runtime = Path(fixture.name)
        self.active = self.runtime / "active"
        self.stop = self.runtime / "stop"
        self.active.touch()
        self.env = dict(os.environ, SSH_ORIGINAL_COMMAND="yid1")
        self.env.pop("SSH_TTY", None)
        self.env.pop("QEMU_LD_PREFIX", None)

    def cmd(self, runtime=None):
        if runtime is None:
            runtime = self.runtime
        # This ELF needs no libraries; don't redirect absolute paths into a QEMU prefix.
        return [ARGS.qemu, "-cpu", "cortex-a9", "-r", KERNEL, ARGS.out / "yi-wifi-session", runtime]

    def refuse(self, reason, runtime=None, env=None, stdin=None):
        inputs = {"stdin": stdin} if stdin is not None else {"input": request(1, "stop")}
        p = subprocess.run(self.cmd(runtime), capture_output=True, timeout=3,
                           env=self.env if env is None else env, **inputs)
        self.assertEqual((p.returncode, p.stdout, p.stderr),
                         (1, b"", f"yi-wifi-session: {reason}\n".encode()))

    @contextmanager
    def session(self, prefix=(), stdout=subprocess.PIPE):
        with subprocess.Popen([*prefix, *self.cmd()], env=self.env, bufsize=0,
                              stdin=subprocess.PIPE, stdout=stdout, stderr=subprocess.PIPE) as p:
            try:
                yield p
            finally:
                if p.poll() is None:
                    p.kill()

    def exchange(self, p, n, command, payload, kind="OK", fd=None):
        self.assertEqual(p.stdin.write(request(n, command)), len(request(n, command)))
        self.assertEqual(read_frame(p.stdout.fileno() if fd is None else fd),
                         response(n, payload, kind))

    def finish(self, p, code=0, err=b""):
        self.assertEqual(p.wait(timeout=3), code)
        if p.stdout is not None and not p.stdout.closed:
            self.assertEqual(p.stdout.read(), b"")
        self.assertEqual(p.stderr.read(), err)

    def test_static_arm_elf(self):
        elf = subprocess.check_output(["readelf", "-W", "-h", "-A", "-l", "-d",
                                       ARGS.out / "yi-wifi-session"], text=True)
        self.assertRegex(elf, r"Machine:\s+ARM")
        self.assertIn("Version5 EABI, hard-float ABI", elf)
        self.assertIn('Tag_CPU_name: "cortex-a9"', elf)
        self.assertNotIn("INTERP", elf)
        self.assertNotIn("(NEEDED)", elf)
        self.assertIn("There is no dynamic section", elf)

    def test_forced_command_and_pty(self):
        env = self.env.copy()
        del env["SSH_ORIGINAL_COMMAND"]
        self.refuse("expected-original-command-yid1", env=env)
        for command in ("", "YID1", " yid1", "yid1 ", "yid1\n", "yid1 ping"):
            self.refuse("expected-original-command-yid1",
                        env=dict(env, SSH_ORIGINAL_COMMAND=command))
        self.refuse("pty-not-allowed", env=dict(self.env, SSH_TTY="/dev/pts/99999"))
        master, slave = pty.openpty()
        try:
            self.refuse("pty-not-allowed", stdin=slave)
        finally:
            os.close(slave)
            os.close(master)
        self.assertFalse(self.stop.exists())

    def test_invalid_runtime(self):
        for name in ("/tmp", "yi-wifi-debug.relative", "/tmp/yi-wifi-debug.",
                     str(self.runtime) + "/", str(self.runtime) + "/..",
                     "/tmp/../tmp/" + self.runtime.name):
            self.refuse("invalid-runtime", runtime=name)
        link = self.runtime.with_name(self.runtime.name + "-link")
        link.symlink_to(self.runtime, target_is_directory=True)
        self.addCleanup(link.unlink)
        self.refuse("invalid-runtime", runtime=link)
        for mode in (0o710, 0o1700):
            self.runtime.chmod(mode)
            self.refuse("invalid-runtime")

    def test_non_tmpfs_runtime(self):
        with tempfile.TemporaryDirectory(prefix="yi-wifi-disk.", dir=Path.home()) as disk:
            if subprocess.check_output(["stat", "-f", "-c", "%T", disk], text=True) == "tmpfs\n":
                self.skipTest("home directory is already on tmpfs")
            subprocess.run(["mount", "--bind", disk, self.runtime], check=True)
            try:
                self.active.touch()
                self.refuse("invalid-runtime")
            finally:
                subprocess.run(["umount", self.runtime], check=True)

    def test_bad_active_and_existing_stop(self):
        self.active.unlink()
        self.refuse("inactive-runtime")
        self.active.write_text("not empty")
        self.refuse("inactive-runtime")
        self.active.unlink()
        self.active.symlink_to("/absent")
        self.refuse("inactive-runtime")
        self.active.unlink()
        self.active.touch()
        self.stop.symlink_to("/absent")
        self.refuse("stopped")

    def test_real_telemetry_and_stop(self):
        with self.session() as p:
            self.exchange(p, 1, "ping", "pong")
            for n, command in enumerate(("status", "usb"), 2):
                before = real_modules()
                p.stdin.write(request(n, command))
                packet = read_frame(p.stdout.fileno()).decode()
                prefix = f"\x18\nYID1 OK {n:032x} "
                self.assertTrue(packet.startswith(prefix), packet)
                fields = dict(v.split("=", 1) for v in packet[len(prefix):-1].split(";"))
                self.assertEqual(fields.get("kernel"), KERNEL if command == "status" else None)
                self.assertIn(fields["modules"], (before, real_modules()))
            self.exchange(p, 4, "shell", "unknown-command", "ERR")
            # SSH input half-close with a buffered command still allows an ACK.
            p.stdin.write(request(5, "stop") + request(6, "ping"))
            p.stdin.close()
            self.assertEqual(read_frame(p.stdout.fileno()), response(5, "stopping"))
            self.finish(p)
        s = self.stop.lstat()
        self.assertTrue(stat.S_ISREG(s.st_mode))
        self.assertEqual(s.st_size, 0)
        self.refuse("stopped")

    def test_lock_disconnect_and_reconnect(self):
        with self.session() as p:
            self.exchange(p, 1, "ping", "pong")
            self.refuse("already-running")
            self.exchange(p, 2, "ping", "pong")
            p.stdin.write(request(3, "stop")[:-1])
            p.stdin.close()
            self.finish(p)
        self.assertFalse(self.stop.exists())
        with self.session() as p:
            self.exchange(p, 4, "ping", "pong")
            p.stdout.close()
            self.finish(p)
        with self.session() as p:
            self.exchange(p, 5, "ping", "pong")
            p.stdin.close()
            self.finish(p)
        self.assertFalse(self.stop.exists())

    def test_local_revoke_while_idle(self):
        with self.session() as p:
            self.exchange(p, 1, "ping", "pong")
            self.active.unlink()
            self.finish(p)
        self.refuse("inactive-runtime")
        self.assertFalse(self.stop.exists())

    def test_local_revoke_before_handling_stop(self):
        with self.session() as p:
            self.exchange(p, 1, "ping", "pong")
            self.active.unlink()
            self.active.touch()  # A different active inode cannot revive this process.
            try:
                p.stdin.write(request(2, "stop"))
            except BrokenPipeError:
                pass
            self.finish(p)
        self.assertFalse(self.stop.exists())

    def test_external_stop_revokes_idle_session(self):
        with self.session() as p:
            self.exchange(p, 1, "ping", "pong")
            self.stop.touch()
            self.finish(p)
        self.refuse("stopped")

    def test_backpressure_does_not_commit_stop(self):
        rd, wr = os.pipe()
        try:
            with self.session(stdout=wr) as p:
                self.exchange(p, 1, "ping", "pong", fd=rd)
                self.assertFalse(os.get_blocking(wr))
                while True:
                    try:
                        os.write(wr, b"x" * 4096)
                    except BlockingIOError:
                        break
                p.stdin.write(request(2, "stop"))
                self.finish(p)
        finally:
            os.close(wr)
            os.close(rd)
        self.assertFalse(self.stop.exists())

    def test_failed_creation_after_ack(self):
        with self.session(prefix=("setpriv", "--bounding-set=-dac_override")) as p:
            self.exchange(p, 1, "ping", "pong")
            self.runtime.chmod(0o500)
            try:
                self.exchange(p, 2, "stop", "stopping")
                self.finish(p, 1, b"yi-wifi-session: stop-create-failed\n")
            finally:
                self.runtime.chmod(0o700)
        self.assertFalse(self.stop.exists())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qemu", default="qemu-arm-static")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--parent-namespace", help=argparse.SUPPRESS)
    ARGS = parser.parse_args()
    mount_namespace = os.readlink("/proc/self/ns/mnt")
    if ARGS.parent_namespace is None:
        os.execvp("unshare", ["unshare", "-Ur", "-m", "--propagation", "private",
                              "sh", "-ec", 'mount -t tmpfs -o mode=1777,nosuid,nodev tmpfs /tmp; exec "$@"',
                              "yi-wifi-test", sys.executable, __file__, *sys.argv[1:],
                              "--parent-namespace", mount_namespace])
    if ARGS.parent_namespace == mount_namespace:
        parser.error("test requires a private mount namespace")
    unittest.main(argv=[sys.argv[0]], verbosity=2)
