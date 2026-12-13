"""Stock ARM wait → idle → IRQ → timer task; no device boot or USB actions."""
import argparse
import importlib.util
import unittest
from pathlib import Path

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_INVALID, UcError
from unicorn.arm_const import (UC_ARM_REG_C1_C0_2, UC_ARM_REG_CPSR, UC_ARM_REG_FPEXC,
                               UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                               UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_SPSR)

spec = importlib.util.spec_from_file_location(
    "rpmsg_rtos", Path(__file__).with_name("test-rpmsg-rtos.py"))
rp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rp)

IRQ_VECTOR = rp.BASE + 0x18
IRQ_DISPATCH, TICK_ISR, KERNEL_TICK = 0xA049762C, 0xA0495C30, 0xA03C2D64
VIC_READ, IRQ_EXIT, TIMER_RESUME = 0xA0481744, 0xA03BFA60, 0xA03C2C1C
SYSTEM_STATE, CURRENT, EXECUTE = 0xA17962E8, 0xA179630C, 0xA1796314
CLOCK, EXPIRED, WHEEL, WHEEL_CURSOR = 0xA1796810, 0xA1796784, 0xA1796788, 0xA1796D0C
TIMER_THREAD, TIMER_ENTRY = 0xA1796C34, 0xA03C2F64
SWITCH, IDLE = 0xA03C094C, 0xA03C0938
WAIT_CHECK, WAIT_GET, SUSPEND, SAVE_CONTEXT = 0xA03C38D0, 0xA03BD714, 0xA03C1D5C, 0xA03C1C8C
CALLBACK_RETURN = 0xA03C316C
CHECKPOINTS = {IRQ_VECTOR, IRQ_DISPATCH, VIC_READ, TICK_ISR, KERNEL_TICK, TIMER_RESUME,
               IRQ_EXIT, SWITCH, TIMER_ENTRY, WAIT_CHECK, WAIT_GET, SUSPEND, SAVE_CONTEXT}

BIND_TCB, TIMER, LATCH = 0xA1011000, 0xA1012000, 0xA1013000
LINK = 0xA17E0364
IRQ_STACK, BIND_STACK_BOTTOM, BIND_STACK = 0xA1018FF0, 0xA101A000, rp.STACK - 0x4000
CALLBACK, TOKEN = 0xA1020300, 0x19C0
VIC = (0xE0003000, 0xE0010000, 0xE001C000)
TIMER_MMIO = 0xE800B000
TICK_IRQ = 0x3F
NO_IRQ = 0x60
TICK_BIT = 1 << (TICK_IRQ & 31)


