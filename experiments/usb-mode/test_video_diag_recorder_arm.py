"""Unicorn execution of the relocatable ARM recorder; synthetic RAM only."""
import struct
import unittest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC,
    UC_ARM_REG_CPSR,
)
from video_diag_recorder_arm import assemble, STATE_SIZE, EVENT_CAPACITY

CODE, END, STATE, STACK = 0x100000, 0x101000, 0x200100, 0x302000
REGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
        UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
        UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
        UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR)


class Recorder(unittest.TestCase):
    def setUp(self):
        self.u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        for base, size in ((CODE, 0x2000), (0x200000, 0x1000), (0x300000, 0x2000)):
            self.u.mem_map(base, size)
        blob = assemble(CODE)
        self.assertEqual(blob, assemble(0x700000))
        self.u.mem_write(CODE, blob)
        self.u.mem_write(STATE - 16, b"\xa5" * 16 + bytes(STATE_SIZE) + b"\x5a" * 16)
        self.writes = []
        self.u.hook_add(UC_HOOK_MEM_WRITE, self.on_write)

    def on_write(self, _u, _access, addr, size, value, _data):
        self.writes.append((addr, size, value))
        self.assertTrue(STATE <= addr and addr + size <= STATE + STATE_SIZE or
                        STACK - 28 <= addr and addr + size <= STACK,
                        (hex(addr), size))

    def test_address_range(self):
        size = len(assemble(CODE))
        self.assertEqual(len(assemble(0x100000000 - size)), size)
        with self.assertRaisesRegex(ValueError, "crosses address space"):
            assemble(0xfffffffc)

    def word(self, offset, value):
        self.u.mem_write(STATE + offset, struct.pack("<I", value))

    def state(self):
        return bytes(self.u.mem_read(STATE, STATE_SIZE))

    def run_arm(self, event=2, seq=0, ptr=STATE, flags=0xa0000013):
        values = [ptr, event, seq] + [0x10203040 + i for i in range(10)] + [STACK, END]
        for reg, value in zip(REGS, values):
            self.u.reg_write(reg, value)
        self.u.reg_write(UC_ARM_REG_CPSR, flags)
        original_cpsr = self.u.reg_read(UC_ARM_REG_CPSR)
        self.writes.clear()
        self.u.emu_start(CODE, END, count=256)
        self.assertEqual(self.u.reg_read(UC_ARM_REG_PC), END)
        self.assertEqual([self.u.reg_read(reg) for reg in REGS], values)
        self.assertEqual(self.u.reg_read(UC_ARM_REG_CPSR), original_cpsr)
        self.assertEqual(bytes(self.u.mem_read(STATE - 16, 16)), b"\xa5" * 16)
        self.assertEqual(bytes(self.u.mem_read(STATE + STATE_SIZE, 16)), b"\x5a" * 16)
        return [(a, n, v) for a, n, v in self.writes if STATE <= a < STATE + STATE_SIZE]

    def test_off_and_invalid_inputs(self):
        for flags in (0x13, 0x60000013, 0xf0000013):
            before = self.state()
            self.assertEqual(self.run_arm(flags=flags), [])
            self.assertEqual(self.state(), before)
        self.word(0, 1)
        for kwargs in ({"ptr": 0}, {"ptr": STATE + 1}, {"event": 1}, {"event": 255}):
            before = self.state()
            self.assertEqual(self.run_arm(**kwargs), [])
            self.assertEqual(self.state(), before)
        self.word(0, 2)
        self.assertEqual(self.run_arm(), [])
        self.word(0, 1)
        self.word(4, 17)
        before = self.state()
        self.assertEqual(self.run_arm(), [])
        self.assertEqual(self.state(), before)

    def test_sixteen_records_overflow_loss_and_saturation(self):
        self.word(0, 1)
        for i in range(EVENT_CAPACITY):
            self.assertTrue(self.run_arm(event=2 if i % 2 == 0 else 4, seq=i * 3))
        gate, count, lost, last = struct.unpack_from("<4I", self.state())
        self.assertEqual((gate, count, lost, last), (1, 16, 0, 45))
        for i in range(EVENT_CAPACITY):
            self.assertEqual(struct.unpack_from("<II", self.state(), 16 + 8*i),
                             (2 if i % 2 == 0 else 4, i * 3))
        before = self.state()
        self.assertEqual(self.run_arm(seq=45), [])
        self.assertEqual(self.state(), before)
        self.run_arm(seq=46)
        self.assertEqual(struct.unpack_from("<4I", self.state()), (1, 16, 1, 46))
        self.assertEqual(self.state()[16:], before[16:])
        self.word(8, 0xfffffffe)
        self.run_arm(seq=47)
        self.assertEqual(struct.unpack_from("<I", self.state(), 8)[0], 0xffffffff)
        self.run_arm(seq=48)
        self.assertEqual(struct.unpack_from("<4I", self.state()), (1, 16, 0xffffffff, 48))
        self.assertEqual(self.state()[16:], before[16:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
