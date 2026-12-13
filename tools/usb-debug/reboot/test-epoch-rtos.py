"""19m: test hardware-generation candidates in YI 4K v1.10.52, no device I/O.

Usage: python3 -B test-epoch-rtos.py base-parts [-v]
Executes the original ARM/Thumb bytes. Peripheral retention, RTC latch, RCT
clock and DES response below are models, not properties of the physical SoC.
"""
import hashlib
from pathlib import Path
import struct
import sys
import unittest

from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MODE_ARM, Uc
from unicorn.arm_const import (
    UC_CPU_ARM_CORTEX_A9, UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC,
    UC_ARM_REG_R0, UC_ARM_REG_SP,
)

BLD, RTOS = 0x10000000, 0xA0100000
SCRATCH_BLD, SCRATCH_RTOS = 0x6001D000, 0xE001B000
RTC, RCT, DES = 0xE800D000, 0xE8170000, 0xF0020000
RTC_PENDING, RTC_TIME, RTC_RESET = RTC + 0x30, RTC + 0x34, RTC + 0x40
RTC_STATUS, RTC_WAKE, PWC_STATUS, PWC_SET = RTC + 0x3C, RTC + 0x7C, RTC + 0xB4, RTC + 0xC0
RCT_COUNT, RCT_CTRL = RCT + 0x254, RCT + 0x258
RTC_GET, RTC_SET = 0xA04935F0, 0xA04935D8
SREG, OUT, RETURN = 0x20000000, 0x20000100, 0x20000200


def load(name, sha):
    blob = (Path(sys.argv[1]) / f"_part_{name}.a9s").read_bytes()
    if hashlib.sha256(blob).hexdigest() != sha:
        raise ValueError(f"unexpected v1.10.52 {name} partition")
    return blob


class Board:
    def __init__(self, base, image, pages=()):
        self.u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A9)
        self.u.mem_map(base, 0x450000 if base == BLD else 0x1B00000)
        self.u.mem_write(base, image)
        self.u.mem_map(SREG, 0x2000)
        self.reads, self.writes = [], []
        self.rtc_latch = False
        self.rct_tick = None
        self.rct_running = False
        for page in pages:
            self.u.mem_map(page, 0x1000)
            self.u.hook_add(UC_HOOK_MEM_READ, self.on_read, begin=page, end=page + 0xFFF)
            self.u.hook_add(UC_HOOK_MEM_WRITE, self.on_write, begin=page, end=page + 0xFFF)

    def get(self, address):
        return struct.unpack("<I", self.u.mem_read(address, 4))[0]

    def put(self, address, value):
        self.u.mem_write(address, struct.pack("<I", value))

    def on_read(self, u, access, address, size, value, data):
        if address == RCT_COUNT and self.rct_running:
            self.put(RCT_COUNT, (self.get(RCT_COUNT) + self.rct_tick) & 0xFFFFFFFF)
        self.reads.append((address, size))

    def on_write(self, u, access, address, size, value, data):
        self.writes.append((address, value & ((1 << (size * 8)) - 1)))
        if address == RTC_RESET and self.rtc_latch and (value & 1) and not (self.get(address) & 1):
            self.put(RTC_TIME, self.get(RTC_PENDING))
        if address == RCT_CTRL and self.rct_tick is not None:
            self.rct_running = value == 0
            if value == 1:
                self.put(RCT_COUNT, 0)

    def invoke(self, entry, arg=0, stop=RETURN):
        u = self.u
        u.reg_write(UC_ARM_REG_CPSR, 0x13)
        u.reg_write(UC_ARM_REG_SP, SREG + 0x1FF0)
        u.reg_write(UC_ARM_REG_LR, RETURN)
        u.reg_write(UC_ARM_REG_R0, arg)
        u.emu_start(entry, stop, count=15000)
        if u.reg_read(UC_ARM_REG_PC) != stop:
            raise AssertionError(f"{entry:#x}: did not reach {stop:#x}")
        return u.reg_read(UC_ARM_REG_R0)


