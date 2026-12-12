"""Reboot client failure boundaries, using temporary PC directories only."""
from contextlib import nullcontext
import io
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import usb_reboot as rb


class Trial(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name) / "trial"
        self.root = self.dest.with_name("model")
        self.snap = self.dest.with_name("snapshot")
        self.root.mkdir()
        (self.root / "DCIM").mkdir()
        (self.root / "wifi.conf").write_bytes(b"sample")
        self.enterContext(patch.object(rb.files, "volume", return_value=self.root))
        self.enterContext(patch("sys.stdout", new=io.StringIO()))
        rb.files.snapshot(self.snap, True)
        rb.stage(self.dest)
        self.expected, self.ticket = rb.bundle(self.dest)
        self.camera = Mock()
        self.camera.sock.getsockname.return_value = ("192.168.100.7", 1234)
        self.names = {k: len(v) for k, v in self.expected.items()}
        self.names[rb.BEFORE] = 10
        self.connect = self.enterContext(patch.object(rb.api, "card", return_value=nullcontext(self.camera)))
        self.enterContext(patch.object(rb.api, "inventory", return_value=self.names))
        self.enterContext(patch.object(rb.api, "source_ip", return_value="192.168.100.7"))
        self.idle = self.enterContext(patch.object(rb.api, "idle"))
        self.check = self.enterContext(patch.object(rb, "preflight"))
        self.send = self.enterContext(patch.object(rb, "send"))
        self.enterContext(patch.object(rb.socket, "create_connection", return_value=nullcontext(None)))
        self.enterContext(patch.object(rb.api, "transfer", side_effect=self.transfer))

    def transfer(self, cam, data, name, size, output=None):
        if output is not None:
            output.write(b"1.50 0.02\n")
            return
        return rb.files.digest(self.dest / "card" / name)

    def test_once_even_if_reply_lost(self):
        self.send.side_effect = ConnectionError("lost PUT reply")
        with self.assertRaises(ConnectionError):
            rb.request(self.dest)
        with self.assertRaises(FileExistsError):
            rb.request(self.dest)
        self.connect.assert_called_once()
        self.send.assert_called_once_with(self.camera, self.ticket)

    def test_busy_or_disconnected(self):
        for error in (RuntimeError("recording"), TimeoutError(), ConnectionError()):
            self.idle.side_effect = error
            with self.assertRaises(type(error)):
                rb.request(self.dest)
        self.send.assert_not_called()

    def test_files_or_transfer_active(self):
        self.check.side_effect = subprocess.CalledProcessError(1, "pwsh")
        with self.assertRaises(subprocess.CalledProcessError):
            rb.request(self.dest)
        self.send.assert_not_called()

    def test_stale_or_conflicting_paths(self):
        for path in ("BOOTCMD.SH", "firmware.bin", rb.REQUEST, rb.AFTER, "yi18/go/"):
            self.names[path] = 1
            with self.assertRaises(RuntimeError):
                rb.request(self.dest)
            del self.names[path]
        self.send.assert_not_called()

    def test_missing_marker_or_changed_bundle(self):
        del self.names[rb.BEFORE]
        with self.assertRaises(ValueError):
            rb.request(self.dest)
        (self.dest / "card" / rb.START).write_bytes(b"changed")
        with self.assertRaises(ValueError):
            rb.request(self.dest)
        self.send.assert_not_called()

    def test_timeout_no_replay(self):
        first, since = rb.request(self.dest)
        self.assertEqual(first, 1.5)
        for error, expected in ((subprocess.TimeoutExpired("pwsh", 160), subprocess.TimeoutExpired),
                                (subprocess.CalledProcessError(1, "pwsh"), RuntimeError)):
            with patch.object(subprocess, "check_output", side_effect=error):
                with self.assertRaises(expected):
                    rb.wait_return(since)
            with self.assertRaises(FileExistsError):
                rb.request(self.dest)
        self.connect.assert_called_once()
        self.send.assert_called_once()

    def test_files_return_and_rollback(self):
        shutil.copytree(self.dest / "card" / "yi18", self.root / "yi18")
        shutil.copyfile(self.dest / "card" / rb.START, self.root / rb.START)
        (self.root / rb.BEFORE).write_bytes(b"1.50 0.02\n")
        (self.root / rb.REQUEST).write_bytes(self.ticket)
        with self.assertRaisesRegex(ValueError, "request verified .*missing boot evidence: yi18/after.txt"):
            rb.verify_return(self.dest, self.snap, "Files", 1.5)
        (self.root / rb.REQUEST).write_bytes(b"partial")
        with self.assertRaisesRegex(ValueError, "mismatch after reboot: yi18/request.txt"):
            rb.verify_return(self.dest, self.snap, "Files", 1.5)
        (self.root / rb.REQUEST).write_bytes(self.ticket)
        stale = self.root / "yi18/once"
        stale.mkdir()
        with self.assertRaisesRegex(ValueError, "unexpected trial paths"):
            rb.verify_return(self.dest, self.snap, "Files", 1.5)
        stale.rmdir()
        (self.root / rb.AFTER).write_bytes(b"2.13 0.01\n")
        rb.verify_return(self.dest, self.snap, "Files", 1.5)
        extra = self.root / "DCIM" / "new.jpg"
        extra.touch()
        with self.assertRaisesRegex(ValueError, "added"):
            rb.verify_return(self.dest, self.snap, "Files", 1.5)
        extra.unlink()
        (self.root / rb.START).unlink()
        for name in (rb.HASH, rb.SCRIPT, rb.REQUEST, rb.BEFORE, rb.AFTER):
            (self.root / name).unlink()
        (self.root / "yi18").rmdir()
        rb.files.snapshot(self.snap, False)


if __name__ == "__main__":
    unittest.main()
