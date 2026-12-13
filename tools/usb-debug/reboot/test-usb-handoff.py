"""Offline YI 4K v1.10.52 USB interleavings. Only emulated RAM is shared."""
import hashlib
from pathlib import Path
import struct
import sys
import unittest

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_MODE_ARM
from unicorn.arm_const import (
    UC_ARM_REG_C1_C0_2, UC_ARM_REG_FPEXC,
    UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_R0, UC_ARM_REG_R1,
    UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
    UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R10, UC_ARM_REG_R11,
)


RTOS, LINUX = 0xA0100000, 0x40008000
STACK, KSTACK, RETURN = 0xA1B00000, 0x407FF000, 0xA1B01000
BOSS, ARGV, BUFFER = 0xA1B02000, 0xA1B03000, 0xA1B04000
CURRENT_APP, SETTINGS = 0xA1B05000, 0xA1B06000
USB_FLAGS, APP = 0xA1A49644, 0xA1055CD8
INSERT = b"/usr/local/share/script/insert_usb_modules.sh start"
REMOVE = b"/usr/local/share/script/remove_usb_modules.sh"
CONNECT = 0xE1000001
REMOVE_EVENT, CONFIGURE = 0xE1000000, 0xE1000006
PREF, DEFAULTS, SERIAL = 0xA1055AD4, 0xA06CCE74, 0xB9
PARTITIONS, PRINT, ON_MESSAGE = 0xA1B07000, 0xA1B08000, 0xA1B09000
REC_APP, MSC_APP = 0xA069B3B0, 0xA06ADE3C
USB_CON, SOFTWARE_CONNECT = 0xA01ABC20, 0xA1A49564
VBUS_POLL, VBUS_WAIT, VBUS_MMIO = 0xA04B30D4, 0xA03BC320, 0xE0003008


def image(name, sha):
    data = (Path(sys.argv[1]) / f"_part_{name}.a9s").read_bytes()
    if hashlib.sha256(data).hexdigest() != sha:
        raise ValueError(f"expected psolyca v1.10.52 {name}")
    return data


class UsbBench(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rtos = image("lrtos", "c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141")
        cls.linux = image("lnx", "d2a56ebe33f42866466b37b4a8ac29cf79a5c60c035ea776c431567ddeec1f7f")

    def setUp(self):
        self.reset_cpu()

    def reset_cpu(self):
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.cpu.mem_map(RTOS, 0x1B00000)
        self.cpu.mem_write(RTOS, self.rtos)
        self.cpu.mem_map(0x40000000, 0x800000)
        self.cpu.mem_write(LINUX, self.linux)
        self.cpu.mem_map(0xE0003000, 4096)  # simulated IRQ controller
        self.cpu.hook_add(UC_HOOK_CODE, self.hook)
        self.word(0xA0789610, BOSS)
        self.word(0x40587384, BOSS)  # model the same IRQ table on both CPUs
        self.word(0x40557D40, BOSS + 0x200)
        self.word(0xA179775C, 1)  # RPC available
        self.word(0xA1797314, 1)  # existing client
        self.word(0xA1A4964C, 0xA06E5A00)  # stock VBUS callback table
        self.word(0xA1A49654 + 12, 100)
        self.word(0xA1A49648, 1)  # hardware ready
        self.word(0xA1055CD4, SETTINGS)  # USBMode = MSC
        self.word(CURRENT_APP, 1)
        self.word(0xA069B01C, 1)  # REC_CONNECTED_CAM
        self.cpu.mem_write(APP + 24, b"\xff")  # no busy slot
        self.rpc = []
        self.messages = []
        self.logs = []
        self.starts = 0
        self.stubs = {
            0x400522E4: 0, 0x400523CC: 0,  # Linux locks
            0xA03BC46C: 0, 0xA03BC498: 0, 0xA03BC39C: 0, 0xA03BC3CC: 0,
            0xA0497160: 1, 0xA022EE88: 0, 0xA04964B0: 0, 0xA0496560: 0,  # VBUS high
            0xA03CD2D8: BUFFER, 0xA03CD264: 0,  # allocation/free
            0xA022F168: 0, 0xA04B2CAC: 0, 0xA04B2BD8: 0,  # device info, USB setup
            0xA0188264: 0, 0xA01096B4: 0, 0xA01881F4: 0,  # idle app
            0xA04B4948: 0, 0xA04B499C: 0, 0xA017575C: 0,  # MSC preparation
        }

    def word(self, address, value):
        self.cpu.mem_write(address, struct.pack("<I", value))

    def read(self, address):
        return struct.unpack("<I", self.cpu.mem_read(address, 4))[0]

    def hook(self, cpu, pc, size, data):
        reg = cpu.reg_read
        r0 = reg(UC_ARM_REG_R0)
        result = 0
        if pc in (0xA02A70EC, 0xA04B2054):
            self.logs.append(r0)
        elif pc == 0xA03C91D0:  # stop at RPC boundary, never execute a command
            self.rpc.append(bytes(cpu.mem_read(r0, 100)).split(b"\0", 1)[0])
            result = self.rpc_result
        elif pc == 0xA01E5DA4:
            self.messages.append(struct.unpack("<3I", cpu.mem_read(r0, 12)))
        elif pc == 0xA04B4D68:  # class 1 backend
            self.starts += 1
        elif pc in self.stubs:
            result = self.stubs[pc]
        else:
            return
        cpu.reg_write(UC_ARM_REG_R0, result)
        cpu.reg_write(UC_ARM_REG_PC, reg(UC_ARM_REG_LR))

    def run_to(self, start, stop):
        self.cpu.emu_start(start, stop, count=2000)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC), stop, "instruction budget exceeded")
        return self.cpu.reg_read(UC_ARM_REG_R0)

    def call(self, start, *args, stop=RETURN, stack=STACK):
        for reg, value in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2), args):
            self.cpu.reg_write(reg, value)
        self.cpu.reg_write(UC_ARM_REG_LR, RETURN)
        self.cpu.reg_write(UC_ARM_REG_SP, stack)
        return self.run_to(start, stop)

    def usb_owner(self, owner, result=0):
        self.rpc_result = result
        self.word(ARGV + 4, ARGV + 16)
        self.cpu.mem_write(ARGV + 16, str(owner).encode("ascii") + b"\0")
        return self.call(0xA0245BA8, 2, ARGV)

    def linux_claim(self):
        # Arguments at ambarella_udc.ko .text+0x2a4c, IRQ from the DTB.
        self.call(0x40020D4C, 4, 1, 1, stack=KSTACK)
        self.assertEqual(self.read(BOSS + 32) & 16, 16)

    def connect(self, message):
        self.assertEqual(message[0], CONNECT)
        self.dispatch(message)

    def dispatch(self, message, stop=0xA019DB34):
        # Enter AppHandler after queue and screen filters, as in experiment 19a.
        code, param, second = message
        for offset, value in ((8, 0xA069B014), (12, 0xA06F307C), (36, 0xA069B01C),
                              (56, 0xA069B068), (84, CURRENT_APP), (88, code)):
            self.word(STACK + offset, value)
        self.cpu.reg_write(UC_ARM_REG_R4, APP)
        self.cpu.reg_write(UC_ARM_REG_R5, param)
        self.cpu.reg_write(UC_ARM_REG_R7, 0xA1055CD4)
        self.cpu.reg_write(UC_ARM_REG_R8, second)
        self.cpu.reg_write(UC_ARM_REG_R11, 0xE8030202)
        self.call(0xA019DA68, stop=stop)


