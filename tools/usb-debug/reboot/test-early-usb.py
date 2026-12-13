"""YI 4K 19e: USB startup, task creation and the first VBUS sample in RAM."""
from importlib import import_module
import struct
import sys
import unittest

from unicorn import UC_HOOK_MEM_WRITE

usb = import_module("test-usb-handoff")
APP_ENTRY, APP_TASK = 0xA019D1E0, 0xA13A20EC
VBUS_TASK, VBUS_STACK = 0xA1A4956C, 0xA1A45508
CALLBACKS, VBUS_STATE = 0xA1A4964C, 0xA1A49654
PHY, SELECT, CONTROL = 0xE8170050, 0xE8170088, 0xE0006404
OCP, LINUX_PHY = 0xE001B00C, 0x407F0000
CREATE, AFFINITY, RESUME = 0xA03C4240, 0xA03C0BC4, 0xA03C4644
CONNECT = (usb.CONNECT, 0, 0)
SHELL_FLAGS = 0xA1446558
POOL, DEVICE, DRIVER = 0xA1B10000, 0xA1B20000, 0xA1B21000
RESET = [(SELECT, 0x40), (PHY, 0), (PHY, 6), (SELECT, 0x20000040),
         (SELECT, 0x40), ("enable-irq", 4)]


class EarlyUsb(usb.PreferenceBench):
    def setUp(self):
        self.sector = self.rtos[usb.DEFAULTS - usb.RTOS:usb.DEFAULTS - usb.RTOS + 512]
        self.phy = 6
        self.before_publish = False
        self.create_error = self.resume_error = self.usbx_error = 0

    def reset_cpu(self):
        super().reset_cpu()
        self.tasks, self.events = {}, []
        self.card_events = []
        self.claim_at = None
        # Undo pre-initialized VBUS state from the post-registration bench.
        for addr in (CALLBACKS, VBUS_STATE + 12, 0xA1A49648):
            self.word(addr, 0)
        self.cpu.mem_map(0xE8170000, 4096)
        self.cpu.mem_map(0xE0006000, 4096)
        self.cpu.mem_map(0xE001B000, 4096)
        self.word(PHY, self.phy)
        self.word(SELECT, 0x20)
        self.word(usb.VBUS_MMIO, 1)
        self.word(0xA13A23E4, POOL)
        self.word(0xA1A454CC, DEVICE)
        self.word(0xA1A4B244, DRIVER + 0x800)
        del self.stubs[0xA022EE88]  # run SystemStart and controller reset
        for addr in (PHY, SELECT, CONTROL, CALLBACKS):
            self.cpu.hook_add(UC_HOOK_MEM_WRITE, self.store, begin=addr, end=addr + 3)
        self.stubs.update({
            0xA03BC534: 0, 0xA03BC3DC: 0,  # queue/semaphore creation
            0xA04B15E8: self.usbx_error, 0xA04B1A94: DRIVER,  # USBX init, allocator
            0xA04B8C34: 0, 0xA04B862C: 0, 0xA04B8B58: 0, 0xA04B8378: 0,
            0xA049647C: 0, 0xA04964C0: 0, 0xA04B7F3C: 0,  # ISR, USB tasks
            usb.VBUS_WAIT: 0,  # skip PHY delays
        })

    def store(self, cpu, access, addr, size, value, data):
        self.assertEqual(size, 4)
        self.events.append((addr, value))

    def hook(self, cpu, pc, size, data):
        reg = cpu.reg_read
        if pc == usb.VBUS_WAIT and reg(usb.UC_ARM_REG_LR) in (0xA04B31B8, 0xA04B3210):
            # Stop on the task's sleep, not on shorter delays during PHY setup.
            cpu.emu_stop()
            return
        if pc == self.claim_at:
            cpu.emu_stop()
            return
        if pc in (0xA03BC6DC, 0xA03BC77C):
            self.assertEqual(reg(usb.UC_ARM_REG_R0), POOL)
            buf = reg(usb.UC_ARM_REG_R1)
            if pc == 0xA03BC77C:
                buf += 4  # default path uses a pool descriptor
            self.word(buf, POOL + 0x100)
            self.stubs[pc] = 0
        elif pc == CREATE:
            task = reg(usb.UC_ARM_REG_R0)
            self.assertIn(task, (APP_TASK, VBUS_TASK))
            stack, length, priority, threshold, ticks, auto, cb_size = struct.unpack(
                "<7I", cpu.mem_read(reg(usb.UC_ARM_REG_SP), 28))
            self.assertEqual((priority, ticks, cb_size), (threshold, 0, 0xD8))
            self.assertEqual(reg(usb.UC_ARM_REG_R3), 0)
            self.tasks[task] = (reg(usb.UC_ARM_REG_R2), stack, length, priority, auto)
            self.events.append(("create", task))
            self.stubs[pc] = self.create_error if task == VBUS_TASK else 0
        elif pc == AFFINITY:
            task = reg(usb.UC_ARM_REG_R0)
            self.events.append(("mask", task, reg(usb.UC_ARM_REG_R1)))
            self.stubs[pc] = 0
        elif pc == RESUME:
            self.assertEqual(reg(usb.UC_ARM_REG_R0), VBUS_TASK)
            self.assertEqual(self.read(CALLBACKS), 0)
            self.assertEqual(self.read(usb.USB_FLAGS), 0)
            self.events.append(("resume", VBUS_TASK))
            self.stubs[pc] = self.resume_error
        elif pc == 0xA019D5CC:
            self.registration = reg(usb.UC_ARM_REG_R0)
        elif pc == 0xA04964B0:
            self.events.append(("enable-irq", reg(usb.UC_ARM_REG_R0)))
        elif pc == 0xA01E5DA4:
            self.events.append(("post", self.read(reg(usb.UC_ARM_REG_R0))))
        elif pc == 0xA03BC4E8 and reg(usb.UC_ARM_REG_R0) == SHELL_FLAGS:
            self.assertEqual(reg(usb.UC_ARM_REG_R1), 2)
            self.card_events.append("shell-ready")
        elif pc == 0xA03BC4AC:
            self.assertEqual(reg(usb.UC_ARM_REG_R0), SHELL_FLAGS)
            self.assertEqual(self.card_events[-1], "shell-ready")
            self.word(reg(usb.UC_ARM_REG_R3), 2)
            self.stubs[pc] = 0
        elif pc in (0xA032E194, 0xA032E0C8):
            name = bytes(cpu.mem_read(reg(usb.UC_ARM_REG_R0), 40)).split(b"\0", 1)[0]
            self.card_events.append(name)
            self.stubs[pc] = -1 if pc == 0xA032E194 else 0  # stat/open: file absent
        super().hook(cpu, pc, size, data)

    def call(self, start, *args, **kwargs):
        if start != APP_ENTRY:
            return super().call(start, *args, **kwargs)
        # PreferenceBench has prepared its stubs. Execute the normal app selector,
        # both task wrappers and RTOS PHY code instead of assuming registration.
        for pc in (0xA04B3C38, 0xA04BBA08, 0xA04B2BD8, 0xA0496560):
            del self.stubs[pc]
        self.cpu.reg_write(usb.UC_ARM_REG_R10, 0)  # ordinary app table
        super().call(0xA0187BC8, stop=0xA0187BE4)
        entry, stack, length, priority, auto = self.tasks[APP_TASK]
        self.assertEqual((entry, stack, length, priority, auto),
                         (0xA01E5BD4, 0xA13901C0, 0x10000, 110, 1))
        super().call(entry, 0, stop=APP_ENTRY, stack=stack + length)
        if self.before_publish:
            self.run_to(APP_ENTRY, 0xA04B3D60)
            saved = self.cpu.context_save()
            self.assertEqual(self.sample(), 100)
            self.cpu.context_restore(saved)
            start = 0xA04B3D60
        return self.run_to(start, kwargs["stop"])

    def linux_resources(self):
        # Share RTOS aliases of the three DTB resources with the Linux driver.
        for offset, addr, physical in ((0x54, OCP, 0x6001B00C), (0x58, PHY, 0x70170050),
                                      (0x5C, SELECT, 0x70170088)):
            self.assertEqual(self.call(0xA04A3B24, addr, stack=usb.KSTACK), physical)
            self.word(LINUX_PHY + offset, addr)
        self.word(LINUX_PHY + 0x60, 2)  # amb,host-phy-num

    def linux_phy_init(self):
        self.linux_resources()
        self.assertEqual(self.read(0x405696B8), 0x401F4A80)
        self.stubs[0x401F4A80] = 0
        self.assertEqual(self.call(0x402B1968, LINUX_PHY, stack=usb.KSTACK), 0)
        self.assertEqual(self.read(PHY), 0x1006)

    def sample(self, *, claim_at=None, init_phy=False):
        self.assertEqual((self.create_error, self.resume_error), (0, 0))
        entry, stack, length, priority, auto = self.tasks[VBUS_TASK]
        self.assertEqual((entry, stack, length, priority, auto),
                         (usb.VBUS_POLL, VBUS_STACK, 0x4000, 255, 0))
        self.assertIn(("resume", VBUS_TASK), self.events)
        self.cpu.reg_write(usb.UC_ARM_REG_SP, stack + length)
        self.cpu.reg_write(usb.UC_ARM_REG_LR, usb.RETURN)
        self.cpu.reg_write(usb.UC_ARM_REG_R0, 0)
        self.claim_at = claim_at
        self.cpu.emu_start(entry, usb.RETURN, count=2000)
        if claim_at is not None:
            self.assertEqual(self.cpu.reg_read(usb.UC_ARM_REG_PC), claim_at)
            self.claim_at = None
            saved = self.cpu.context_save()
            if init_phy:
                self.linux_phy_init()
            self.linux_claim()
            self.events.append(("linux", 4))
            self.cpu.context_restore(saved)
            self.cpu.emu_start(claim_at, usb.RETURN, count=2000)
        self.assertEqual(self.cpu.reg_read(usb.UC_ARM_REG_PC), usb.VBUS_WAIT)
        return self.cpu.reg_read(usb.UC_ARM_REG_R0)

    def start_files(self):
        self.assertEqual(self.messages, [CONNECT])
        self.connect(self.messages.pop())
        self.assertEqual(self.starts, 1)
        self.assertEqual(self.read(usb.USB_FLAGS) & 4, 4)
        self.assertEqual(self.io, ["read", "register"])

    def card_ready(self):
        # Primary slot 2, no further pending slot. Run the stock preference
        # checks and AmbaShell up to clearing the signal after a missing script.
        self.stubs.update({
            0xA02231E0: 0, 0xA0222DE8: 2, 0xA02231B8: 0, 0xA0223744: 0,
            0xA02237CC: -1, 0xA0223274: 3, 0xA022328C: 2, 0xA04899EC: 2,
            0xA0193280: 0, 0xA01B0AB0: 0, 0xA01B0F6C: 0, 0xA019CE8C: 0,
            0xA01972CC: 0, 0xA019B1F4: 0,
        })
        self.dispatch((0x38010002, 2, 0))
        self.call(0xA029D4D8, stop=0xA029D574, stack=usb.STACK - 0x30000)
        self.assertEqual(self.card_events, [
            b"c:\\system.pref.upload", b"c:\\system.pref.download",
            "shell-ready", b"c:\\autoexec.ash",
        ])

    def test_idle_slot_without_mod_before_first_sample(self):
        self.boot()
        self.cpu.mem_write(usb.APP + 24, b"\x02")
        self.assertIn((CONTROL, 0x400), self.events)
        self.card_ready()
        self.assertEqual(self.vbus_reads, [])
        self.assertEqual(self.sample(), 100)
        self.start_files()

    def test_busy_slot_defers_class_but_not_controller_reset(self):
        self.boot()
        self.cpu.mem_write(usb.APP + 24, b"\x02")
        self.assertEqual(self.sample(), 100)
        self.connect(self.messages.pop())
        self.assertEqual(self.starts, 0)
        self.assertEqual(self.cpu.mem_read(usb.APP + 418, 1), b"\x01")
        self.assertEqual(self.events[8:14], RESET)
        self.assertEqual(self.card_events, [])
        self.card_ready()
        self.call(0xA0192004, stop=0xA01920C4)
        self.assertEqual(self.messages[-1], (usb.CONNECT, 1, 0))
        self.connect(self.messages.pop())
        self.assertEqual(self.starts, 1)

    def test_device_setup_precedes_task_and_first_poll(self):
        self.boot()
        self.assertEqual(self.events, [
            ("create", APP_TASK), ("mask", APP_TASK, 1),
            (SELECT, 0), (CONTROL, 0x400),
            ("create", VBUS_TASK), ("mask", VBUS_TASK, 2),
            ("resume", VBUS_TASK), (CALLBACKS, 0xA06E5A00),
        ])
        self.assertEqual(self.registration, 0)
        self.assertEqual(self.vbus_reads, [])
        self.assertEqual(self.sample(), 100)
        self.assertEqual(self.vbus_reads, [1])
        self.assertEqual(self.events[8:], RESET + [("post", usb.CONNECT)])
        self.start_files()

    def test_phy_initially_off_is_toggled_before_registration(self):
        self.phy = 0
        self.boot()
        self.assertEqual(self.events[2:8], [(SELECT, 0), (PHY, 0), (PHY, 6),
                                          (CONTROL, 0x400), (PHY, 0), ("create", VBUS_TASK)])
        self.assertEqual(self.sample(), 100)
        self.start_files()

    def test_linux_claim_before_app_init_is_overwritten(self):
        self.boot(linux_first=True)
        self.assertEqual(self.call(0xA03CD260, 4), 0)
        self.assertEqual(self.sample(), 100)
        self.start_files()

    def test_other_rtos_entries_can_initialize_usb_without_vbus_task(self):
        # Enter each handler directly on fresh RAM. Stop at return from the
        # shared init, before class setup. No assertion about reachability.
        for name, entry, arg, stop in (
            ("MSC", 0xA0175980, 1, 0xA0175BD4),
            ("UART", 0xA0231FC8, 0, 0xA0232014),
            ("UVC", 0xA0233608, 0, 0xA0233648),
        ):
            with self.subTest(name=name):
                self.reset_cpu()
                self.stubs.update({0xA03BC49C: 0, 0xA03BC4E8: 0})
                del self.stubs[0xA04B2BD8], self.stubs[0xA0496560]
                self.linux_claim()
                self.assertEqual(self.call(entry, arg, stop=stop), 0)
                self.assertEqual(self.events, [(SELECT, 0), (CONTROL, 0x400)])
                self.assertEqual(self.call(0xA03CD260, 4), 0)
                self.assertNotIn(VBUS_TASK, self.tasks)

    def test_linux_claim_after_registration_before_first_poll(self):
        self.boot()
        self.linux_claim()
        self.assertEqual(self.sample(), 10000)
        self.assertEqual(self.messages, [])
        self.assertEqual(self.read(VBUS_STATE + 4), 0)
        self.assertIn((CONTROL, 0x400), self.events)
        self.assertNotIn(("enable-irq", 4), self.events)
        # Explicit return by the model, not an automatic Linux rollback.
        self.call(0x40020D4C, 4, 0, 1, stack=usb.KSTACK)
        self.assertEqual(self.sample(), 100)
        self.start_files()

    def test_linux_claim_after_first_poll_is_too_late(self):
        self.boot()
        self.assertEqual(self.sample(), 100)
        self.linux_claim()
        self.start_files()
        self.assertEqual(self.call(0xA03CD260, 4), 1)

    def test_claim_during_initial_poll_before_owner_read_skips_reset(self):
        self.boot()
        self.assertEqual(self.sample(claim_at=0xA04B31E4), 10000)
        self.assertEqual(self.events[-1], ("linux", 4))
        self.assertEqual(self.messages, [])
        self.assertEqual(self.read(usb.USB_FLAGS), 1)

    def test_claim_after_owner_read_does_not_prevent_controller_reset(self):
        self.boot()
        self.assertEqual(self.sample(claim_at=0xA04B3150), 100)
        self.assertEqual(self.events[8:], [("linux", 4)] + RESET + [("post", usb.CONNECT)])
        self.assertIn(0xA0638500, self.logs)  # second IRQ read already sees Linux
        self.assertEqual(self.call(0xA03CD260, 4), 1)
        self.start_files()

    def test_linux_phy_init_before_rtos_update_preserves_bit(self):
        self.boot()
        self.assertEqual(self.sample(claim_at=0xA04B3150, init_phy=True), 100)
        self.assertEqual(self.events[8:13], [(PHY, 0x1006), ("linux", 4), (SELECT, 0x40),
                                            (PHY, 0x1000), (PHY, 0x1006)])
        self.assertEqual(self.read(PHY), 0x1006)
        self.start_files()

    def test_linux_phy_init_inside_rtos_update_loses_bit(self):
        self.boot()
        # RTOS has read the PHY word and cleared bits 1/2 in its register.
        self.assertEqual(self.sample(claim_at=0xA0498588, init_phy=True), 100)
        self.assertEqual(self.events[8:13], [(SELECT, 0x40), (PHY, 0x1006), ("linux", 4),
                                            (PHY, 0), (PHY, 6)])
        self.assertEqual(self.read(PHY), 6)
        self.assertEqual(self.call(0xA03CD260, 4), 1)
        self.start_files()

    def test_linux_probe_writes_before_irq_claim(self):
        self.boot()
        self.linux_resources()
        self.cpu.hook_add(UC_HOOK_MEM_WRITE, self.store, begin=OCP, end=OCP + 3)
        self.word(OCP, 0x2000)
        self.word(usb.KSTACK + 0x1C, 0)  # DTB amb,ocp-polarity
        self.cpu.reg_write(usb.UC_ARM_REG_R4, LINUX_PHY)
        # Successful resource mappings, no owner overrides or GPIOs in the DTB.
        self.stubs.update({0x402EA09C: 0, 0x40231724: -2, 0x4001D520: 0, 0x4012D51C: 0})
        self.call(0x402B17CC, stop=0x402B16B4, stack=usb.KSTACK)
        self.assertEqual(self.events[8:], [(OCP, 0)] * 4 + [(SELECT, 0)])
        self.assertEqual(self.call(0xA03CD260, 4), 0)
        self.assertEqual(self.sample(), 100)
        self.start_files()

    def test_linux_restore_overwrites_selection_while_connect_pending(self):
        self.boot()
        self.linux_resources()
        dev = LINUX_PHY + 0x1000
        self.word(dev + 0x44, 0x40574EF8)  # platform device_driver
        self.stubs[0x4026D2C8] = LINUX_PHY  # dev_get_drvdata
        self.cpu.hook_add(UC_HOOK_MEM_WRITE, self.store, begin=OCP, end=OCP + 3)
        self.assertEqual(self.call(0x4026F920, dev, stack=usb.KSTACK), 0)
        self.assertEqual(self.read(LINUX_PHY + 0x80), 0)
        self.assertEqual(self.sample(), 100)
        self.assertEqual(self.read(SELECT), 0x40)
        self.assertEqual(self.call(0x4026FA04, dev, stack=usb.KSTACK), 0)
        self.assertEqual(self.events[-3:], [("post", usb.CONNECT), (OCP, 0), (SELECT, 0)])
        self.assertEqual(self.read(SELECT), 0)
        self.assertEqual(self.call(0xA03CD260, 4), 0)
        self.start_files()

    def test_serial_preference_skips_class_but_not_reset(self):
        sector = bytearray(self.sector)
        sector[usb.SERIAL] = 1
        self.sector = bytes(sector)
        self.boot()
        self.assertEqual(self.sample(), 100)
        self.assertEqual(self.events[8:], RESET + [("post", usb.CONNECT)])
        self.connect(self.messages.pop())
        self.assertEqual(self.starts, 0)
        self.assertEqual(self.read(usb.USB_FLAGS), 0x1B)
        self.assertEqual(self.io, ["read", "register"])

    def test_usbx_failure_still_posts_and_requests_class_after_wait(self):
        self.usbx_error = 1
        self.boot()
        self.assertEqual(self.sample(), 100)
        self.assertIn(0xA06382D8, self.logs)
        self.assertEqual(self.read(0xA1A49648), 0)
        self.assertEqual(self.events[8:], [("enable-irq", 4), ("post", usb.CONNECT)])
        self.start_files()
        self.assertIn(0xA0638780, self.logs)  # can't wait usb device HW init done

    def test_first_poll_before_callback_publication_consumes_high_level(self):
        self.before_publish = True
        self.boot()
        self.assertIn(0xA0638408, self.logs)  # no SystemStart callback, default path
        self.assertEqual(self.read(usb.USB_FLAGS), 0x1B)  # USBX and hardware, no MSC
        self.assertEqual(self.events[7:], RESET + [(CALLBACKS, 0xA06E5A00)])
        self.assertEqual(self.read(VBUS_STATE + 4), 1)
        self.assertEqual(self.sample(), 100)
        self.assertEqual(self.vbus_reads, [1, 1])
        self.assertEqual(self.messages, [])
        self.assertEqual(self.starts, 0)

    def test_creation_failure_does_not_stop_app_registration(self):
        self.create_error = 1
        self.boot()
        self.assertEqual(self.registration, 0xFF)
        self.assertNotIn(("resume", VBUS_TASK), self.events)
        self.assertIn(0xA0638BF8, self.logs)
        self.assertEqual(self.read(CALLBACKS), 0)
        self.assertEqual(self.read(usb.USB_FLAGS), 0)
        self.assertIn((CONTROL, 0x400), self.events)

    def test_resume_failure_still_publishes_callbacks_and_blocks_retry(self):
        self.resume_error = 1
        self.boot()
        self.assertEqual(self.registration, 0)
        self.assertEqual(self.read(usb.USB_FLAGS), 1)
        self.assertEqual(self.read(CALLBACKS), 0xA06E5A00)
        self.assertEqual(self.call(0xA022F128), 0)
        self.assertEqual(self.events.count(("resume", VBUS_TASK)), 1)
        self.assertEqual(self.events.count(("create", VBUS_TASK)), 1)
        self.assertEqual(self.messages, [])

    def test_new_app_boot_with_same_settings_and_cable_restarts_files(self):
        for _ in range(2):
            self.boot()
            self.assertEqual(self.sample(), 100)
            self.start_files()
            self.assertEqual(self.sector[usb.SERIAL], 0)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test-early-usb.py base-parts [-v]")
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
