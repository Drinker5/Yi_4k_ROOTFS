#!/usr/bin/env python3
"""YI 4K 19d: active MSC REMOVE, with physical VBUS held high.

Run: python -B test-msc-app.py DIRECTORY_WITH_BOTH_A9S_FILES
No device or image writes. The inherited bench checks both image hashes and
maps ARM code at RTOS 0xa0100000 / Linux 0x40008000 (not file offsets).
"""
from importlib import import_module
import struct
import sys
import unittest

from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R4,
    UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R11, UC_ARM_REG_SP,
)


handoff = import_module("test-usb-handoff")
PreferenceBench = handoff.PreferenceBench
APP, MSC_APP, REC_APP = handoff.APP, handoff.MSC_APP, handoff.REC_APP
USB_FLAGS, SOFTWARE_CONNECT = handoff.USB_FLAGS, handoff.SOFTWARE_CONNECT
CONNECT, REMOVE, CONFIGURE = handoff.CONNECT, handoff.REMOVE_EVENT, handoff.CONFIGURE
USB_REMOVED, USB_CONNECTED = 0xE8010200, 0xE8010201
SHUTDOWN, APP_READY = 0xE001000A, 0xF0010318
FS_REQUEST, FS_RESULT = 0x98010001, 0x98018001
APP_QUEUE, FS_QUEUE = 0xA13A2200, 0xA1390180
ACTIVE_APP, POWEROFF_APP = 0xA104E594, 0xA069B1B8
USB_SESSION, APP_USB_MODE_STATE = 0xA142F64C, 0xA1056040