class Epoch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bld = load("bld", "259ed36093252298186c7e39c5f3400ba307f44224aba467ab885da8e1e5cbd7")
        cls.rtos = load("lrtos", "c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141")

    def test_rtc_read_collides_across_fresh_contexts(self):
        for time in (0, 0x23546789, 0xFFFFFFFF):
            for _ in range(2):
                b = Board(RTOS, self.rtos, (RTC,))
                b.put(RTC_TIME, time)
                self.assertEqual(b.invoke(RTC_GET), time)
                self.assertEqual(b.reads, [(RTC_TIME, 4)])
                self.assertEqual(b.writes, [])

    def test_same_rtc_has_working_backward_set_path(self):
        b = Board(RTOS, self.rtos, (RTC,))
        b.rtc_latch = True
        b.put(PWC_STATUS, 0x18)
        b.put(RTC_TIME, 100)
        b.put(0xA1A3A6D0, 2)  # small finite delay loop, not a bypass
        self.assertEqual(b.invoke(RTC_GET), 100)
        for value in (99, 99, 0, 0xFFFFFFFF, 0):
            with self.subTest(value=value):
                b.writes.clear()
                b.invoke(RTC_SET, value)
                self.assertEqual(b.invoke(RTC_GET), value)
                self.assertEqual([v for a, v in b.writes if a == RTC_PENDING][-1:], [value])
                self.assertEqual([v & 1 for a, v in b.writes if a == RTC_RESET],
                                 [0, 1, 0, 0, 1, 0])

    def test_rtc_get_wrapper_can_suppress_one_tick_of_progress(self):
        def reply(u, address, size, data):
            u.reg_write(UC_ARM_REG_R0, ticks if address == 0xA03BC6A0 else 0)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

        for raw, ticks, expected, rewrites in ((101, 999, 100, True), (101, 1000, 101, False),
                                                (99, 999, 99, False)):
            with self.subTest(raw=raw, ticks=ticks):
                b = Board(RTOS, self.rtos, (RTC,))
                b.rtc_latch = True
                b.put(RTC_TIME, raw)
                b.put(0xA1A37EA0, 100)  # previous software set value
                b.put(0xA1A38318, 0)    # tick of previous software set
                b.put(0xA1A3A6D0, 2)
                b.put(0xA06F22A0, 0)  # do not notify Linux in this fixture
                for address in (0xA03BC46C, 0xA03BC498, 0xA03BC6A0):
                    b.u.hook_add(UC_HOOK_CODE, reply, begin=address, end=address)
                self.assertEqual(b.invoke(0xA0489110, OUT), 0)
                self.assertEqual(b.get(OUT), expected)
                self.assertEqual(b.get(RTC_TIME), expected)
                self.assertEqual(any(a == RTC_PENDING for a, _ in b.writes), rewrites)

    def test_bld_reason_is_six_valued_not_time(self):
        b = Board(BLD, self.bld, (RTC,))
        results = set()
        for curt in (0x12345678, 0xFFFF0123):
            for flags in range(32):
                wake, alarm, status = flags & 7, bool(flags & 8), bool(flags & 16)
                b.put(RTC_TIME, curt)
                b.put(RTC_WAKE, 0xABCDEF08 | wake)
                b.put(RTC_STATUS, 0xB00 | (8 if alarm else 0))
                b.put(PWC_STATUS, 0xF00 | (16 if status else 0))
                b.reads.clear()
                choices = ((status, 0), (alarm, 2), (wake & 1, 3), (wake & 2, 4), (wake & 4, 5), (True, 1))
                expected = next(value for match, value in choices if match)
                actual = b.invoke(0x100057C8)
                self.assertEqual(actual, expected)
                self.assertIn((PWC_STATUS, 4), b.reads)
                self.assertNotIn((RTC_TIME, 4), b.reads)
                self.assertTrue(all(a in (PWC_STATUS, RTC_STATUS, RTC_WAKE) for a, _ in b.reads))
                results.add(actual)
        self.assertEqual(results, set(range(6)))
        self.assertEqual(b.writes, [])

    def test_bld_early_pwc_setup_copies_reason_bit_not_epoch(self):
        for alarm_wake in (0, 4):
            for curt in (0x12345678, 0xFFFF0123):
                b = Board(BLD, self.bld, (RTC, RCT))
                b.rtc_latch = True
                b.put(0x10441FE0, 1)  # calibrated loop scalar; no physical delay asserted
                b.put(RTC_STATUS, 0x8 | alarm_wake)
                b.put(PWC_STATUS, 0xA8)
                b.put(RTC_TIME, curt)
                b.invoke(0x10006A84, stop=0x10006AA4)
                self.assertEqual([v for a, v in b.writes if a == PWC_SET], [0xA0, 0xB8 if alarm_wake else 0xA8])
                self.assertEqual(b.get(RTC_TIME), curt)
                self.assertEqual([v for a, v in b.writes if a == RTC_PENDING], [curt] * 3)
                self.assertEqual(b.reads.count((RTC_TIME, 4)), 3)

    def test_scratch_write_is_idempotent(self):
        for initial in (0x10203040, 0x10203240):
            b = Board(BLD, self.bld, (SCRATCH_BLD,))
            target = SCRATCH_BLD + 4
            b.put(target, initial)
            for _ in range(2):
                b.writes.clear()
                b.invoke(0x10000014, stop=0x10000024)
                self.assertEqual(b.writes, [(target, 0x10203040)])
        b = Board(RTOS, self.rtos, (SCRATCH_RTOS,))
        for irq in range(74, 88):
            offset, bit = (0x14, irq - 74) if irq <= 80 else (0x48, irq - 81)
            target = SCRATCH_RTOS + offset
            b.put(target, 0x5A00)
            for _ in range(2):
                b.writes.clear()
                self.assertEqual(b.invoke(0xA0481A48, irq), 0)
                self.assertEqual(b.writes, [(target, 0x5A00 | (1 << bit))])
        b.writes.clear()
        self.assertEqual(b.invoke(0xA0481A48, 88), 0xFFFFFFFF)
        self.assertEqual(b.writes, [])

    def test_rct_timer_is_restarted_for_delays(self):
        for base, image, entry in ((BLD, self.bld, 0x10006678), (RTOS, self.rtos, 0xA04A550C)):
            b = Board(base, image, (RCT,))
            b.rct_tick = 6000 if base == BLD else 6
            loops = []
            for initial in (7, 0xDEADBEEF):
                b.put(RCT_COUNT, initial)
                b.reads.clear()
                b.writes.clear()
                ret = b.invoke(entry, 1)
                if base == RTOS:
                    self.assertEqual(ret, 0)
                self.assertEqual(b.writes, [(RCT_CTRL, 1), (RCT_CTRL, 0), (RCT_CTRL, 1)])
                self.assertTrue(all(a == RCT_COUNT for a, _ in b.reads))
                self.assertGreater(len(b.reads), 1)
                loops.append(len(b.reads))
            self.assertEqual(loops[0], loops[1])

    def test_thumb_rand_replays_ram_state(self):
        a, b = [Board(RTOS, self.rtos) for _ in range(2)]  # MMIO deliberately unmapped
        state = a.get(0xA0821050) + 0xA8
        self.assertEqual(state, 0xA0820CD0)
        self.assertEqual(a.get(state), 1)
        for seed in (None, 42):
            if seed is not None:
                for c in (a, b):
                    c.invoke(0xA04F8F31, seed)
                    self.assertEqual((c.get(state), c.get(state + 4)), (42, 0))
            saved = a.get(state), a.get(state + 4)
            x = [a.invoke(0xA04F8F49) for _ in range(4)]
            self.assertEqual(x, [b.invoke(0xA04F8F49) for _ in range(4)])
            self.assertEqual(len(set(x)), 4)
            for offset, word in enumerate(saved):
                a.put(state + offset * 4, word)
            self.assertEqual(x, [a.invoke(0xA04F8F49) for _ in range(4)])

    def test_crypto_candidate_is_key_input_ready_output(self):
        b = Board(RTOS, self.rtos, (DES,))
        for i, pointer in enumerate((SREG + 0x40, SREG + 0x48, OUT)):
            b.put(SREG + i * 4, pointer)
        b.put(SREG + 0x40, 0x11223344)
        b.put(SREG + 0x48, 0x55667788)
        b.put(DES + 0x18, 0x12345678)  # supplied accelerator response, not an RNG sample
        b.put(DES + 0x20, 1)  # ready
        self.assertEqual(b.invoke(0xA0490488, SREG), 0)
        self.assertEqual(b.get(DES), 0x11223344)
        self.assertEqual(b.get(DES + 8), 0x55667788)
        self.assertEqual(b.get(OUT), 0x12345678)
        self.assertIn((DES + 0x20, 4), b.reads)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(f"usage: {sys.argv[0]} base-parts [-v]")
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