class Handoff(UsbBench):
    def test_registered_msc_does_not_block_request(self):
        self.connect((CONNECT, 0, 0))
        self.assertEqual(self.read(USB_FLAGS) & 4, 4)
        self.assertEqual(self.usb_owner(1), 0)
        self.assertEqual(self.rpc, [INSERT])
        self.assertEqual(self.read(USB_FLAGS) & 4, 4)
        self.assertEqual(self.read(BOSS + 32), 0)

    def test_duplicate_msc_reports_zero_without_second_start(self):
        self.assertEqual(self.call(0xA022F4B4), 0)
        self.assertEqual(self.call(0xA022F4B4), 0)
        self.assertIn(0xA06386C8, self.logs)  # no ClassUnHook
        self.assertEqual(self.starts, 1)

    def test_missing_rpc_is_not_reported(self):
        self.word(0xA179775C, 0)
        self.assertEqual(self.usb_owner(1), 0)
        self.assertEqual(self.rpc, [])
        self.assertEqual(self.read(0xA144532C), 1)

    def test_failed_claim_is_only_logged(self):
        self.assertEqual(self.usb_owner(1, result=1), 0)
        self.assertEqual(self.rpc, [INSERT])
        self.assertIn(0xA060DD7C, self.logs)
        self.assertEqual(self.call(0xA03CD260, 4), 0)

    def test_failed_release_does_not_return_irq(self):
        self.linux_claim()
        self.assertEqual(self.usb_owner(0, result=1), 0)
        self.assertEqual(self.rpc, [REMOVE])
        self.assertIn(0xA060DD7C, self.logs)
        self.assertEqual(self.call(0xA03CD260, 4), 1)

    def test_claim_before_poll_suppresses_connect(self):
        self.linux_claim()
        self.assertEqual(self.call(0xA04B30D4, stop=0xA03BC320), 10000)
        self.assertEqual(self.messages, [])

    def test_claim_during_poll_still_posts_connect(self):
        # Preempt just after the RTOS owner check, before callback or queue entry.
        self.call(0xA04B30D4, stop=0xA04B3150)
        self.assertEqual(self.messages, [])
        context = self.cpu.context_save()
        self.linux_claim()
        self.cpu.context_restore(context)
        self.assertEqual(self.run_to(0xA04B3150, 0xA03BC320), 100)
        self.assertIn(0xA0638500, self.logs)  # second read sees AmbaLink
        self.assertEqual(self.messages, [(CONNECT, 0, 0)])
        self.connect(self.messages.pop())
        self.assertEqual(self.starts, 1)

    def test_normal_duplicate_skips_msc_but_forced_event_retries(self):
        self.connect((CONNECT, 0, 0))
        self.connect((CONNECT, 0, 0))
        self.assertEqual(self.logs.count(0xA0638638), 1)  # ClassHook entry
        self.connect((CONNECT, 1, 0))
        self.assertEqual(self.logs.count(0xA0638638), 2)
        self.assertIn(0xA06386C8, self.logs)
        self.assertEqual(self.starts, 1)

    def test_serial_preference_before_connect_skips_msc(self):
        # Model only the preference byte. No settings save or console startup.
        self.cpu.mem_write(SETTINGS + 0xB9, b"\x01")
        for param in (0, 1):
            self.connect((CONNECT, param, 0))
        self.assertEqual(self.logs.count(0xA0561DEC), 2)  # LINUX SERIAL
        self.assertEqual(self.starts, 0)
        self.assertEqual(self.call(0xA03CD260, 4), 0)

    def test_late_serial_preference_does_not_release_msc(self):
        self.connect((CONNECT, 0, 0))
        self.cpu.mem_write(SETTINGS + 0xB9, b"\x01")
        self.connect((CONNECT, 1, 0))
        self.assertIn(0xA0561DEC, self.logs)
        self.assertEqual(self.read(USB_FLAGS) & 4, 4)

    def test_deferred_connect_survives_claim(self):
        self.cpu.mem_write(APP + 24, b"\x02")
        self.connect((CONNECT, 0, 0))
        self.assertEqual(self.starts, 0)
        self.assertEqual(self.cpu.mem_read(APP + 418, 1), b"\x01")
        self.messages.clear()  # discard unrelated notifications
        self.assertEqual(self.usb_owner(1), 0)
        self.assertEqual(self.rpc, [INSERT])
        self.linux_claim()
        self.cpu.mem_write(APP + 24, b"\xff")  # storage now idle
        self.call(0xA0192004, stop=0xA01920C4)
        self.assertEqual(self.messages, [(CONNECT, 1, 0)])
        self.assertEqual(self.cpu.mem_read(APP + 7, 1), b"\0")
        self.connect(self.messages.pop())
        self.assertEqual(self.starts, 1)


