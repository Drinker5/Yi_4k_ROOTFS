"""19n: stock RTOS SD command dispatch, IRQ completion and R1 use, offline.

Usage: python3 -B test-sd-status.py base-parts [-v]
Model: SD host registers, card response, IRQ timing, timeout and OS mutexes.
No device operations, hardware timing, or filesystem are involved.
"""
from hashlib import sha256
from pathlib import Path
import struct
import sys
import unittest

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MODE_ARM
from unicorn.arm_const import (
    UC_CPU_ARM_CORTEX_A9, UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC,
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP,
)

BASE = 0xA0100000
WRITE, SINGLE, MULTI, STATUS = 0xA048D3CC, 0xA048BAC8, 0xA048BC28, 0xA048B4C0
DISPATCH, WAIT, EVENT_GET = 0xA04939F8, 0xA0489ED8, 0xA03BC4AC
IRQ_FUN = (0xA04936D8, 0xA04936E0)
PORTS = (0xE0002000, 0xE000C000)
CARD, REQ = 0xA1A3875C, 0xA078B614
CMD, ARG, RESP, PRESENT, CLOCK, INT = 0x0C, 8, 0x10, 0x24, 0x2C, 0x30
R1_READY_TRAN, R1_PRG = 0x900, 0xE00
STACK, RETURN, REQUEST, BUFFER = 0xA1B01000, 0xA1B02000, 0xA1B03000, 0xA1B04000
RS = UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3


class SD:
    def __init__(self, firmware, slot=0, blockaddr=True, response=R1_READY_TRAN, irqs=(1, 2)):
        self.u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A9)
        self.u.mem_map(BASE, 0x1B00000)
        self.u.mem_write(BASE, firmware)
        self.slot, self.port, self.card, self.req = slot, PORTS[slot], CARD + slot * 0x354, REQ + slot * 0x4C
        for page in (*PORTS, 0xF0002000):
            self.u.mem_map(page, 0x1000)
        self.put(self.port + PRESENT, 0x140000)  # card inserted and DAT0 high initially
        self.put(self.port + CLOCK, 2)         # internal clock stable
        self.put(self.card, 0x4456444E)         # ThreadX event group ID
        self.u.mem_write(self.card + 0xB4, bytes((int(blockaddr), 0, 1)))  # addressing / initialized
        self.put(self.req + 0x34, 0x1234)       # fixture RCA
        self.put(0xA06F22A0, 0)  # select local mutex branch, not alternate AmbaLink lock
        self.put(0xA1A3A4B8, 0xA048998C)        # stock IRQ callback target
        self.default_r1, self.irq_sequence = response, irqs
        self.interrupt_status, self.pending = 0, False
        self.trace, self.waits, self.response_reads = [], [], []
        self.timeouts, self.irq_calls = 0, 0
        self.remove_at = None
        self.u.hook_add(UC_HOOK_CODE, self.hook)
        self.u.hook_add(UC_HOOK_MEM_READ, self.read_mmio, begin=self.port, end=self.port + 0xFFF)
        self.u.hook_add(UC_HOOK_MEM_WRITE, self.write_mmio, begin=self.port, end=self.port + 0xFFF)

    def get(self, addr):
        return struct.unpack('<I', self.u.mem_read(addr, 4))[0]

    def put(self, addr, value):
        self.u.mem_write(addr, struct.pack('<I', value))

    def read_mmio(self, u, access, addr, size, value, data):
        if addr == self.port + CLOCK:
            self.put(addr, (self.get(addr) & ~0x07000000) | 2)  # resets self-clear in fixture
        elif addr == self.port + INT:
            self.put(addr, self.interrupt_status)
        elif addr == self.port + RESP:
            self.response_reads.append(u.reg_read(UC_ARM_REG_PC))

    def write_mmio(self, u, access, addr, size, value, data):
        if addr == self.port + CMD and size == 4:
            self.trace.append(((value >> 24) & 63, self.get(self.port + ARG), value & 0xFFFF))
            self.put(self.port + RESP, self.default_r1)
            self.pending = True
        elif addr == self.port + INT:
            self.interrupt_status &= ~value  # W1C

    def ret(self, value):
        self.u.reg_write(UC_ARM_REG_R0, value)
        self.u.reg_write(UC_ARM_REG_PC, self.u.reg_read(UC_ARM_REG_LR))

    def hook(self, u, pc, size, data):
        if pc == self.remove_at:
            self.put(self.port + PRESENT, 0)  # removal after outer presence check
        if pc == WAIT:
            self.waits.append(tuple(u.reg_read(r) for r in RS))
            if self.pending:
                u.emu_stop()
        elif pc == EVENT_GET and u.reg_read(UC_ARM_REG_R0) == self.card:
            mask = u.reg_read(UC_ARM_REG_R1)
            option = u.reg_read(UC_ARM_REG_R2)
            flags = self.get(self.card + 8)
            actual = flags & mask
            satisfied = actual == mask if option & 2 else bool(actual)
            if satisfied:
                return  # execute actual ThreadX fast path
            # No scheduler is installed: bound the no-completion wait.
            self.timeouts += 1
            self.ret(7)
        elif pc in (0xA03BC46C, 0xA03BC498, 0xA02A70EC):
            self.ret(0)

    def begin(self, entry, args, stack=STACK, stop=RETURN):
        self.u.reg_write(UC_ARM_REG_CPSR, 0x13)
        self.u.reg_write(UC_ARM_REG_SP, stack)
        self.u.reg_write(UC_ARM_REG_LR, RETURN)
        for reg, value in zip(RS, (*args, *([0] * (4 - len(args))))):
            self.u.reg_write(reg, value)
        self.u.emu_start(entry, stop, count=200000)

    def run(self, entry, *args):
        self.begin(entry, args)
        while self.pending:
            if self.u.reg_read(UC_ARM_REG_PC) != WAIT:
                raise AssertionError('command did not reach the stock IRQ wait')
            # Keep the write stack and CPSR, inject the real controller IRQ wrapper
            # and resume at the same instruction. No nested emulation in a hook.
            ctx = self.u.context_save()
            self.pending = False
            self.waits.pop()  # count a resumed wait once
            for irq_status in self.irq_sequence:
                self.interrupt_status |= irq_status
                self.begin(IRQ_FUN[self.slot], (), stack=STACK - 0x800)
                if self.u.reg_read(UC_ARM_REG_PC) != RETURN or self.interrupt_status:
                    raise AssertionError('IRQ failed to complete/acknowledge')
                self.irq_calls += 1
            self.u.context_restore(ctx)
            self.u.emu_start(WAIT, RETURN, count=200000)
        if self.u.reg_read(UC_ARM_REG_PC) != RETURN:
            raise AssertionError('instruction budget exhausted')
        return self.u.reg_read(UC_ARM_REG_R0)

    def write(self, count, lba=0x345, buffer=BUFFER):
        self.u.mem_write(REQUEST, struct.pack('<III', count, lba, buffer))
        return self.run(WRITE, self.slot, REQUEST)


