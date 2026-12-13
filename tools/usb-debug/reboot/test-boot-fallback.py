"""19k: isolated BOSS fallback and independent resume entry, no device I/O."""
from importlib import import_module
import sys
import unittest

usb = import_module("test-usb-handoff")
origin = import_module("test-boot-origin")
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3

WORKER = 0xA03CEC94
DIRECT_CALLER = 0xA0247658
LOADERS = (0xA0484F84, 0xA0488904)
WAIT, SET = 0xA03BC4AC, 0xA03BC4E8


class Fallback(origin.Origin):
    def setUp(self):
        super().setUp()
        self.calls = []
        self.stubs.update({
            0xA0484F80: 0, 0xA04A3BD4: usb.BUFFER,
            WAIT: 0, SET: 0, 0xA03CD86C: 0, 0xA048E63C: 100,
            LOADERS[0]: 0, LOADERS[1]: 0,
            0xA03BC320: 0, 0xA03C6548: 0, 0xA03C5E80: 1,
        })

    def hook(self, cpu, pc, size, data):
        if hasattr(self, "calls") and pc in (
            origin.COMPARE, origin.RAM, origin.NAND, *LOADERS, WAIT, SET,
            0xA03CD86C, 0xA03BC320, 0xA03C6548, 0xA03C5E80, 0xA03C7840,
        ):
            self.calls.append((pc, tuple(cpu.reg_read(r) for r in (
                UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))))
        super().hook(cpu, pc, size, data)

    def worker(self, ram, restore, backend, load_result, wait=0, signal=0):
        self.cpu.mem_write(origin.MARKER, self.tag + (self.tag if ram else bytes(16)))
        self.word(0xA14453AC, backend)
        self.stubs.update({origin.RAM: restore, origin.NAND: restore,
                           LOADERS[backend]: load_result & 0xFFFFFFFF,
                           WAIT: wait, SET: signal})
        self.call(WORKER)
        return [p for p, _ in self.calls]

    def test_worker_restore_success_skips_load_both_origins(self):
        for ram in (False, True):
            with self.subTest(ram=ram):
                self.setUp()
                calls = self.worker(ram, 0, 0, -1)
                self.assertIn(origin.RAM if ram else origin.NAND, calls)
                self.assertNotIn(LOADERS[0], calls)
                self.assertNotIn(LOADERS[1], calls)
                self.assertEqual([args[1] for pc, args in self.calls if pc == SET], [2])

    def test_failed_restore_fallback_success_and_error(self):
        for ram in (False, True):
            for backend in (0, 1):
                for result in (0, 1, -1):
                    with self.subTest(ram=ram, backend=backend, result=result):
                        self.setUp()
                        calls = self.worker(ram, 1, backend, result)
                        self.assertEqual(calls.count(origin.RAM if ram else origin.NAND), 1)
                        self.assertNotIn(origin.NAND if ram else origin.RAM, calls)
                        self.assertEqual(calls.count(LOADERS[backend]), 1)
                        self.assertNotIn(LOADERS[1 - backend], calls)
                        args = next(args for pc, args in self.calls if pc == LOADERS[backend])
                        self.assertEqual(args, (1, 4, usb.BUFFER, 5000))
                        self.assertLess(calls.index(origin.RAM if ram else origin.NAND),
                                        calls.index(LOADERS[backend]))
                        self.assertEqual([args[1] for pc, args in self.calls if pc == SET],
                                         [2] if result >= 0 else [])
                        if result >= 0:
                            self.assertLess(calls.index(LOADERS[backend]), calls.index(SET))
                        error_log = 0xA060F510 if backend == 0 else 0xA060F530
                        self.assertEqual(error_log in self.logs, result < 0)

    def test_wait_failure_stops_before_selector(self):
        calls = self.worker(False, 1, 0, 0, wait=1)
        self.assertNotIn(origin.COMPARE, calls)
        self.assertNotIn(origin.NAND, calls)
        self.assertNotIn(origin.RAM, calls)
        self.assertNotIn(LOADERS[0], calls)
        self.assertNotIn(LOADERS[1], calls)
        self.assertNotIn(SET, calls)
        self.assertEqual(self.read(0xA0789694), 0)

    def test_signal_error_is_logged_after_attempt(self):
        calls = self.worker(False, 1, 0, 0, signal=1)
        self.assertIn(SET, calls)
        self.assertIn(0xA060EDB8, self.logs)

    def test_independent_entry_caller_bypasses_comparison(self):
        for arg in (0, 1, 2, 3, 4):
            for result in (0, 1):
                for wait_result in (0, 7):
                    with self.subTest(arg=arg, result=result, wait_result=wait_result):
                        self.setUp()
                        self.cpu.mem_write(origin.MARKER, self.tag + self.tag)
                        self.stubs.update({origin.RAM: result, origin.NAND: result,
                                           0xA03C5E80: wait_result})
                        self.word(0xA1445328, 1)  # skip simulated SEV/WFE
                        self.assertEqual(self.call(DIRECT_CALLER, arg), wait_result)
                        calls = [pc for pc, _ in self.calls]
                        self.assertEqual(calls.count(0xA03C7840), 1)
                        entry_args = next(args for pc, args in self.calls if pc == 0xA03C7840)
                        self.assertEqual(entry_args[0], arg)
                        self.assertNotIn(origin.COMPARE, calls)
                        self.assertNotIn(SET, calls)
                        self.assertEqual(calls.count(origin.NAND), int(arg == 0))
                        self.assertEqual(calls.count(origin.RAM), int(1 <= arg <= 3))
                        self.assertEqual(calls.count(0xA03C5E80), 1)
                        self.assertLess(calls.index(0xA03C7840), calls.index(0xA03C5E80))
                        if arg < 4:
                            attempt = origin.NAND if arg == 0 else origin.RAM
                            self.assertLess(calls.index(0xA03C7840), calls.index(attempt))
                            self.assertLess(calls.index(attempt), calls.index(0xA03C5E80))
                        self.assertEqual(self.read(0xA1796DEC), 1)
                        self.assertEqual(self.cpu.mem_read(origin.MARKER, 32), self.tag + self.tag)

    def test_independent_entry_return_and_residual_flag(self):
        for arg in (0, 1, 2, 3, 4):
            for result in (0, 1, 0xFFFFFFFF):
                with self.subTest(arg=arg, result=result):
                    self.setUp()
                    self.stubs.update({origin.RAM: result, origin.NAND: result})
                    self.word(0xA1445328, 1)
                    self.assertEqual(self.call(0xA03C7840, arg),
                                     result if arg <= 3 else 0xFFFFFFFF)
                    self.assertEqual(self.read(0xA1796DEC), 1)
                    self.assertNotIn(origin.COMPARE, [pc for pc, _ in self.calls])


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test-boot-fallback.py base-parts [-v]")
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
