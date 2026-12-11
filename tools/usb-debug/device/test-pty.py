#!/usr/bin/env python3
"""ARM Linux-user/QEMU regression. Only reads the base image; PTYs/state are local."""
import argparse
from contextlib import ExitStack, contextmanager
import errno
import os
from pathlib import Path
import pty
import select
import signal
import subprocess
import tempfile
import time
import unittest


FRAME = b"\x18\n"
ROOT = Path("/dev/shm")
KERNEL = "3.10.71"


def req(n, command):
    return f"YID1 REQ {n:032x} ".encode() + command


def reply(n, payload, kind="OK"):
    return FRAME + f"YID1 {kind} {n:032x} ".encode() + payload + b"\n"


def read_exact(fd, length, timeout=3):
    deadline = time.monotonic() + timeout
    data = b""
    while len(data) < length:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
            raise AssertionError(f"short read: {data!r}")
        chunk = os.read(fd, length - len(data))
        if not chunk:
            raise AssertionError(f"unexpected EOF after {data!r}")
        data += chunk
    return data


@contextmanager
def tty(root):
    master, slave = pty.openpty()
    link = root / "dev/ttyGS0"
    target = os.ttyname(slave)
    os.close(slave)
    try:
        link.symlink_to(target)
        yield master
    finally:
        os.close(master)
        link.unlink(missing_ok=True)