class SDStatus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = (Path(sys.argv[1]) / '_part_lrtos.a9s').read_bytes()
        if sha256(cls.image).hexdigest() != 'c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141':
            raise ValueError('not the pinned psolyca v1.10.52 RTOS partition')

    def bench(self, **kw):
        return SD(self.image, **kw)

    def test_sdhc_and_sdsc_issue_cmd24_or_cmd25_only(self):
        for slot in (0, 1):
            for blockaddr in (False, True):
                for count in (1, 3):
                    with self.subTest(slot=slot, blockaddr=blockaddr, count=count):
                        b = self.bench(slot=slot, blockaddr=blockaddr)
                        self.assertEqual(b.write(count), 0)
                        opcode = 24 if count == 1 else 25
                        self.assertEqual(b.trace, [(opcode, 0x345 * (1 if blockaddr else 512),
                                                     1 if count == 1 else 0x27)])
                        self.assertEqual(b.waits, [(slot, 3, 3, 2000)])
                        self.assertEqual(b.irq_calls, 2)
                        self.assertEqual(b.timeouts, 0)
                        self.assertEqual(b.response_reads, [])

    def test_completion_and_error_paths(self):
        for count in (1, 3):
            for events, result in (((1,), -10), ((2,), -10), ((0x208000,), -2), ((0x1008000,), -5)):
                with self.subTest(count=count, events=events):
                    b = self.bench(irqs=events)
                    self.assertEqual(b.write(count), result & 0xFFFFFFFF)
                    self.assertEqual([cmd for cmd, _, _ in b.trace], [24 if count == 1 else 25] * 3)
                    self.assertEqual(b.timeouts, 3 if events in ((1,), (2,)) else 0)

    def test_write_success_does_not_consume_r1(self):
        # Counterfactual: force the same host completion with contradictory R1.
        # This is about software inputs consumed, not a claim about a real card.
        for count in (1, 3):
            for response in (R1_READY_TRAN, R1_PRG, R1_READY_TRAN | (1 << 26)):
                b = self.bench(response=response)
                self.assertEqual(b.write(count), 0)
                self.assertEqual(b.response_reads, [])
                self.assertEqual([cmd for cmd, _, _ in b.trace], [24 if count == 1 else 25])

    def test_cmd13_positive_control_copies_status_but_is_not_a_ready_loop(self):
        for response in (R1_READY_TRAN, R1_PRG, R1_READY_TRAN | (1 << 26)):
            b = self.bench(response=response, irqs=(1,))
            self.assertEqual(b.run(STATUS, b.slot, REQUEST), 1)
            self.assertEqual(b.trace, [(13, 0x12340000, 0)])
            self.assertEqual(b.waits, [(0, 1, 3, 1000)])
            self.assertEqual(b.response_reads, [0xA04938D0])
            self.assertEqual(b.get(REQUEST), response)

    def test_removal_between_presence_checks(self):
        for count, cut, expected in ((1, SINGLE, 0xFFFFFFFF), (3, MULTI, 0xFFFFFFFF)):
            b = self.bench()
            b.remove_at = cut
            self.assertEqual(b.write(count), expected)
            self.assertEqual(b.trace, [])
            self.assertEqual(b.waits, [])

    def test_dispatch_builder_inventory(self):
        # 27 sequential A32 command builders; stop at their common tail entry.
        b = self.bench()
        first = 0xA0494128
        opcodes = []
        for addr in range(first, 0xA0494F50, 4):
            word, = struct.unpack_from('<I', self.image, addr - BASE)
            imm = word & 0xFFFFFF
            target = addr + 8 + ((imm ^ 0x800000) - 0x800000) * 4
            if word & 0x0E000000 != 0x0A000000 or target != DISPATCH:
                continue
            b.begin(first, (0, REQUEST, BUFFER, BUFFER), stop=DISPATCH)
            self.assertEqual(b.u.reg_read(UC_ARM_REG_PC), DISPATCH)
            opcodes.append(b.u.mem_read(REQ, 1)[0])
            first = addr + 12  # branch + two-instruction error epilogue
        self.assertEqual(opcodes, [0, 1, 2, 3, 6, 6, 7, 8, 8, 9, 11, 13, 16, 17, 18, 19, 24,
                                   25, 32, 33, 38, 55, 6, 41, 42, 51, 5])
        self.assertFalse({48, 49, 58, 59}.intersection(opcodes))


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(f'usage: {sys.argv[0]} base-parts [-v]')
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
