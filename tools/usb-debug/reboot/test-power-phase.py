"""19з: run the stock reason-3 probe in an exclusive pre-arbitration RTOS phase."""
from importlib import import_module
import sys
import unittest

hold = import_module("test-hold-rtos")
deferred, early, usb = hold.deferred, hold.early, hold.usb

PMIC_DONE, PROBE_DONE = 0xA019E340, 0xA019E358
SLEEP, SLEEP_RETURN = 0xA03BC320, 0xA04B3ADC
LINUX_PHY_INIT, LINUX_IRQ = 0x402B1968, 0x40020D4C
CTRL, STATUS = deferred.PROBE_CTRL, deferred.PROBE_STATUS
PROBE_PREFIX = [
    (0xA04970CC, CTRL, 4, None),
    (0xA0497148, CTRL, 4, None), (0xA0497154, CTRL, 4, 0),
    (0xA049710C, CTRL, 4, None), (0xA0497114, CTRL, 4, 4),
    (0xA0497128, CTRL, 4, None), (0xA0497130, CTRL, 4, 0xC),
]
PROBE_TAIL = [(0xA04970E0, STATUS, 4, None), (0xA04970F8, CTRL, 4, 0x10)]
BUSY_ENTRIES = ((deferred.INIT, 0), (deferred.REGISTER, 0),
                (hold.USB_APP, 1), (hold.SYSTEM_START, 0), (hold.RESET, 0),
                (deferred.CLASS_HOOK, 0), (deferred.SOFT_CONNECT, 1),
                (hold.ENABLE_IRQ, 4))