class PreferenceBench(UsbBench):
    """Boot the app with a modeled settings sector and the stock VBUS callback."""

    def setUp(self):
        self.sector = self.rtos[DEFAULTS - RTOS:DEFAULTS - RTOS + 512]
        self.assertEqual(self.sector[SERIAL], 0)
        self.boot()

    def boot(self, *, fail_first_read=False, linux_first=False):
        self.reset_cpu()
        # Stock memcpy uses NEON when restoring defaults.
        self.cpu.reg_write(UC_ARM_REG_C1_C0_2, 0xF00000)
        self.cpu.reg_write(UC_ARM_REG_FPEXC, 0x40000000)
        self.io = []
        self.write_fails = False
        self.read_fails = fail_first_read
        self.app_events = []
        self.vbus_reads = []
        del self.stubs[0xA0497160]  # run the stock accessor, with modeled MMIO
        self.cpu.hook_add(UC_HOOK_MEM_READ, self.vbus_read,
                          begin=VBUS_MMIO, end=VBUS_MMIO)
        self.word(0xA078B604, PARTITIONS)
        self.cpu.mem_write(PARTITIONS + 9 * 64 + 0x28, b"\x10")  # FTL enabled
        self.word(0xA1A39C44, BUFFER)
        self.stubs.update({0xA049F890: 1, 0xA04A07E4: 0})  # partition ready
        self.stubs[0xA04AFD68] = 0  # class 1 backend teardown (startup is stubbed too)
        self.stubs[0xA049681C] = 0  # stable USB status between edges
        self.word(0xA1A355A4, BUFFER)  # empty optional board callbacks
        self.word(CURRENT_APP + 40, ON_MESSAGE)
        self.cpu.hook_add(UC_HOOK_MEM_READ, self.console_read,
                          begin=0xA055F300, end=0xA055F328)
        # Peripherals and unrelated startup services before VBUS registration.
        self.stubs.update(dict.fromkeys((
            0xA0197644, 0xA03BC458, 0xA01BBAB8, 0xA0225848, 0xA01CA6E0,
            0xA018623C, 0xA01845DC, 0xA01E50E8, 0xA0225C3C, 0xA01CA864,
            0xA0225868, 0xA018C918, 0xA0193F78, 0xA0193EC0, 0xA01987C4,
            0xA019A18C, 0xA01AD800, 0xA01AD65C, 0xA04805C8, 0xA011F594,
            0xA01AD7FC, 0xA02256D8, 0xA02256F8, 0xA02251D8, 0xA02251F8,
            0xA01E1698, 0xA019AE2C, 0xA02038A4, 0xA0204184, 0xA0225364,
            0xA018654C, 0xA0225384, 0xA0225688, 0xA0225690, 0xA01EC39C,
            0xA01ECF00, 0xA01EC500, 0xA02262F0, 0xA01EC684,
            0xA03BC49C, 0xA03BC4E8, 0xA04BBA08,  # init event flags and USB hardware
            0xA04B3C38, 0xA0197C14, 0xA0181ED0, 0xA01B29C0, 0xA01549FC,
        ), 0))
        self.stubs[0xA0193DA4] = 1  # no board-specific override of defaults
        if linux_first:
            self.linux_claim()
        self.call(0xA019D1E0, stop=0xA019D708)  # through registration of the MSC app
        self.assertEqual(self.read(0xA1055CD4), PREF)
        self.assertEqual(self.io[-1], "register")
        self.assertEqual(self.cpu.mem_read(APP + 0xB1, 1), b"\0")
        self.cpu.mem_write(APP + 24, b"\xff")  # later idle state at 0xa019d8c8

    def console_read(self, cpu, access, addr, size, value, data):
        self.fail(f"usb_console.sh literal read at {cpu.reg_read(UC_ARM_REG_PC):#x}")

    def vbus_read(self, cpu, access, addr, size, value, data):
        self.vbus_reads.append(self.read(addr))

    def hook(self, cpu, pc, size, data):
        reg = cpu.reg_read
        r0, r1 = reg(UC_ARM_REG_R0), reg(UC_ARM_REG_R1)
        if pc in (0xA049F9A8, 0xA04A006C):
            # Below both stock sector wrappers. Never access a physical device.
            self.assertEqual((r0, reg(UC_ARM_REG_R2), reg(UC_ARM_REG_R3)), (9, 0, 1))
            if pc == 0xA049F9A8:
                self.io.append("read")
                if not self.read_fails:
                    cpu.mem_write(r1, self.sector)
                self.stubs[pc] = -1 if self.read_fails else 0
                self.read_fails = False
            else:
                self.io.append("write")
                if not self.write_fails:
                    self.sector = bytes(cpu.mem_read(r1, 512))
                self.stubs[pc] = -1 if self.write_fails else 0
        elif pc == 0xA04B3C38:
            self.assertEqual(r0, 0xA06E5A00)
            self.io.append("register")
        elif pc == PRINT:
            self.logs.append(r0)
            self.stubs[pc] = 0
        elif pc == 0xA01881F4 and pc in self.stubs:
            self.word(r0, CURRENT_APP)
        elif pc == ON_MESSAGE:
            self.app_events.append(r0)
            self.stubs[pc] = 0
        elif pc == 0xA03C91D0:
            self.fail("unexpected Linux RPC")
        super().hook(cpu, pc, size, data)

    def serial(self, enabled):
        self.word(ARGV, ARGV + 16)
        self.cpu.mem_write(ARGV + 16, b"on\0" if enabled else b"off\0")
        self.assertEqual(self.call(0xA01A8F94, 1, ARGV, PRINT, stack=STACK - 0x10000), 0)
        self.assertEqual(self.logs[-1], 0xA0569574)  # "success", even on I/O error
        self.assertEqual(self.cpu.mem_read(PREF + SERIAL, 1), bytes([enabled]))

    def usb_con(self, *args):
        """Call stock usb_con with argument tokens (without the command name)."""
        cursor = ARGV + 4 * (len(args) + 1)
        for i, arg in enumerate(args):
            token = str(arg).encode("ascii") + b"\0"
            self.word(ARGV + 4 * i, cursor)
            self.cpu.mem_write(cursor, token)
            cursor += len(token)
        self.word(ARGV + 4 * len(args), 0)
        # Separate shell/task stacks. Callers must save/restore a paused task's registers.
        return self.call(USB_CON, len(args), ARGV, PRINT, stack=STACK - 0x10000)

    def poll_vbus(self, high, *, stop=VBUS_WAIT):
        """Set the modeled physical level and run until sleep (or an ARM PC).

        Does not dispatch messages. At the sleep entry, r0 is the delay in ticks.
        """
        self.word(VBUS_MMIO, int(high))
        return self.call(VBUS_POLL, stop=stop)

    def poll(self, high):
        self.assertEqual(self.poll_vbus(high), 100)
        self.assertEqual(self.messages, [(CONNECT if high else REMOVE_EVENT, 0, 0)])
        self.dispatch(self.messages.pop())
        self.assertEqual(self.messages, [(0xE8010201 if high else 0xE8010200, 0, 0)])
        self.messages.clear()

    def prepare_rec_app(self, state):
        # Use the stock registered OnMessage, app switch and usb_msc_start.
        # Model the current app, its readiness and its parent's active child.
        rec_id = self.read(0xA069B01C)
        self.assertEqual(self.read(REC_APP), rec_id)
        self.assertEqual(self.read(0xA069B008), self.read(MSC_APP))
        self.word(0xA104E594, rec_id)
        self.word(self.read(0xA1056250) + 0x10, rec_id)
        self.word(REC_APP + 0x14, state)
        self.call(0xA0113594, stop=0xA01135EC)  # install REC command table
        del self.stubs[0xA01881F4]
        self.stubs.update({
            0xA0113554: 0,  # previous app shutdown
            0xA048DD38: 1, 0xA02230DC: 0,  # no media info, storage service
            0xA020C7F8: 0, 0xA047F894: 0,  # post-start services
        })

    def check_rec_app(self, state):
        self.prepare_rec_app(state)
        self.call(0xA0192004, stop=0xA01920C4)


