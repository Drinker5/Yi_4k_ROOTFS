"""Execute task-context ARM snapshot with an injected Unicorn sink."""
import struct
import unittest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC,
)
from video_diag_snapshot_arm import assemble, MAX_BYTES, STACK_BYTES

CODE, END, SINK, STATE, STACK = 0x100000, 0x101000, 0x101100, 0x200100, 0x302000
CALLEE = (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
          UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11)


class Snapshot(unittest.TestCase):
    def setUp(self):
        self.u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        for base, size in ((CODE, 0x2000), (0x200000, 0x1000), (0x300000, 0x2000)):
            self.u.mem_map(base, size)
        code = assemble(CODE)
        self.assertEqual(code, assemble(0x700000))
        self.u.mem_write(CODE, code)
        self.u.mem_write(STATE - 16, b"\xa5" * 16 + bytes(144) + b"\x5a" * 16)
        self.payloads, self.writes, self.sink_result = [], [], 0
        self.u.hook_add(UC_HOOK_CODE, self.hook)
        self.u.hook_add(UC_HOOK_MEM_WRITE, self.write_hook)

    def hook(self, cpu, pc, _size, _data):
        if pc == SINK:
            pointer = cpu.reg_read(UC_ARM_REG_R0)
            length = cpu.reg_read(UC_ARM_REG_R1)
            self.assertEqual(cpu.reg_read(UC_ARM_REG_SP) % 8, 0)
            self.assertTrue(STACK - STACK_BYTES <= pointer and pointer + length <= STACK)
            self.assertLessEqual(length, MAX_BYTES)
            self.payloads.append(bytes(cpu.mem_read(pointer, length)))
            for reg in (UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R12):
                cpu.reg_write(reg, 0xfeedface)
            cpu.reg_write(UC_ARM_REG_R0, self.sink_result)
            cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def write_hook(self, _cpu, _access, addr, size, _value, _data):
        self.writes.append((addr, size))
        self.assertTrue(STACK - STACK_BYTES <= addr and addr + size <= STACK,
                        (hex(addr), size))

    def word(self, offset, value):
        self.u.mem_write(STATE + offset, struct.pack("<I", value))

    def run_arm(self, complete=1, ptr=STATE, build=1, session=2, sink=SINK):
        for reg, value in zip(CALLEE, [complete] + [0x100 + i for i in range(7)]):
            self.u.reg_write(reg, value)
        expected = [self.u.reg_read(reg) for reg in CALLEE]
        for reg, value in ((UC_ARM_REG_R0, ptr), (UC_ARM_REG_R1, build),
                           (UC_ARM_REG_R2, session), (UC_ARM_REG_R3, sink),
                           (UC_ARM_REG_SP, STACK), (UC_ARM_REG_LR, END)):
            self.u.reg_write(reg, value)
        state = bytes(self.u.mem_read(STATE, 144))
        self.payloads.clear()
        self.writes.clear()
        self.u.emu_start(CODE, END, count=1024)
        self.assertEqual(self.u.reg_read(UC_ARM_REG_PC), END)
        self.assertEqual(self.u.reg_read(UC_ARM_REG_SP), STACK)
        self.assertEqual([self.u.reg_read(reg) for reg in CALLEE], expected)
        self.assertEqual(bytes(self.u.mem_read(STATE, 144)), state)
        self.assertEqual(bytes(self.u.mem_read(STATE - 16, 16)), b"\xa5" * 16)
        self.assertEqual(bytes(self.u.mem_read(STATE + 144, 16)), b"\x5a" * 16)
        return self.u.reg_read(UC_ARM_REG_R0)

    def populate(self, count=16, lost=0):
        self.word(0, 1)
        self.word(4, count)
        self.word(8, lost)
        self.word(12, (count - 1) * 2 if count else 0)
        for i in range(min(count, 16)):
            self.word(16 + i * 8, 2 if i % 2 == 0 else 4)
            self.word(20 + i * 8, i * 2)

    def test_off_and_invalid(self):
        self.assertEqual(self.run_arm(), 0xfffffffe)
        self.assertEqual(self.payloads, [])
        self.populate()
        for kwargs in ({"ptr": 0}, {"ptr": STATE + 1}, {"build": 0},
                       {"session": 0}, {"sink": 0}, {"complete": 2}):
            self.assertEqual(self.run_arm(**kwargs), 0xffffffff)
            self.assertEqual(self.payloads, [])
        self.word(4, 17)
        self.assertEqual(self.run_arm(), 0xffffffff)
        self.assertEqual(self.payloads, [])

    def test_full_snapshot_and_loss(self):
        self.populate()
        self.assertEqual(self.run_arm(), 0)
        self.assertEqual(len(self.payloads[0]), 156)
        header = struct.unpack_from("<7I", self.payloads[0])
        self.assertEqual(header, (0x31445659, 1, 1, 2, 16, 0, 0))
        for i in range(16):
            self.assertEqual(struct.unpack_from("<II", self.payloads[0], 28 + i * 8),
                             (2 if i % 2 == 0 else 4, i * 2))
        self.assertEqual(self.run_arm(complete=0), 0)
        self.assertEqual(struct.unpack_from("<I", self.payloads[0], 24)[0], 1)
        self.word(8, 0xffffffff)
        self.assertEqual(self.run_arm(), 0)
        self.assertEqual(struct.unpack_from("<II", self.payloads[0], 20), (0xffffffff, 1))

    def test_corruption_and_sink_failure(self):
        self.populate(2)
        self.word(16, 8)
        self.assertEqual(self.run_arm(), 0xffffffff)
        self.assertEqual(self.payloads, [])
        self.word(16, 2)
        self.word(28, 0)
        self.assertEqual(self.run_arm(), 0xffffffff)
        self.assertEqual(self.payloads, [])
        self.word(28, 2)
        self.word(12, 1)
        self.assertEqual(self.run_arm(), 0xffffffff)
        self.assertEqual(self.payloads, [])
        self.word(12, 2)
        self.sink_result = 23
        self.assertEqual(self.run_arm(), 0xfffffffd)
        self.assertEqual(len(self.payloads), 1)

    def test_empty_and_relocation_boundary(self):
        self.word(0, 1)
        self.assertEqual(self.run_arm(), 0)
        self.assertEqual(len(self.payloads[0]), 28)
        size = len(assemble(CODE))
        self.assertEqual(len(assemble(0x100000000 - size)), size)
        with self.assertRaises(ValueError):
            assemble(0xfffffffc)

    def test_last_sequence_mismatch_without_loss(self):
        self.populate(1)
        self.word(12, 9)
        self.assertEqual(self.run_arm(complete=1), 0xffffffff)
        self.assertEqual(self.payloads, [])
        self.word(8, 1)
        self.assertEqual(self.run_arm(complete=1), 0)
        self.assertEqual(struct.unpack_from("<I", self.payloads[0], 24)[0], 1)
        self.populate(0)
        self.word(12, 9)
        self.assertEqual(self.run_arm(complete=1), 0xffffffff)
        self.assertEqual(self.payloads, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
