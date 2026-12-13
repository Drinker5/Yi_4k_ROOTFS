"""YI 4K v1.10.52: emulate the BOSS partition-4/GuestTask boundary, offline.

Usage: python3 -B test-boot-entry.py PARTS [-v]
PTB/transport, DTB preparation, and task scheduling are models. No device I/O.
"""
import hashlib
from pathlib import Path
import struct
import sys
import unittest

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM
from unicorn.arm_const import (
    UC_CPU_ARM_CORTEX_A9, UC_ARM_REG_C1_C0_2, UC_ARM_REG_CPSR,
    UC_ARM_REG_FPEXC, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP,
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
)

RTOS, CFG, CTL, OPS = 0xA0100000, 0xA14452B0, 0xA0789610, 0xA078965C
EVENT, FLAG = 0xA17E0118, 0xA17E0140
ENTRY, DTB, FIRST_BL_TARGET = 0xDCA08000, 0xDCA00000, 0xDCA14740
STACK, RETURN = 0xA1B01000, 0xA1B02000
WORKER, GUEST, CALLBACK = 0xA03CEC94, 0xA03CEBF8, 0xA03D0998
HANDOFF, SPIN, BX, RESUME = 0xA03D22C0, 0xA03D24E0, 0xA03D24E4, 0xA03CFC14
NAND, SD, SD_READ = 0xA0484F84, 0xA0488904, 0xA048D104
NAND_PAGES, NAND_TAIL, NAND_GEOM = 0xA04831F0, 0xA0484234, 0xA0628938
PTB, NAND_BLOCK, SD_LBA = 0xA1A39C80, 16, 512
LOG = 0xA02A70EC
REGS = UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3
WATCH = {WORKER, GUEST, CALLBACK, HANDOFF, SPIN, BX, RESUME, NAND, SD,
         0xA03C71A8, 0xA03C7764, 0xA03C723C, 0xA03D0940, ENTRY, FIRST_BL_TARGET,
         0xA03BC4AC, 0xA03BC4E8, 0xA03CEC58, 0xA03D0A30}


def verified(name, digest):
    data = (Path(sys.argv[1]) / f"_part_{name}.a9s").read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"not the pinned v1.10.52 {name} partition")
    return data