class Preferences(PreferenceBench):
    """19c: preserve only a model of the user-settings sector across resets."""

    def test_flag_is_loaded_before_registration_and_survives_restart(self):
        self.assertEqual(self.io, ["read", "register"])
        self.serial(True)
        self.assertEqual(self.io, ["read", "register", "write"])
        self.assertEqual(self.sector[SERIAL], 1)
        self.boot()
        self.assertEqual(self.io, ["read", "register"])
        self.poll(True)
        self.dispatch((CONFIGURE, 1, 0))
        self.poll(False)
        self.assertIn(0xA0561F70, self.logs)  # REMOVE [LINUX SERIAL]
        self.assertEqual(self.app_events, [])
        self.assertEqual(self.starts, 0)
        self.assertEqual(self.call(0xA03CD260, 4), 0)

    def test_failed_enable_changes_ram_but_next_boot_starts_msc(self):
        self.write_fails = True
        self.serial(True)
        self.assertEqual(self.io[-1], "write")
        self.assertEqual(self.sector[SERIAL], 0)
        self.poll(True)
        self.assertEqual(self.starts, 0)
        self.boot()
        self.poll(True)
        self.assertEqual(self.starts, 1)

    def test_failed_disable_leaves_next_boot_without_msc(self):
        self.serial(True)
        self.boot()
        self.write_fails = True
        self.serial(False)
        self.assertEqual(self.sector[SERIAL], 1)
        self.boot()
        self.poll(True)
        self.assertEqual(self.starts, 0)

    def test_ram_only_change_is_included_in_later_save(self):
        self.cpu.mem_write(PREF + SERIAL, b"\x01")
        self.assertEqual(self.call(0xA018C6D8), 0)
        self.assertEqual(self.sector[SERIAL], 1)

    def test_disable_with_cable_does_not_create_new_edge(self):
        self.serial(True)
        self.poll(True)
        self.serial(False)
        self.assertEqual(self.call(0xA04B30D4, stop=0xA03BC320), 100)
        self.assertEqual(self.messages, [])
        self.assertEqual(self.starts, 0)
        self.call(0xA0192004, stop=0xA01920C4)
        self.assertEqual(self.app_events, [0xF0010314])
        self.poll(False)
        self.poll(True)
        self.assertEqual(self.starts, 1)

    def test_deferred_check_with_ready_app_can_restart_msc(self):
        self.serial(True)
        self.poll(True)
        self.serial(False)
        self.check_rec_app(state=7)
        self.assertIn(0xA05337F0, self.logs)  # AMSG_CMD_USB_APP_START
        self.assertIn(0xA0559624, self.logs)  # usb_msc_start
        self.assertEqual(self.starts, 1)
        self.assertEqual(self.read(0xA104E594), self.read(MSC_APP))

    def test_deferred_check_with_busy_app_skips_switch(self):
        self.serial(True)
        self.poll(True)
        self.serial(False)
        self.check_rec_app(state=7 | 0x10)
        self.assertIn(0xA05337F0, self.logs)
        self.assertEqual(self.starts, 0)
        self.assertEqual(self.read(0xA104E594), self.read(REC_APP))

    def test_deferred_app_switch_can_start_msc_after_linux_claim(self):
        self.serial(True)
        self.poll(True)
        self.linux_claim()
        self.serial(False)
        self.check_rec_app(state=7)
        self.assertEqual(self.call(0xA03CD260, 4), 1)
        self.assertEqual(self.starts, 1)

    def test_deferred_check_with_serial_still_enabled_skips_switch(self):
        self.serial(True)
        self.poll(True)
        self.check_rec_app(state=7)
        self.assertNotIn(0xA05337F0, self.logs)
        self.assertEqual(self.starts, 0)

    def test_configure_sentinel_blocks_deferred_return(self):
        self.serial(True)
        self.poll(True)
        # Feed the registered configure callback the VBUS timeout sentinel.
        self.call(self.read(0xA06E5A00 + 16), 0xFFFF)
        self.assertEqual(self.messages, [(CONFIGURE, 0xFFFF, 0)])
        self.dispatch(self.messages.pop())
        self.assertEqual(self.cpu.mem_read(APP + 7, 1)[0] & 0x60, 0x60)
        self.assertIn(0xA06387D8, self.logs)  # ClassUnHook, despite serial flag
        self.serial(False)
        self.check_rec_app(state=7)
        self.assertEqual(self.starts, 0)

    def test_late_enable_can_skip_unhook_on_remove(self):
        self.poll(True)
        self.assertEqual(self.starts, 1)
        self.serial(True)
        self.poll(False)
        self.assertIn(0xA0561F70, self.logs)
        self.assertNotIn(0xA06387D8, self.logs)
        self.assertEqual(self.read(USB_FLAGS) & 4, 4)

    def test_successful_disable_restores_msc_after_reset(self):
        self.serial(True)
        self.boot()
        self.serial(False)
        self.boot()
        self.poll(True)
        self.assertEqual(self.starts, 1)

    def test_incompatible_version_rewrites_defaults(self):
        self.serial(True)
        self.sector = bytes([self.sector[0] ^ 1]) + self.sector[1:]
        self.boot()
        self.assertEqual(self.io, ["read", "write", "read", "register"])
        self.assertEqual(self.sector[SERIAL], 0)
        self.poll(True)
        self.assertEqual(self.starts, 1)

    def test_read_failure_attempts_default_write_before_vbus(self):
        self.serial(True)
        self.boot(fail_first_read=True)
        self.assertEqual(self.io, ["read", "write", "read", "register"])
        self.assertEqual(self.sector[SERIAL], 0)

    def test_setting_after_handler_read_cannot_cancel_msc(self):
        self.dispatch((CONNECT, 0, 0), stop=0xA01A02EC)
        context = self.cpu.context_save()
        self.serial(True)
        self.cpu.context_restore(context)
        self.run_to(0xA01A02EC, 0xA019DB34)
        self.assertEqual(self.starts, 1)