class Bench(rp.RtosRpmsg):
    def __init__(self, image, *, armed=True, linked=False):
        super().__init__(image)
        self.u.hook_add(UC_HOOK_MEM_INVALID, self.unmapped)
        self._require(self.read(rp.BASE) == 0xEA00003D
                      and self.read(rp.BASE + 0xF0) == 0xA03BC150, "RTOS base/vector")
        # Core 0 (Unicorn MPIDR), SVC; real kernel data init, not board startup.
        self.u.reg_write(UC_ARM_REG_CPSR, 0x13)
        self.u.reg_write(UC_ARM_REG_C1_C0_2, 0xF00000)
        self.u.reg_write(UC_ARM_REG_FPEXC, 0x40000000)
        self._require(self.call(0xA03C0CEC) == 0, "core 0 required")
        self.call(0xA03C0D7C)
        self.call(0xA03BDF9C)
        self._require(self.call(0xA03BC49C, rp.DEVICE) == 0, "event group create")
        self._require(
            self.call(0xA03BFC90, BIND_TCB, 0, 0xA03C982C, rp.DEVICE,
                      extra=(BIND_STACK_BOTTOM, 0x2000, 10, 10, 0, 1)) == 0,
            "bind thread create")
        self._require(
            self.call(0xA03C47A4, TIMER, 0, CALLBACK, TOKEN,
                      extra=(2, 0, int(armed), 0x30)) == 0,
            "one-shot timer create")
        self._require(self.read(EXECUTE) == BIND_TCB, "expected bind to be runnable")

        # Two BSS pages for HAL bookkeeping; MMIO is a passive register model.
        for page in (0xA1A39000, 0xA1A3A000, *VIC, TIMER_MMIO):
            self.u.mem_map(page, 0x1000)
        entry = 0xA078B700 + 7 * 28  # configuration for hardware timer index 7
        self._require(self.read(entry) == TICK_IRQ and self.read(entry + 4) == TICK_ISR,
                      "IRQ table/base mismatch")
        self.u.mem_write(rp.DATA, b"\x02\x00\x01\x00")
        self.word(rp.DATA + 4, self.read(entry + 4))
        self._require(self.call(0xA04975BC, self.read(entry), rp.DATA) == 0,
                      "ISR registration")
        self.linked = linked
        self.word(0xA06F22A0, int(linked))
        self._require(self.read(0xA0789610) == LINK, "LinkCtrl record pointer")
        if linked:
            # LinkCtrl record: pointer to latched IRQ ID and VIC masks read by ARM.
            self.word(LINK + 0x1C, LATCH)
            self.word(LINK + 0x24, TICK_BIT)
            self.word(LINK + 0x84, TICK_BIT)

        self.u.reg_write(UC_ARM_REG_CPSR, 0x92)  # IRQ bank
        self.u.reg_write(UC_ARM_REG_SP, IRQ_STACK)
        self.u.reg_write(UC_ARM_REG_CPSR, 0x13)
        self.word(SYSTEM_STATE, 0)
        self.word(CURRENT, BIND_TCB)  # start with this ready thread already running
        self.trace = []
        self.callbacks = []
        self.u.hook_add(UC_HOOK_CODE, self.observe)

    @staticmethod
    def _require(condition, what):
        if not condition:
            raise AssertionError(what)

    def observe(self, u, pc, _size, _data):
        if pc in CHECKPOINTS:
            self.trace.append(pc)
        if pc == CALLBACK:
            self.callbacks.append((u.reg_read(UC_ARM_REG_R0), self.read(CURRENT),
                                   u.reg_read(UC_ARM_REG_LR), self.read(SYSTEM_STATE)))
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    @staticmethod
    def unmapped(u, access, addr, size, _value, _data):
        pc = u.reg_read(UC_ARM_REG_PC)
        raise AssertionError(f"unexpected memory access {access} ({addr:#x}, {size}) at {pc:#x}")

    def run_to_idle(self, start):
        try:
            self.u.emu_start(start, IDLE, count=20000)
        except UcError as error:
            raise AssertionError(f"ARM stop at {self.u.reg_read(UC_ARM_REG_PC):#x}: {error}") from error
        pc = self.u.reg_read(UC_ARM_REG_PC)
        self._require(pc == IDLE, f"expected idle WFI, stopped at {pc:#010x}")

    def suspend_bind(self, *, descriptor=False):
        self.buffer_available = descriptor
        args = self.cold_bind_until_wait()
        self.wait_result = self.u.reg_read(UC_ARM_REG_R3)
        self.word(self.wait_result, 0xDEADBEEF)
        # Continue from the actual wait entry. No modeled namespace reply.
        self.run_to_idle(rp.WAIT_EVENT)
        self.bind_sp = self.read(BIND_TCB + 8)
        self._require(BIND_STACK_BOTTOM <= self.bind_sp < BIND_STACK, "bind stack not saved")
        self.bind_stack = bytes(self.u.mem_read(self.bind_sp, BIND_STACK - self.bind_sp))
        return args

    def inject_irq_at_idle(self, *, deliver_tick=True):
        # Model only exception entry and the IRQ inputs, not a call to the ISR.
        self._require(self.u.reg_read(UC_ARM_REG_PC) == IDLE, "not at idle")
        cpsr = self.u.reg_read(UC_ARM_REG_CPSR)
        self._require((cpsr & 0x9F) == 0x13, "IRQ masked or not in SVC")
        # With LinkCtrl, keep VIC pending even for the invalid latched-ID control.
        self.word(VIC[1] + 4, TICK_BIT if deliver_tick or self.linked else 0)
        self.word(VIC[1] + 0x6C, TICK_IRQ & 31)
        self.word(VIC[1] + 0x38, 0)  # observe a fresh controller ack write
        if self.linked:
            self.word(LATCH, TICK_IRQ if deliver_tick else NO_IRQ)
        self.u.reg_write(UC_ARM_REG_CPSR, (cpsr & ~0x1F) | 0x92)
        self.u.reg_write(UC_ARM_REG_SPSR, cpsr)
        self.u.reg_write(UC_ARM_REG_LR, IDLE + 4)
        self.run_to_idle(IRQ_VECTOR)


