"""Isolated target ARM RPMsg RAM-restore regression; not an OS boot."""
import argparse
import hashlib
import struct
import unittest
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM
from unicorn.arm_const import (
    UC_CPU_ARM_CORTEX_A9, UC_ARM_REG_C1_C0_2, UC_ARM_REG_CPSR,
    UC_ARM_REG_FPEXC, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
    UC_ARM_REG_R1, UC_ARM_REG_SP,
)

HASHES = {
    "_part_lrtos.a9s": "c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141",
    "_part_lnx.a9s": "d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f",
}
END, STACK = 0x100000, 0x10FFF0
RINGS = (0xDC400000, 0xDC40A000)
SIZE, SNAPSHOT = 0x7006, 0xDC416000
A = 0xA1797760


def image(parts, name):
    blob = (parts / name).read_bytes()
    if hashlib.sha256(blob).hexdigest() != HASHES[name]:
        raise ValueError(f"unexpected SHA-256: {name}")
    return blob


def word(cpu, addr, value):
    cpu.mem_write(addr, struct.pack("<I", value))


def readword(cpu, addr):
    return struct.unpack("<I", cpu.mem_read(addr, 4))[0]


class Arm:
    def __init__(self, base, size, blob):
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A9)
        u.mem_map(base, size)
        u.mem_write(base, blob)
        u.mem_map(0x100000, 0x50000)
        u.mem_map(0xDC400000, 0x25000)
        u.reg_write(UC_ARM_REG_CPSR, 0x13)
        u.reg_write(UC_ARM_REG_C1_C0_2, 0x00F00000)
        u.reg_write(UC_ARM_REG_FPEXC, 0x40000000)

    def call(self, pc, r0=0, r1=0):
        u = self.u
        u.reg_write(UC_ARM_REG_SP, STACK)
        u.reg_write(UC_ARM_REG_LR, END)
        u.reg_write(UC_ARM_REG_R0, r0)
        u.reg_write(UC_ARM_REG_R1, r1)
        u.emu_start(pc, END, count=2000000)
        if u.reg_read(UC_ARM_REG_PC) != END:
            raise RuntimeError(f"instruction limit, PC={u.reg_read(UC_ARM_REG_PC):#x}")
        return u.reg_read(UC_ARM_REG_R0)


class Restore(unittest.TestCase):
    def setUp(self):
        self.r = Arm(0xA0100000, 0x728000, self.rtos)
        u = self.r.u
        for addr, size in ((0xA1445000, 0x1000), (0xA17E0000, 0x1000),
                           (0xA1796000, 0x3000)):
            u.mem_map(addr, size)
        self.lengths = []
        self.calls = []
        self.allocation = 0x124000
        u.hook_add(UC_HOOK_CODE, self.hook)
        self.r.call(0xA0295CF8)
        self.r.call(0xA0295B38)
        for pa, va in zip((0x3C400000, 0x3C40A000), RINGS):
            self.assertEqual(self.r.call(0xA04A3BD4, pa), va)
        word(u, 0xA17E0140, 1)
        word(u, 0xA17979C0, 0)
        for off, value in ((0x224, 0x120000), (0x238, 0x3C400000),
                           (0x240, 0x120100), (0x254, 0x3C40A000)):
            word(u, A + off, value)
        word(u, 0x120064, 1024)
        word(u, 0x120164, 1024)
        block = bytearray(0xF0)
        for off, ring, i, j in ((0x64, RINGS[0], 0x11, 0x22),
                                (0xDC, RINGS[1], 0x33, 0x44)):
            struct.pack_into("<IIIIHH", block, off, 1024, ring,
                             ring + 0x4000, ring + 0x5000, i, j)
        self.patterns = (bytes((i * 13 + 19) & 255 for i in range(SIZE)),
                         bytes((i * 17 + 71) & 255 for i in range(SIZE)))
        self.snapshot = bytes(block) + bytes(4) + b"".join(self.patterns)
        u.mem_write(SNAPSHOT, self.snapshot)

    def hook(self, u, pc, size, data):
        if pc == 0xA03C6428:
            from unicorn.arm_const import UC_ARM_REG_R5
            self.lengths.append(u.reg_read(UC_ARM_REG_R5))
        stubs = {0xA03CD2D8: self.allocation, 0xA03CD264: 0,
                 0xA03BC388: 0, 0xA03C6548: 0, 0xA02A70EC: 0}
        if pc in stubs:
            self.calls.append(pc)
            u.reg_write(UC_ARM_REG_R0, stubs[pc])
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def assert_restored(self):
        u = self.r.u
        self.assertEqual(self.lengths, [0xF0, 4, SIZE, SIZE, 0])
        for ring, expected in zip(RINGS, self.patterns):
            self.assertEqual(bytes(u.mem_read(ring, SIZE)), expected)
        self.assertEqual(readword(u, 0x120074), 0x00220011)
        self.assertEqual(readword(u, 0x120174), 0x00440033)
        self.assertEqual(bytes(u.mem_read(SNAPSHOT, len(self.snapshot))), self.snapshot)
        self.assertIn(0xA03CD264, self.calls)
        self.assertIn(0xA03C6548, self.calls)

    def test_restore_from_snapshot(self):
        for ring in RINGS:
            self.assertEqual(bytes(self.r.u.mem_read(ring, SIZE)), bytes(SIZE))
        self.r.call(0xA03C9E78)
        self.assert_restored()

    def test_linux_clear_then_rtos_restore(self):
        linux = Arm(0x40008000, 0x5C0000, self.linux)
        for ring, pattern in zip(RINGS, self.patterns):
            linux.u.mem_write(ring, pattern)
            linux.u.mem_write(ring + SIZE, b"\xA5" * 16)
            linux.call(0x401F47A0, ring, SIZE)
            cleared = bytes(linux.u.mem_read(ring, SIZE))
            self.assertEqual(cleared, bytes(SIZE))
            self.assertEqual(bytes(linux.u.mem_read(ring + SIZE, 16)), b"\xA5" * 16)
            self.r.u.mem_write(ring, cleared)
        self.assertEqual(bytes(self.r.u.mem_read(SNAPSHOT, len(self.snapshot))), self.snapshot)
        self.r.call(0xA03C9E78)
        self.assert_restored()

    def test_allocation_failure_leaves_rings_and_snapshot(self):
        self.allocation = 0
        for ring, pattern in zip(RINGS, self.patterns):
            self.r.u.mem_write(ring, pattern)
        before = [bytes(self.r.u.mem_read(ring, SIZE)) for ring in RINGS]
        self.r.call(0xA03C9E78)
        self.assertEqual(self.lengths, [])
        self.assertEqual([bytes(self.r.u.mem_read(ring, SIZE)) for ring in RINGS], before)
        self.assertEqual(bytes(self.r.u.mem_read(SNAPSHOT, len(self.snapshot))), self.snapshot)
        self.assertEqual((readword(self.r.u, 0x120074), readword(self.r.u, 0x120174)), (0, 0))
        self.assertNotIn(0xA03CD264, self.calls)
        self.assertNotIn(0xA03C6548, self.calls)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("parts", type=Path)
    args, unittest_args = parser.parse_known_args()
    Restore.rtos = image(args.parts, "_part_lrtos.a9s")
    Restore.linux = image(args.parts, "_part_lnx.a9s")
    unittest.main(argv=[__file__, *unittest_args])