class PowerPhase(hold.HoldRtos):
    def setUp(self):
        super().setUp()
        self.probe_return = None  # never intercept the probe or write its return register
        self.status_at_tick = 1
        self.overlap_control = False

    def reset_cpu(self):
        super().reset_cpu()
        self.phase = "rtos"
        self.in_probe = self.checked = self.shutdown_seen = False
        self.tick = 0
        self.observed_pmic = self.result = None
        self.timeline = []
        self.linux_attempts = []
        self.early_linux = []
        # Board service called by the stock low-battery shutdown path.
        self.stubs[0xA012F030] = 0

    def is_linux(self, pc):
        return usb.LINUX <= pc < usb.LINUX + len(self.linux)

    def record_mmio(self, cpu, access, addr, size, value, data):
        super().record_mmio(cpu, access, addr, size, value, data)
        self.timeline.append((self.phase, self.in_probe, self.tick, *self.mmio[-1]))

    def hook(self, cpu, pc, size, data):
        reg = cpu.reg_read
        if self.phase != "linux" and pc in (LINUX_PHY_INIT, LINUX_IRQ):
            self.early_linux.append((self.in_probe, pc))
        if pc == PMIC_DONE:
            rc = reg(usb.UC_ARM_REG_R0)
            self.observed_pmic = (rc, int.from_bytes(cpu.mem_read(
                reg(usb.UC_ARM_REG_SP) + 0x68, 2), "little") if rc == 0 else None)
        elif pc == deferred.EARLY_PROBE:
            self.assertEqual(self.phase, "rtos")
            self.assertEqual(reg(usb.UC_ARM_REG_LR), PROBE_DONE)
            self.assertFalse(self.in_probe)
            self.assertIsNone(self.result)
            self.in_probe = True
        elif pc == SLEEP and reg(usb.UC_ARM_REG_LR) == SLEEP_RETURN and self.tick == 0:
            self.assertTrue(self.in_probe)
            self.assertEqual(reg(usb.UC_ARM_REG_R0), 1)
            cpu.emu_stop()  # schedule at the sleep entry, not inside a Unicorn callback
            return
        elif pc == PROBE_DONE:
            self.assertTrue(self.in_probe)
            self.assertEqual(self.tick, 1)
            self.assertEqual(self.read(CTRL), 0x10)
            self.result = reg(usb.UC_ARM_REG_R0)
            self.in_probe = False
            self.assertFalse(self.open_arbitration(fresh=True))
        elif pc == hold.QUEUE_DISPATCH and reg(usb.UC_ARM_REG_R0) == hold.SHUTDOWN:
            self.shutdown_seen = True  # observe only; deliver through the stock handler
        super().hook(cpu, pc, size, data)

    def run_to(self, start, stop):
        if start != early.APP_ENTRY:
            return super().run_to(start, stop)
        self.cpu.emu_start(start, stop, count=100000)
        if self.cpu.reg_read(usb.UC_ARM_REG_PC) == SLEEP:
            self.assertEqual(self.mmio, PROBE_PREFIX)
            self.assertEqual(self.read(CTRL), 0xC)
            self.assertIsNone(self.result)
            self.assertEqual(self.deferred, [])
            self.assertFalse(self.open_arbitration(fresh=True))
            self.assertFalse(self.grant_linux_usb(ready=True, released=True))
            self.assertFalse(self.linux_usb("phy"))
            self.assertFalse(self.linux_usb("irq"))
            for entry, arg in BUSY_ENTRIES:
                self.other_task(self.call, entry, arg)
            self.assertEqual(self.blocked, [entry for entry, _ in BUSY_ENTRIES])
            self.assertEqual(self.mmio, PROBE_PREFIX)

            if self.overlap_control:
                # Deliberately break the model's Linux hold as a negative control.
                self.other_task(self.linux_phy_init)
            self.tick += 1
            self.word(STATUS, self.status_at_tick)
            return super().run_to(SLEEP, stop)
        self.assertEqual(self.cpu.reg_read(usb.UC_ARM_REG_PC), stop)
        return self.cpu.reg_read(usb.UC_ARM_REG_R0)

    def run_power_phase(self, *, exclusive):
        if not exclusive:
            return False  # no safe entry to this probe; do not fake a result
        self.boot_to_loop()
        self.assertEqual(self.deferred, [deferred.INIT_CALL, deferred.REGISTER_CALL])
        self.assertEqual(self.read(CTRL), 0x10)
        self.assertFalse(self.in_probe)
        self.assertNotIn(deferred.EARLY_PROBE, self.blocked)
        self.checked = True
        if self.result is not None:
            self.assertEqual(self.result, self.status_at_tick & 1)
            self.assertEqual(self.tick, 1)
            self.assertEqual(self.mmio[:len(PROBE_PREFIX)], PROBE_PREFIX)
            self.assertEqual(self.mmio[-len(PROBE_TAIL):], PROBE_TAIL)
            rtos_accesses = [(tick, addr) for _, active, tick, pc, addr, _, _ in self.timeline
                             if active and not self.is_linux(pc)]
            self.assertEqual(rtos_accesses, [(0, CTRL)] * len(PROBE_PREFIX)
                             + [(1, STATUS), (1, CTRL)])
            if not self.overlap_control:
                self.assertEqual(self.mmio, PROBE_PREFIX + PROBE_TAIL)
        else:
            self.assertEqual(self.tick, 0)
            self.assertEqual(self.mmio, [])
        self.mmio.clear()  # timeline retains the full trace; check later USB accesses separately
        self.assert_quiet()
        return True

    def shutdown_pending(self):
        return self.shutdown_seen or any(msg[0] == hold.SHUTDOWN for msg in self.messages)

    def open_arbitration(self, *, fresh):
        # Local power gate only; external freshness/non-USB startup are model inputs.
        conflict = self.early_linux or any(phase != "linux" and self.is_linux(pc)
                                          for phase, _, _, pc, *_ in self.timeline)
        if (self.phase != "rtos" or not fresh or not self.checked or self.in_probe
                or self.observed_pmic is None or self.observed_pmic[0] != 0
                or self.observed_pmic[1] > 2 or self.result != 1
                or self.app_byte(0x1A8) or self.shutdown_pending() or conflict):
            return False
        self.phase = "arbitration"
        return True

    def grant_linux_usb(self, *, ready, released):
        if self.phase != "arbitration" or not ready or not released or self.shutdown_pending():
            return False
        self.phase = "linux"
        return True

    def linux_usb(self, kind):
        self.linux_attempts.append((self.phase, self.in_probe, self.tick, kind))
        if self.phase != "linux":
            return False
        fn = {"phy": self.linux_phy_init, "irq": self.linux_claim}[kind]
        self.other_task(fn)
        return True

    def case_no_confirmed_exclusivity_does_not_run_the_probe(self):
        self.reset_cpu()
        self.assertFalse(self.run_power_phase(exclusive=False))
        self.assertEqual(self.tasks, {})
        self.assertEqual(self.timeline, [])
        self.assertIsNone(self.result)
        self.assertFalse(self.open_arbitration(fresh=True))

    def case_low_battery_uses_stock_shutdown_without_arbitration(self):
        self.probe_status, self.status_at_tick = 1, 0x100
        self.run_power_phase(exclusive=True)
        self.assertEqual((self.observed_pmic, self.result), ((0, 0), 0))
        self.assertEqual(self.app_byte(0x1A8), 1)
        self.assertIn(0xA0561918, self.logs)  # SHUTDOWN_LOW_BAT passed to the stock log call
        self.assertEqual(self.messages, [deferred.INSERT, (hold.SHUTDOWN, 1, 0)])
        self.word(hold.POWEROFF_ID, 0x50)
        self.assertFalse(self.open_arbitration(fresh=True))
        self.assertFalse(self.grant_linux_usb(ready=True, released=True))
        self.tick_app()  # FIFO insertion first; do not reorder/erase the shutdown
        self.assertEqual(self.storage, [(0x98010003, 2, 0)])
        self.tick_app()
        self.assertEqual(self.delivered[-1], (hold.SHUTDOWN, 1, 0))
        self.assertTrue(self.shutdown_seen)
        self.assertTrue(self.seen(0xA010588C))
        self.assertEqual(self.seen(0xA0191394)[-1], 0x50)  # modeled POWEROFF selection
        self.assertEqual(self.early_linux, [])
        self.assert_quiet()

    def case_good_power_opens_only_arbitration_and_keeps_other_usb_held(self):
        self.pmic_value = 2
        self.probe_status, self.status_at_tick = 0, 0x101
        self.run_power_phase(exclusive=True)
        self.assertEqual((self.observed_pmic, self.result), ((0, 2), 1))
        self.assertEqual(self.app_byte(0x1A8), 0)
        self.assertEqual(self.messages, [deferred.INSERT])
        self.assertFalse(self.open_arbitration(fresh=False))
        self.assertFalse(self.linux_usb("phy"))
        self.assertTrue(self.open_arbitration(fresh=True))
        self.assertFalse(self.grant_linux_usb(ready=False, released=True))
        self.assertFalse(self.grant_linux_usb(ready=True, released=False))
        self.assertFalse(self.linux_usb("phy"))
        self.service_card()
        self.stale_connect(3)
        self.assertEqual(self.dropped, [(usb.CONNECT, 1, 0)])
        self.assert_quiet()

        self.assertTrue(self.grant_linux_usb(ready=True, released=True))
        self.assertFalse(self.grant_linux_usb(ready=True, released=True))
        self.assertTrue(self.linux_usb("phy"))
        self.assertTrue(self.linux_usb("irq"))
        self.assertTrue(any(addr == early.PHY and value == 0x1006
                            for _, addr, _, value in self.mmio))
        self.assertEqual(self.mmio[-2:], [(0x40020E58, usb.BOSS + 32, 4, 0x10),
                                         (0x40020F0C, 0xE0003010, 4, 0x10)])
        self.assertTrue(all(self.is_linux(pc) for pc, *_ in self.mmio))
        self.assertEqual(self.linux_attempts[:2], [("rtos", True, 0, "phy"),
                                                   ("rtos", True, 0, "irq")])
        self.assertEqual(self.early_linux, [])
        self.mmio.clear()
        self.other_task(self.call, deferred.UART)
        self.stale_connect(0)
        self.assertEqual(self.blocked[-1], deferred.UART)
        self.assertEqual(self.dropped[-1], (usb.CONNECT, 1, 0))
        self.assert_quiet()

    def case_unknown_pmic_never_opens_arbitration_even_if_card_is_ready(self):
        for rc, value in ((-1, 0), (0, 3), (0, 0xFFFF)):
            with self.subTest(rc=rc, value=value):
                self.pmic_rc, self.pmic_value = rc, value
                self.run_power_phase(exclusive=True)
                self.assertEqual(self.observed_pmic, (rc & 0xFFFFFFFF, value if rc == 0 else None))
                self.assertIsNone(self.result)
                self.assertEqual(self.app_byte(0x1A8), 0)
                self.assertFalse(self.shutdown_pending())  # not itself a positive check
                self.service_card()
                self.assertFalse(self.open_arbitration(fresh=True))
                self.assertFalse(self.grant_linux_usb(ready=True, released=True))
                self.assertFalse(self.linux_usb("irq"))
                self.assertEqual(self.timeline, [])

    def case_shutdown_after_positive_probe_still_blocks_grant(self):
        self.run_power_phase(exclusive=True)
        self.service_card()
        self.assertTrue(self.open_arbitration(fresh=True))
        self.word(hold.POWEROFF_ID, 0x50)
        self.other_task(self.call, 0xA019CF5C, 0, 0)
        self.assertEqual(self.messages, [(hold.SHUTDOWN, 0, 0)])
        self.assertFalse(self.grant_linux_usb(ready=True, released=True))
        self.tick_app()
        self.assertTrue(self.shutdown_seen)
        self.assertEqual(self.seen(0xA0191394)[-1], 0x50)
        self.assertFalse(self.grant_linux_usb(ready=True, released=True))
        self.assert_quiet()

    def case_control_probe_success_is_insufficient_without_exclusivity(self):
        self.overlap_control = True
        self.run_power_phase(exclusive=True)
        self.assertEqual(self.result, 1)
        self.assertEqual(self.early_linux, [(True, LINUX_PHY_INIT)])
        self.assertTrue(any(phase == "rtos" and active and tick == 0
                            and self.is_linux(pc) and addr == early.PHY and value == 0x1006
                            for phase, active, tick, pc, addr, _, value in self.timeline))
        self.assertEqual(self.app_byte(0x1A8), 0)
        self.assertFalse(self.open_arbitration(fresh=True))
        self.assertFalse(self.grant_linux_usb(ready=True, released=True))


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(PowerPhase(name) for name in sorted(PowerPhase.__dict__)
                              if name.startswith("case_"))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test-power-phase.py base-parts [-v]")
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