class SoftwareConnect(PreferenceBench):
    """19d: command, sampled VBUS, and the AppHandler REMOVE reset."""

    def tearDown(self):
        self.assertEqual(self.io, ["read", "register"])  # no settings write

    def test_command_parses_two_tokens_and_sets_override_bits(self):
        self.assertEqual(self.read(SOFTWARE_CONNECT), 0)
        for enable, connect, expected in ((1, 0, 1), (1, 1, 0x10001),
                                          (0, 1, 0x10000), (0, 0, 0),
                                          (-1, 2, 0x10001), ("bad", 1, 0x10000)):
            with self.subTest(enable=enable, connect=connect):
                self.assertEqual(self.usb_con(enable, connect), 0)
                self.assertEqual(self.read(SOFTWARE_CONNECT), expected)
        self.assertEqual(self.read(BOSS + 32), 0)  # command does not claim IRQ
        self.assertEqual(self.messages, [])
        self.assertEqual(self.vbus_reads, [])

    def test_missing_argument_preserves_override(self):
        self.assertEqual(self.usb_con(1, 1), 0)
        for args in ((), (0,)):
            with self.subTest(args=args):
                self.assertEqual(self.usb_con(*args), 0xFFFFFFFF)
                self.assertEqual(self.logs[-1], 0xA056A89C)  # usage
                self.assertEqual(self.read(SOFTWARE_CONNECT), 0x10001)

    def test_mutex_failure_is_logged_but_does_not_prevent_override(self):
        self.stubs.update({0xA03BC46C: 1, 0xA03BC498: 1})
        self.assertEqual(self.usb_con(1, 0), 0)
        self.assertIn(0xA0638218, self.logs)  # can't get Mutex
        self.assertEqual(self.read(SOFTWARE_CONNECT), 1)
        self.assertEqual(self.poll_vbus(True), 100)
        self.assertEqual(self.vbus_reads, [])
        self.assertEqual(self.messages, [])

    def test_forced_low_skips_high_mmio_until_explicit_release(self):
        self.assertEqual(self.usb_con(1, 0), 0)
        for high in (False, True, True):
            self.assertEqual(self.poll_vbus(high), 100)
        self.assertEqual(self.read(SOFTWARE_CONNECT), 1)
        self.assertEqual(self.vbus_reads, [])
        self.assertEqual(self.messages, [])
        self.assertEqual(self.starts, 0)

        self.assertEqual(self.usb_con(0, 0), 0)
        self.poll(True)
        self.assertEqual(self.vbus_reads, [1])
        self.assertEqual(self.starts, 1)

    def test_forced_high_posts_connect_and_ignores_physical_unplug(self):
        self.assertEqual(self.usb_con(1, 1), 0)
        self.assertEqual(self.poll_vbus(False), 100)
        self.assertEqual(self.messages, [(CONNECT, 0, 0)])
        self.connect(self.messages.pop())
        self.assertEqual(self.messages, [(0xE8010201, 0, 0)])
        self.messages.clear()
        for high in (True, False):
            self.assertEqual(self.poll_vbus(high), 100)
            self.assertEqual(self.messages, [])
        self.assertEqual(self.vbus_reads, [])
        self.assertEqual(self.starts, 1)

        self.assertEqual(self.usb_con(0, 1), 0)  # bit 16 alone does not force high
        self.assertEqual(self.read(SOFTWARE_CONNECT), 0x10000)
        self.poll(False)
        self.assertEqual(self.vbus_reads, [0])
        self.assertEqual(self.read(SOFTWARE_CONNECT), 0)

    def test_forced_high_cannot_bypass_existing_linux_irq_owner(self):
        self.linux_claim()
        self.assertEqual(self.usb_con(1, 1), 0)
        self.assertEqual(self.poll_vbus(False), 10000)
        self.assertEqual(self.read(SOFTWARE_CONNECT), 0x10001)
        self.assertEqual(self.vbus_reads, [])
        self.assertEqual(self.messages, [])

    def test_override_after_poll_snapshot_does_not_cancel_current_connect(self):
        # Stop after reading the override and releasing the modeled mutex.
        self.poll_vbus(True, stop=0xA04B3120)
        self.assertEqual(self.messages, [])
        self.assertEqual(self.vbus_reads, [])
        context = self.cpu.context_save()
        self.assertEqual(self.usb_con(1, 0), 0)
        self.cpu.context_restore(context)
        self.assertEqual(self.run_to(0xA04B3120, VBUS_WAIT), 100)
        self.assertEqual(self.read(SOFTWARE_CONNECT), 1)
        self.assertEqual(self.vbus_reads, [1])
        self.assertEqual(self.messages, [(CONNECT, 0, 0)])

    def test_handled_remove_resets_override_and_high_vbus_reconnects(self):
        self.poll(True)
        self.assertEqual(self.read(USB_FLAGS) & 4, 4)
        self.assertEqual(self.usb_con(1, 0), 0)
        self.assertEqual(self.poll_vbus(True), 100)
        self.assertEqual(self.vbus_reads, [1])  # forced REMOVE without physical unplug
        self.assertEqual(self.messages, [(REMOVE_EVENT, 0, 0)])
        self.assertEqual(self.read(SOFTWARE_CONNECT), 1)  # callback alone did not reset it

        self.dispatch(self.messages.pop(), stop=0xA019252C)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R0), 0)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R1), 0)
        self.run_to(0xA019252C, 0xA019DB34)
        self.assertEqual(self.read(SOFTWARE_CONNECT), 0)
        self.assertEqual(self.read(USB_FLAGS) & 4, 0)
        self.assertEqual(self.messages, [(0xE8010200, 0, 0)])
        self.messages.clear()

        self.poll(True)  # no operator or cable change
        self.assertEqual(self.vbus_reads, [1, 1])
        self.assertEqual(self.starts, 2)

    def test_remove_that_skips_app_teardown_does_not_reset_override(self):
        for case in ("no app connect bit", "serial preference", "APP state > 1"):
            with self.subTest(case=case):
                self.boot()
                if case == "no app connect bit":
                    self.assertEqual(self.poll_vbus(True), 100)
                    self.assertEqual(self.messages.pop(), (CONNECT, 0, 0))
                else:
                    self.poll(True)
                    if case == "serial preference":
                        self.cpu.mem_write(PREF + SERIAL, b"\x01")  # no save
                    else:
                        self.word(APP + 8, 2)
                self.assertEqual(self.usb_con(1, 0), 0)
                self.poll_vbus(True)
                self.assertEqual(self.messages, [(REMOVE_EVENT, 0, 0)])
                self.dispatch(self.messages.pop())
                self.assertEqual(self.messages, [(0xE8010200, 0, 0)])
                self.messages.clear()
                self.assertNotIn(0xA06387D8, self.logs)  # no ClassUnHook
                self.assertEqual(self.read(SOFTWARE_CONNECT), 1)
                self.assertEqual(self.poll_vbus(True), 100)
                self.assertEqual(self.vbus_reads, [1])
                self.assertEqual(self.messages, [])

    def test_override_is_not_restored_after_modeled_boot(self):
        self.assertEqual(self.usb_con(1, 0), 0)
        self.assertEqual(self.read(SOFTWARE_CONNECT), 1)
        self.assertEqual(self.io, ["read", "register"])
        self.boot()
        self.assertEqual(self.read(SOFTWARE_CONNECT), 0)
        self.poll(True)
        self.assertEqual(self.vbus_reads, [1])
        self.assertEqual(self.starts, 1)


