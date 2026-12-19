"""Fail-closed tests that do not need firmware or the external packer."""
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BUILDER = Path(__file__).with_name("package-rtos.py")


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.parent, self.raw, self.packer = [root / n for n in ("parent", "raw", "packer")]
        for path in (self.parent, self.raw, self.packer):
            path.write_bytes(b"fixture")
        self.out = root / "out"
        sha = hashlib.sha256(b"fixture").hexdigest()
        self.args = ["--parent", str(self.parent), "--parent-sha256", sha,
                     "--parent-size", "7", "--rtos", str(self.raw),
                     "--rtos-sha256", sha, "--rtos-size", "7",
                     "--packer", str(self.packer), "--packer-sha256", sha,
                     "--purpose", "packaging-selftest", "--out-dir", str(self.out)]

    def invoke(self, args=None, optimized=False):
        return subprocess.run([sys.executable, "-O" if optimized else "-B", str(BUILDER),
                               *(args or self.args)], capture_output=True, text=True)

    def test_wrong_hash_refuses_without_output(self):
        args = self.args.copy()
        args[args.index("--rtos-sha256") + 1] = "0" * 64
        result = self.invoke(args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SHA-256 mismatch", result.stderr)
        self.assertFalse(self.out.exists())

    def test_wrong_size_refuses_without_output(self):
        args = self.args.copy()
        args[args.index("--parent-size") + 1] = "8"
        result = self.invoke(args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("size mismatch", result.stderr)
        self.assertFalse(self.out.exists())

    def test_invalid_structure_refuses_without_output(self):
        result = self.invoke()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("AssertionError", result.stderr)
        self.assertFalse(self.out.exists())

    def test_existing_directory_untouched(self):
        self.out.mkdir()
        marker = self.out / "marker"
        marker.write_bytes(b"untouched")
        result = self.invoke()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("already exists", result.stderr)
        self.assertEqual(marker.read_bytes(), b"untouched")

    def test_optimized_python_refused(self):
        result = self.invoke(optimized=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("assertions must be enabled", result.stderr)
        self.assertFalse(self.out.exists())


@unittest.skipUnless(os.environ.get("YI_PACKAGE_FIXTURE"), "YI_PACKAGE_FIXTURE not set")
class SyntheticPackerTests(unittest.TestCase):
    """Synthetic packer uses pre-extracted known files; no real packer is invoked."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.fixture = Path(os.environ["YI_PACKAGE_FIXTURE"])
        self.parent = self.fixture / "parent.bin"
        self.raw = self.fixture / "verify" / "_part_lrtos.a9s"

    def run_case(self, mode):
        tool = self.root / ("synthetic-" + mode + ".py")
        # A controlled subprocess can corrupt its own private copy or the final
        # image after extraction; the builder must reject both behaviors.
        source = f"""
import pathlib, shutil, sys
args = sys.argv
source = pathlib.Path({str(self.fixture / 'verify')!r})
parent = pathlib.Path({str(self.parent)!r})
mode = {mode!r}
if '-x' in args:
    dest = pathlib.Path(args[args.index('-d') + 1])
    for item in source.glob('*.a9s'):
        shutil.copyfile(item, dest / item.name)
    if mode == 'tool-swap':
        with open(__file__, 'a') as f: f.write('# changed\\n')
    if mode == 'final-mutation' and dest.name == 'verify':
        image = pathlib.Path(args[args.index('-f') + 1])
        with image.open('r+b') as f:
            f.seek(0)
            f.write(b'X')
    if mode in ('parent-mutation', 'control-mutation') and dest.name == 'verify':
        victim = dest.parent / ('parent.bin' if mode == 'parent-mutation' else 'control.bin')
        with victim.open('r+b') as f:
            f.seek(0)
            f.write(b'X')
else:
    dest = pathlib.Path(args[args.index('-f') + 1])
    shutil.copyfile(parent, dest)
"""
        tool.write_text(source, encoding="utf-8")
        h = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        out = self.root / ("out-" + mode)
        cmd = [sys.executable, "-B", str(BUILDER),
               "--parent", str(self.parent), "--parent-sha256", h(self.parent),
               "--parent-size", str(self.parent.stat().st_size),
               "--rtos", str(self.raw), "--rtos-sha256", h(self.raw),
               "--rtos-size", str(self.raw.stat().st_size),
               "--packer", str(tool), "--packer-sha256", h(tool),
               "--out-dir", str(out), "--purpose", "packaging-selftest"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        return result, out

    def test_synthetic_success(self):
        result, out = self.run_case("success")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((out / "manifest.json").is_file())

    def test_packer_copy_swap_rejected(self):
        result, out = self.run_case("tool-swap")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("private packer changed during", result.stderr)
        self.assertFalse((out / "manifest.json").exists())

    def test_final_mutation_rejected(self):
        result, out = self.run_case("final-mutation")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("final packaged image changed", result.stderr)
        self.assertFalse((out / "manifest.json").exists())

    def test_retained_parent_mutation_rejected(self):
        result, out = self.run_case("parent-mutation")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("retained parent/control changed", result.stderr)
        self.assertFalse((out / "manifest.json").exists())

    def test_retained_control_mutation_rejected(self):
        result, out = self.run_case("control-mutation")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("retained parent/control changed", result.stderr)
        self.assertFalse((out / "manifest.json").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