class BootEntry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rtos = verified("lrtos", "c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141")
        cls.lnx = verified("lnx", "d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f")
        cls.fdt = verified("fdt", "3c0ecea9d98f0f60051811bbf58a41ab049f73335b53eafb70cedf9a28454e9f")

    def setUp(self):
        self.u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A9)
        self.u.mem_map(0xA0000000, 0x1C00000)
        self.u.mem_map(DTB, 0x800000)
        for addr in (0xE0003000, 0xE0010000, 0xE001C000, 0xF0002000):
            self.u.mem_map(addr, 0x1000)
        self.u.mem_write(RTOS, self.rtos)
        self.u.reg_write(UC_ARM_REG_CPSR, 0x13)
        self.u.reg_write(UC_ARM_REG_C1_C0_2, 0xF00000)
        self.u.reg_write(UC_ARM_REG_FPEXC, 0x40000000)
        self.trace, self.tasks, self.reads, self.logs = [], {}, [], []
        self.io_error = False
        self.cut_at = None
        self.u.hook_add(UC_HOOK_CODE, self.hook)
        self.stubs = {
            # Platform/IPC initialization and ThreadX task/mutex operations.
            # Event set/get are NOT stubbed; we call the workers sequentially.
            0xA03CFCAC: 0, 0xA03D1AD0: 0, 0xA03BC458: 0,
            0xA03BC384: 0, 0xA03BC7DC: 0, 0xA03BC7D8: 0, 0xA03BC46C: 0,
            0xA03BC31C: 0, 0xA03C44D8: 0, 0xA03BC498: 0,
            0xA03CD2D8: 0xA1B03000, 0xA03BC39C: 0, 0xA03BC3CC: 0,
            0xA048E63C: 100, 0xA0483560: 3,  # model clock / good NAND block
        }
        # Execute the stock translation table initializer and AmbaLink defaults.
        self.invoke(0xA0295CF8)
        self.invoke(0xA0295B38)
        self.assertEqual(self.word(CFG + 0x14), ENTRY)
        self.assertEqual(self.word(CFG + 0x1C), 0x3CA00000)
        self.assertEqual(self.word(0xA06F22F4), 0xA14453B0)
        self.assertEqual(self.word(OPS + 4), CALLBACK)
        self.put(EVENT, 0x4456444E)  # initialized ThreadX event object fixture
        self.put(0xA078B604, PTB)
        self.put(0xA078B60C, PTB)
        self.put(0xA1A39C44, NAND_GEOM)

    def word(self, addr):
        return struct.unpack("<I", self.u.mem_read(addr, 4))[0]

    def put(self, addr, value):
        self.u.mem_write(addr, struct.pack("<I", value))

    def reg(self, reg):
        return self.u.reg_read(reg)

    def ret(self, value):
        self.u.reg_write(UC_ARM_REG_R0, value & 0xFFFFFFFF)
        self.u.reg_write(UC_ARM_REG_PC, self.reg(UC_ARM_REG_LR))

    def hook(self, cpu, pc, _size, _data):
        args = tuple(self.reg(reg) for reg in REGS)
        if pc in WATCH:
            self.trace.append((pc, args, self.reg(UC_ARM_REG_CPSR), self.reg(UC_ARM_REG_LR)))
        if pc == self.cut_at:
            cpu.emu_stop()
        elif pc == LOG:
            self.logs.append(args[0])
            self.ret(0)
        elif pc == 0xA03BC2BC:  # ThreadX task creation boundary
            self.tasks[args[3]] = self.word(self.reg(UC_ARM_REG_SP))
            self.ret(0)
        elif pc == 0xA03CD86C:  # substitute the DTB preparation, not the kernel loader
            cpu.mem_write(DTB, self.fdt)
            self.ret(0)
        elif pc == SD_READ:
            dev, request, _, _ = args
            sectors, lba, target = struct.unpack("<III", cpu.mem_read(request, 12))
            self.assertEqual(dev, 0)
            self.transfer((lba - SD_LBA) * 512, sectors * 512, target)
        elif pc in (NAND_PAGES, NAND_TAIL):
            page, a1, a2, a3 = args
            offset = (page - NAND_BLOCK * 64) * 2048
            self.assertEqual(self.word(self.reg(UC_ARM_REG_SP)), 5000)
            if pc == NAND_PAGES:
                self.assertEqual(a3, 0)
                self.transfer(offset, a1 * 2048, a2)
            else:
                self.assertEqual(a2, 0)
                self.transfer(offset, a3, a1)
        elif pc in self.stubs:
            self.ret(self.stubs[pc])

    def transfer(self, offset, count, target):
        self.assertGreaterEqual(offset, 0)
        self.assertEqual(target, ENTRY + offset)
        self.assertGreater(count, 0)
        self.reads.append((offset, count))
        if not self.io_error:
            self.u.mem_write(target, self.lnx[offset:offset + count].ljust(count, b"\0"))
        self.ret(-1 if self.io_error else 0)

    def invoke(self, start, arg=0, stop=RETURN):
        for reg, value in zip(REGS, (arg, 0, 0, 0)):
            self.u.reg_write(reg, value)
        self.u.reg_write(UC_ARM_REG_SP, STACK)
        self.u.reg_write(UC_ARM_REG_LR, RETURN)
        self.cut_at = stop if stop != RETURN else None
        self.u.emu_start(start, RETURN, count=120000)
        self.assertEqual(self.reg(UC_ARM_REG_PC), stop)
        return self.reg(UC_ARM_REG_R0)

    def prepare(self, backend, ram=False, error=False, guest_arg=0, resume_ok=False):
        self.io_error = error
        self.put(CFG + 0xFC, backend)
        marker = b"AmbarellaCamera\0"
        self.u.mem_write(0xA0000020, (marker if ram else bytes(16)) + marker)
        # Illustrative runtime PTB, not a raw flash dump. Part 6 empty;
        # partition 4 byte length / physical load address from the release.
        record = PTB + 8 + 4 * 64
        for off, value in ((0x28, (len(self.lnx) + (511 if backend else 131071)) //
                            (512 if backend else 131072)),
                           (0x2C, SD_LBA if backend else NAND_BLOCK),
                           (0x30, 0x3CA08000), (0x34, len(self.lnx))):
            self.put(record + off, value)
        self.assertEqual(self.invoke(0xA03CF18C, guest_arg), 0)
        self.assertEqual(self.word(CTL + 0x14), OPS)
        self.assertEqual(self.invoke(0xA03CD3B4), 0)  # real production of mask 1
        self.assertEqual(self.invoke(0xA03CF31C, 5000), 0)
        self.assertEqual(self.tasks, {WORKER: CTL, GUEST: 5000})
        if ram:
            boss = self.word(CTL)
            self.put(boss + 0x10, boss + 0x100)  # model the callback's flag destination
            if resume_ok:
                self.stubs[0xA03D0780] = 0  # no snapshot context is fabricated
            else:
                # Force the stock mode-3 callback's rejection of BOSS state 1.
                self.put(boss + 0xAC, 1)
        self.invoke(WORKER, self.tasks[WORKER])
        if resume_ok:
            self.assertEqual(self.calls(SD), [])
            self.assertEqual(self.calls(NAND), [])
            self.assertEqual(self.reads, [])
            return
        self.assertEqual(self.calls(SD if backend else NAND), [(1, 4, ENTRY, 5000)])
        self.assertEqual(self.calls(NAND if backend else SD), [])
        self.assertTrue(self.reads)
        if not error:
            self.assertEqual(bytes(self.u.mem_read(ENTRY, len(self.lnx))), self.lnx)

    def calls(self, pc):
        return [args for p, args, _, _ in self.trace if pc == p]

    def test_partition_to_linux_head_for_both_loaders(self):
        for backend in (0, 1):
            with self.subTest(backend=backend):
                self.setUp()
                self.prepare(backend)
                self.assertEqual(len(self.calls(0xA03C723C)), 1)
                self.assertEqual(self.word(FLAG), 0)
                self.assertEqual(self.word(EVENT + 8), 2)
                self.invoke(GUEST, self.tasks[GUEST], FIRST_BL_TARGET)
                self.assertEqual(self.word(EVENT + 8), 0)
                self.assertEqual(self.calls(0xA03CEC58)[0][3], CALLBACK)
                self.assertEqual(self.calls(HANDOFF), [(ENTRY, 0x1019, DTB, 0)])
                self.assertEqual(self.calls(ENTRY), [(0, 0x1019, DTB, 0)])
                self.assertEqual(self.calls(RESUME), [])
                self.assertEqual(self.calls(BX), [(0, 0x1019, DTB, 0)])
                _, _, cpsr, lr = next(row for row in self.trace if row[0] == ENTRY)
                self.assertEqual(cpsr & 0xBF, 0x93)  # ARM/SVC, IRQ masked
                self.assertEqual(lr, ENTRY)
                self.assertEqual(self.reg(UC_ARM_REG_LR), ENTRY + 4)  # executed Linux BL
                self.assertEqual(self.word(0xE001C01C), 0xFFFFFFFF)
                self.assertEqual(self.word(0xA078967C), 1)
                self.assertEqual(bytes(self.u.mem_read(DTB, 4)), bytes.fromhex("d00dfeed"))

    def test_ram_restore_state_rejected_but_flag_survives_fallback(self):
        self.prepare(1, ram=True)
        self.assertEqual(self.calls(0xA03C7764)[0][0], 3)
        self.assertEqual(len(self.calls(0xA03D0940)), 1)
        self.assertEqual(self.word(FLAG), 1)
        self.assertEqual(self.word(EVENT + 8), 2)
        self.invoke(GUEST, self.tasks[GUEST], RESUME)
        self.assertEqual(self.calls(RESUME)[0][0], CTL)
        self.assertEqual(self.word(self.word(CTL) + 0x100), 1)
        self.assertEqual(self.calls(HANDOFF), [])

    def test_modelled_restore_success_uses_same_signal_without_read(self):
        self.prepare(1, ram=True, resume_ok=True)
        self.assertEqual(self.word(FLAG), 1)
        self.assertEqual(self.word(EVENT + 8), 2)
        self.invoke(GUEST, self.tasks[GUEST], RESUME)
        self.assertEqual(self.calls(HANDOFF), [])
        self.assertIn(0xA060F4C0, self.logs)  # "Boot Linux kernel" is also printed here

    def test_read_error_no_guest_signal(self):
        for backend in (0, 1):
            with self.subTest(backend=backend):
                self.setUp()
                self.prepare(backend, error=True)
                self.assertNotIn((EVENT, 2), [a[:2] for a in self.calls(0xA03BC4E8)])
                self.assertEqual(self.word(EVENT + 8), 0)
                self.assertEqual(self.word(ENTRY), 0)
                self.invoke(GUEST, 0)  # zero wait: exercise the failure side without a scheduler
                self.assertEqual(self.calls(CALLBACK), [])

    def test_nonzero_handoff_arg_cannot_branch(self):
        self.prepare(1, guest_arg=1)
        self.invoke(GUEST, self.tasks[GUEST], SPIN)
        self.assertEqual(self.calls(HANDOFF), [(ENTRY, 0x1019, DTB, 1)])
        self.u.emu_start(SPIN, RETURN, count=10)
        self.assertEqual(self.reg(UC_ARM_REG_PC), SPIN)
        self.assertEqual(self.calls(BX), [])
        self.assertEqual(self.calls(ENTRY), [])


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(f"usage: {sys.argv[0]} base-parts [-v]")
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