class Bench(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="yi-debug-", dir=ROOT)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.owned = self.root / "owned-serial"
        self.enable = self.root / "enable"
        self.modules = self.root / "proc/modules"
        self.modules.parent.mkdir()
        self.modules.write_bytes(b"")
        (self.root / "dev").mkdir()

    def qemu(self, prefix):
        return [ARGS.qemu, "-cpu", "cortex-a9", "-r", KERNEL, "-L", str(prefix)]

    def bench(self):
        return self.qemu(ARGS.rootfs) + [str(ARGS.out / "yi-usb-debug-pty"), str(self.root)]

    def run_checked(self, cmd, code, error=b""):
        result = subprocess.run(cmd, capture_output=True, timeout=4)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (code, b"", error))

    def refusal(self, code, reason):
        self.run_checked(self.bench(), code, f"yi-usb-debug: {reason}\n".encode())

    @contextmanager
    def daemon(self, *args):
        p = subprocess.Popen(self.bench() + list(args), stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        try:
            yield p
        finally:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait(timeout=2)
            p.stdout.close()
            p.stderr.close()

    def event(self, p, message):
        line = f"yi-usb-debug: {message}\n".encode()
        self.assertEqual(read_exact(p.stderr.fileno(), len(line)), line)

    def done(self, p, reason):
        out, err = p.communicate(timeout=3)
        self.assertEqual((p.returncode, out, err),
                         (0, b"", f"yi-usb-debug: {reason}\n".encode()))
        self.assertFalse(self.owned.exists())

    def exchange(self, master, n, command, payload, kind="OK", ending=b"\n"):
        os.write(master, FRAME + req(n, command) + ending)
        expected = reply(n, payload, kind)
        self.assertEqual(read_exact(master, len(expected)), expected)

    def test_elf_and_release_loader(self):
        for name in ("yi-usb-debug-camera-blocked", "yi-usb-debug-pty"):
            elf = subprocess.check_output(["readelf", "-W", "-h", "-A", "-l", "-d",
                                           ARGS.out / name], text=True)
            self.assertRegex(elf, r"Machine:\s+ARM")
            self.assertIn("Version5 EABI, hard-float ABI", elf)
            self.assertIn('Tag_CPU_name: "cortex-a9"', elf)
            self.assertNotIn("INTERP", elf)
            self.assertNotIn("(NEEDED)", elf)
            self.assertIn("There is no dynamic section", elf)
        busybox = ARGS.rootfs / "bin/busybox"
        elf = subprocess.check_output(["readelf", "-W", "-l", "-d", busybox], text=True)
        self.assertIn("/lib/ld-linux-armhf.so.3", elf)
        self.assertRegex(elf, r"\(NEEDED\).*\[libc\.so\.6\]")
        self.assertTrue((ARGS.rootfs / "lib/ld-linux-armhf.so.3").is_file())
        self.assertTrue((ARGS.rootfs / "lib/libc.so.6").is_file())
        self.assertEqual(subprocess.check_output(self.qemu(ARGS.rootfs) +
                                                [busybox, "uname", "-r"], timeout=4),
                         KERNEL.encode() + b"\n")

    def test_camera_fail_closed(self):
        # QEMU -L resolves the absolute marker against this throwaway prefix.
        tmp = self.root / "tmp"
        tmp.mkdir()
        fn = tmp / "yi-usb-debug.enable"
        cmd = self.qemu(self.root) + [str(ARGS.out / "yi-usb-debug-camera-blocked")]
        self.run_checked(cmd, 0)
        fn.touch()
        self.run_checked(cmd, 12, b"yi-usb-debug: owner_unknown\n")
        self.run_checked(cmd + [str(self.root)], 18, b"yi-usb-debug: no arguments accepted\n")
        self.assertEqual(fn.read_bytes(), b"")
        fn.write_text("invalid")
        self.run_checked(cmd, 10, b"yi-usb-debug: bad-marker\n")

    def test_opt_in_and_no_stealing(self):
        self.run_checked(self.bench(), 0)
        self.assertFalse(self.owned.exists())
        self.enable.write_text("not empty")
        self.refusal(10, "bad-marker")
        self.enable.unlink()
        self.enable.symlink_to("missing")
        self.refusal(10, "bad-marker")
        self.enable.unlink()
        self.enable.touch()
        self.modules.unlink()
        self.refusal(12, "modules-unavailable")
        (self.root / "files-active").touch()
        self.refusal(13, "files-active")
        (self.root / "files-active").unlink()
        for raw, code, reason in (
            (b"g_mass_storage 33 0 - Live 0\n", 13, "files-active"),
            (b"g_ether 33 0 - Live 0\n", 14, "g_ether-active"),
            (b"g_serial 33 0 - Live 0\n", 15, "udc-busy"),
        ):
            self.modules.write_bytes(raw)
            self.refusal(code, reason)
            self.assertEqual(self.modules.read_bytes(), raw)
            self.assertFalse(self.owned.exists())
        self.modules.touch()
        self.modules.write_bytes(b"")
        (self.root / "udc-busy").touch()
        self.refusal(15, "udc-busy")
        (self.root / "udc-busy").unlink()
        self.owned.write_bytes(b"foreign")
        self.refusal(15, "udc-busy")
        self.assertEqual(self.owned.read_bytes(), b"foreign")
        self.owned.unlink()
        self.assertFalse(self.owned.exists())

    def test_start_failures(self):
        self.enable.touch()
        with tty(self.root):
            failure = self.root / "module-fail"
            failure.touch()
            self.refusal(16, "module-failed")
            self.assertTrue(failure.exists())
            self.assertFalse(self.owned.exists())
            failure.unlink()
        self.refusal(17, "ttyGS0-unavailable")
        self.assertFalse(self.owned.exists())
        (self.root / "dev/ttyGS0").symlink_to("/dev/ttyGS0")
        self.refusal(17, "ttyGS0-unavailable")
        self.assertFalse(self.owned.exists())

    def test_session_framing_telemetry_and_stop(self):
        self.enable.touch()
        raw = b"unrelated 80 0 - Live 0\nu_serial 22 0 - Live 0\nlibcomposite 33 0 - Live 0\n"
        self.modules.write_bytes(raw)
        phy = self.root / "proc/ambarella/usbphy0"
        phy.parent.mkdir()
        phy.write_text("device\n")
        udc = self.root / "sys/class/udc/fake.0"
        udc.mkdir(parents=True)
        (udc / "state").write_text("configured\n")
        (udc / "function").write_text("ambiguous;value=should-not-be-sent\n")
        (udc / "current_speed").write_text("high-speed\n")
        with tty(self.root) as master, self.daemon() as p:
            self.event(p, "ready")
            self.assertTrue(self.owned.exists())
            self.refusal(11, "already-running")
            self.exchange(master, 1, b"ping", b"pong", ending=b"\r\n")
            fields = b"modules=u_serial,libcomposite,g_serial;phy.mode=device"
            fields += b";udc.state=configured;udc.current_speed=high-speed"
            self.exchange(master, 2, b"status", b"kernel=3.10.71;" + fields)
            self.exchange(master, 3, b"usb", fields)
            self.exchange(master, 4, b"shell", b"unknown-command", "ERR")
            self.exchange(master, 5, b"x" * 32, b"unknown-command", "ERR")
            upper_id = b"YID1 REQ " + f"{0xABC:032X}".encode() + b" stop\n"
            corrupt = (b"\n\r\n" + req(80, b"stop\0") + b"\n" + req(81, b"st\xffop") +
                       b"\n" + req(82, b"stop\r ") + b"\n" + req(83, b" stop") +
                       b"\n" + req(84, b"STOP") + b"\n" + req(85, b"x" * 33) +
                       b"\n" + upper_id +
                       b"YID1 REQ " + b"0" * 31 + b" stop\n" +
                       b"x" * 128 + req(86, b"stop") + b"\n")
            os.write(master, corrupt)
            self.assertFalse(select.select([master], [], [], 0.1)[0])
            # A syntactically complete old stop lacked LF; CAN must cancel it.
            os.write(master, FRAME + req(87, b"stop"))
            self.exchange(master, 6, b"ping", b"pong")
            # The USB diagnostic opens its sources anew on each request.
            self.modules.unlink()
            (udc.parent / "other.1").mkdir()
            self.exchange(master, 7, b"usb", b"modules=unavailable;phy.mode=device")
            os.write(master, FRAME + req(8, b"stop") + b"\n" + FRAME + req(9, b"ping") + b"\n")
            expected = reply(8, b"stopping")
            self.assertEqual(read_exact(master, len(expected)), expected)
            self.done(p, "stopped")
            try:
                tail = os.read(master, 256)
            except OSError as err:
                self.assertEqual(err.errno, errno.EIO)
            else:
                self.assertEqual(tail, b"")
        self.assertTrue(self.enable.exists())
        self.modules.write_bytes(raw)
        with tty(self.root) as master, self.daemon() as p:
            self.event(p, "ready")
            self.exchange(master, 10, b"ping", b"pong")
            self.exchange(master, 11, b"stop", b"stopping")
            self.done(p, "stopped")
        self.assertEqual(self.modules.read_bytes(), raw)

    def test_reconnect_and_signal(self):
        self.enable.touch()
        with self.daemon() as p:
            with tty(self.root) as master:
                self.event(p, "ready")
                self.exchange(master, 1, b"ping", b"pong")
                os.write(master, FRAME + req(88, b"st"))
            self.event(p, "disconnected")
            self.assertTrue(self.owned.exists())
            self.assertIsNone(p.poll())
            with tty(self.root) as master:
                self.event(p, "ready")
                os.write(master, b"op\n")
                self.exchange(master, 2, b"ping", b"pong")
                self.exchange(master, 3, b"stop", b"stopping")
                self.done(p, "stopped")
        with tty(self.root) as master, self.daemon() as p:
            self.event(p, "ready")
            self.exchange(master, 4, b"ping", b"pong")
            p.send_signal(signal.SIGTERM)
            self.done(p, "interrupted")

    def test_adapter_explicit_slave(self):
        self.enable.touch()
        with tty(self.root) as master:
            path = os.readlink(self.root / "dev/ttyGS0")
            (self.root / "dev/ttyGS0").unlink()
            with self.daemon(path) as p:
                self.event(p, "ready")
                self.exchange(master, 1, b"ping", b"pong")
                self.exchange(master, 2, b"stop", b"stopping")
                self.done(p, "stopped")
        # A fixed target must not reopen an unrelated PTY after number reuse.
        with ExitStack() as stack:
            with tty(self.root) as master:
                path = os.readlink(self.root / "dev/ttyGS0")
                p = stack.enter_context(self.daemon(path))
                self.event(p, "ready")
                self.exchange(master, 3, b"ping", b"pong")
            self.done(p, "disconnected")

    def test_foreign_replacement_survives_cleanup(self):
        self.enable.touch()
        with tty(self.root) as master, self.daemon() as p:
            self.event(p, "ready")
            self.owned.unlink()
            self.owned.write_bytes(b"replacement")
            self.exchange(master, 1, b"stop", b"stopping")
            out, err = p.communicate(timeout=3)
            self.assertEqual((p.returncode, out, err),
                             (18, b"", b"yi-usb-debug: module-release-failed\n"))
            self.assertEqual(self.owned.read_bytes(), b"replacement")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qemu", default="qemu-arm-static")
    parser.add_argument("--rootfs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    ARGS = parser.parse_args()
    ARGS.rootfs = ARGS.rootfs.resolve(strict=True)
    ARGS.out = ARGS.out.resolve(strict=True)
    unittest.main(argv=[__file__], verbosity=2)
