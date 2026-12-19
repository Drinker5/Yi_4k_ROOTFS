"""Offline regression: the stock-only linker cannot accept exact 2749r raw.

No Keystone execution, firmware output, device or SD access. The fake module is
only sufficient to import Section; neither assembler nor redirect is invoked.
"""
import hashlib
import sys
import types
import unittest
from pathlib import Path

stub = types.ModuleType("keystone")
stub.Ks = lambda *_args: None
stub.KS_ARCH_ARM = 1
stub.KS_MODE_ARM = 1
sys.modules["keystone"] = stub
import rtos_link

EXPECTED = "38b88f9d87ba92f4b183f5268c4c61ec721343047c74a34025707e3abd4865c9"


class ExactBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if len(sys.argv) != 2:
            raise RuntimeError("supply exact 2749r raw path")
        cls.raw = Path(sys.argv.pop()).read_bytes()
        if len(cls.raw) != 7491432 or hashlib.sha256(cls.raw).hexdigest() != EXPECTED:
            raise RuntimeError("2749r raw size/hash mismatch")

    def test_link_refuses_already_integrated_raw(self):
        with self.assertRaisesRegex(ValueError, "unexpected RTOS base"):
            rtos_link.link(self.raw, recovery=True, teardown=True,
                           automatic=True, pool_guard=True)
        print("PASS exact 2749r rejected by stock-only link before allocation")

    def test_section_rejects_occupied_existing_regions(self):
        occupied = [
            (lo, hi, sum(byte != 0 for byte in self.raw[lo-rtos_link.BASE:hi-rtos_link.BASE]))
            for lo, hi in (*rtos_link.REGIONS, (rtos_link.STATE, rtos_link.STATE + 56))
        ]
        self.assertTrue(any(count for _, _, count in occupied))
        with self.assertRaisesRegex(ValueError, "occupied region"):
            rtos_link.Section(self.raw)
        print("PASS section refuses occupied 2749r reservations:", occupied)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2)
