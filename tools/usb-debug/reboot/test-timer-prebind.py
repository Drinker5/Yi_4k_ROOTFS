"""Core-0 ThreadX timer bring-up and scheduling; offline ARM, no USB or device boot."""
import argparse
import hashlib
import importlib.util
import struct
import unittest
from pathlib import Path

from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_MODE_ARM, Uc, UcError
from unicorn.arm_const import (UC_CPU_ARM_CORTEX_A9, UC_ARM_REG_C1_C0_2, UC_ARM_REG_CPSR,
                               UC_ARM_REG_FPEXC, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                               UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_SPSR)

spec = importlib.util.spec_from_file_location(
    "timer_rtos", Path(__file__).with_name("test-timer-rtos.py"))
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)
rp = t.rp

BOOT = 0xA03BC1B0  # core 0 after the reset stub's stack/VFP/BSS setup
HAL_WAIT, HAL_ACK, REGISTERED, STARTED = 0xA04A1D78, 0xA07895E0, 0xA04A1D88, 0xA04A1DB0
TX_WAIT, TX_RELEASE, TX_PEER_READY = 0xA03BE0A0, 0xA03BE0B8, 0xA17962E4
IRQ_OPEN = 0xA03C0900  # immediately after scheduler clears CPSR.I/F
ROOT_TCB, ROOT_ENTRY = 0xA144D9D8, 0xA02A7968
BOSS_IPC_INIT, BIND_ENTRY = 0xA03D0170, 0xA03C982C
ALLOC_ENDPOINT = 0xA1019000
VIC_BANK = t.VIC[1]
ISR_SLOT = 0xA1A3A548 + 4 * t.TICK_IRQ
TIMER7_CONTROL = 1 << 28
TIMER7_RELOAD = t.TIMER_MMIO + 0x74
HAL_CLOCK_CACHE, MODEL_BUS_CLOCK = 0xA078C1A8, 24_000_000
TIMER_EXCLUDE = t.TIMER + 0x24  # internal timer +0x1c, read by 0xa03c2fe4
THREAD_EXCLUDE = 0xA03BC7D8
THREAD_CREATE, THREAD_RESUME = 0xA03C4240, 0xA03BC31C
IRQ_SAVE_THREAD, ROTATE_READY = 0xA03BFB00, 0xA03C2780
WORK_TCB, WORK_ENTRY, WORK_FLAG = 0xA1014000, 0xA1020400, 0xA1015000
WORK2_TCB, WORK2_ENTRY, WORK2_FLAG = WORK_TCB + 0x100, WORK_ENTRY + 0x100, WORK_FLAG + 4

# Test thread payload only: poll the model flag, then return to the stock
# ThreadX thread shell (which marks the TCB complete and reschedules).
WORK = struct.pack("<4I", 0xE5901000, 0xE3510000, 0x0AFFFFFC, 0xE12FFF1E)
CHECKS = t.CHECKPOINTS | {IRQ_SAVE_THREAD, ROTATE_READY, 0xA03C5464, 0xA03C5494, 0xA03C9C94}
STUBS = {0xA04A41E8: "MMU/cache setup", 0xA04A4558: "PLL setup",
         0xA0187E78: "early UART setup", 0xA02A70EC: "log",
         0xA03CA084: "peer link setup in the separate BossIpcInit slice"}


