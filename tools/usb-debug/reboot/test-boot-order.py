"""Exercise stock YI 4K RTOS USB and card event paths offline (Unicorn 2.1.4)."""
import hashlib
from pathlib import Path
import struct
import sys
import unittest

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM
from unicorn.arm_const import (
    UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_R0, UC_ARM_REG_R1,
    UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R11,
)


BASE = 0xA0100000
STACK = 0xA1B00000
BOSS, SETTINGS, APP, ON_MESSAGE = (STACK + n for n in (0x1000, 0x2000, 0x3000, 0x4000))
STATUS = 0xA1055CD8
USB_CONNECT = (0xE1000001, 0, 0)
STORAGE_IDLE = (0x38010002, 2, 0)
SHA256 = "c1cde4bcd290bdfac9f48ad5eb04f20bc3d208dd1e041ac1376b255dcf846141"


class BootOrder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = Path(sys.argv[1]).read_bytes()
        if hashlib.sha256(cls.image).hexdigest() != SHA256:
            raise ValueError("expected psolyca v1.10.52 _part_lrtos.a9s")

    def setUp(self):
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.cpu.mem_map(BASE, 0x1B00000)
        self.cpu.mem_write(BASE, self.image)
        self.cpu.hook_add(UC_HOOK_CODE, self.hook)
        self.messages = []
        self.events = []
        self.flags = 0
        self.vbus = 1
        self.word(0xA0789610, BOSS)
        self.word(0xA1055CD4, SETTINGS)
        self.cpu.mem_write(STATUS + 24, b"\xff")  # no busy slot, as at 0xa019d8c8
        self.word(0xA1A49654 + 12, 100)  # stock sampling interval
        self.word(0xA1A4964C, 0xA06E5A00)  # registered VBUS callbacks
        self.word(APP, 1)
        self.word(0xA069B01C, 1)  # current app matches REC_CONNECTED_CAM
        self.word(APP + 40, ON_MESSAGE)
        # Model successful services outside the decision paths under test.
        self.stubs = {
            0xA02A70EC: 0, 0xA04B2054: 0,  # logging
            0xA03BC46C: 0, 0xA03BC498: 0, 0xA03BC39C: 0, 0xA03BC3CC: 0,  # locks
            0xA022EE88: 0, 0xA04964B0: 0, 0xA0496560: 0,  # USB system, ISR, PHY
            0xA0188264: 0, 0xA01096B4: 0, 0xA01881F4: 0,  # idle app
            0xA04B2BD8: 0, 0xA04B4948: 0, 0xA04B499C: 0, 0xA017575C: 0,
            0xA022F168: 0,  # device info
            0xA02231E0: 0, 0xA0222DE8: 2, 0xA02231B8: 0, 0xA0223744: 0,
            0xA02237CC: -1, 0xA0223274: 3, 0xA022328C: 2,  # primary SD, no pending slot
            0xA04899EC: 2, 0xA0193280: 0, ON_MESSAGE: 0, 0xA0197CF4: 0,
            0xA01B0AB0: 0, 0xA01B0F6C: 0, 0xA019CE8C: 0, 0xA01972CC: 0,
            0xA019B1F4: 0,
        }

    def word(self, address, value):
        self.cpu.mem_write(address, struct.pack("<I", value))

    def hook(self, cpu, pc, size, data):
        read = cpu.reg_read
        result = 0
        if pc == 0xA0497160:
            result = self.vbus
        elif pc == 0xA01E5DA4:  # capture the message before queue delivery
            self.messages.append(struct.unpack("<3I", cpu.mem_read(read(UC_ARM_REG_R0), 12)))
        elif pc == 0xA04B35B0:  # AmbaUSB_System_ClassHook
            self.assertEqual(cpu.mem_read(read(UC_ARM_REG_R0), 1), b"\x01")
            self.events.append("MSC hook")
        elif pc == 0xA03BC4E8:  # signal the AmbaShell task
            self.assertEqual(read(UC_ARM_REG_R0), 0xA1446558)
            self.flags |= read(UC_ARM_REG_R1)
            self.events.append("shell signal")
        elif pc == 0xA03BC4AC:
            self.assertEqual(read(UC_ARM_REG_R0), 0xA1446558)
            self.assertTrue(self.flags & read(UC_ARM_REG_R1))
            self.word(read(UC_ARM_REG_R3), self.flags)
        elif pc in self.stubs:
            result = self.stubs[pc]
        else:
            return
        cpu.reg_write(UC_ARM_REG_R0, result)
        cpu.reg_write(UC_ARM_REG_PC, read(UC_ARM_REG_LR))

    def run_to(self, start, stop):
        self.cpu.reg_write(UC_ARM_REG_SP, STACK)
        self.cpu.emu_start(start, stop, count=2000)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC), stop, "instruction budget exceeded")

    def owner(self, linux):
        # AmbaBoss_GetIrqOwner(4) executes from the image, including its mask lookup.
        self.word(BOSS + 32, (1 << 4) if linux else 0)

    def sample(self):
        self.run_to(0xA04B30D4, 0xA03BC320)  # one pass, stop at sleep
        return self.cpu.reg_read(UC_ARM_REG_R0)

    def dispatch(self, message):
        # AppHandler_Entry after queue and screen filters. Normal recording app, idle.
        code, first, second = message
        for reg, value in ((UC_ARM_REG_R4, STATUS), (UC_ARM_REG_R5, first),
                           (UC_ARM_REG_R7, 0xA1055CD4), (UC_ARM_REG_R8, second),
                           (UC_ARM_REG_R11, 0xE8030202)):
            self.cpu.reg_write(reg, value)
        for offset, value in ((8, 0xA069B014), (12, 0xA06F307C), (36, 0xA069B01C),
                              (56, 0xA069B068), (84, APP), (88, code)):
            self.word(STACK + offset, value)
        self.run_to(0xA019DA68, 0xA019DB34)

    def test_attached_before_card_ready(self):
        self.owner(False)
        self.assertEqual(self.sample(), 100)
        self.assertEqual(self.messages, [USB_CONNECT])
        self.dispatch(self.messages.pop())
        self.assertEqual(self.events, ["MSC hook"])
        self.assertEqual(self.flags, 0)

    def test_linux_already_owns_irq(self):
        self.owner(True)
        self.assertEqual(self.sample(), 10000)
        self.assertEqual(self.messages, [])

    def test_linux_boot_done_is_not_irq_ownership(self):
        self.cpu.reg_write(UC_ARM_REG_R1, 0x10000001)  # SendToRTOS boot_done
        self.cpu.reg_write(UC_ARM_REG_R2, 0)
        self.run_to(0xA023C164, 0xA023C208)
        self.assertEqual(self.messages.pop(), (0xD8FF0001, 0, 0))
        self.assertEqual(self.cpu.mem_read(0xA143AF91, 1), b"\x01")
        # Before the app consumes BOSS_BOOTED, the VBUS task can run independently.
        self.sample()
        self.assertEqual(self.messages, [USB_CONNECT])

    def test_owner_change_after_enqueue(self):
        self.owner(False)
        self.sample()
        self.owner(True)
        self.dispatch(self.messages.pop())
        self.assertEqual(self.events, ["MSC hook"])

    def test_busy_slot_defers_msc(self):
        self.cpu.mem_write(STATUS + 24, b"\x02")
        self.dispatch(USB_CONNECT)
        self.assertEqual(self.events, [])
        self.assertEqual(self.cpu.mem_read(STATUS + 418, 1), b"\x01")
        self.dispatch(STORAGE_IDLE)
        self.assertEqual(self.events, ["shell signal"])
        # Schedule the deferred-event check before giving AmbaShell any CPU.
        self.run_to(0xA0192004, 0xA01920C4)
        self.assertEqual(self.messages[-1], (USB_CONNECT[0], 1, 0))
        self.dispatch(self.messages.pop())
        self.assertEqual(self.events, ["shell signal", "MSC hook"])

    def test_card_ready_before_cable(self):
        self.vbus = 0
        self.sample()
        self.assertEqual(self.messages, [])
        self.cpu.mem_write(STATUS + 24, b"\x02")
        self.dispatch(STORAGE_IDLE)
        self.assertEqual(self.flags, 2)
        self.run_to(0xA029D4D8, 0xA032E0C8)  # before opening any script
        self.assertEqual(self.cpu.mem_read(self.cpu.reg_read(UC_ARM_REG_R0), 16),
                         b"c:\\autoexec.ash\0")
        self.vbus = 1
        self.sample()
        self.dispatch(self.messages.pop())
        self.assertEqual(self.events, ["shell signal", "MSC hook"])

    def test_other_slot_does_not_signal_shell(self):
        self.cpu.mem_write(STATUS + 24, b"\x01")
        self.dispatch(STORAGE_IDLE)
        self.assertEqual(self.flags, 0)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test-boot-order.py _part_lrtos.a9s [-v]")
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
