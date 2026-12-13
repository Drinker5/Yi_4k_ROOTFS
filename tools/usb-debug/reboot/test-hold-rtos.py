"""19з: hold stock RTOS USB paths in ARM/Unicorn; image copies are read-only."""
from importlib import import_module
import struct
import sys
import unittest

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_WRITE

deferred = import_module("test-deferred-rtos")
early, usb = deferred.early, deferred.usb

QUEUE_DISPATCH, LOOP_TAIL = 0xA019DA54, 0xA019DB34
SHUTDOWN, POWEROFF_ID = 0xE001000A, 0xA069B00C
USB_EVENTS = {usb.REMOVE_EVENT, usb.CONNECT, usb.CONFIGURE, 0xE8010200, 0xE8010201}
PENDING = usb.APP + 0x1A2
AMAGE, MSC, USB_APP = 0xA0231058, 0xA022F4B4, 0xA0192474
CLASS2_BACKEND = 0xA04B56E0
CLASS_START = (MSC, AMAGE, deferred.UART, deferred.UVC)
SYSTEM_START, DEVICE_START, RESET = 0xA022EE88, 0xA04B2F08, 0xA04984DC
UNHOOK, ENABLE_IRQ = 0xA04B3830, 0xA04964B0
CALLBACKS = {usb.REMOVE_EVENT: 0xA022EFCC, usb.CONNECT: 0xA022EFEC,
             usb.CONFIGURE: 0xA022EE58}
CALLBACK_LINK_STATE = 0xA142F648
REPLAY = ((0xA0192004, 0xA01923B4, 0xA01920C0, 0xA01920C4),
          (0xA0191C34, 0xA0191FF0, 0xA0191CF0, 0xA0191CF4))
REPLAY_POST = {row[1] for row in REPLAY}
REPLAY_APP_START = {row[2] for row in REPLAY}
# Error returns are modeling choices, not a proposed production ABI. In
# particular, negative ClassHook alone does not stop the caller's SoftConnect.
DRIVER_GATES = dict.fromkeys((
    *CLASS_START, deferred.MSC_APP_START, deferred.INIT, deferred.REGISTER,
    deferred.CLASS_HOOK, deferred.SOFT_CONNECT, SYSTEM_START, DEVICE_START,
    RESET, UNHOOK,
), -1)
DRIVER_GATES[USB_APP] = 0  # its result is not used by the observed callers


