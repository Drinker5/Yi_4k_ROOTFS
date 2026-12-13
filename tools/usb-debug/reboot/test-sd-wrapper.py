"""C write wrapper linked to stock AmbaSD_WriteSector, in an offline SD model.

The reinitialization *call* is observed but its implementation is modeled:
it returns a selected value without changing the model card. IRQs, registers,
OS waits and the card are modeled as in test-sd-status.py. This test proves
neither physical writes nor SD cache flush/FLUSH_DONE.
"""
from hashlib import sha256
from importlib import import_module
from pathlib import Path
import sys
import unittest

from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1

sd = import_module("test-sd-status")
WRAPPER, INIT, RET_WRITE = 0xA048D7D4, 0xA048D928, 0xA048D87C
RET_INIT, RET_WRAPPER = 0xA048D864, 0xA033016C
RETRIES = 0xA078B180
CALLBACK, COMPLETED = 0xA0330148, 0xA1B05000


class Bench(sd.SD):
    def __init__(self, firmware, outcomes, retries=2, init_result=0, remove=False):
        super().__init__(firmware)
        self.outcomes = outcomes
        self.init_result = init_result
        self.remove = remove
        self.calls = []
        self.init_returns = []
        self.wrapper_returns = []
        self.init_pending = False
        self.put(RETRIES, retries)

    def hook(self, u, pc, size, data):
        if pc == sd.WRITE:
            channel, req = (u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1))
            if u.reg_read(UC_ARM_REG_LR) != RET_WRITE:
                raise AssertionError("write not called from the C wrapper")
            self.calls.append(("write", channel, tuple(self.get(req + 4*i) for i in range(3))))
        elif pc == RET_WRITE:
            self.calls.append(("returned", u.reg_read(UC_ARM_REG_R0)))
            if self.remove:
                self.put(self.port + sd.PRESENT, 0)
        elif pc == INIT:
            if u.reg_read(UC_ARM_REG_LR) != RET_INIT:
                raise AssertionError("init not called from the C wrapper")
            self.calls.append(("init-model", u.reg_read(UC_ARM_REG_R0), self.init_result))
            self.init_pending = True
            self.ret(self.init_result)
            return
        elif pc == RET_INIT and self.init_pending:
            self.init_returns.append(u.reg_read(UC_ARM_REG_R0))
            self.init_pending = False
        elif pc == RET_WRAPPER:
            self.wrapper_returns.append(u.reg_read(UC_ARM_REG_R0))
        super().hook(u, pc, size, data)

    def write_mmio(self, u, access, addr, size, value, data):
        if addr == self.port + sd.CMD and size == 4:
            index = len(self.trace)
            if index >= len(self.outcomes):
                raise AssertionError("unexpected command")
            self.irq_sequence = self.outcomes[index]
        super().write_mmio(u, access, addr, size, value, data)

    def wrapper(self, count=1, lba=0x345, buf=sd.BUFFER):
        return self.run(WRAPPER, buf, lba, count)

    def callback(self, count=1):
        self.put(sd.STACK, COMPLETED)  # fifth AAPCS argument
        self.put(COMPLETED, 0xDEADBEEF)
        return self.run(CALLBACK, 0x10302, sd.BUFFER, 0x345, count)