class Bench:
    # Reuse the AAPCS call/memory helpers, not the RPMsg fixture or its stubs.
    word, read, call = rp.RtosRpmsg.word, rp.RtosRpmsg.read, rp.RtosRpmsg.call

    def __init__(self, image):
        blob = Path(image).read_bytes()
        self.require(hashlib.sha256(blob).hexdigest() == rp.HASH, "unexpected RTOS SHA-256")
        self.u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A9)
        self.u.mem_map(rp.BASE, 0x1800000)
        self.u.mem_write(rp.BASE, blob)
        self.require(self.read(rp.BASE) == 0xEA00003D
                     and self.read(rp.BASE + 0xF0) == 0xA03BC150, "base/vector")
        # Verify the *file-backed* entries before any HAL code modifies them.
        index7 = 0xA078B700 + 7 * 28
        self.require((self.read(index7), self.read(index7 + 4)) == (t.TICK_IRQ, t.TICK_ISR),
                     "timer #7 IRQ/ISR entry")
        self.require(self.read(0xA0789610) == t.LINK, "initial LinkCtrl pointer")
        for page in (*t.VIC, t.TIMER_MMIO, 0xF0002000, 0xE001B000, 0xE800D000,
                     0xA1A39000, 0xA1A3A000):
            self.u.mem_map(page, 0x1000)
        self.u.reg_write(UC_ARM_REG_CPSR, 0xD2)
        self.u.reg_write(UC_ARM_REG_SP, t.IRQ_STACK)
        self.u.reg_write(UC_ARM_REG_CPSR, 0xD3)
        self.u.reg_write(UC_ARM_REG_C1_C0_2, 0xF00000)
        self.u.reg_write(UC_ARM_REG_FPEXC, 0x40000000)
        self.trace, self.stubs, self.callbacks = [], [], []
        self.irq_enabled = False
        self.u.hook_add(UC_HOOK_CODE, self.hook)
        self.u.hook_add(UC_HOOK_MEM_WRITE, self.vic_enable,
                        begin=VIC_BANK + 0x10, end=VIC_BANK + 0x14)
        self.require(self.call(0xA03C0CEC) == 0, "core 0 required")

    @staticmethod
    def require(condition, label):
        if not condition:
            raise AssertionError(label)

    def hook(self, u, pc, _size, _data):
        if pc in CHECKS:
            self.trace.append(pc)
        if pc == t.CALLBACK:
            self.callbacks.append((self.read(t.CLOCK), u.reg_read(UC_ARM_REG_R0),
                                   self.read(t.CURRENT), u.reg_read(UC_ARM_REG_LR),
                                   self.read(t.SYSTEM_STATE)))
        elif pc in STUBS:
            self.stubs.append(pc)
            u.reg_write(UC_ARM_REG_R0, 0)
        elif pc == 0xA03CD2D8:  # no boot heap in the isolated BossIpcInit slice
            self.require(u.reg_read(UC_ARM_REG_R0) == 0x60
                         and u.reg_read(UC_ARM_REG_LR) == 0xA03C9768, "endpoint allocation")
            self.stubs.append(pc)
            u.reg_write(UC_ARM_REG_R0, ALLOC_ENDPOINT)
        else:
            return
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def vic_enable(self, _u, _access, addr, size, value, _data):
        self.require(size == 4 and addr in (VIC_BANK + 0x10, VIC_BANK + 0x14),
                     "expected VIC enable set/clear writes")
        if value & t.TICK_BIT:
            self.irq_enabled = addr == VIC_BANK + 0x10

    def run(self, stop, *, start=None, count=20000, bounded_loop=False):
        start = self.u.reg_read(UC_ARM_REG_PC) if start is None else start
        try:
            self.u.emu_start(start, 0 if bounded_loop else stop, count=count)
        except UcError as error:
            raise AssertionError(f"ARM stop at {self.u.reg_read(UC_ARM_REG_PC):#x}: {error}") from error
        pc = self.u.reg_read(UC_ARM_REG_PC)
        self.require(pc == stop, f"expected stop at {stop:#x}, got {pc:#x}")

    def inject_tick(self, stop):
        """One external pending tick and architectural IRQ entry; no ISR shortcut."""
        cpsr = self.u.reg_read(UC_ARM_REG_CPSR)
        if cpsr & 0x80 or not self.irq_enabled or not (
                self.read(t.TIMER_MMIO + 0x30) & TIMER7_CONTROL
                and self.read(VIC_BANK + 0x30) & t.TICK_BIT):
            return False
        pc = self.u.reg_read(UC_ARM_REG_PC)
        self.require(cpsr & 0x1F == 0x13, "expected SVC IRQ source context")
        self.require(self.read(t.LINK + 0x1C) == 0, "expected pre-handoff VIC selection")
        self.word(VIC_BANK + 4, t.TICK_BIT)
        self.word(VIC_BANK + 0x6C, t.TICK_IRQ & 31)
        self.word(VIC_BANK + 0x38, 0)
        self.u.reg_write(UC_ARM_REG_CPSR, (cpsr & ~0x1F) | 0x92)
        self.u.reg_write(UC_ARM_REG_SPSR, cpsr)
        self.u.reg_write(UC_ARM_REG_LR, pc + 4)
        self.run(stop, start=t.IRQ_VECTOR)
        self.require(self.read(VIC_BANK + 0x38) == t.TICK_BIT, "missing VIC ack")
        self.word(VIC_BANK + 4, 0)
        return True

    def arm(self, *, exclude_peer=False):
        self.require(self.call(0xA03C47A4, t.TIMER, 0, t.CALLBACK, t.TOKEN,
                               extra=(2, 0, 1, 0x30)) == 0, "timer create")
        self.require(self.read(TIMER_EXCLUDE) == 0, "stock timer exclusion word")
        if exclude_peer:
            # The stock timer thread reads this field and reapplies its own
            # exclusion. Pinning only the TCB does not isolate a callback.
            self.word(TIMER_EXCLUDE, 2)

    def worker(self, priority, threshold, quantum, *, second=False):
        tcb, entry, flag, stack = ((WORK2_TCB, WORK2_ENTRY, WORK2_FLAG, 0xA101C000)
                                   if second else (WORK_TCB, WORK_ENTRY, WORK_FLAG, 0xA1016000))
        self.u.mem_write(entry, WORK)
        self.require(self.call(THREAD_CREATE, tcb, 0, entry, flag,
                               extra=(stack, 0x2000, priority, threshold, quantum,
                                      0, 0xD8)) == 0, "worker create")
        self.require(self.call(THREAD_EXCLUDE, tcb, 2) == 0, "worker core exclusion")
        self.require(self.call(THREAD_RESUME, tcb) == 0, "worker resume")