class PendingUsb(PreferenceBench):
    """19d: queue order, application state and IRQ ownership are independent."""

    def tearDown(self):
        self.assertEqual(self.io, ["read", "register"])

    def test_initial_usb_setup_reclaims_irq_but_repeated_call_does_not(self):
        self.boot(linux_first=True)
        self.assertEqual(self.call(0xA03CD260, 4), 0)
        self.assertEqual(self.read(0xA06E59FC), 0)  # initial setup complete
        self.poll(True)
        self.assertEqual(self.starts, 1)
        self.linux_claim()
        self.assertEqual(self.call(0xA022F07C), 1)
        self.assertEqual(self.call(0xA03CD260, 4), 1)

    def test_queued_connect_survives_forced_low_and_linux_claim(self):
        self.poll_vbus(True)
        self.assertEqual(self.messages, [(CONNECT, 0, 0)])
        self.assertEqual(self.usb_con(1, 0), 0)
        self.linux_claim()
        self.connect(self.messages.pop())
        self.assertEqual(self.starts, 1)
        self.assertEqual(self.read(SOFTWARE_CONNECT), 1)
        self.assertEqual(self.call(0xA03CD260, 4), 1)

    def test_releasing_override_alone_does_not_restore_msc_after_claim(self):
        self.assertEqual(self.usb_con(1, 0), 0)
        self.assertEqual(self.poll_vbus(True), 100)
        self.linux_claim()
        self.assertEqual(self.usb_con(0, 0), 0)
        self.assertEqual(self.poll_vbus(True), 10000)
        self.assertEqual(self.vbus_reads, [1])
        self.assertEqual(self.messages, [])
        self.assertEqual(self.starts, 0)
        # Positive control only: supply the missing IRQ handback explicitly.
        # This is not a call observed in the stock unload path.
        self.call(0x40020D4C, 4, 0, 1, stack=KSTACK)
        self.assertEqual(self.call(0xA03CD260, 4), 0)
        self.poll(True)
        self.assertEqual(self.starts, 1)

    def queue_remove_while_busy(self):
        self.cpu.mem_write(APP + 24, b"\x02")
        self.poll(True)
        self.assertEqual(self.starts, 0)
        self.assertEqual(self.cpu.mem_read(APP + 418, 1), b"\x01")
        self.assertEqual(self.usb_con(1, 0), 0)
        self.poll_vbus(True)
        self.assertEqual(self.messages, [(REMOVE_EVENT, 0, 0)])
        self.cpu.mem_write(APP + 24, b"\xff")

    def test_remove_before_deferred_check_cancels_pending_slot(self):
        self.queue_remove_while_busy()
        self.dispatch(self.messages.pop())
        self.assertEqual(self.cpu.mem_read(APP + 418, 1), b"\0")
        self.assertEqual(self.read(SOFTWARE_CONNECT), 0)
        self.call(0xA0192004, stop=0xA01920C4)
        self.assertEqual(self.messages, [(0xE8010200, 0, 0)])
        self.assertEqual(self.starts, 0)

    def test_deferred_check_before_remove_queues_forced_connect_behind_it(self):
        # Both stock checks post Param1=1 and clear APP's connected bit.
        for start, stop in ((0xA0192004, 0xA01920C4), (0xA0191C34, 0xA0191CF4)):
            with self.subTest(check=hex(start)):
                self.boot()
                self.queue_remove_while_busy()
                self.call(start, stop=stop)
                self.assertEqual(self.messages, [(REMOVE_EVENT, 0, 0), (CONNECT, 1, 0)])
                self.assertEqual(self.cpu.mem_read(APP + 7, 1)[0] & 0x20, 0)
                self.dispatch(self.messages.pop(0))
                self.assertNotIn(0xA06387D8, self.logs)  # REMOVE skipped ClassUnHook
                self.assertEqual(self.read(SOFTWARE_CONNECT), 1)
                self.linux_claim()
                self.connect(self.messages.pop(0))
                self.assertEqual(self.starts, 1)
                self.assertEqual(self.call(0xA03CD260, 4), 1)
                self.assertEqual(self.io, ["read", "register"])

    def test_class_clear_failure_still_signals_release_and_clears_registration(self):
        self.poll(True)
        self.assertEqual(self.read(USB_FLAGS) & 4, 4)
        self.word(0xA142F61C, BUFFER + 0x800)  # model an allocated device buffer
        self.stubs[0xA03BC714] = 0  # free
        self.stubs[0xA04AFD68] = 1  # USBX class clear error
        self.assertEqual(self.usb_con(1, 0), 0)
        self.poll_vbus(True)
        self.assertEqual(self.messages, [(REMOVE_EVENT, 0, 0)])
        self.dispatch(self.messages.pop(), stop=0xA022F050)  # DeviceSystemRelease
        self.assertEqual(self.read(0xA142F61C), 0)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R0), 0xA142F620)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_R1), 1)
        self.run_to(0xA022F050, 0xA019DB34)
        self.assertIn(0xA0639ACC, self.logs)  # Failed to clear USBX device class
        self.assertIn(0xA0637FAC, self.logs)  # MSC class reset
        self.assertEqual(self.read(USB_FLAGS) & 4, 0)
        self.assertEqual(self.read(SOFTWARE_CONNECT), 0)

    def queue_configure(self):
        # Enter the device event branch with an accepted configuration.
        # Hardware status, the USBX operation and interrupt timing are modeled.
        self.stubs.update({0xA049681C: 1, 0xA04AFF90: 0})
        self.cpu.reg_write(UC_ARM_REG_R6, BUFFER + 0x800)
        self.word(BUFFER + 0x804, 1)
        self.call(0xA04B9414, stop=0xA04B9178)
        self.stubs[0xA049681C] = 0
        self.assertEqual(self.messages[-1], (CONFIGURE, 1, 0))

    def test_configure_behind_remove_can_restart_msc_without_another_edge(self):
        for state, expected in ((7, 2), (0x17, 1)):
            with self.subTest(rec_state=state):
                self.boot()
                self.poll(True)
                self.assertEqual(self.usb_con(1, 0), 0)
                self.poll_vbus(True)
                self.queue_configure()
                self.assertEqual(self.messages, [(REMOVE_EVENT, 0, 0), (CONFIGURE, 1, 0)])
                self.dispatch(self.messages.pop(0))
                self.assertEqual(self.read(USB_FLAGS) & 4, 0)
                self.assertEqual(self.read(SOFTWARE_CONNECT), 0)
                self.assertEqual(self.usb_con(1, 0), 0)
                self.linux_claim()
                self.prepare_rec_app(state)
                self.dispatch(self.messages.pop(0))
                self.assertIn(0xA05337F0, self.logs)  # AMSG_CMD_USB_APP_START
                self.assertEqual(self.starts, expected)
                self.assertEqual(self.read(USB_FLAGS) & 4, 4 if state == 7 else 0)
                self.assertEqual(self.call(0xA03CD260, 4), 1)
                self.assertEqual(self.vbus_reads, [1])
                self.assertEqual(self.io, ["read", "register"])

    def test_deferred_app_switch_before_remove_does_not_need_another_class_hook(self):
        self.poll(True)
        self.queue_configure()
        self.dispatch(self.messages.pop())  # model receipt without switching apps yet
        self.assertEqual(self.app_events, [0xF0010314])
        self.assertEqual(self.usb_con(1, 0), 0)
        self.poll_vbus(True)
        self.assertEqual(self.messages, [(REMOVE_EVENT, 0, 0)])
        self.linux_claim()
        self.check_rec_app(state=7)
        self.assertIn(0xA0559624, self.logs)  # usb_msc_start
        self.assertEqual(self.read(0xA104E594), self.read(MSC_APP))
        self.assertEqual(self.starts, 1)  # still registered from CONNECT
        self.assertEqual(self.call(0xA03CD260, 4), 1)


