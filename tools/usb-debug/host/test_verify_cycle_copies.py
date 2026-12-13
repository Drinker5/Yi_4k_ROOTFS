"""Offline tests using only synthetic temporary PC data, never a camera."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import files_snapshot
import verify_cycle_copies as verifier


class CopyVerificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="yi-offline-copies-")
        self.root = Path(self.temp.name).resolve()
        project = Path(__file__).resolve().parents[3]
        if self.root == project or project in self.root.parents:
            self.temp.cleanup()
            self.fail("temporary directory must be outside the project")
        self.a, self.b = self.root / "a", self.root / "b"
        for root in (self.a, self.b):
            (root / "DCIM" / "empty").mkdir(parents=True)
            (root / "DCIM" / "photo.bin").write_bytes(b"synthetic photo")
            (root / "wifi.conf").write_bytes(b"synthetic configuration")
        self.manifest = self.root / "manifest.json"
        self.manifest.write_text(json.dumps(files_snapshot.scan(self.a)), encoding="utf-8")
        self.digest = hashlib.sha256(self.manifest.read_bytes()).hexdigest()

    def tearDown(self):
        self.temp.cleanup()

    def verify(self, a=None, b=None, manifest=None, digest=None):
        return verifier.verify(a or self.a, b or self.b, manifest or self.manifest, digest)

    def test_two_sequential_synthetic_cycles(self):
        # Two independent verification invocations, not two camera boots.
        self.assertEqual(self.verify(digest=self.digest), "matched")
        (self.b / "DCIM" / "photo.bin").write_bytes(b"second observation")
        self.assertEqual(self.verify(digest=self.digest), "mismatch")
        (self.b / "DCIM" / "photo.bin").write_bytes(b"synthetic photo")
        self.assertEqual(self.verify(digest=self.digest), "matched")

    def test_mismatch_and_shared_error(self):
        for root in (self.a, self.b):
            (root / "DCIM" / "photo.bin").write_bytes(b"same wrong data")
        self.assertEqual(self.verify(), "mismatch")

    def test_empty_directory_and_extra_file(self):
        (self.b / "DCIM" / "empty").rmdir()
        self.assertEqual(self.verify(), "mismatch")
        (self.b / "DCIM" / "extra").write_bytes(b"")
        self.assertEqual(self.verify(), "mismatch")

    def test_both_scanned_even_if_first_differs(self):
        (self.a / "DCIM" / "photo.bin").write_bytes(b"wrong")
        (self.b / "wifi.conf").unlink()
        self.assertEqual(self.verify(), "unverifiable")

    def test_manifest_validation_and_hash(self):
        self.assertEqual(self.verify(digest="0" * 64), "unverifiable")
        self.assertEqual(self.verify(digest="bad"), "unverifiable")
        for data in ('{"DCIM/":null,"DCIM/":null}', '{"../x":"bad"}',
                     '{"DCIM/":null,"dcim/":null,"wifi.conf":"' + "a" * 64 + '"}',
                     '{"DCIM/":null,"DCIM/x":"' + "a" * 64 + '"}'):
            self.manifest.write_text(data, encoding="utf-8")
            self.assertEqual(self.verify(), "unverifiable")

    def test_same_nested_and_manifest_inside(self):
        self.assertEqual(self.verify(b=self.a), "unverifiable")
        self.assertEqual(self.verify(b=self.a / "DCIM"), "unverifiable")
        inside = self.a / "manifest.json"
        inside.write_bytes(self.manifest.read_bytes())
        self.assertEqual(self.verify(manifest=inside), "unverifiable")

    def test_cross_tree_hardlink(self):
        target = self.b / "DCIM" / "photo.bin"
        target.unlink()
        try:
            os.link(self.a / "DCIM" / "photo.bin", target)
        except OSError:
            self.skipTest("hard links unavailable")
        with mock.patch.object(verifier, "_manifest", side_effect=AssertionError("read manifest")), \
             mock.patch.object(files_snapshot, "scan", side_effect=AssertionError("read copy")):
            self.assertEqual(self.verify(), "unverifiable")

    def test_within_tree_hardlink_rejected_before_reading(self):
        target = self.a / "DCIM" / "another.bin"
        try:
            os.link(self.a / "DCIM" / "photo.bin", target)
        except OSError:
            self.skipTest("hard links unavailable")
        with mock.patch.object(verifier, "_manifest", side_effect=AssertionError("read manifest")), \
             mock.patch.object(files_snapshot, "scan", side_effect=AssertionError("read copy")):
            self.assertEqual(self.verify(), "unverifiable")

    def test_ambiguous_names_rejected_before_reading(self):
        for name in ("bad.", "bad ", "CON", "x:y"):
            data = files_snapshot.scan(self.a)
            data["DCIM/" + name] = "a" * 64
            self.manifest.write_text(json.dumps(data), encoding="utf-8")
            with mock.patch.object(files_snapshot, "scan", side_effect=AssertionError("read copy")):
                self.assertEqual(self.verify(), "unverifiable")

        # Windows cannot create trailing-dot names normally; simulate directory listing.
        bad = self.a / "DCIM" / "bad."
        original = Path.iterdir

        def listing(path):
            entries = list(original(path))
            if path == self.a / "DCIM":
                entries.append(bad)
            return iter(entries)

        with mock.patch.object(Path, "iterdir", listing), \
             mock.patch.object(verifier, "_manifest", side_effect=AssertionError("read manifest")), \
             mock.patch.object(files_snapshot, "scan", side_effect=AssertionError("read copy")):
            self.assertEqual(self.verify(), "unverifiable")

    def test_ancestor_checked_before_descendant(self):
        parent = self.root / "untrusted"
        child = parent / "child"
        parent.mkdir()
        child.mkdir()
        original = Path.lstat
        visited = []

        def lstat(path, *args, **kwargs):
            visited.append(path)
            if path == child:
                raise AssertionError("accessed child of unverified ancestor")
            info = original(path, *args, **kwargs)
            if path == parent:
                return mock.Mock(st_mode=info.st_mode, st_file_attributes=0x400)
            return info

        with mock.patch.object(Path, "lstat", lstat):
            self.assertEqual(self.verify(a=child), "unverifiable")
        self.assertIn(parent, visited)
        self.assertNotIn(child, visited)

    def test_repeated_arguments_rejected_without_reads(self):
        args = ["--copy-a", str(self.a), "--copy-b", str(self.b),
                "--manifest", str(self.manifest), "--manifest-sha256", self.digest]
        for option, value in (("--copy-a", str(self.a)), ("--copy-b", str(self.b)),
                              ("--manifest", str(self.manifest)),
                              ("--manifest-sha256", self.digest)):
            err = io.StringIO()
            with mock.patch.object(verifier, "verify", side_effect=AssertionError("access")), \
                 contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as result:
                verifier.main(args + [option + "=" + value])
            self.assertEqual(result.exception.code, 2)
            self.assertNotIn(str(self.root), err.getvalue())

    def test_old_python_fails_before_accessing_paths(self):
        err = io.StringIO()
        with mock.patch.object(verifier.sys, "version_info", (3, 10)), \
             mock.patch.object(verifier, "_local_path", side_effect=AssertionError("path accessed")), \
             contextlib.redirect_stderr(err):
            self.assertEqual(verifier.main(["--copy-a", str(self.a)]), 2)
            self.assertEqual(verifier.verify(self.a, self.b, self.manifest), "unverifiable")
        self.assertIn("Python 3.12 or newer", err.getvalue())
        self.assertNotIn(str(self.root), err.getvalue())

    def test_symbolic_link(self):
        link = self.b / "DCIM" / "link"
        try:
            link.symlink_to(self.a / "DCIM" / "photo.bin")
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assertEqual(self.verify(), "unverifiable")

    def test_scan_failure_and_reparse_point(self):
        with mock.patch.object(files_snapshot, "scan", side_effect=OSError("private path")):
            self.assertEqual(self.verify(), "unverifiable")
        real_lstat = Path.lstat
        target = self.b / "DCIM" / "photo.bin"

        def reparse(path, *args, **kwargs):
            info = real_lstat(path, *args, **kwargs)
            if path == target:
                return mock.Mock(st_mode=info.st_mode, st_dev=info.st_dev,
                                 st_ino=info.st_ino, st_file_attributes=0x400)
            return info

        with mock.patch.object(Path, "lstat", reparse):
            self.assertEqual(self.verify(), "unverifiable")

    def test_cli_status_and_no_path_leak(self):
        out = io.StringIO()
        args = ["--copy-a", str(self.a), "--copy-b", str(self.b),
                "--manifest", str(self.manifest)]
        with contextlib.redirect_stdout(out):
            self.assertEqual(verifier.main(args), 0)
        self.assertIn("NOT CONFIRMED", out.getvalue())
        self.assertIn("not independently authenticated", out.getvalue())
        self.assertNotIn(str(self.root), out.getvalue())
        (self.a / "DCIM" / "photo.bin").write_bytes(b"wrong")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(verifier.main(args), 1)
        (self.b / "wifi.conf").unlink()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(verifier.main(args), 2)
        self.assertNotIn(str(self.root), out.getvalue())


if __name__ == "__main__":
    unittest.main()
