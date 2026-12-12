import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import files_snapshot as files


class FilesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "camera"
        self.dest = self.root.with_name("backup")
        (self.root / "DCIM" / "empty").mkdir(parents=True)
        (self.root / "wifi.conf").write_bytes(b"sample")
        (self.root / "rtmp.log").touch()
        hidden = self.root / "System Volume Information"
        hidden.mkdir()
        (hidden / "index").write_bytes(b"1")
        self.volume = self.enterContext(patch.object(files, "volume", return_value=self.root))

    def test_roundtrip_and_no_overwrite(self):
        files.snapshot(self.dest, True)
        self.assertTrue((self.dest / "card/DCIM/empty").is_dir())
        self.assertEqual((self.dest / "card/rtmp.log").read_bytes(), b"")
        files.snapshot(self.dest, False)
        with self.assertRaises(FileExistsError):
            files.snapshot(self.dest, True)
        (self.dest / "card/System Volume Information/index").unlink()
        with self.assertRaisesRegex(ValueError, "1 missing"):
            files.snapshot(self.dest, False)

    def test_refuse_autostart(self):
        for name in ("BOOTCMD.SH", "AutoExec.ash", "FIRMWARE.BIN", "yi-wifi-debug"):
            with self.subTest(name=name):
                path = self.root / name
                path.touch()
                with self.assertRaisesRegex(ValueError, "startup"):
                    files.scan(self.root)
                path.unlink()

    def test_change_during_backup(self):
        def detect(_):
            if self.volume.call_count == 2:
                (self.root / "wifi.conf").write_bytes(b"edited")
            return self.root

        self.volume.side_effect = detect
        with self.assertRaisesRegex(ValueError, "1 changed"):
            files.snapshot(self.dest, True)
        self.assertFalse((self.dest / "manifest.json").exists())

    def test_volume_changed(self):
        self.volume.side_effect = [self.root, self.root.with_name("other")]
        with self.assertRaisesRegex(RuntimeError, "drive changed"):
            files.snapshot(self.dest, True)
        self.assertFalse((self.dest / "manifest.json").exists())

    def test_addition_after_backup(self):
        files.snapshot(self.dest, True)
        (self.root / "DCIM/new.mp4").write_bytes(b"new")
        with self.assertRaisesRegex(ValueError, "1 added"):
            files.snapshot(self.dest, False)


if __name__ == "__main__":
    unittest.main()