class Tests(unittest.TestCase):
    def assert_bind_blocked(self, b):
        self.assertEqual((b.read(SYSTEM_STATE), b.read(CURRENT), b.read(EXECUTE)),
                         (0, 0, 0))
        self.assertEqual((b.read(BIND_TCB + 0x30), b.read(BIND_TCB + 0x4C),
                          b.read(BIND_TCB + 0x64), b.read(BIND_TCB + 0x70),
                          b.read(BIND_TCB + 0x7C), b.read(BIND_TCB + 0x80),
                          b.read(BIND_TCB + 0x84)),
                         (7, 0xFFFFFFFF, 0, rp.DEVICE, 1, b.wait_result, 3))
        self.assertEqual((b.read(rp.DEVICE + 0x10), b.read(rp.DEVICE + 0x14),
                          b.read(rp.DEVICE + 0x50), b.read(b.wait_result), b.events),
                         (BIND_TCB, 1, rp.NS, 0xDEADBEEF, []))
        self.assertEqual(b.read(BIND_TCB + 8), b.bind_sp)
        self.assertEqual(bytes(b.u.mem_read(b.bind_sp, len(b.bind_stack))), b.bind_stack)
        self.assertEqual(b.read(TIMER_THREAD + 0x30), 3)  # suspended, not running

    def suspend(self, b, *, descriptor=False):
        self.assertEqual(b.suspend_bind(descriptor=descriptor),
                         (rp.DEVICE, 1, 3, 0xFFFFFFFF))
        self.assertEqual((len(b.submitted), b.kicks), (int(descriptor), int(descriptor)))
        self.assertEqual(b.trace, [WAIT_CHECK, WAIT_GET, SUSPEND, SAVE_CONTEXT])
        b.trace.clear()
        self.assert_bind_blocked(b)

    def assert_tick(self, b, when, *, dispatched=False):
        self.assertEqual((b.read(CLOCK), b.read(WHEEL_CURSOR), b.read(EXPIRED)),
                         (when, WHEEL + 4 * when, 0))
        self.assertEqual(b.read(VIC[1] + 0x38), TICK_BIT)
        trace = [IRQ_VECTOR, IRQ_DISPATCH]
        if not b.linked:
            trace += [VIC_READ]
        trace += [TICK_ISR, KERNEL_TICK]
        if dispatched:
            trace += [TIMER_RESUME]
        trace += [IRQ_EXIT]
        if dispatched:
            trace += [SWITCH, TIMER_ENTRY, SUSPEND, SAVE_CONTEXT]
        self.assertEqual(b.trace, trace)
        self.assert_bind_blocked(b)
        b.trace.clear()

    def test_irq_expires_timer_without_releasing_bind(self):
        for linked in (False, True):
            for descriptor in (False, True):
                with self.subTest(linked=linked, descriptor=descriptor):
                    b = Bench(self.image, linked=linked)
                    self.suspend(b, descriptor=descriptor)
                    self.assertEqual(b.read(WHEEL + 4), TIMER + 8)
                    b.inject_irq_at_idle()
                    self.assert_tick(b, 1)
                    self.assertEqual(b.callbacks, [])
                    b.inject_irq_at_idle()
                    self.assert_tick(b, 2, dispatched=True)
                    self.assertEqual(b.callbacks, [(TOKEN, TIMER_THREAD, CALLBACK_RETURN, 0)])
                    self.assertEqual((b.read(WHEEL + 4), b.read(TIMER + 0x20)), (0, 0))
                    b.inject_irq_at_idle()
                    self.assert_tick(b, 3)
                    self.assertEqual(len(b.callbacks), 1)

    def assert_irq_not_delivered(self, *, linked):
        b = Bench(self.image, linked=linked)
        self.suspend(b)
        for _ in range(2):
            b.inject_irq_at_idle(deliver_tick=False)
            trace = [IRQ_VECTOR, IRQ_DISPATCH] + ([] if linked else [VIC_READ]) + [IRQ_EXIT]
            self.assertEqual(b.trace, trace)
            self.assertEqual(b.read(VIC[1] + 0x38), 0)
            self.assertEqual((b.read(CLOCK), b.read(WHEEL_CURSOR), b.read(WHEEL + 4)),
                             (0, WHEEL, TIMER + 8))
            self.assertEqual(b.callbacks, [])
            self.assert_bind_blocked(b)
            b.trace.clear()

    def test_no_pending_vic_irq_does_not_consume_armed_timer(self):
        self.assert_irq_not_delivered(linked=False)

    def test_out_of_range_link_irq_does_not_consume_armed_timer(self):
        self.assert_irq_not_delivered(linked=True)

    def test_tick_without_armed_timer_does_not_schedule_timer_thread(self):
        b = Bench(self.image, armed=False)
        self.suspend(b)
        for when in (1, 2):
            b.inject_irq_at_idle()
            self.assert_tick(b, when)
            self.assertEqual(b.callbacks, [])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    Tests.image = args.image
    unittest.main(argv=[__file__], verbosity=2)
