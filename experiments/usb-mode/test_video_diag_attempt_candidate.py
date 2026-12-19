"""Offline Unicorn differential test of emitted hooks; no device access."""
import hashlib
import struct
import sys
import unittest
from pathlib import Path
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12,
    UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_CPSR)
import video_diag_attempt_candidate as c

REGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
        UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
        UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
        UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_CPSR)
STACK = 0xa200f000
TARGETS = (0xa01e6598, 0xa04509dc)


class Hooks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stock = Path(sys.argv[1]).read_bytes()
        cls.candidate, cls.ranges, cls.code_length, _ = c.build(stock)
        cls.baseline = Path(sys.argv[2]).read_bytes()
        if hashlib.sha256(cls.baseline).hexdigest() != c.MARKED_SHA:
            raise RuntimeError("marked baseline identity mismatch")
        initial = cls.candidate[c.STATE-c.BASE:c.STATE-c.BASE+256]
        if initial != struct.pack("<6I",0,1,0,1,0,0) + bytes(232):
            raise AssertionError("cold image state is not OFF/incomplete")
        for i, (a, b) in enumerate(zip(cls.candidate, cls.baseline)):
            if a != b and not any(lo <= i < hi for lo,hi in cls.ranges):
                raise AssertionError(f"unlisted diff {i:#x}")

    def run_site(self, patched, index, gate=0, count=0, lost=0, lock=0,
                 flags=0xa0000013, fail_strex=False):
        u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        u.mem_map(c.BASE, 0x800000)
        u.mem_write(c.BASE, self.candidate if patched else self.baseline)
        u.mem_map(0xa2000000, 0x10000)
        if patched:
            u.mem_write(c.STATE, struct.pack("<6I", gate, 1, count, 1, lost, lock))
        observed, writes = [], []
        site = c.SITES[index][0]
        strex_pc = c.CODE + c.assemble().index(
            bytes(Ks(KS_ARCH_ARM, KS_MODE_ARM).asm("strex r2,r0,[r1]")[0]))
        def hook(cpu, pc, _n, _d):
            if fail_strex and pc == strex_pc:
                cpu.reg_write(UC_ARM_REG_R2, 1)
                cpu.reg_write(UC_ARM_REG_PC, pc + 4)
            elif pc in TARGETS:
                observed.append((pc, [cpu.reg_read(reg) for reg in REGS]))
                cpu.reg_write(UC_ARM_REG_R0, 0x76543210)
                cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))
            elif pc == site + 4:
                cpu.emu_stop()
        def write(cpu, _access, address, size, value, _d):
            self.assertTrue(c.STATE <= address and address + size <= c.STATE + 256 or
                            STACK-28 <= address and address+size <= STACK,
                            (hex(address), size))
            writes.append((address,size,value))
        u.hook_add(UC_HOOK_CODE, hook)
        u.hook_add(UC_HOOK_MEM_WRITE, write)
        for i,reg in enumerate(REGS[:13]):
            u.reg_write(reg, 0x12340000 + i)
        u.reg_write(UC_ARM_REG_SP, STACK)
        u.reg_write(UC_ARM_REG_LR, 0x11112222)
        u.reg_write(UC_ARM_REG_CPSR, flags)
        u.emu_start(site, site + 4, count=512)
        self.assertEqual(u.reg_read(UC_ARM_REG_PC), site + 4)
        self.assertEqual(len(observed), 1)
        self.assertEqual(observed[0][0], TARGETS[index])
        return observed, writes, bytes(u.mem_read(c.STATE, 256))

    def test_exact_off_and_on_both_sites(self):
        for index in range(2):
            for flags in (0x13, 0xa0000013, 0xf0000013):
                expected, _, _ = self.run_site(False, index, flags=flags)
                for gate in (0, 2, 1):
                    observed, writes, state = self.run_site(True, index, gate=gate, flags=flags)
                    self.assertEqual(observed, expected)
                    state_writes = [x for x in writes if c.STATE <= x[0] < c.STATE + 256]
                    if gate != 1:
                        self.assertEqual(state_writes, [])
                    else:
                        self.assertEqual(struct.unpack_from("<6I", state),
                                         (1, 1, 1, 1, 0, 0))
                        self.assertEqual(struct.unpack_from("<II",state,24),(index+1,1))

    def test_busy_and_full(self):
        for index in range(2):
            expected, _, _ = self.run_site(False, index)
            observed, writes, state = self.run_site(True,index,gate=1,lock=1)
            self.assertEqual(observed, expected)
            self.assertFalse(any(c.STATE <= x[0] < c.STATE + 256 for x in writes))
            self.assertEqual(struct.unpack_from("<6I",state),(1,1,0,1,0,1))
            observed, writes, state = self.run_site(True,index,gate=1,fail_strex=True)
            self.assertEqual(observed, expected)
            self.assertFalse(any(c.STATE <= x[0] < c.STATE + 256 for x in writes))
            self.assertEqual(struct.unpack_from("<6I",state),(1,1,0,1,0,0))
            observed, _, state = self.run_site(True,index,gate=1,count=15)
            self.assertEqual(observed,expected)
            self.assertEqual(struct.unpack_from("<6I",state),(1,1,16,1,0,0))
            self.assertEqual(struct.unpack_from("<II",state,24 + 15*8),(index+1,16))
            for lost in (0,0xffffffff):
                observed, _, state = self.run_site(True,index,gate=1,count=16,lost=lost)
                self.assertEqual(observed,expected)
                self.assertEqual(struct.unpack_from("<6I",state),
                                 (1,1,16,1,1 if lost == 0 else lost,0))


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2)