class MediaStatus(PreferenceBench):
    """19d follow-up: distinguish an ejected LUN from a stopped MSC class."""

    STORE, EP_IN, CBW, CSW, READY = range(BUFFER + 0x100, BUFFER + 0xA00, 0x200)

    def setUp(self):
        super().setUp()
        self.poll(True)
        self.assertEqual(self.read(USB_FLAGS) & 4, 4)
        self.word(self.EP_IN + 0x50, self.CSW)
        self.word(self.STORE + 0x30, self.READY)
        self.stubs[0xA04B13AC] = 0  # endpoint transfer
        self.ready_calls = 0
        self.medium_error = 0

    def hook(self, cpu, pc, size, data):
        if pc == self.READY:
            self.ready_calls += 1
            self.word(cpu.reg_read(UC_ARM_REG_R3), self.medium_error)
            self.stubs[pc] = int(bool(self.medium_error))
        super().hook(cpu, pc, size, data)

    def command(self, opcode, action=0, *, status=0):
        # Enter the stock MSC switch after receiving a valid CBW for LUN 0.
        # Only the six-byte CDB, tag and endpoints are needed from this point.
        tag = 0x12340000 | (opcode << 8) | action
        self.word(self.STORE + 0x20, tag)
        self.cpu.mem_write(self.CBW + 15, bytes((opcode, 0, 0, 0, action, 0)))
        self.cpu.mem_write(self.CSW, b"\xff" * 13)
        for reg, value in ((UC_ARM_REG_R4, BUFFER), (UC_ARM_REG_R5, self.EP_IN + 128),
                           (UC_ARM_REG_R6, 0), (UC_ARM_REG_R7, self.EP_IN),
                           (UC_ARM_REG_R8, self.CBW), (UC_ARM_REG_R10, self.STORE)):
            self.cpu.reg_write(reg, value)
        self.call(0xA04BF3AC, stop=0xA04BF1E8)
        expected = struct.pack("<4sIIB", b"USBS", tag, 0, status)
        self.assertEqual(self.cpu.mem_read(self.CSW, 13), expected)
        self.assertEqual(self.read(USB_FLAGS) & 4, 4)
        self.assertEqual(self.messages, [])
        self.assertEqual(self.io, ["read", "register"])

    def test_eject_and_load_change_readiness_without_class_teardown(self):
        self.command(0)  # TEST UNIT READY
        self.assertEqual(self.ready_calls, 1)
        self.command(0x1B, 2)  # START STOP UNIT: LoEj=1, Start=0
        self.command(0, status=1)
        self.assertEqual(self.cpu.mem_read(self.STORE + 0x24, 3), b"\x02\x3a\0")
        self.assertEqual(self.ready_calls, 1)
        self.command(0x1B, 3)  # load
        self.command(0)
        self.assertEqual(self.ready_calls, 2)
        self.assertEqual(self.starts, 1)
        self.assertNotIn(0xA06387D8, self.logs)

    def test_load_ack_does_not_confirm_backing_medium_ready(self):
        self.command(0x1B, 2)
        self.command(0x1B, 2)
        self.command(0x1B, 1)  # Start without LoEj does not load the medium
        self.command(0, status=1)
        self.assertEqual(self.ready_calls, 0)
        self.medium_error = 0x010402  # modeled NOT READY, becoming ready
        self.command(0x1B, 3)
        self.assertEqual(self.ready_calls, 0)
        self.command(0, status=1)
        self.assertEqual(self.cpu.mem_read(self.STORE + 0x24, 3), b"\x02\x04\x01")
        self.medium_error = 0
        self.command(0)
        self.assertEqual(self.ready_calls, 2)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test-usb-handoff.py base-parts [-v]")
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
