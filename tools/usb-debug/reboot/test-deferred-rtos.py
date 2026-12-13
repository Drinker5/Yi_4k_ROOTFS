"""19ж: boot-local RTOS USB deferral; execute stock ARM, never edit an image."""
from importlib import import_module
import struct
import sys
import unittest

from unicorn import UC_HOOK_MEM_WRITE, UcError

early = import_module("test-early-usb")
usb = early.usb

INIT_CALL, REGISTER_CALL = 0xA019D5C4, 0xA019D5C8
INIT, REGISTER = 0xA022F07C, 0xA022F128
LOOP, APP_QUEUE, STORAGE_QUEUE = 0xA019DA24, 0xA13A2200, 0xA1390180
CARD_CALLBACK = 0xA0222B78
EARLY_PROBE = 0xA04B3AB8
PROBE_CTRL, PROBE_STATUS = 0xE81702C4, 0xE817031C
INSERT = (0xE8030201, 2, 1)
BUSY, IDLE = (0x38010001, ord("C"), 0), (0x38010002, ord("C"), 0)
USB_MODE_OFFSET = 0x77
CLASS_HOOK, SOFT_CONNECT = 0xA04B35B0, 0xA04B2BD8
UART, UVC, MSC_EVENT = 0xA0231FC8, 0xA0233608, 0xA0175980
MSC_APP_START = 0xA0175698
CLASS_BACKENDS = {0xA04B4D68: 1, 0xA04B3EA0: 4, 0xA04B6050: 9}
USB_ENTRY = (INIT, REGISTER, CLASS_HOOK, SOFT_CONNECT, usb.VBUS_POLL)
MODES = ((0, 1), (2, 4), (3, 9))  # preference byte -> ClassHook id
CARD_FILES = [b"c:\\system.pref.upload", b"c:\\system.pref.download",
              "shell-ready", b"c:\\autoexec.ash"]