class ActiveMsc(PreferenceBench):
    def setUp(self):
        self.trace = []
        self.fs_queue = []
        self.fail_post = None
        super().setUp()
        # Finish stock registration, but not the unrelated boot work/dispatcher loop.
        self.run_to(0xA019D708, 0xA019D7E4)
        # Keep a copy of the stock dispatcher frame away from other task stacks.
        original_sp = self.cpu.reg_read(UC_ARM_REG_SP)
        self.handler_stack = handoff.STACK + 0x10000
        self.cpu.mem_write(self.handler_stack, bytes(
            self.cpu.mem_read(original_sp, handoff.STACK - original_sp)))
        self.prepare_rec_app(state=7)
        self.stubs.update(dict.fromkeys((
            0xA019C680,  # status text/UI, not the subsequent OnMessage dispatch
            0xA0104EFC, 0xA0104AC8,  # screen/power services called by message filter
            0xA0202984, 0xA020C278, 0xA02014A8, 0xA0201B34, 0xA0201CDC,
            0xA01ECC5C, 0xA0225F18, 0xA01EC7F0, 0xA01ECA80, 0xA01ECB58,
            0xA01ECCCC, 0xA0201AC0, 0xA01ECD2C, 0xA01ED2B4, 0xA01ED360,
            0xA02027B0, 0xA0202718, 0xA0201F58, 0xA0201E90, 0xA02022C8,
            0xA0134948, 0xA01321C0,  # MSC ready: screen/LED
            0xA020C5F8, 0xA047F878, 0xA03BC714,  # app services and buffer free
            0xA01B6A00, 0xA048E63C, 0xA01E6ACC, 0xA01AD7FC, 0xA0197994,
            0xA012F804, 0xA02A6BE4, 0xA01972CC,  # poweroff prep
            0xA0298008, 0xA0298020,  # poweroff log/services initialization
            0xA03BC6A0, 0xA03BC41C,  # queue timestamp and wakeup
            0xA0222ED0,  # filesystem worker's storage operation, not modeled
        ), 0))
        # Enter the dispatch loop after boot; emulate its queue receive, not an
        # injected USB_APP_START or a hard-coded CURRENT_APP pointer.
        self.assertEqual(self.poll_vbus(True), 100)
        self.deliver(CONNECT)
        self.deliver(USB_CONNECTED)
        self.assert_current(REC_APP)
        self.assertEqual(self.read(USB_FLAGS) & 4, 4)
        self.queue_configure()
        self.deliver(CONFIGURE)
        self.deliver(APP_READY)
        self.assert_current(MSC_APP)
        self.assertEqual(self.read(MSC_APP + 0x14) & 7, 7)
        self.assertEqual(self.cpu.mem_read(APP + 7, 1)[0] & 0x20, 0x20)
        self.assertEqual(self.starts, 1)
        self.assertEqual(self.messages, [])
        self.assertIn(0xA0559624, self.logs)  # usb_msc_start
        self.trace.clear()
        self.logs.clear()

    def hook(self, cpu, pc, size, data):
        r0, r1, r2 = (cpu.reg_read(reg) for reg in
                      (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        if pc == 0xA01E5F08:
            self.assertTrue(self.messages, "unexpected empty AppHandler queue")
            cpu.mem_write(r0, struct.pack("<4I", *self.messages.pop(0), 0))
            self.stubs[pc] = 0
        elif pc == 0xA01E5DA4:
            return  # run the stock wrapper rather than the inherited queue stub
        elif pc == 0xA03BC598:
            self.assertIn(r0, (APP_QUEUE, FS_QUEUE))
            msg = struct.unpack("<3I", cpu.mem_read(r1, 12))
            self.trace.append(("post", *msg))
            self.stubs[pc] = int(msg[0] == self.fail_post)
            if not self.stubs[pc]:
                (self.messages if r0 == APP_QUEUE else self.fs_queue).append(msg)
        elif pc == 0xA03BC56C:
            self.assertEqual(r0, FS_QUEUE)
            cpu.mem_write(r1, struct.pack("<3I", *self.fs_queue.pop(0)))
            self.stubs[pc] = 0
        elif pc in (0xA0175348, 0xA0175980, 0xA019CF5C, 0xA04B2E68,
                    0xA04B3830, 0xA04AFD68, 0xA022F010, 0xA03BC4E8, 0xA03BC714,
                    0xA0175660, 0xA01057CC, 0xA0105730, 0xA0105918,
                    0xA04B4D68, 0xA018C6D8):
            self.trace.append((pc, r0, r1, r2))
        super().hook(cpu, pc, size, data)

    def assert_current(self, descriptor):
        self.assertEqual(self.read(ACTIVE_APP), self.read(descriptor))

    def deliver(self, code, *, stop=0xA019DB34):
        self.assertEqual(self.messages[0][0], code)
        # 0xa019da24 reloads the real current app before consuming each message.
        self.cpu.reg_write(UC_ARM_REG_R4, APP)
        self.cpu.reg_write(UC_ARM_REG_R7, 0xA1055CD4)
        self.cpu.reg_write(UC_ARM_REG_R11, 0xE8030202)
        self.call(0xA019DA24, stop=stop, stack=self.handler_stack)

    def queue_configure(self):
        # Same accepted USB configuration device-event branch as in 19g.
        self.stubs.update({0xA049681C: 1, 0xA04AFF90: 0})
        self.cpu.reg_write(UC_ARM_REG_R6, handoff.BUFFER + 0x800)
        self.word(handoff.BUFFER + 0x804, 1)
        self.call(0xA04B9414, stop=0xA04B9178)
        self.stubs[0xA049681C] = 0
        self.assertEqual(self.messages[-1], (CONFIGURE, 1, 0))

    def queue_remove(self):
        self.assertEqual(self.usb_con(1, 0), 0)
        self.trace.clear()
        self.assertEqual(self.poll_vbus(True), 100)
        self.assertEqual(self.messages, [(REMOVE, 0, 0)])
        self.assertEqual(self.vbus_reads, [1])  # forced low skipped the MMIO read
        self.assertEqual(self.read(SOFTWARE_CONNECT), 1)
        self.assertEqual(self.read(USB_FLAGS) & 4, 4)
        self.assert_current(MSC_APP)

    def pcs(self):
        return [entry[0] for entry in self.trace]

    def test_remove_notifies_active_app_before_class_unhook(self):
        self.queue_remove()
        self.deliver(REMOVE, stop=0xA019252C)
        self.assertEqual(self.messages, [(USB_REMOVED, 0, 0), (SHUTDOWN, 5, 0)])
        self.assertIn((0xA0175348, 0xF0010315, 0, 0), self.trace)
        self.assertIn((0xA0175980, 8, 0, 0), self.trace)
        self.assertIn((0xA019CF5C, 5, 0, 0), self.trace)
        self.assertNotIn(0xA04B3830, self.pcs())
        self.assertEqual(self.read(USB_SESSION), 0)
        self.assertEqual(self.read(APP_USB_MODE_STATE), 0)
        self.assertEqual(self.read(SOFTWARE_CONNECT), 1)
        self.run_to(0xA019252C, 0xA019DB34)
        self.assertEqual(self.read(SOFTWARE_CONNECT), 0)
        self.assertEqual(self.read(USB_FLAGS) & 4, 4)
        self.assert_current(MSC_APP)

    def test_shutdown_message_switches_app_and_unhooks(self):
        self.queue_remove()
        self.deliver(REMOVE)
        self.deliver(USB_REMOVED)
        self.assert_current(MSC_APP)
        self.assertNotIn(0xA04B3830, self.pcs())
        self.word(0xA142F61C, handoff.BUFFER + 0x900)  # allocated device buffer
        self.deliver(SHUTDOWN)
        self.assert_current(POWEROFF_APP)
        self.assertEqual(self.read(MSC_APP + 0x14) & 6, 0)
        self.assertEqual(self.read(USB_FLAGS) & 4, 0)
        self.assertEqual(self.starts, 1)
        pcs = self.pcs()
        chain = (0xA0175660, 0xA04B3830, 0xA04AFD68, 0xA022F010,
                 0xA03BC4E8, 0xA01057CC)
        self.assertEqual([pc for pc in pcs if pc in chain], list(chain))
        self.assertIn((0xA03BC4E8, 0xA142F620, 1, 0), self.trace)
        self.assertEqual(self.read(0xA142F61C), 0)
        self.assertEqual(self.messages, [(APP_READY, 0, 0)])
        self.assertEqual(self.io, ["read", "register", "write"])  # modeled sector only

    def test_high_vbus_connect_ahead_of_poweroff_ready_rehooks_class(self):
        self.queue_remove()
        self.deliver(REMOVE)
        # If the VBUS task runs now, CONNECT cannot overtake the shutdown
        # request, but can get ahead of POWEROFF's APP_READY in this FIFO.
        self.assertEqual(self.poll_vbus(True), 100)
        self.assertEqual(self.vbus_reads, [1, 1])
        self.assertEqual(self.messages, [(USB_REMOVED, 0, 0), (SHUTDOWN, 5, 0),
                                         (CONNECT, 0, 0)])
        self.assertEqual(self.starts, 1)
        self.deliver(USB_REMOVED)
        self.deliver(SHUTDOWN)
        self.assert_current(POWEROFF_APP)
        self.assertEqual(self.read(USB_FLAGS) & 4, 0)
        self.assertEqual(self.messages, [(CONNECT, 0, 0), (APP_READY, 0, 0)])
        self.deliver(CONNECT)
        self.assertEqual(self.starts, 2)
        self.assertEqual(self.read(USB_FLAGS) & 4, 4)
        self.assert_current(POWEROFF_APP)  # class registered, no MSC app restart
        self.assertEqual(self.read(MSC_APP + 0x14) & 6, 0)
        self.assertNotIn(0xA0559624, self.logs)
        self.deliver(APP_READY)
        self.deliver(USB_CONNECTED)
        self.queue_configure()
        self.deliver(CONFIGURE)
        self.assertIn((0xA0105730, 0xF0010314, 1, 0), self.trace)
        self.assert_current(POWEROFF_APP)
        self.assertEqual(self.starts, 2)

    def test_known_negative_pending_connect_and_configure_restart_after_unhook(self):
        # PASS means the unsafe restart was reproduced, not that a fence exists.
        # FIFO and VBUS scheduling are explicit; no RELEASED/APP_READY is consumed.
        self.queue_remove()
        self.deliver(REMOVE)
        self.assertEqual(self.poll_vbus(True), 100)
        self.queue_configure()
        self.assertEqual(self.messages, [
            (USB_REMOVED, 0, 0), (SHUTDOWN, 5, 0),
            (CONNECT, 0, 0), (CONFIGURE, 1, 0)])
        self.deliver(USB_REMOVED)
        self.word(0xA142F61C, handoff.BUFFER + 0x900)
        self.deliver(SHUTDOWN)
        self.assert_current(POWEROFF_APP)
        self.assertEqual(self.read(USB_FLAGS) & 4, 0)
        self.assertEqual(self.read(0xA142F61C), 0)
        self.assertIn(0xA04B3830, self.pcs())  # actual ClassUnHook entry
        self.assertTrue(any(pc == 0xA03BC714 and r0 == handoff.BUFFER + 0x900
                            for pc, r0, *_ in self.trace))
        self.assertEqual(self.messages, [
            (CONNECT, 0, 0), (CONFIGURE, 1, 0), (APP_READY, 0, 0)])
        self.assertEqual(self.starts, 1)
        self.trace.clear()
        self.deliver(CONNECT)
        self.assertEqual(self.starts, 2)  # backend entry is a success stub
        self.assertIn(0xA04B4D68, self.pcs())
        self.assertEqual(self.read(USB_FLAGS) & 4, 4)
        self.assert_current(POWEROFF_APP)
        self.assertEqual(self.messages[0], (CONFIGURE, 1, 0))
        self.deliver(CONFIGURE)
        self.assertEqual(self.starts, 2)
        self.assertIn((0xA0105730, 0xF0010314, 1, 0), self.trace)
        self.assertEqual(self.messages[0], (APP_READY, 0, 0))

    def test_even_connect_behind_poweroff_ready_can_rehook_before_worker_reply(self):
        self.queue_remove()
        self.deliver(REMOVE)
        self.deliver(USB_REMOVED)
        self.deliver(SHUTDOWN)
        self.assertEqual(self.poll_vbus(True), 100)
        self.assertEqual(self.messages, [(APP_READY, 0, 0), (CONNECT, 0, 0)])
        self.deliver(APP_READY)
        self.assertIn((0xA0105918, 5, 0, 0), self.trace)
        self.assertEqual(self.fs_queue, [(FS_REQUEST, 0, 0)])
        self.assertEqual(self.messages, [(CONNECT, 0, 0)])
        self.assertEqual(self.starts, 1)
        self.assertEqual(self.read(USB_FLAGS) & 4, 0)
        self.call(0xA01E51D4, stop=0xA01E52FC)  # one storage worker iteration
        self.assertEqual(self.fs_queue, [])
        self.assertEqual(self.messages, [(CONNECT, 0, 0), (FS_RESULT, 0, 0)])
        self.deliver(CONNECT)
        self.assertEqual(self.starts, 2)
        self.assert_current(POWEROFF_APP)
        self.stubs.update({0xA01AD708: 0, 0xA012F38C: 0})  # no beep wait, LED
        self.deliver(FS_RESULT, stop=0xA049A3CC)  # stop at poweroff preparation
        self.assertIn((0xA0105918, 4, 0, 0), self.trace)
        self.assertEqual(self.read(USB_FLAGS) & 4, 4)

    def test_configure_already_queued_does_not_restart_the_active_msc_app(self):
        self.queue_remove()
        self.queue_configure()
        self.deliver(REMOVE)
        self.assertEqual(self.messages, [(CONFIGURE, 1, 0), (USB_REMOVED, 0, 0),
                                         (SHUTDOWN, 5, 0)])
        self.deliver(CONFIGURE)
        self.assertIn((0xA0175348, 0xF0010314, 1, 0), self.trace)
        self.assert_current(MSC_APP)
        self.assertEqual(self.starts, 1)
        self.deliver(USB_REMOVED)
        self.deliver(SHUTDOWN)
        self.assert_current(POWEROFF_APP)
        self.assertEqual(self.read(USB_FLAGS) & 4, 0)

    def test_linux_irq_owner_blocks_new_vbus_connect_not_pending_shutdown(self):
        self.queue_remove()
        self.deliver(REMOVE)
        self.linux_claim()
        self.assertEqual(self.poll_vbus(True), 10000)
        self.assertEqual(self.messages, [(USB_REMOVED, 0, 0), (SHUTDOWN, 5, 0)])
        self.deliver(USB_REMOVED)
        self.deliver(SHUTDOWN)
        self.assert_current(POWEROFF_APP)
        self.assertEqual(self.read(USB_FLAGS) & 4, 0)
        self.assertEqual(self.call(0xA03CD260, 4), 1)

    def test_registered_bit_can_clear_even_if_usb_x_clear_fails(self):
        self.queue_remove()
        self.stubs[0xA04AFD68] = 1
        self.deliver(REMOVE)
        self.deliver(USB_REMOVED)
        self.deliver(SHUTDOWN)
        self.assertIn(0xA0639ACC, self.logs)  # Failed to clear USBX device class
        self.assertIn(0xA0637FAC, self.logs)  # MSC class reset
        self.assert_current(POWEROFF_APP)
        self.assertEqual(self.read(USB_FLAGS) & 4, 0)

    def assert_remove_does_not_stop(self):
        self.queue_remove()
        self.deliver(REMOVE)
        self.assertEqual(self.messages, [(USB_REMOVED, 0, 0)])
        self.deliver(USB_REMOVED)
        self.assert_current(MSC_APP)
        self.assertEqual(self.read(USB_FLAGS) & 4, 4)
        self.assertEqual(self.read(SOFTWARE_CONNECT), 1)
        self.assertNotIn(0xA04B3830, self.pcs())
        self.assertEqual(self.io, ["read", "register"])

    def test_late_serial_flag_leaves_active_msc_and_override_in_place(self):
        self.cpu.mem_write(handoff.PREF + handoff.SERIAL, b"\x01")  # RAM only
        self.assert_remove_does_not_stop()

    def test_app_state_greater_than_one_skips_active_msc_stop(self):
        self.word(APP + 8, 2)
        self.assert_remove_does_not_stop()

    def test_refused_shutdown_post_is_not_an_acknowledged_stop(self):
        self.queue_remove()
        self.fail_post = SHUTDOWN
        self.deliver(REMOVE)
        self.assertIn(("post", SHUTDOWN, 5, 0), self.trace)
        self.assertIn(0xA057E008, self.logs)  # app queue send error
        self.assertEqual(self.messages, [(USB_REMOVED, 0, 0)])
        self.assertEqual(self.read(SOFTWARE_CONNECT), 0)
        self.deliver(USB_REMOVED)
        self.assertEqual(self.poll_vbus(True), 100)
        self.deliver(CONNECT)
        self.assertIn(0xA06386C8, self.logs)  # duplicate ClassHook, not a backend start
        self.assertNotIn(0xA04B3830, self.pcs())
        self.assert_current(MSC_APP)
        self.assertEqual(self.read(USB_FLAGS) & 4, 4)
        self.assertEqual(self.starts, 1)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