class Tests(unittest.TestCase):
    def assert_callback(self, b, tick):
        self.assertEqual(b.callbacks, [(tick, t.TOKEN, t.TIMER_THREAD, t.CALLBACK_RETURN, 0)])
        self.assertEqual((b.read(t.TIMER_THREAD + 0x30), b.read(t.EXPIRED),
                          b.read(t.TIMER + 0x20)), (3, 0, 0))

    def advance_to_scheduler_release(self, b, *, check_gates=False):
        b.run(HAL_WAIT, start=BOOT)
        if check_gates:
            b.run(HAL_WAIT, count=3, bounded_loop=True)
            self.assertEqual((b.read(HAL_ACK), b.read(ISR_SLOT)), (1, 0))
            self.assertFalse(b.inject_tick(HAL_WAIT))
        b.word(HAL_ACK, 0x00504D53)  # core 1 response; no second CPU emulated
        b.word(HAL_CLOCK_CACHE, 4 * MODEL_BUS_CLOCK)  # read by 0xa04a4b68 >> 2
        b.run(REGISTERED)
        self.assertEqual((b.read(ISR_SLOT), b.irq_enabled,
                          b.read(t.TIMER_MMIO + 0x30) & TIMER7_CONTROL),
                         (t.TICK_ISR, False, 0))
        b.run(STARTED)
        self.assertEqual((b.read(TIMER7_RELOAD), b.read(TIMER7_RELOAD + 4),
                          b.read(t.TIMER_MMIO + 0x30) & TIMER7_CONTROL,
                          b.read(VIC_BANK + 0x30) & t.TICK_BIT, b.irq_enabled),
                         (24000, 24000, TIMER7_CONTROL, t.TICK_BIT, True))
        self.assertTrue(b.u.reg_read(UC_ARM_REG_CPSR) & 0x80)
        self.assertFalse(b.inject_tick(STARTED))
        b.run(TX_WAIT)
        if check_gates:
            b.run(TX_WAIT, count=6, bounded_loop=True)
            self.assertEqual((b.read(t.SYSTEM_STATE), b.read(t.SYSTEM_STATE + 4),
                              b.read(TX_PEER_READY), b.read(t.CURRENT)),
                             (0xF0F0F0F0, 0xF0F0F0F0, 1, 0))
            self.assertFalse(b.inject_tick(TX_WAIT))
        b.word(t.SYSTEM_STATE + 4, 0)  # modeled completion of core 1's ThreadX rendezvous
        b.run(TX_RELEASE)

    def test_irq_opens_and_timer_runs_before_bind_probe(self):
        b = Bench(self.image)
        self.advance_to_scheduler_release(b, check_gates=True)
        b.run(IRQ_OPEN)
        self.assertEqual((b.read(t.SYSTEM_STATE), b.read(t.CURRENT), b.read(t.EXECUTE),
                          b.read(t.CLOCK), b.read(t.WHEEL_CURSOR)), (0, 0, ROOT_TCB, 0, t.WHEEL))
        self.assertTrue(b.inject_tick(ROOT_ENTRY))
        self.assertEqual(b.trace, [t.IRQ_VECTOR, t.IRQ_DISPATCH, t.VIC_READ,
                                   t.TICK_ISR, t.KERNEL_TICK, t.IRQ_EXIT, t.SWITCH])
        self.assertEqual((b.read(t.CLOCK), b.read(t.CURRENT), b.callbacks), (1, ROOT_TCB, []))
        context = b.u.context_save()
        # Isolated calls while RootTask is current, before its first instruction.
        self.assertEqual(b.call(THREAD_EXCLUDE, ROOT_TCB, 2), 0)
        self.assertEqual(b.call(THREAD_EXCLUDE, t.TIMER_THREAD, 2), 0)
        b.arm(exclude_peer=True)
        b.u.context_restore(context)
        self.assertTrue(b.inject_tick(ROOT_ENTRY + 4))
        self.assertEqual((b.read(t.CLOCK), b.callbacks), (2, []))
        self.assertTrue(b.inject_tick(ROOT_ENTRY + 8))
        self.assert_callback(b, 3)

        # Separate caller slice; not a claim that RootTask called BossIpcInit.
        b.trace.clear()
        b.call(BOSS_IPC_INIT, 0, stop=BIND_ENTRY)
        self.assertEqual(b.trace, [0xA03C5464, 0xA03C5494, 0xA03C9C94])
        self.assertEqual((b.u.reg_read(UC_ARM_REG_R0), b.u.reg_read(UC_ARM_REG_R1)),
                         (ALLOC_ENDPOINT, 0xA060DF30))
        self.assertEqual((b.read(0xA1796DE8), b.read(0xA17979BC)), (ALLOC_ENDPOINT, 0))
        self.assertEqual(b.stubs, [0xA04A41E8, 0xA04A4558, 0xA0187E78,
                                   0xA02A70EC, 0xA03CA084, 0xA03CD2D8])

    def work_bench(self, priority, threshold, quantum, *, exclude_timer=True, second=False):
        b = Bench(self.image)
        self.advance_to_scheduler_release(b)
        context = b.u.context_save()
        # Real create/resume calls in ThreadX init state, using a scratch stack.
        self.assertEqual(b.call(THREAD_EXCLUDE, ROOT_TCB, 2), 0)
        if exclude_timer:
            self.assertEqual(b.call(THREAD_EXCLUDE, t.TIMER_THREAD, 2), 0)
        b.worker(priority, threshold, quantum)
        if second:
            b.worker(priority, threshold, quantum, second=True)
        b.arm(exclude_peer=exclude_timer)
        b.u.context_restore(context)
        b.run(WORK_ENTRY)
        self.assertEqual((b.read(t.CURRENT), b.read(t.EXECUTE), b.read(t.EXECUTE + 4),
                          b.read(ROOT_TCB + 0x30), b.read(t.TIMER_THREAD + 0x2C)),
                         (WORK_TCB, WORK_TCB, 0, 0, 0))
        self.assertEqual((b.read(WORK_TCB + 0x2C), b.read(WORK_TCB + 0x3C),
                          b.read(WORK_TCB + 0x1C)), (priority, threshold, quantum))
        return b

    def run_busy_ticks(self, b, n, *, callback_tick=None, peer=False):
        for tick in range(1, n + 1):
            if tick > 1:
                b.run(WORK_ENTRY)
            b.trace.clear()
            self.assertTrue(b.inject_tick(WORK_ENTRY + 4))
            self.assertEqual((b.read(t.CLOCK), b.read(t.CURRENT), b.read(t.SYSTEM_STATE)),
                             (tick, WORK_TCB, 0))
            if callback_tick is not None and tick >= callback_tick:
                self.assert_callback(b, callback_tick)
                self.assertEqual(b.read(t.WHEEL_CURSOR), t.WHEEL + 4 * (tick - callback_tick + 2))
                if tick == callback_tick:
                    self.assertLess(b.trace.index(t.IRQ_EXIT), b.trace.index(IRQ_SAVE_THREAD))
                    self.assertLess(b.trace.index(IRQ_SAVE_THREAD), b.trace.index(t.SWITCH))
            else:
                self.assertEqual(b.callbacks, [])
                if tick >= 2:
                    self.assertEqual((b.read(t.TIMER_THREAD + 0x30), b.read(t.EXPIRED),
                                      b.read(t.WHEEL_CURSOR), b.read(t.WHEEL + 4)),
                                     (0, 1, t.WHEEL + 4, t.TIMER + 8))
                    self.assertEqual(b.read(t.EXECUTE + 4), t.TIMER_THREAD if peer else 0)

    def test_lower_priority_is_preempted_on_expiry(self):
        self.run_busy_ticks(self.work_bench(7, 7, 0), 5, callback_tick=2)

    def test_equal_priority_timeslice_dispatches_on_tick_four(self):
        b = self.work_bench(0, 0, 4)
        self.run_busy_ticks(b, 4, callback_tick=4)
        self.assertIn(ROTATE_READY, b.trace)

    def test_two_equal_priority_workers_put_two_quanta_before_callback(self):
        b = self.work_bench(0, 0, 4, second=True)
        self.assertEqual(b.read(WORK2_TCB + 0x30), 0)
        self.run_busy_ticks(b, 3)
        b.run(WORK_ENTRY)
        b.trace.clear()
        self.assertTrue(b.inject_tick(WORK2_ENTRY))
        self.assertEqual((b.read(t.CLOCK), b.read(t.CURRENT), b.callbacks), (4, WORK2_TCB, []))
        self.assertIn(ROTATE_READY, b.trace)
        for tick in range(5, 9):
            if tick > 5:
                b.run(WORK2_ENTRY)
            self.assertTrue(b.inject_tick(WORK2_ENTRY + 4 if tick < 8 else WORK_ENTRY + 4))
            self.assertEqual(b.read(t.CLOCK), tick)
            if tick < 8:
                self.assertEqual((b.read(t.CURRENT), b.callbacks), (WORK2_TCB, []))
                self.assertEqual((b.read(t.EXPIRED), b.read(t.WHEEL_CURSOR)), (1, t.WHEEL + 4))
        self.assertEqual(b.read(t.CURRENT), WORK_TCB)
        self.assert_callback(b, 8)

    def test_no_slice_or_preemption_threshold_can_defer_callback(self):
        for priority, threshold, quantum in ((0, 0, 0), (7, 0, 4)):
            with self.subTest(priority=priority, threshold=threshold, quantum=quantum):
                b = self.work_bench(priority, threshold, quantum)
                self.run_busy_ticks(b, 8)
                self.assertNotIn(ROTATE_READY, b.trace)
                b.word(WORK_FLAG, 1)
                b.run(ROOT_ENTRY)
                self.assertEqual((b.read(WORK_TCB + 0x30), b.read(t.CLOCK)), (1, 8))
                self.assert_callback(b, 8)  # no ninth tick needed

    def test_stock_timer_eligibility_allows_peer_assignment(self):
        b = self.work_bench(0, 0, 4, exclude_timer=False)
        self.run_busy_ticks(b, 5, peer=True)
        self.assertEqual(b.read(t.CURRENT + 4), 0)  # the peer CPU did not execute


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    Tests.image = args.image
    unittest.main(argv=[__file__], verbosity=2)
