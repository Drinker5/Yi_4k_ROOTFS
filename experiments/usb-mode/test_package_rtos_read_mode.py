import runpy
import unittest
from pathlib import Path


check_mode = runpy.run_path(
    str(Path(__file__).parent / "results" / "package-rtos.py")
)["check_shared_read_mode"]


class SharedReadMode(unittest.TestCase):
    def test_build_digits_can_change(self):
        for marker in (b"2748r\0", b"2749r\0", b"2751r\0"):
            check_mode(bytes(0x441ADC) + marker)

    def test_bad_mode_or_missing_terminator_rejected(self):
        for marker in (b"2749a\0", b"2749w\0", b"2749r+", b"2749r"):
            with self.subTest(marker=marker), self.assertRaisesRegex(ValueError, "read mode"):
                check_mode(bytes(0x441ADC) + marker)
