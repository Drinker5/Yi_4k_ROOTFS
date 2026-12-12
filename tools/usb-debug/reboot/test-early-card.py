"""YI 4K 19e: run storage detection and preference import on synthetic RAM only."""
from importlib import import_module
import struct
import sys
import unittest

usb = import_module("test-usb-handoff")
FS, WORK = 0xA1B20000, 0xA1B30000  # above the bench's stack and event buffers
UPLOAD, DOWNLOAD = b"c:\\system.pref.upload", b"c:\\system.pref.download"
IDLE = (0x38010002, 2, 0)


class EarlyCard(usb.PreferenceBench):
    def setUp(self):
        self.payload = None
        self.download = self.fail_open = False
        self.status = "ready"
        self.actions = []
        # A synthetic sector with a valid version and no personal settings.
        self.sector = self.rtos[usb.DEFAULTS - usb.RTOS:usb.DEFAULTS - usb.RTOS + 2] + bytes(510)
        self.boot()

    def boot(self):
        super().boot()
        self.stubs.update({
            0xA032E0D0: 0, 0xA03BC714: 0,  # close, free
            0xA02231E0: 0, 0xA0222DE8: 2, 0xA02231B8: 0, 0xA0223744: 0,
            0xA02237CC: -1, 0xA0223274: 3, 0xA022328C: 2, 0xA04899EC: 2,
            0xA0193280: 0, 0xA01B0AB0: 0, 0xA01B0F6C: 0, 0xA019CE8C: 0,
            0xA01972CC: 0, 0xA019B1F4: 0,
        })

    def run_to(self, start, stop):
        # The stock text parser initializes a 0x22000 byte descriptor buffer.
        self.cpu.emu_start(start, stop, count=16000000)
        self.assertEqual(self.cpu.reg_read(usb.UC_ARM_REG_PC), stop, "instruction budget exceeded")
        return self.cpu.reg_read(usb.UC_ARM_REG_R0)

    def hook(self, cpu, pc, size, data):
        reg = cpu.reg_read
        r0, r1 = reg(usb.UC_ARM_REG_R0), reg(usb.UC_ARM_REG_R1)
        if pc == 0xA029BC84:
            self.assertEqual(r0, 2)
            self.word(r1, int(self.status != "absent"))
            self.word(r1 + 4, int(self.status != "not-mountable"))
            self.word(r1 + 0x50, 0xFFFFFFFF if self.status == "not-ready" else 0)
            self.stubs[pc] = -1 if self.status == "stat-fails" else 0
        elif pc == 0xA029A7D8:
            self.word(r1, {0x22000: WORK, 0x8000: FS, 0x800: FS + 0x8000}[reg(usb.UC_ARM_REG_R3)])
            self.word(reg(usb.UC_ARM_REG_R2), 1)
            self.stubs[pc] = 0
        elif pc in (0xA032E194, 0xA032E0C8):
            name = bytes(cpu.mem_read(r0, 40)).split(b"\0", 1)[0]
            self.assertIn(name, (UPLOAD, DOWNLOAD))
            if pc == 0xA032E0C8:
                self.assertEqual((name, cpu.mem_read(r1, 3)), (UPLOAD, b"rb\0"))
                self.stubs[pc] = int(not self.fail_open)
            elif name == UPLOAD and self.payload is not None:
                self.word(r1 + 8, len(self.payload))
                self.stubs[pc] = 0
            else:
                self.stubs[pc] = 0 if name == DOWNLOAD and self.download else -1
        elif pc == 0xA032E0D4:
            self.assertEqual((r1, reg(usb.UC_ARM_REG_R2), reg(usb.UC_ARM_REG_R3)),
                             (1, len(self.payload), 1))
            cpu.mem_write(r0, self.payload)
            self.stubs[pc] = len(self.payload)
        elif pc in (0xA018F5C0, 0xA0222ED4):
            self.actions.append("export" if pc == 0xA018F5C0 else "reboot")
            self.stubs[pc] = 0
        super().hook(cpu, pc, size, data)

    def test_primary_slot(self):
        for status in ("absent", "stat-fails", "not-mountable", "not-ready", "ready"):
            with self.subTest(status=status):
                self.status = status
                self.messages.clear()
                self.call(0xA0223884, 0)
                self.assertEqual(self.messages, [(0xE8030201, 2, 1)] if status == "ready" else [])

    def test_usb_fields_in_descriptor_table(self):
        count = self.call(0xA018CA78, FS, WORK, 0x400)
        self.assertEqual(count, 135)
        fields = []
        for i in range(count):
            name, offset, length = struct.unpack("<128sII", self.cpu.mem_read(WORK + 136 * i, 136))
            if any(offset <= key < offset + length for key in (0x77, usb.SERIAL, 0x137)):
                fields.append((name.split(b"\0", 1)[0], offset, length))
        self.assertEqual(fields, [(b"CustomPref.linux_usb_serial", usb.SERIAL, 1)])

    def select_serial(self, enabled=True):
        self.payload = (f"SystemPref.SystemVersion=0x{self.sector[:2].hex()}\n"
                        f"CustomPref.linux_usb_serial=0x{int(enabled):02x}\n").encode("ascii")

    def serial_byte(self):
        return self.cpu.mem_read(usb.PREF + usb.SERIAL, 1)[0]

    def test_absent_or_unreadable_upload(self):
        self.call(0xA0197CF4)
        self.assertEqual(self.io, ["read", "register"])
        self.select_serial()
        self.fail_open = True
        self.call(0xA0197CF4)
        self.assertEqual(self.io, ["read", "register"])
        self.assertEqual(self.actions, [])
        self.assertEqual(self.serial_byte(), 0)

    def test_equal_fields_preserve_omitted_bytes_until_import_changes(self):
        # Undo startup normalization so all fields in the import table match.
        self.cpu.mem_write(usb.PREF, self.sector)
        self.cpu.mem_write(usb.PREF + 0x77, b"\x03")
        self.cpu.mem_write(usb.PREF + 0x137, b"\x02")
        self.select_serial(False)
        self.call(0xA0197CF4)
        self.assertEqual(self.io, ["read", "register"])
        self.assertEqual(self.cpu.mem_read(usb.PREF + 0x77, 1), b"\x03")
        self.select_serial()
        self.call(0xA0197CF4)
        self.assertEqual(self.io, ["read", "register", "write"])
        self.assertEqual(self.actions, ["reboot"])
        self.assertEqual((self.sector[0x77], self.sector[0x137], self.sector[usb.SERIAL]), (0, 0, 1))
        self.boot()
        self.assertEqual(self.serial_byte(), 1)

    def test_partial_upload_can_request_reboot_again_after_startup(self):
        self.select_serial()
        for attempt in range(2):
            if attempt:
                self.boot()
                self.assertEqual(self.serial_byte(), 1)
            self.assertEqual(self.cpu.mem_read(usb.PREF + 0xB, 3), b"\x01\x00\x01")
            self.call(0xA0197CF4)
            self.assertEqual(self.io, ["read", "register", "write"])
            self.assertEqual(self.actions, ["reboot"] * (attempt + 1))
            self.assertEqual(self.sector[0xB:0xE], bytes(3))

    def test_export_only_and_after_import(self):
        self.download = True
        self.call(0xA0197CF4)
        self.assertEqual(self.actions, ["export"])
        self.assertEqual(self.io, ["read", "register"])
        self.select_serial()
        self.call(0xA0197CF4)
        self.assertEqual(self.actions, ["export", "export", "reboot"])
        self.assertEqual(self.sector[usb.SERIAL], 1)

    def test_failed_write_changes_only_ram(self):
        self.select_serial()
        self.write_fails = True
        self.call(0xA0197CF4)
        self.assertEqual(self.io, ["read", "register", "write"])
        self.assertEqual(self.actions, [])
        self.assertEqual(self.serial_byte(), 1)
        self.boot()
        self.assertEqual(self.serial_byte(), 0)

    def test_skipped_write_still_requests_reboot(self):
        self.select_serial()
        self.cpu.mem_write(usb.APP + 0xB1, b"\x01")
        self.call(0xA0197CF4)
        self.assertEqual(self.io, ["read", "register"])
        self.assertEqual(self.actions, ["reboot"])
        self.assertEqual(self.serial_byte(), 1)
        self.boot()
        self.assertEqual(self.serial_byte(), 0)

    def import_on_idle(self):
        self.select_serial()
        self.cpu.mem_write(usb.APP + 24, b"\x02")
        self.dispatch(IDLE)
        self.assertEqual(self.actions, ["reboot"])  # request intercepted in RAM
        self.assertEqual(self.serial_byte(), 1)
        self.assertEqual(self.call(0xA03CD260, 4), 0)

    def test_import_does_not_remove_existing_msc(self):
        self.poll_vbus(True)
        self.connect(self.messages.pop())
        self.assertEqual(self.starts, 1)
        self.import_on_idle()
        self.assertEqual(self.read(usb.USB_FLAGS) & 4, 4)

    def test_import_before_dispatch_skips_msc_even_with_connect_pending(self):
        self.poll_vbus(True)
        self.import_on_idle()
        self.connect(self.messages.pop())
        self.assertEqual(self.starts, 0)
        self.boot()
        self.poll_vbus(True)
        self.connect(self.messages.pop())
        self.assertEqual(self.starts, 0)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test-early-card.py base-parts [-v]")
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
