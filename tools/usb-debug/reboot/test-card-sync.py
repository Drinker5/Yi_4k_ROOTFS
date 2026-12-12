"""Offline stock RTOS AmpCFS_Sync: lower-level responses are modeled, not hardware."""
from importlib import import_module
import sys
import unittest

usb = import_module("test-usb-handoff")
SYNC = 0xA03D8EF8
MUTEX_GET, MUTEX_PUT = 0xA03BC46C, 0xA03BC498
LOWER, ERROR = 0xA0355B28, 0xA032E114


class SyncBench(usb.UsbBench):
    def setUp(self):
        super().setUp()
        self.cpu.mem_write(0xA1963BB8, b"\x01")  # initialized flag
        self.trace = []
        self.low_result = 0
        self.lock_result = 0
        self.unlock_result = 0
        self.stubs.update({MUTEX_GET: 0, MUTEX_PUT: 0, LOWER: 0, ERROR: 42})

    def hook(self, cpu, pc, size, data):
        r0, r1 = cpu.reg_read(usb.UC_ARM_REG_R0), cpu.reg_read(usb.UC_ARM_REG_R1)
        if pc == MUTEX_GET:
            self.trace.append(("lock", r0, r1))
            self.stubs[pc] = self.lock_result
        elif pc == LOWER:
            self.trace.append(("lower", r0, r1))
            if pc in self.stubs:
                self.stubs[pc] = self.low_result
        elif pc == MUTEX_PUT:
            self.trace.append(("unlock", r0))
            self.stubs[pc] = self.unlock_result
        elif pc == ERROR:
            self.trace.append(("error-detail",))
        elif pc == 0xA0344BC8:
            self.trace.append(("entry-write", r0, r1))
        elif pc == 0xA029BC84 and pc in self.stubs:
            # Model five slot descriptors; only slot 2 passes the stock filter.
            self.trace.append(("slot", r0))
            cpu.mem_write(r1, bytes([int(r0 == 2)]) + bytes(111))
        elif pc == 0xA0222E84:
            self.trace.append(("sync-return", r0))
        elif pc == 0xA02A70EC and r0 == 0xA0596310:
            self.trace.append(("sync-log", cpu.reg_read(usb.UC_ARM_REG_R2),
                               cpu.reg_read(usb.UC_ARM_REG_R3)))
        super().hook(cpu, pc, size, data)


class CardSync(SyncBench):
    def test_lower_result_propagation_for_c(self):
        # Execute 0xa032e284 -> 0xa033a674 and 0xa0339d00, stubbing
        # only 0xa0355b28: no claim about the physical card or its cache.
        for result, expected in ((0, 0), (1, 0xFFFFFFF4),
                                 (10, 0xFFFFFFF4), (0xFFFFFFFF, 0xFFFFFFF4)):
            with self.subTest(lower=result):
                self.trace.clear()
                self.low_result = result
                self.assertEqual(self.call(SYNC, ord("C"), 0), expected)
                self.assertEqual(self.trace[0], ("lock", 0xA1962584, 30000))
                self.assertIn(("lower", ord("C"), 0), self.trace)
                self.assertEqual(("error-detail",) in self.trace, result != 0)
                self.assertEqual(self.trace[-1], ("unlock", 0xA1962584))

    def test_lock_failure_skips_lower_and_unlock(self):
        self.lock_result = 1
        self.assertEqual(self.call(SYNC, ord("C"), 0), 0xFFFFFFFF)
        self.assertEqual(self.trace, [("lock", 0xA1962584, 30000)])

    def test_unlock_failure_does_not_change_success(self):
        self.unlock_result = 1
        self.assertEqual(self.call(SYNC, ord("C"), 0), 0)
        self.assertEqual(self.trace[-1], ("unlock", 0xA1962584))

    def test_stock_slot_walk_continues_after_c_sync_error(self):
        # Execute the stock walk and AmpCFS_Sync, with model descriptors and
        # model lower-layer failure; no inference about the real card state.
        self.stubs[0xA029BC84] = 0
        self.low_result = 7
        self.assertEqual(self.call(0xA0222E20), 0)
        self.assertEqual(self.trace, [
            ("slot", 0), ("slot", 1), ("slot", 2),
            ("lock", 0xA1962584, 30000), ("lower", ord("C"), 0),
            ("error-detail",), ("unlock", 0xA1962584),
            ("sync-return", 0xFFFFFFF4),
            ("sync-log", ord("C"), 0xFFFFFFF4),
            ("slot", 3), ("slot", 4),
        ])

    def test_modeled_dirty_entry_write_failure_through_real_lower_function(self):
        volume, context, entry = 0xA1B10000, 0xA1B18000, 0xA1B1D000
        del self.stubs[LOWER]
        self.stubs.update({0xA0354A84: context, 0xA035492C: volume,
                           0xA032FEE4: 0, 0xA032FF4C: 0,
                           0xA0354504: 0, 0xA033F170: 0,
                           0xA0344BC8: 7, 0xA033F1A0: 0})
        self.word(volume + 0x75C8, 1)
        self.word(volume + 0x61D8, 1)
        self.word(volume + 0x61E0, entry)
        self.word(entry, 4)
        self.assertEqual(self.call(SYNC, ord("C"), 0), 0xFFFFFFF4)
        self.assertEqual(self.read(context + 0x4D98), 7)
        self.assertEqual(self.read(entry), 4)  # dirty flags not cleared
        self.assertIn(("entry-write", entry + 88, 1), self.trace)
        self.assertEqual(self.trace[-2:], [("error-detail",),
                                          ("unlock", 0xA1962584)])
        self.trace.clear()
        self.stubs[0xA0344BC8] = 0
        self.assertEqual(self.call(SYNC, ord("C"), 0), 0)
        self.assertIn(("entry-write", entry + 88, 1), self.trace)
        self.assertEqual(self.read(entry), 0)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test-card-sync.py base-parts [-v]")
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