class DeferredRtos(early.EarlyUsb):
    def setUp(self):
        super().setUp()
        self.reason = 0

    def reset_cpu(self):
        super().reset_cpu()
        self.choice = None
        self.deferred = []
        self.entries = []
        self.class_attempts = []
        self.class_backends = []
        self.delivered = []
        self.storage = []
        self.card_status = "ready"
        self.descriptor_error = 0
        self.hold_common_init = False
        self.hold_entries = False
        self.blocked = []
        self.word(PROBE_CTRL, 0x10)
        self.word(PROBE_STATUS, 1)
        for addr in (early.OCP, PROBE_CTRL):
            self.cpu.hook_add(UC_HOOK_MEM_WRITE, self.store, begin=addr, end=addr + 3)
        self.stubs.update(dict.fromkeys((
            # Unrelated startup peripherals/services after registration.
            0xA01880F8, 0xA0191610, 0xA0191394, 0xA0199930, 0xA012F38C,
            0xA01EE290, 0xA01EEE68, 0xA01E78FC, 0xA0184318, 0xA047C974,
            0xA01E57D8, 0xA01E6834, 0xA01E6ACC, 0xA0186BE8, 0xA01765A8,
            0xA0177C3C, 0xA019271C, 0xA01A6030, 0xA01ACE50, 0xA023CECC,
            0xA0246E78, 0xA02C11B0, 0xA019D198,
            # Kernel synchronization/time; one idle foreground app.
            0xA03BC3F0, 0xA03BC41C, 0xA03BC6A0, 0xA048E63C, 0xA0104EF8,
            0xA0104AC8, 0xA018821C,
            # Card HAL/FS and storage service boundaries.
            0xA03D8FF4, 0xA03D84B4, 0xA0222BC4, 0xA01EA088,
            0xA04899EC, 0xA0193280, 0xA01B0AB0, 0xA01B0F6C, 0xA019CE8C,
            0xA01972CC, 0xA019B1F4,
            # Unrelated functions after CONNECT and alternate-class services.
            0xA0134AAC, 0xA02965C0, 0xA023166C, 0xA048DD38, 0xA02230DC,
            0xA020C7F8, 0xA047F894,
            0xA04B3EA0, 0xA04B6050,
        ), 0))
        self.stubs[0xA04899EC] = 2
        self.stubs[0xA048DD38] = 1  # no media info on the alternate MSC path
        self.stubs[0xA02C1148] = 1
        self.word(0xA06D47D8, 0xFF)  # no primary card yet
        self.word(0xA06D47E0, 0xFF)  # no insertion currently processing
        self.word(0xA13C8640, early.DEVICE)  # storage-stage object already created
        self.word(usb.CURRENT_APP, 0xF1)
        self.word(usb.CURRENT_APP + 0x28, usb.ON_MESSAGE)

    def skip(self, dest, result=None):
        if result is not None:
            self.cpu.reg_write(usb.UC_ARM_REG_R0, result & 0xFFFFFFFF)
        self.cpu.reg_write(usb.UC_ARM_REG_PC, dest)

    def hook(self, cpu, pc, size, data):
        reg = cpu.reg_read
        r0, r1, lr = reg(usb.UC_ARM_REG_R0), reg(usb.UC_ARM_REG_R1), reg(usb.UC_ARM_REG_LR)
        if pc in (INIT_CALL, REGISTER_CALL):
            self.assertIsNone(self.choice)
            self.deferred.append(pc)
            if pc == REGISTER_CALL:
                # Satisfy the inherited fixture's boot checkpoint without calling the wrapper.
                self.io.append("register")
            self.skip(pc + 4)
            return
        if pc == INIT and self.hold_common_init:
            self.blocked.append(pc)
            self.skip(lr, 1)
            return
        if self.hold_entries and (pc in (MSC_EVENT, UART, UVC)
                                  or (pc == 0xA0192474 and r0 == 1)):
            self.blocked.append(pc)
            self.skip(lr, 0)
            return
        if pc in (*USB_ENTRY, EARLY_PROBE):
            self.entries.append(pc)
        if pc == CLASS_HOOK:
            self.class_attempts.append(cpu.mem_read(r0, 1)[0])
        elif pc in CLASS_BACKENDS:
            self.class_backends.append(CLASS_BACKENDS[pc])
        elif pc == 0xA04805C8:
            self.stubs[pc] = self.reason
        elif pc == 0xA047FC10:  # reason-3 PMIC read succeeds, value 0 <= 2
            self.assertEqual((r0, reg(usb.UC_ARM_REG_R2)), (0x1C, 2))
            cpu.mem_write(r1, b"\0\0")
            self.stubs[pc] = 0
        elif pc == 0xA022F168 and self.descriptor_error:
            self.skip(lr, self.descriptor_error)
            return
        elif pc == 0xA029BC84:
            present = r0 == 2 and self.card_status != "absent"
            self.word(r1, int(present))
            self.word(r1 + 4, int(present and self.card_status != "unmountable"))
            self.word(r1 + 0x50, 0xFFFFFFFF if self.card_status == "not-ready" else 0)
            self.stubs[pc] = -1 if r0 == 2 and self.card_status == "error" else 0
        elif pc == 0xA01E5DA4:
            return  # execute the stock app send wrapper instead of the inherited stub
        elif pc == 0xA03BC598:  # ThreadX queue send
            msg = struct.unpack("<3I", cpu.mem_read(r1, 12))
            if r0 == APP_QUEUE:
                self.messages.append(msg)
                self.events.append(("post", msg[0]))
            else:
                self.assertEqual(r0, STORAGE_QUEUE)
                self.storage.append(msg)
            self.stubs[pc] = 0
        elif pc == 0xA03BC56C:  # ThreadX dequeue under the stock app receive wrapper
            if r0 == APP_QUEUE:
                self.assertTrue(self.messages, "ran the modeled scheduler with an empty queue")
                msg = self.messages.pop(0)
                cpu.mem_write(r1, struct.pack("<4I", *msg, 0))
                self.delivered.append(msg)
                self.stubs[pc] = 0
            else:
                self.assertIn(r0, (0xA13A22B4, 0xA13A21C4))
                self.stubs[pc] = 10  # TX_QUEUE_EMPTY
        super().hook(cpu, pc, size, data)

    def run_to(self, start, stop):
        try:
            self.cpu.emu_start(start, stop, count=100000)
        except UcError as error:
            pc = self.cpu.reg_read(usb.UC_ARM_REG_PC)
            raise RuntimeError(f"Unicorn stopped at {pc:#010x}") from error
        pc = self.cpu.reg_read(usb.UC_ARM_REG_PC)
        self.assertEqual(pc, stop, f"{start:#010x} did not reach {stop:#010x}, PC={pc:#010x}")
        return self.cpu.reg_read(usb.UC_ARM_REG_R0)

    def boot_to_loop(self, card_status="ready", *, high=True):
        self.boot()  # stock task startup and AppHandler through 0xA019D708
        self.assertEqual(self.io, ["read", "register"])
        self.io.pop()  # remove the synthetic fixture checkpoint, not a real registration
        del self.stubs[0xA022F168]  # run the stock descriptor-copy wrapper
        self.card_status = card_status
        self.word(usb.VBUS_MMIO, int(high))
        self.run_to(0xA019D708, LOOP)
        self.assertEqual(self.deferred, [INIT_CALL, REGISTER_CALL])
        self.assertIn(CARD_CALLBACK, [self.read(0xA1446348 + i * 4) for i in range(8)])
        if self.reason == 0:
            self.assert_held()

    def assert_held(self):
        self.assertEqual(self.entries, [])
        self.assertEqual(self.events, [("create", early.APP_TASK), ("mask", early.APP_TASK, 1)]
                         + [("post", msg[0]) for msg in self.delivered + self.messages
                            if msg in (INSERT, BUSY, IDLE)])
        self.assertNotIn(early.VBUS_TASK, self.tasks)
        self.assertEqual(self.vbus_reads, [])
        self.assertEqual(self.read(early.CALLBACKS), 0)
        self.assertEqual(self.read(usb.USB_FLAGS), 0)
        self.assertEqual(self.class_attempts, [])

    def tick_app(self):
        # Leave the same AppHandler frame on its original stack at each receive.
        self.assertEqual(self.cpu.reg_read(usb.UC_ARM_REG_PC), LOOP)
        self.run_to(LOOP, LOOP + 4)
        self.run_to(LOOP + 4, LOOP)

    def other_task(self, fn, *args, **kwargs):
        state = self.cpu.context_save()
        try:
            return fn(*args, **kwargs)
        finally:
            self.cpu.context_restore(state)

    def card_through_busy(self):
        self.assertEqual(self.messages, [INSERT])
        self.tick_app()
        self.assertEqual(self.storage, [(0x98010003, 2, 0)])
        _, drive, _ = self.storage.pop()
        # Dispatch a single queued worker command, not the storage thread loop.
        self.assertEqual(self.other_task(self.call, 0xA0223A24, drive), 0)
        self.assertEqual(self.messages, [BUSY, IDLE])
        self.tick_app()
        self.assertEqual(self.cpu.mem_read(usb.APP + 0x18, 1), b"\x02")
        self.assertEqual(self.card_events, [])

    def finish_card(self):
        self.tick_app()
        self.assertEqual(self.cpu.mem_read(usb.APP + 0x18, 1), b"\xff")
        self.other_task(self.call, 0xA029D4D8, stop=0xA029D574, stack=usb.STACK - 0x30000)
        self.assertEqual(self.card_events, CARD_FILES)

    def service_card(self):
        self.card_through_busy()
        self.finish_card()
        self.assertEqual(self.io, ["read"])  # no settings write
        self.assert_held()

    def choose(self, owner):
        # An external boot decision, not a purported stock message or protocol.
        if self.choice is not None:
            return False
        self.choice = owner
        if owner == "files":
            self.assertEqual(self.other_task(self.call, INIT), 0)
            self.assertEqual(self.other_task(self.call, REGISTER), 0)
        elif owner == "linux":
            self.other_task(self.linux_claim)
        else:
            self.fail(owner)
        return True

    def stale_connect(self, mode):
        # Demand the stock forced-connect path without inventing a VBUS poll.
        self.assertEqual(self.cpu.mem_read(usb.PREF + usb.SERIAL, 1), b"\0")
        self.cpu.mem_write(usb.PREF + USB_MODE_OFFSET, bytes([mode]))
        if mode == 3:
            self.word(0xA142FA6C, early.DEVICE)  # exercise UVC with its task already allocated
        self.messages.append((usb.CONNECT, 1, 0))
        self.tick_app()

    def case_card_then_late_files_with_high_vbus(self):
        self.boot_to_loop()
        self.service_card()
        start = len(self.events)
        self.assertTrue(self.choose("files"))
        self.assertFalse(self.choose("files"))
        self.assertEqual(self.events[start:], [
            (early.SELECT, 0), (early.CONTROL, 0x400),
            ("create", early.VBUS_TASK), ("mask", early.VBUS_TASK, 2),
            ("resume", early.VBUS_TASK), (early.CALLBACKS, 0xA06E5A00),
        ])
        self.assertEqual(self.vbus_reads, [])
        start = len(self.events)
        self.assertEqual(self.other_task(self.sample), 100)
        self.assertEqual(self.vbus_reads, [1])
        self.assertEqual(self.events[start:], early.RESET + [("post", usb.CONNECT)])
        self.assertEqual(self.messages, [early.CONNECT])
        self.tick_app()
        self.assertEqual(self.class_attempts, [1])
        self.assertEqual(self.class_backends, [1])
        self.assertEqual(self.read(usb.USB_FLAGS) & 4, 4)
        self.assertEqual(self.io, ["read", "register"])

    def case_absent_or_failed_card_does_not_prevent_files_fallback(self):
        for status in ("absent", "error", "unmountable", "not-ready"):
            with self.subTest(status=status):
                self.boot_to_loop(status)
                self.assertEqual(self.messages, [])
                self.choose("files")
                self.assertEqual(self.other_task(self.sample), 100)
                self.tick_app()
                self.assertEqual(self.class_backends, [1])
                self.assertEqual(self.card_events, [])

    def case_files_without_high_vbus_does_not_start_msc(self):
        self.boot_to_loop("absent", high=False)
        self.choose("files")
        self.assertEqual(self.other_task(self.sample), 100)
        self.assertEqual(self.vbus_reads, [0])
        self.assertEqual(self.messages, [])
        self.assertEqual(self.class_attempts, [])

    def case_files_selected_while_card_busy_replays_connect_after_idle(self):
        self.boot_to_loop()
        self.card_through_busy()
        idle = self.messages.pop()  # scheduler has not delivered the worker's IDLE yet
        self.assertEqual(idle, IDLE)
        self.choose("files")
        self.assertEqual(self.other_task(self.sample), 100)
        self.assertEqual(self.messages, [early.CONNECT])
        self.tick_app()
        self.assertEqual(self.class_attempts, [])
        self.assertEqual(self.cpu.mem_read(usb.APP + 0x1A2, 1), b"\x01")
        self.assertEqual(self.messages, [(0xE8010201, 0, 0)])
        self.messages[:] = [idle]  # isolate the IDLE/forced-CONNECT path from this notification
        self.finish_card()
        self.other_task(self.call, 0xA0192004, stop=0xA01920C4)
        self.assertEqual(self.messages, [(usb.CONNECT, 1, 0)])
        self.tick_app()
        self.assertEqual(self.class_backends, [1])

    def case_idle_forward_only_when_param2_is_one(self):
        self.boot_to_loop()
        self.card_through_busy()
        self.messages.insert(0, (*IDLE[:2], 1))
        self.tick_app()
        self.assertEqual(self.app_events[-1], IDLE[0])
        self.assertEqual(self.cpu.mem_read(usb.APP + 0x18, 1), b"\x02")
        self.assertEqual(self.card_events, [])
        self.finish_card()
        self.assert_held()

    def case_idle_requeues_during_pending_primary_insertion(self):
        self.boot_to_loop()
        self.card_through_busy()
        # Model a higher-priority insertion still being processed, not another disk.
        self.word(0xA06D47D8, 3)
        self.word(0xA06D47E0, 2)
        self.tick_app()
        self.assertEqual(self.events[-1], ("post", IDLE[0]))
        self.assertEqual(self.messages, [IDLE])
        self.assertEqual(self.cpu.mem_read(usb.APP + 0x18, 1), b"\x02")
        self.assertEqual(self.card_events, [])
        self.word(0xA06D47D8, 0)
        self.word(0xA06D47E0, 0xFF)
        self.finish_card()
        self.assert_held()

    def case_linux_holds_both_calls_through_card_and_late_files_request(self):
        self.boot_to_loop()
        self.choose("linux")
        self.service_card()
        self.assertFalse(self.choose("files"))
        self.assertEqual(self.other_task(self.call, 0xA03CD260, 4), 1)
        self.assert_held()

    def case_stale_connect_reaches_msc_uart_uvc_without_any_vbus_task(self):
        for mode, class_id in MODES:
            with self.subTest(mode=mode):
                self.boot_to_loop("absent")
                self.choose("linux")
                self.stale_connect(mode)
                self.assertEqual(self.class_attempts, [class_id])
                self.assertEqual(self.class_backends, [class_id])
                self.assertEqual(self.read(usb.USB_FLAGS) & 4, 4)
                self.assertNotIn(early.VBUS_TASK, self.tasks)
                self.assertEqual(self.vbus_reads, [])
                self.assertEqual(self.entries.count(INIT), int(mode != 0))
                self.assertEqual(self.other_task(self.call, 0xA03CD260, 4), int(mode == 0))
                self.assertIn(("enable-irq", 4), self.events)
                self.assertIn(0xA0638780, self.logs)  # wait expired, not a ClassHook veto

    def case_msc_app_start_bypasses_vbus_and_steals_back_irq(self):
        self.boot_to_loop("absent")
        self.choose("linux")
        self.assertEqual(self.read(usb.MSC_APP + 0x20), MSC_APP_START)
        self.other_task(self.call, MSC_APP_START, stop=0xA0175708)
        self.assertIn(INIT, self.entries)
        self.assertIn((early.SELECT, 0), self.events)
        self.assertEqual(self.class_backends, [1])
        self.assertEqual(self.other_task(self.call, 0xA03CD260, 4), 0)
        self.assertNotIn(early.VBUS_TASK, self.tasks)

    def case_holding_common_init_does_not_stop_class_attempts(self):
        for mode, class_id in MODES:
            with self.subTest(mode=mode):
                self.boot_to_loop("absent")
                self.choose("linux")
                self.hold_common_init = True
                self.stale_connect(mode)
                self.assertEqual(self.blocked, [INIT] if mode else [])
                self.assertEqual(self.other_task(self.call, 0xA03CD260, 4), 1)
                self.assertEqual(self.class_backends, [class_id])
                self.assertIn(("enable-irq", 4), self.events)

    def case_descriptor_failure_aborts_uart_uvc_but_not_msc(self):
        for mode, class_id in MODES:
            with self.subTest(mode=mode):
                self.boot_to_loop("absent")
                self.choose("linux")
                self.descriptor_error = -1
                self.stale_connect(mode)
                self.assertEqual(self.class_attempts, [] if mode else [class_id])
                self.assertEqual(self.class_backends, [] if mode else [class_id])
                self.assertEqual(self.entries.count(INIT), int(mode != 0))
                self.assertEqual(self.other_task(self.call, 0xA03CD260, 4), int(mode == 0))

    def case_linux_gate_blocks_the_exercised_alternate_entries(self):
        self.boot_to_loop()
        self.hold_entries = True
        self.choose("linux")
        self.service_card()
        for mode, _ in MODES:
            self.stale_connect(mode)
        for entry, arg in ((MSC_EVENT, 1), (UART, 0), (UVC, 0)):
            self.other_task(self.call, entry, arg)
        self.assertEqual(self.blocked, [0xA0192474] * 3 + [MSC_EVENT, UART, UVC])
        self.assertEqual(self.other_task(self.call, 0xA03CD260, 4), 1)
        self.assert_held()

    def case_reason_three_touches_phy_even_before_both_deferred_calls(self):
        self.reason = 3
        self.boot_to_loop("absent")
        self.assertEqual(self.entries, [EARLY_PROBE])
        self.assertEqual(self.events, [("create", early.APP_TASK), ("mask", early.APP_TASK, 1)]
                         + [(PROBE_CTRL, v) for v in (0, 4, 12, 0x10)])
        self.assertNotIn(early.VBUS_TASK, self.tasks)
        self.assertEqual(self.read(PROBE_CTRL), 0x10)


def load_tests(loader, tests, pattern):
    loader = unittest.TestLoader()
    loader.testMethodPrefix = "case_"
    return loader.loadTestsFromTestCase(DeferredRtos)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test-deferred-rtos.py base-parts [-v]")
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
