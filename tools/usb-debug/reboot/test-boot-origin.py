"""19i: does the RTOS marker select a cold boot? No restore or device I/O."""
from importlib import import_module
import sys
import unittest

usb = import_module("test-usb-handoff")
MARKER = 0xA0000020
SELECT, COMPARE = 0xA03CED08, 0xA04A1E24
RAM, NAND, SIGNAL = 0xA03C7764, 0xA03C71A8, 0xA03CED38


class Origin(usb.UsbBench):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        bst = usb.image("bst", "dcb31946b6c7e7ef11be09913e088ace60937bdc93bd5264dd8dd259cda051ab")
        cls.tag = bst[0x610:0x620]

    def setUp(self):
        super().setUp()
        self.cpu.mem_map(0xA0000000, 4096)
        self.assertEqual(self.tag, b"AmbarellaCamera\0")

    def check_origin(self, marker, reference, expected):
        self.cpu.mem_write(MARKER, marker + reference)
        self.assertEqual(self.call(COMPARE), int(expected == RAM))
        # Enter after the worker's wait. Stop before executing any restore.
        arg = self.call(SELECT, stop=expected)
        if expected == RAM:
            self.assertEqual(arg, 3)
        self.assertEqual(self.cpu.mem_read(MARKER, 32), marker + reference)
        # Simulate success at this entry only. Both branches reach the same
        # notification; observing it does not identify which branch ran.
        self.stubs[expected] = 0
        self.run_to(expected, SIGNAL)
        self.assertEqual(self.cpu.reg_read(usb.UC_ARM_REG_R1), 2)

    def test_equal_bst_tags(self):
        self.check_origin(self.tag, self.tag, RAM)

    def test_last_byte_mismatch(self):
        self.check_origin(self.tag[:-1] + b"\x01", self.tag, NAND)

    def test_absent_marker(self):
        self.check_origin(b"\xff" * 16, self.tag, NAND)

    def test_erased_pair(self):
        self.check_origin(b"\xff" * 16, b"\xff" * 16, NAND)

    def test_equal_zeroes_are_not_a_cold_boot(self):
        self.check_origin(bytes(16), bytes(16), RAM)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test-boot-origin.py base-parts [-v]")
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
