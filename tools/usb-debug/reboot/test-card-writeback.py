"""Offline ARM writeback path; all volume, cache and driver responses are models."""
from importlib import import_module
import sys
import unittest

sync = import_module("test-card-sync")
usb = sync.usb

VOLUME, CONTEXT, ENTRY = 0xA1B10000, 0xA1B18000, 0xA1B1D000
CACHE, DATA, TABLE, CALLBACK = 0xA1B1E000, 0xA1B1F000, 0xA1B20000, 0xA1B21000
DRIVE = 1  # model drive id; not a claim about the live C: mapping


class WritebackBench(sync.SyncBench):
    def setUp(self):
        super().setUp()
        del self.stubs[sync.LOWER]
        self.stubs.update({
            0xA0354A84: CONTEXT, 0xA035492C: VOLUME,
            0xA032FEE4: 0, 0xA032FF4C: 0,
            0xA0354504: 0, 0xA033F170: 0, 0xA033F1A0: 0,
            0xA03518B8: 0,  # model name conversion
            0xA033B410: 1, 0xA033B458: 0, 0xA033E76C: 0,
            0xA033E5E4: 0, 0xA033DAC0: 0,
            0xA0338DC0: 0, 0xA03387AC: 0, 0xA0338F88: 0,
            0xA0338068: 0,
        })
        self.word(VOLUME, 512)
        self.word(VOLUME + 0x14, 200)
        self.word(VOLUME + 0x38, 100)
        self.word(VOLUME + 0x75C8, 1)
        self.word(VOLUME + 0x758C, 1)  # model write-through cache policy
        self.word(VOLUME + 0x7634, DRIVE)
        self.cpu.mem_write(VOLUME + 0x28, b"\x09")  # model 512-byte sectors
        self.word(VOLUME + 0x61D8, 1)
        self.word(VOLUME + 0x61E0, ENTRY)
        self.word(ENTRY, 4)
        self.word(ENTRY + 88 + 0x22C, VOLUME)
        self.word(ENTRY + 88 + 0x238, 100)
        self.word(CACHE + 4, DATA)
        self.word(CACHE + 8, DATA)
        self.word(CACHE + 0x18, 7)
        self.calls = []
        self.response = 0
        self.completed = 1

    def hook(self, cpu, pc, size, data):
        r = cpu.reg_read
        if pc == 0xA033E76C:
            self.word(r(usb.UC_ARM_REG_R2), CACHE)
        elif pc == 0xA033E5E4:
            self.word(CACHE, 2)
            self.word(CACHE + 12, DATA)
            self.word(CACHE + 16, DATA + 31)
        elif pc == 0xA0338F88:
            sp = r(usb.UC_ARM_REG_SP)
            self.word(self.read(sp), r(usb.UC_ARM_REG_R1))
            self.word(self.read(sp + 4), r(usb.UC_ARM_REG_R2))
        elif pc == CALLBACK and pc in self.stubs:
            sp = r(usb.UC_ARM_REG_SP)
            count = r(usb.UC_ARM_REG_R3)
            self.calls.append((r(usb.UC_ARM_REG_R0), r(usb.UC_ARM_REG_R1),
                               r(usb.UC_ARM_REG_R2), count))
            self.word(self.read(sp), self.completed)
            self.stubs[CALLBACK] = self.response
        elif pc in (0xA0344C04, 0xA0355BC4, 0xA0353910, 0xA033DFC0,
                    0xA033962C, 0xA0339624, 0xA03396DC, 0xA03384B8):
            self.trace.append((hex(pc), r(usb.UC_ARM_REG_R0)))
        super().hook(cpu, pc, size, data)


class Writeback(WritebackBench):
    def setUp(self):
        super().setUp()
        # Synthetic binding for the original 19m callback fault injections only.
        self.stubs[CALLBACK] = 0
        self.word(0xA14C21D8 + DRIVE * 88 + 0x10C, TABLE)
        self.word(TABLE + 0x18, CALLBACK)
        self.word(0xA14C21D8 + DRIVE * 64 + 0x68C, DRIVE)
        self.word(0xA14C21D8 + DRIVE * 64 + 0x6A0, 1000)

    def check_write(self, error=0):
        self.assertEqual(self.calls, [(DRIVE, DATA, 7, 1)])
        self.assertIn(("entry-write", ENTRY + 88, 1), self.trace)
        self.assertEqual(self.read(CONTEXT + 0x4D98), error)
        self.assertEqual(self.read(CACHE) & 2, 2 if error else 0)
        self.assertEqual(self.read(ENTRY) & 4, 4 if error else 0)

    def test_complete_block(self):
        self.assertEqual(self.call(sync.SYNC, ord("C"), 0), 0)
        self.check_write()

    def test_short_write(self):
        self.completed = 0
        self.assertEqual(self.call(sync.SYNC, ord("C"), 0), 0xFFFFFFF4)
        self.check_write(17)

    def test_driver_error(self):
        self.response, self.completed = 1, 0
        self.assertEqual(self.call(sync.SYNC, ord("C"), 0), 0xFFFFFFF4)
        self.check_write(4096)

    def test_driver_error_despite_full_count(self):
        self.response = 1
        self.assertEqual(self.call(sync.SYNC, ord("C"), 0), 0xFFFFFFF4)
        self.check_write(4096)

    def test_slot_walk_ignores_short_write(self):
        self.stubs[0xA029BC84] = 0  # model C: as the only populated slot
        self.completed = 0
        self.assertEqual(self.call(0xA0222E20), 0)
        self.assertIn(("sync-return", 0xFFFFFFF4), self.trace)
        self.assertEqual(self.trace[-3:], [("sync-log", ord("C"), 0xFFFFFFF4),
                                           ("slot", 3), ("slot", 4)])
        self.check_write(17)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test-card-writeback.py base-parts [-v]")
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
