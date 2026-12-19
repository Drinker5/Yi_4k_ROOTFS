"""Standalone ARM shell callback with injected task-context ABI fixtures."""
import struct
import unittest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC,
)
from video_diag_shell_arm import assemble, MAX_BYTES, STACK_BYTES

CODE, END, CONTROL, CAPTURE, PRINT = 0x100000, 0x101000, 0x101100, 0x101200, 0x101300
ARG, STACK = 0x200000, 0x302000
CALLEE = (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
          UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11)


class Shell(unittest.TestCase):
    def setUp(self):
        self.u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        for base, size in ((CODE, 0x2000), (ARG, 0x1000), (0x300000, 0x2000)):
            self.u.mem_map(base, size)
        code = assemble(CODE, CONTROL, CAPTURE)
        self.assertEqual(code, assemble(0x700000, CONTROL, CAPTURE))
        self.u.mem_write(CODE, code)
        self.actions, self.output, self.captures, self.writes = [], [], 0, []
        self.control_rc, self.capture_rc, self.omit_bit = 0, None, None
        self.fixture = struct.pack("<7I", 0x31445659, 1, 0x1234, 0x5678, 0, 0, 1)
        self.u.hook_add(UC_HOOK_CODE, self.hook)
        self.u.hook_add(UC_HOOK_MEM_WRITE, self.on_write)

    def hook(self, cpu, pc, _size, _data):
        if pc not in (CONTROL, CAPTURE, PRINT):
            return
        self.assertEqual(cpu.reg_read(UC_ARM_REG_SP) % 8, 0)
        r0, r1 = cpu.reg_read(UC_ARM_REG_R0), cpu.reg_read(UC_ARM_REG_R1)
        if pc == CONTROL:
            self.actions.append(r0)
            result = self.control_rc
        elif pc == CAPTURE:
            self.captures += 1
            self.assertEqual(r1, MAX_BYTES)
            self.assertTrue(STACK - STACK_BYTES <= r0 and r0 + r1 <= STACK)
            bitmap = cpu.reg_read(UC_ARM_REG_R2)
            self.assertEqual(bitmap, r0 + MAX_BYTES)
            result = len(self.fixture) if self.capture_rc is None else self.capture_rc
            if self.capture_rc is None:
                cpu.mem_write(r0, self.fixture)
                mask = bytearray(20)
                for i in range(len(self.fixture)):
                    mask[i // 8] |= 1 << (i % 8)
                if self.omit_bit is not None:
                    mask[self.omit_bit // 8] &= ~(1 << (self.omit_bit % 8))
                cpu.mem_write(bitmap, bytes(mask))
        else:
            fmt = bytes(cpu.mem_read(r0, 5))
            if fmt[:4] == b"%02x":
                self.output.append(f"{r1:02x}")
            else:
                self.assertEqual(fmt[:2], b"\n\0")
                self.output.append("\n")
            result = 0
        cpu.reg_write(UC_ARM_REG_R0, result & 0xffffffff)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def on_write(self, _cpu, _access, addr, size, _value, _data):
        self.writes.append((addr, size))
        self.assertTrue(STACK - STACK_BYTES <= addr and addr + size <= STACK,
                        (hex(addr), size))

    def call(self, cmd=b"dump", first=b"diag", argc=2, argv=ARG, printer=PRINT):
        self.u.mem_write(ARG, struct.pack("<II", ARG + 0x100, ARG + 0x200))
        self.u.mem_write(ARG + 0x100, first + b"\0")
        self.u.mem_write(ARG + 0x200, cmd + b"\0")
        for i, reg in enumerate(CALLEE):
            self.u.reg_write(reg, 0x33330000 + i)
        for reg, value in ((UC_ARM_REG_R0, argc), (UC_ARM_REG_R1, argv),
                           (UC_ARM_REG_R2, printer), (UC_ARM_REG_SP, STACK),
                           (UC_ARM_REG_LR, END)):
            self.u.reg_write(reg, value)
        self.actions.clear(); self.output.clear(); self.captures = 0; self.writes.clear()
        self.u.emu_start(CODE, END, count=20000)
        self.assertEqual(self.u.reg_read(UC_ARM_REG_PC), END)
        self.assertEqual(self.u.reg_read(UC_ARM_REG_SP), STACK)
        self.assertEqual([self.u.reg_read(r) for r in CALLEE],
                         [0x33330000 + i for i in range(len(CALLEE))])
        return self.u.reg_read(UC_ARM_REG_R0)

    def test_strict_args_no_output(self):
        for kwargs in ({"argc": 0}, {"argc": 3}, {"argv": 0}, {"argv": ARG+1},
                       {"printer": 0}, {"first": b"diagx"}, {"cmd": b"onx"},
                       {"cmd": b"offx"}, {"cmd": b"dumpx"}, {"cmd": b""}):
            with self.subTest(kwargs=kwargs):
                self.assertEqual(self.call(**kwargs), 0xffffffff)
                self.assertFalse(self.output or self.actions or self.captures)

    def test_on_off_and_control_error(self):
        for cmd, expected in ((b"on", 1), (b"off", 0)):
            self.assertEqual(self.call(cmd), 0)
            self.assertEqual(self.actions, [expected])
            self.assertEqual(self.output, [])
        self.control_rc = 1
        self.assertEqual(self.call(b"on"), 0xffffffff)
        self.assertEqual(self.output, [])

    def test_dump_maximum_and_capture_failure(self):
        pairs = b"".join(struct.pack("<II", 2 if i % 2 == 0 else 4, i)
                         for i in range(16))
        self.fixture = struct.pack("<7I", 0x31445659, 1, 0x1234, 0x5678,
                                   16, 7, 1) + pairs
        self.assertEqual(self.call(), 0)
        self.assertEqual("".join(self.output), self.fixture.hex() + "\n")
        self.assertEqual(len(self.output), 157)
        self.assertEqual(self.captures, 1)
        for rc in (-2, -3, 0, 27, 157):
            self.capture_rc = rc
            self.assertEqual(self.call(), 0xffffffff)
            self.assertEqual(self.output, [])

    def test_invalid_snapshot_no_print(self):
        fixtures = [
            struct.pack("<7I", 0,1,1,1,0,0,1),
            struct.pack("<7I", 0x31445659,2,1,1,0,0,1),
            struct.pack("<7I", 0x31445659,1,0,1,0,0,1),
            struct.pack("<7I", 0x31445659,1,1,1,17,0,1),
            struct.pack("<7I", 0x31445659,1,1,1,0,1,0),
            struct.pack("<7I", 0x31445659,1,1,1,1,0,1) + struct.pack("<II", 8, 0),
            struct.pack("<7I", 0x31445659,1,1,1,2,0,1) + struct.pack("<4I", 2,1,4,1),
        ]
        for fixture in fixtures:
            self.fixture = fixture
            self.assertEqual(self.call(), 0xffffffff)
            self.assertEqual(self.output, [])

    def test_stale_stack_positive_length_without_writes(self):
        self.fixture = (struct.pack("<7I", 0x31445659,1,1,2,1,0,1)
                        + struct.pack("<II", 2,7))
        self.assertEqual(self.call(), 0)
        self.assertEqual("".join(self.output), self.fixture.hex() + "\n")
        self.capture_rc = 36
        self.assertEqual(self.call(), 0xffffffff)
        self.assertEqual(self.output, [])
        self.capture_rc = None
        self.omit_bit = 35
        self.assertEqual(self.call(), 0xffffffff)
        self.assertEqual(self.output, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
