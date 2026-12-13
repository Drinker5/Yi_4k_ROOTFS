"""Offline stock writeback -> registered C callback -> native SD write.

The registration is native, but volume/cache/partition and controller/IRQ
are modeled. No card, persistence, SD cache state or FLUSH_DONE is established.
Use --events alone after base-parts to emit both validated JSON lines.
Consumers must require exit status 0 and exactly the two named scenarios.
"""
from importlib import import_module
from contextlib import redirect_stdout
from io import StringIO
import json
import sys
import unittest

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE

binding = import_module("test-card-binding")
sd = import_module("test-sd-status")
wb, usb = binding.wb, binding.usb
EMIT = "--events" in sys.argv
EVENTS = []


class ObservedSD(sd.SD):
    def write_mmio(self, u, access, addr, size, value, data):
        if addr == self.port + sd.CMD and size == 4:
            self.history.append(("command", (value >> 24) & 63,
                                 self.get(self.port + sd.ARG), value & 0xFFFF))
        super().write_mmio(u, access, addr, size, value, data)


class WritebackObserver(binding.Binding):
    # This fixture reuses registration, not Binding's stubbed-driver test cases.
    test_c_success = test_c_error = test_d_success = test_d_error = None

    def setUp(self):
        self.history = []
        self.opens = []
        super().setUp()
        # Binding only used stubs while registering; execute the C wrapper now.
        del self.stubs[binding.SD_WRITE_C]
        self.word(wb.VOLUME + 0x7634, self.handles[0])
        self.stubs[0xA029BC84] = 0  # same five-slot model as test-card-sync
        self.card = ObservedSD(self.rtos)
        self.card.history = self.history
        self.card.u = self.cpu
        for page in (*sd.PORTS, 0xF0002000):
            self.cpu.mem_map(page, 0x1000)
        self.card.put(self.card.port + sd.PRESENT, 0x140000)
        self.card.put(self.card.port + sd.CLOCK, 2)
        self.card.put(self.card.card, 0x4456444E)
        self.cpu.mem_write(self.card.card + 0xB4, b"\x01\x00\x01")
        self.card.put(self.card.req + 0x34, 0x1234)
        self.card.put(0xA06F22A0, 0)
        self.card.put(0xA1A3A4B8, 0xA048998C)
        self.card.put(0xA078B180, 1)  # one wrapper invocation; internal retries remain stock
        self.cpu.hook_add(UC_HOOK_CODE, self.card.hook)
        self.cpu.hook_add(UC_HOOK_MEM_READ, self.card.read_mmio,
                          begin=self.card.port, end=self.card.port + 0xFFF)
        self.cpu.hook_add(UC_HOOK_MEM_WRITE, self.card.write_mmio,
                          begin=self.card.port, end=self.card.port + 0xFFF)
        self.history.clear()

    def hook(self, cpu, pc, size, data):
        r = cpu.reg_read
        if pc == 0xA03390C8:
            self.opens.append((r(usb.UC_ARM_REG_R0), r(usb.UC_ARM_REG_R1)))
        elif pc == 0xA0330148:
            sp = r(usb.UC_ARM_REG_SP)
            self.callback_ptr = self.read(sp)
            self.history.append(("callback-enter", r(usb.UC_ARM_REG_R0),
                                 r(usb.UC_ARM_REG_R1), r(usb.UC_ARM_REG_R2),
                                 r(usb.UC_ARM_REG_R3), self.callback_ptr,
                                 self.read(wb.ENTRY) & 4, r(usb.UC_ARM_REG_LR)))
        elif pc == sd.WRITE:
            p = r(usb.UC_ARM_REG_R1)
            self.history.append(("driver-enter", r(usb.UC_ARM_REG_R0),
                                 self.read(p), self.read(p + 4), self.read(p + 8),
                                 r(usb.UC_ARM_REG_LR)))
        elif pc == 0xA048D87C:
            self.history.append(("driver-return", r(usb.UC_ARM_REG_R0)))
        elif pc == sd.WAIT and self.card.pending:
            self.history.append(("pending", self.read(wb.ENTRY) & 4,
                                 self.read(self.callback_ptr)))
        elif pc == 0xA03384F8:
            ptr = self.read(r(usb.UC_ARM_REG_SP))
            self.history.append(("callback-return", r(usb.UC_ARM_REG_R0), self.read(ptr), ptr))
        elif pc == 0xA0222E84:
            self.history.append(("sync-return", r(usb.UC_ARM_REG_R0)))
        wb.WritebackBench.hook(self, cpu, pc, size, data)

    def run_walk(self):
        cpu = self.cpu
        cpu.reg_write(usb.UC_ARM_REG_SP, usb.STACK)
        cpu.reg_write(usb.UC_ARM_REG_LR, usb.RETURN)
        cpu.emu_start(0xA0222E20, usb.RETURN, count=3000000)
        while self.card.pending:
            self.assertEqual(cpu.reg_read(usb.UC_ARM_REG_PC), sd.WAIT)
            ctx = cpu.context_save()
            self.card.pending = False
            self.card.waits.pop()
            for irq in self.card.irq_sequence:
                self.history.append(("irq-injected", irq))
                self.card.interrupt_status |= irq
                self.card.begin(sd.IRQ_FUN[0], (), stack=sd.STACK - 0x800)
                self.assertEqual(cpu.reg_read(usb.UC_ARM_REG_PC), sd.RETURN)
                self.assertEqual(self.card.interrupt_status, 0)
                self.card.irq_calls += 1
            cpu.context_restore(ctx)
            cpu.emu_start(sd.WAIT, usb.RETURN, count=3000000)
        self.assertEqual(cpu.reg_read(usb.UC_ARM_REG_PC), usb.RETURN)
        return cpu.reg_read(usb.UC_ARM_REG_R0)

    def check_case(self, error):
        self.card.irq_sequence = (0x208000,) if error else (1, 2)
        result = self.run_walk()
        self.history.append(("walk-return", result, self.read(wb.ENTRY) & 4,
                             self.read(wb.CACHE) & 2))
        self.assertEqual(result, 0)
        self.assertEqual(self.card.trace, [(24, 7, 1)] * (3 if error else 1))
        self.assertEqual(self.card.waits, [(0, 3, 3, 2000)] * (3 if error else 1))
        self.assertEqual(self.card.timeouts, 0)
        self.assertEqual(self.card.irq_calls, 3 if error else 2)
        self.assertEqual(self.card.response_reads, [])
        self.assertEqual((self.card.pending, self.card.interrupt_status), (False, 0))
        self.assertEqual([x[0] for x in self.history],
                         ["callback-enter", "driver-enter"] + (
                         ["command", "pending", "irq-injected"] * 3 if error else
                         ["command", "pending", "irq-injected", "irq-injected"]) +
                         ["driver-return", "callback-return", "sync-return", "walk-return"])
        self.assertEqual(self.history[0][1:5], (self.devices[0], wb.DATA, 7, 1))
        self.assertEqual(self.history[0][-2:], (4, 0xA03384F8))
        self.assertEqual(self.history[1][1:], (0, 1, 7, wb.DATA, 0xA048D87C))
        self.assertTrue(all(x[1:] == (4, 0) for x in self.history if x[0] == "pending"))
        self.assertEqual(self.history[-4][1], 0xFFFFFFFE if error else 0)
        self.assertEqual(self.history[-3][1:3], (0xFFFFFFFF, 0) if error else (0, 1))
        self.assertEqual(self.history[-3][3], self.history[0][5])
        self.assertEqual(self.history[-2][1], 0xFFFFFFF4 if error else 0)
        self.assertEqual(self.history[-1][1:], (0, 4, 2) if error else (0, 0, 0))
        self.assertEqual(self.read(wb.ENTRY) & 4, 4 if error else 0)
        self.assertEqual(self.trace[-3:],
                         [("sync-log", ord("C"), 0xFFFFFFF4 if error else 0),
                          ("slot", 3), ("slot", 4)])
        if EMIT:
            EVENTS.append({"scenario": "crc" if error else "success",
                           "history": self.history})

    def test_writeback_success(self):
        self.check_case(False)

    def test_writeback_crc(self):
        self.check_case(True)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test-sd-writeback-observer.py base-parts [--events] [-v]")
    if EMIT:
        if sys.argv[2:] != ["--events"]:
            sys.exit("--events requires exactly base-parts and --events, without other options")
        suite = unittest.TestSuite(WritebackObserver(name) for name in
                                   ("test_writeback_crc", "test_writeback_success"))
        unexpected = StringIO()
        with redirect_stdout(unexpected):
            result = unittest.TextTestRunner(stream=sys.stderr).run(suite)
        if not result.wasSuccessful() or result.testsRun != 2 or \
                [e["scenario"] for e in EVENTS] != ["crc", "success"] or unexpected.getvalue():
            if unexpected.getvalue():
                print("unexpected test stdout; refusing event export", file=sys.stderr)
            sys.exit(1)
        sys.stdout.write("".join(json.dumps(e, separators=(",", ":")) + "\n" for e in EVENTS))
    else:
        unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