class Wrapper(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = (Path(sys.argv[1]) / "_part_lrtos.a9s").read_bytes()
        if sha256(cls.image).hexdigest() != "c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141":
            raise ValueError("not the pinned psolyca v1.10.52 RTOS partition")

    def check_commands(self, b, count, number):
        self.assertEqual(b.trace, [(24 if count == 1 else 25, 0x345,
                                    1 if count == 1 else 0x27)] * number)
        self.assertEqual(b.waits, [(0, 3, 3, 2000)] * number)
        self.assertEqual(b.response_reads, [])
        self.assertEqual(b.pending, False)
        self.assertEqual(b.init_pending, False)
        self.assertEqual(b.interrupt_status, 0)
        self.assertEqual(b.get(b.port + sd.PRESENT), 0 if b.remove else 0x140000)

    def test_success_and_retry_success(self):
        for count in (1, 3):
            for retry in (False, True):
                with self.subTest(count=count, retry=retry):
                    b = Bench(self.image, [(0x208000,)] * (3 if retry else 0) + [(1, 2)])
                    self.assertEqual(b.wrapper(count), 0)
                    req = ("write", 0, (count, 0x345, sd.BUFFER))
                    self.assertEqual(b.calls, ([req, ("returned", 0xFFFFFFFE),
                                                ("init-model", 0, 0)] if retry else [])
                                     + [req, ("returned", 0)])
                    self.check_commands(b, count, 4 if retry else 1)
                    self.assertEqual(b.irq_calls, 5 if retry else 2)
                    self.assertEqual(b.timeouts, 0)

    def test_terminal_failure_and_init_return_ignored(self):
        for init_result in (0, 7):
            with self.subTest(init_result=init_result):
                b = Bench(self.image, [(0x208000,)] * 6, init_result=init_result)
                self.assertEqual(b.wrapper(), 0xFFFFFFFE)
                req = ("write", 0, (1, 0x345, sd.BUFFER))
                self.assertEqual(b.calls, [req, ("returned", 0xFFFFFFFE),
                                           ("init-model", 0, init_result),
                                           req, ("returned", 0xFFFFFFFE)])
                self.assertEqual(b.init_returns, [init_result])
                self.check_commands(b, 1, 6)
                self.assertEqual(b.irq_calls, 6)
                self.assertEqual(b.timeouts, 0)

    def test_callback_mixed_terminal_failure_uses_last_error(self):
        b = Bench(self.image, [(0x208000,)] * 3 + [(1,)] * 3)
        self.assertEqual(b.callback(), 0xFFFFFFFF)
        self.assertEqual(b.get(COMPLETED), 0)
        req = ("write", 0, (1, 0x345, sd.BUFFER))
        self.assertEqual(b.calls, [req, ("returned", 0xFFFFFFFE),
                                   ("init-model", 0, 0),
                                   req, ("returned", 0xFFFFFFF6)])
        self.assertEqual(b.init_returns, [0])
        self.assertEqual(b.wrapper_returns, [0xFFFFFFF6])
        self.check_commands(b, 1, 6)
        self.assertEqual(b.irq_calls, 6)
        self.assertEqual(b.timeouts, 3)

    def test_timeout_then_retry(self):
        b = Bench(self.image, [(1,)] * 3 + [(1, 2)])
        self.assertEqual(b.wrapper(), 0)
        req = ("write", 0, (1, 0x345, sd.BUFFER))
        self.assertEqual(b.calls, [req, ("returned", 0xFFFFFFF6),
                                   ("init-model", 0, 0), req, ("returned", 0)])
        self.check_commands(b, 1, 4)
        self.assertEqual(b.timeouts, 3)
        self.assertEqual(b.irq_calls, 5)

    def test_callback_c_through_native_write(self):
        for outcomes, result, completed, n, retry in (
                ([(1, 2)], 0, 3, 1, False),
                ([(0x208000,)] * 3 + [(1, 2)], 0, 3, 4, True),
                ([(0x208000,)] * 6, 0xFFFFFFFF, 0, 6, True)):
            with self.subTest(commands=n):
                b = Bench(self.image, outcomes)
                self.assertEqual(b.callback(3), result)
                self.assertEqual(b.get(COMPLETED), completed)
                req = ("write", 0, (3, 0x345, sd.BUFFER))
                expected = ([req, ("returned", 0xFFFFFFFE), ("init-model", 0, 0)]
                            if retry else [])
                self.assertEqual(b.calls, expected + [req, ("returned",
                                 0 if result == 0 else 0xFFFFFFFE)])
                self.check_commands(b, 3, n)
                self.assertEqual(b.irq_calls, n + int(result == 0))
                self.assertEqual(b.timeouts, 0)

    def test_absence_after_failure_skips_init_and_retry(self):
        b = Bench(self.image, [(0x208000,)] * 3, remove=True)
        self.assertEqual(b.wrapper(), 0xFFFFFFFE)
        self.assertEqual(b.calls, [("write", 0, (1, 0x345, sd.BUFFER)),
                                   ("returned", 0xFFFFFFFE)])
        self.check_commands(b, 1, 3)
        self.assertEqual(b.irq_calls, 3)
        self.assertEqual(b.timeouts, 0)

    def test_zero_attempts(self):
        b = Bench(self.image, [], retries=0)
        self.assertEqual(b.wrapper(), 0xFFFFFFFF)
        self.assertEqual(b.calls, [])
        self.check_commands(b, 1, 0)
        self.assertEqual(b.irq_calls, 0)
        self.assertEqual(b.timeouts, 0)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test-sd-wrapper.py base-parts [-v]")
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