class HoldRtos(deferred.DeferredRtos):
    def setUp(self):
        super().setUp()
        self.reason = 3
        self.probe_return = 1  # do not execute the destructive probe; take stock nonzero branch
        self.pmic_value, self.pmic_rc, self.probe_status = 0, 0, 1
        self.ingress_gate = self.app_start_gate = True
        self.driver_gates = DRIVER_GATES

    def reset_cpu(self):
        super().reset_cpu()
        self.mmio, self.trace, self.dropped = [], [], []
        self.word(deferred.PROBE_STATUS, self.probe_status)
        for page in (0xE0003000, 0xE0006000, 0xE001B000, 0xE8170000):
            self.cpu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE,
                              self.record_mmio, begin=page, end=page + 4095)
        self.cpu.hook_add(UC_HOOK_MEM_WRITE, self.record_mmio,
                          begin=usb.BOSS + 32, end=usb.BOSS + 35)
        self.stubs.update(dict.fromkeys((
            # Stop before real IPC transport, interrupts and scheduling.
            0xA03CA084, 0xA03C5464, 0xA03C90C8, 0xA03CC558, 0xA03C82EC,
            0xA0482E5C, 0xA0482EAC,
            0xA0191384, 0xA0104EFC,  # UI/screen
            0xA04B5638,  # Amage storage/backend setup before ClassHook
            CLASS2_BACKEND,
        ), 0))
        self.stubs.update({0xA03C9C70: early.DEVICE, 0xA03C9C84: 0})

    def record_mmio(self, cpu, access, addr, size, value, data):
        self.mmio.append((cpu.reg_read(usb.UC_ARM_REG_PC), addr, size,
                          value if access == UC_MEM_WRITE else None))

    def hook(self, cpu, pc, size, data):
        r0, r1, r2, lr = (cpu.reg_read(reg) for reg in (
            usb.UC_ARM_REG_R0, usb.UC_ARM_REG_R1, usb.UC_ARM_REG_R2, usb.UC_ARM_REG_LR))
        if pc in (0xA0480118, 0xA047FC10, deferred.EARLY_PROBE, 0xA01AD7FC,
                  0xA012F38C, 0xA0199930, 0xA019CF5C, 0xA0191394,
                  0xA03C7908, 0xA03C9C70, 0xA03C9C84, 0xA03BC2BC, 0xA03BC31C,
                  CLASS2_BACKEND, 0xA019F5A4, 0xA019F9A4, 0xA01A0420,
                  0xA019F614, 0xA010588C, *REPLAY_POST, *REPLAY_APP_START):
            self.trace.append((pc, r0, r1, r2, lr))
        if pc == 0xA047FC10:
            self.assertEqual((r0, r2), (0x1C, 2))
            cpu.mem_write(r1, struct.pack("<H", self.pmic_value))
            self.skip(lr, self.pmic_rc)
            return
        if pc == deferred.EARLY_PROBE and self.probe_return is not None:
            self.blocked.append(pc)
            self.skip(lr, self.probe_return)
            return
        if self.ingress_gate and pc == QUEUE_DISPATCH and r0 in USB_EVENTS:
            self.dropped.append((r0, cpu.reg_read(usb.UC_ARM_REG_R5),
                                 cpu.reg_read(usb.UC_ARM_REG_R8)))
            self.skip(LOOP_TAIL)
            return
        if self.app_start_gate and pc in REPLAY_APP_START:
            self.assertEqual(r0, 0xF0010314)  # only this BLX; do not skip the full check
            self.blocked.append(pc)
            self.skip(pc + 4)
            return
        result = self.driver_gates.get(pc)
        if result is None and (pc, r0) in ((deferred.MSC_EVENT, 1), (ENABLE_IRQ, 4)):
            result = -1 if self.driver_gates else None
        if result is not None:
            self.blocked.append(pc)
            self.skip(lr, result)
            return
        if pc == CLASS2_BACKEND:
            self.class_backends.append(2)
        super().hook(cpu, pc, size, data)

    def assert_held(self):
        self.assert_quiet()

    def assert_quiet(self):
        self.assertEqual(self.mmio, [])
        self.assertEqual(self.starts, 0)
        self.assertEqual(self.class_attempts, [])
        self.assertEqual(self.class_backends, [])
        self.assertEqual(self.vbus_reads, [])
        self.assertEqual(set(self.tasks), {early.APP_TASK})
        self.assertEqual(self.read(early.CALLBACKS), 0)
        self.assertEqual(self.read(usb.USB_FLAGS), 0)
        self.assertEqual(self.read(usb.SOFTWARE_CONNECT), 0)
        self.assertNotIn(("enable-irq", 4), self.events)
        self.assertEqual(self.io, ["read"])

    def seen(self, pc):
        return [r0 for addr, r0, *_ in self.trace if addr == pc]

    def grant_linux(self):
        self.assertIsNone(self.choice)
        self.assertEqual(self.mmio, [])
        self.assertTrue(self.choose("linux"))
        # Account separately for the stock Linux owner word and VIC write.
        self.assertEqual(self.mmio, [(0x40020E58, usb.BOSS + 32, 4, 0x10),
                                     (0x40020F0C, 0xE0003010, 4, 0x10)])
        self.mmio.clear()

    def queued(self, code, param=0):
        self.other_task(self.call, CALLBACKS[code], param)
        self.assertEqual(self.messages[-1], (code, param, 0))
        if code in (usb.CONNECT, usb.REMOVE_EVENT):
            # The stock producer may change local RAM before the receiver gate.
            self.assertEqual(self.read(CALLBACK_LINK_STATE), int(code == usb.CONNECT))

    def mode(self, mode):
        self.cpu.mem_write(usb.PREF + deferred.USB_MODE_OFFSET, bytes([mode]))
        if mode == 3:
            self.word(0xA142FA6C, early.DEVICE)  # UVC already allocated its task object

    def app_byte(self, offset):
        return self.cpu.mem_read(usb.APP + offset, 1)[0]

    def seed_pending(self, pending):
        # A previous USB event is represented by these exact app-local flags.
        self.cpu.mem_write(usb.APP + 7, b"\x20")
        self.cpu.mem_write(PENDING, bytes([pending]))

    def case_reason_three_pmic_checks_survive_hold_and_card_runs(self):
        for reason, rc, value, probe_reached in (
            (0, 0, 0, False), (3, -1, 0, False), (3, 0, 3, False),
            (3, 0, 2, True), (3, 0, 0, True),
        ):
            with self.subTest(reason=reason, rc=rc, value=value):
                self.reason, self.pmic_rc, self.pmic_value = reason, rc, value
                self.boot_to_loop()
                self.assertEqual(self.seen(0xA047FC10), [0x1C] if reason == 3 else [])
                self.assertEqual(self.blocked, [deferred.EARLY_PROBE] if probe_reached else [])
                self.assertEqual(self.app_byte(0x1A8), 0)
                self.assertEqual(self.seen(0xA01AD7FC), [2])
                self.assertEqual(self.seen(0xA0199930), [self.sector[0xE1]])
                self.assertEqual(self.seen(0xA019CF5C), [])
                self.service_card()

    def case_power_controls_stock_probe_zero_and_one_and_false_zero(self):
        for return_override, status, low_power in ((None, 0, True), (None, 1, False), (0, 1, True)):
            with self.subTest(return_override=return_override, status=status):
                self.probe_return, self.probe_status = return_override, status
                self.boot_to_loop()
                self.assertEqual(self.read(deferred.PROBE_CTRL), 0x10)
                writes = [(addr, val) for _, addr, _, val in self.mmio if val is not None]
                self.assertEqual(writes, [(deferred.PROBE_CTRL, v) for v in (0, 4, 12, 0x10)]
                                 if return_override is None else [])
                self.assertEqual([addr for _, addr, _, val in self.mmio
                                  if val is None and addr == deferred.PROBE_STATUS],
                                 [deferred.PROBE_STATUS] if return_override is None else [])
                if return_override is not None:
                    self.assert_quiet()
                self.assertEqual(self.app_byte(0x1A8), int(low_power))
                self.assertEqual(self.seen(0xA01AD7FC), [] if low_power else [2])
                self.assertEqual(self.seen(0xA012F38C), [int(not low_power)])
                self.assertEqual(self.messages, [deferred.INSERT, (SHUTDOWN, 1, 0)]
                                 if low_power else [deferred.INSERT])
                self.assertEqual(self.seen(0xA019CF5C), [1] if low_power else [])
                for log in (0xA0561C18, 0xA0561918):
                    self.assertEqual(log in self.logs, low_power)

    def case_non_usb_shutdown_is_not_suppressed(self):
        self.boot_to_loop()
        self.grant_linux()
        self.service_card()
        # Model a registered POWEROFF app and a shutdown-button request; stop
        # at the app-switch stub, not at a model of actual power removal.
        self.word(POWEROFF_ID, 0x50)
        self.other_task(self.call, 0xA019CF5C, 0, 0)
        self.assertIn(0xA05618EC, self.logs)  # SHUTDOWN_BUTTON
        self.assertEqual(self.messages, [(SHUTDOWN, 0, 0)])
        self.tick_app()
        self.assertEqual(self.delivered[-1], (SHUTDOWN, 0, 0))
        self.assertIn(0xA010588C, [pc for pc, *_ in self.trace])
        self.assertEqual(self.seen(0xA0191394)[-1], 0x50)
        self.assertEqual(self.dropped, [])
        self.assert_quiet()

    def case_queued_usb_dropped_before_app_state_changes_or_card_idle(self):
        for mode in range(4):
            with self.subTest(mode=mode):
                self.boot_to_loop()
                self.mode(mode)
                self.card_through_busy()
                idle = self.messages.pop()
                self.assertEqual(idle, deferred.IDLE)
                self.queued(usb.CONNECT)
                self.tick_app()  # pending choice, already high VBUS, busy card
                self.queued(usb.REMOVE_EVENT)  # left queued across the grant
                self.grant_linux()
                self.tick_app()
                for code, param in ((usb.CONFIGURE, 1), (usb.CONFIGURE, 0xFFFF),
                                    (usb.CONNECT, 1), (0xE8010200, 0), (0xE8010201, 0)):
                    if code == usb.CONNECT:
                        self.messages.append((code, param, 0))  # forced form; tested producer below
                    elif code not in CALLBACKS:
                        self.other_task(self.call, 0xA01E6598, code, param, 0)
                    else:
                        self.queued(code, param)
                    self.tick_app()
                self.assertEqual(self.dropped, [
                    (usb.CONNECT, 0, 0), (usb.REMOVE_EVENT, 0, 0),
                    (usb.CONFIGURE, 1, 0), (usb.CONFIGURE, 0xFFFF, 0), (usb.CONNECT, 1, 0),
                    (0xE8010200, 0, 0), (0xE8010201, 0, 0),
                ])
                for pc in (0xA019F9A4, 0xA019F5A4, 0xA01A0420, 0xA019F614):
                    self.assertEqual(self.seen(pc), [])
                for offset in (0x7, 0xC, 0x1A2):
                    self.assertEqual(self.app_byte(offset), 0)
                self.assertEqual(self.app_byte(0x10) & 1, 0)
                self.assertEqual(self.app_byte(0x18), 2)
                self.assertEqual(self.messages, [])
                self.messages.append(idle)
                self.finish_card()
                self.assertEqual(self.blocked, [deferred.EARLY_PROBE])
                self.assertEqual(self.other_task(self.call, 0xA03CD260, 4), 1)
                self.assert_quiet()

    def case_driver_gates_alone_leave_a_deferred_connect(self):
        self.boot_to_loop()
        self.card_through_busy()
        idle = self.messages.pop()
        self.assertEqual(idle, deferred.IDLE)
        self.grant_linux()
        self.ingress_gate = False
        self.queued(usb.CONNECT)
        self.tick_app()
        self.assertEqual([self.app_byte(o) for o in (7, 0xC, 0x10, 0x18, 0x1A2)],
                         [0x20, 1, 1, 2, 1])
        self.assertEqual(self.messages, [(0xE8010201, 0, 0)])
        self.assert_quiet()

        self.ingress_gate = True
        self.tick_app()  # consume the already queued notification
        self.messages.append(idle)
        self.finish_card()
        self.other_task(self.call, 0xA0192004, stop=0xA01920C4)
        self.assertEqual(self.messages, [(usb.CONNECT, 1, 0)])
        self.tick_app()
        self.assertEqual(self.dropped, [(0xE8010201, 0, 0), (usb.CONNECT, 1, 0)])
        self.assertEqual(self.messages, [])
        self.assert_quiet()

    def case_late_producers_repost_connect_or_call_app_start(self):
        self.boot_to_loop()
        self.grant_linux()
        self.service_card()
        for entry, repost, app_start, stop in REPLAY:
            with self.subTest(entry=hex(entry)):
                self.seed_pending(1)
                self.other_task(self.call, entry, stop=stop)
                self.assertEqual(self.seen(repost), [usb.CONNECT])
                self.assertEqual(self.messages, [(usb.CONNECT, 1, 0)])
                self.assertEqual(self.app_byte(7) & 0x20, 0)
                self.tick_app()
                self.assertEqual(self.dropped[-1], (usb.CONNECT, 1, 0))
                self.assertEqual(self.app_byte(0x1A2), 1)  # dequeue is NOT a cleanup API

                self.seed_pending(0)
                self.other_task(self.call, entry, stop=stop)
                self.assertEqual(self.seen(app_start), [0xF0010314])
                self.assertEqual(self.blocked[-1], app_start)
                self.assertNotIn(0xF0010314, self.app_events)
        self.assertEqual(self.messages, [])
        self.assert_quiet()

    def case_control_forced_connect_reaches_all_four_classes_without_vbus(self):
        self.ingress_gate = False
        self.driver_gates = {}
        for mode, class_id in enumerate((1, 2, 4, 9)):
            with self.subTest(mode=mode):
                self.boot_to_loop("absent")
                self.grant_linux()
                self.stale_connect(mode)
                self.assertEqual(self.class_attempts, [class_id])
                self.assertEqual(self.class_backends, [class_id])
                self.assertNotIn(early.VBUS_TASK, self.tasks)
                self.assertEqual(self.vbus_reads, [])
                self.assertIn(("enable-irq", 4), self.events)
                self.assertEqual(self.other_task(self.call, 0xA03CD260, 4), int(mode < 2))

    def case_direct_and_nested_usb_boundaries_stay_closed_after_grant(self):
        self.boot_to_loop()
        self.grant_linux()
        self.service_card()
        entry = self.read(usb.MSC_APP + 0x20)
        self.assertEqual(entry, deferred.MSC_APP_START)
        cases = ((USB_APP, 1), (USB_APP, 0), (entry, 0), (deferred.MSC_EVENT, 1),
                 *((target, 0) for target in CLASS_START),
                 (deferred.INIT, 0), (deferred.REGISTER, 0), (SYSTEM_START, 0),
                 (DEVICE_START, 0), (RESET, 0), (UNHOOK, 0), (ENABLE_IRQ, 4),
                 (deferred.CLASS_HOOK, 0), (deferred.SOFT_CONNECT, 1))
        for target, arg in cases:
            self.other_task(self.call, target, arg)
        self.assertEqual(self.blocked, [deferred.EARLY_PROBE, *(pc for pc, _ in cases)])

        # Deliberately omit the outer MSC wrapper gate; negative ClassHook
        # still falls through to SoftConnect (stock BL at 0xa022f524).
        self.driver_gates = {k: v for k, v in DRIVER_GATES.items() if k != MSC}
        self.assertEqual(self.other_task(self.call, MSC), 0xFFFFFFFF)
        self.assertEqual(self.blocked[-2:], [deferred.CLASS_HOOK, deferred.SOFT_CONNECT])
        self.assertEqual(self.other_task(self.call, 0xA03CD260, 4), 1)
        self.assert_quiet()

    def case_cold_ipc_task_reaches_linkctrl_setup_without_usb(self):
        for rc in (0, -1):
            with self.subTest(registration_result=rc):
                self.boot_to_loop()
                self.stubs[0xA03C9C84] = rc
                self.stubs.update(dict.fromkeys((0xA03BC2BC, 0xA03BC7D8, 0xA03BC31C), 0))
                self.other_task(self.call, 0xA03D0170, stop=0xA03D01D8,
                                stack=usb.STACK - 0x50000)
                self.assertEqual(self.seen(0xA03C9C70), [0xA060D388])
                name = b"AmbaRpdev_LinkCtrl\0"
                self.assertEqual(bytes(self.cpu.mem_read(0xA060D388, len(name))), name)
                self.assertEqual(self.seen(0xA03C9C84), [early.DEVICE])
                self.assertEqual(self.seen(0xA03BC2BC)[-1:], [0xA1796E38])
                self.assertEqual(self.seen(0xA03BC31C)[-1:], [0xA1796E38])
                self.assertEqual(self.messages, [deferred.INSERT])
                self.grant_linux()
                self.service_card()


def load_tests(loader, tests, pattern):
    loader = unittest.TestLoader()
    loader.testMethodPrefix = "case_"
    # DeferredRtos supplies the fixture, not the scenarios for this policy.
    return unittest.TestSuite(HoldRtos(name) for name in loader.getTestCaseNames(HoldRtos)
                              if name in HoldRtos.__dict__)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test-hold-rtos.py base-parts [-v]")
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
