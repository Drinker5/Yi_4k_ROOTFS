"""19zh/19z: what do boot_id, RTOS boot reason and last power-off RTC identify?"""
from importlib import import_module
import struct
import sys
import unittest

usb = import_module("test-usb-handoff")
BOOT_ID, UUID = 0x4056D330, 0x4056D354
UUID_HANDLER, UUID_CACHE = 0x40266C08, 0x405A20D4
BOOT_REASON = 0xA019A5EC
SET_LAST_POWER_OFF_RTC = 0xA0297ED0


class Evidence(usb.UsbBench):
    def setUp(self):
        super().setUp()
        self.samples = 0
        self.boot_info = bytes(2048)
        self.write_requests = []
        self.cpu.reg_write(usb.UC_ARM_REG_C1_C0_2, 0xF00000)
        self.cpu.reg_write(usb.UC_ARM_REG_FPEXC, 0x40000000)
        for table, name, addr in ((BOOT_ID, b"boot_id\0", UUID_CACHE), (UUID, b"uuid\0", 0)):
            self.assertEqual(self.cpu.mem_read(self.read(table), len(name)), name)
            self.assertEqual(self.read(table + 4), addr)
            self.assertEqual(self.read(table + 20), UUID_HANDLER)

    def hook(self, cpu, pc, size, data):
        reg = cpu.reg_read
        if pc == 0x40266AC4:  # replace entropy extraction, not UUID formatting bits
            self.assertEqual(reg(usb.UC_ARM_REG_R2), 16)
            self.samples += 1
            cpu.mem_write(reg(usb.UC_ARM_REG_R1), bytes([self.samples]) * 16)
            self.stubs[pc] = 16
        elif pc == 0xA0485FB8:  # simulated NAND read
            self.assertEqual(reg(usb.UC_ARM_REG_R1), len(self.boot_info))
            self.assertEqual(reg(usb.UC_ARM_REG_R2), 8)
            cpu.mem_write(reg(usb.UC_ARM_REG_R0), self.boot_info)
            self.stubs[pc] = 0
        elif pc == 0xA0486284:  # capture the request in RAM instead of writing
            self.assertEqual(reg(usb.UC_ARM_REG_R1), len(self.boot_info))
            self.assertEqual(reg(usb.UC_ARM_REG_R2), 8)
            self.write_requests.append(bytes(cpu.mem_read(reg(usb.UC_ARM_REG_R0), 2048)))
            self.stubs[pc] = 0
        super().hook(cpu, pc, size, data)

    def read_uuid(self, table=BOOT_ID):
        # Stop just before formatting the selected 16 bytes with "%pU".
        self.call(UUID_HANDLER, table, 0, 0, stop=0x40266C88, stack=usb.KSTACK)
        self.assertEqual(self.cpu.mem_read(self.cpu.reg_read(usb.UC_ARM_REG_R1), 4), b"%pU\0")
        return bytes(self.cpu.mem_read(self.cpu.reg_read(usb.UC_ARM_REG_R2), 16))

    def test_restored_boot_id_cache_survives_another_read(self):
        first = self.read_uuid()
        self.assertEqual(first, self.read_uuid())
        self.assertEqual(self.samples, 1)
        self.reset_cpu()
        self.cpu.mem_write(UUID_CACHE, first)  # model only the restored cache
        self.assertEqual(self.read_uuid(), first)
        self.assertEqual(self.samples, 1)

    def test_boot_id_page_outside_arch_nosave_ranges(self):
        # Stock mapping table as shipped, not runtime page flags/bitmaps.
        for va, physical, excluded in ((UUID_CACHE, 0x3CFA20D4, 0),
                                       (0x4054C000, 0x3CF4C000, 1),
                                       (0xDC000000, 0x3C000000, 1)):
            self.assertEqual(self.call(0x4001D62C, va, stack=usb.KSTACK), physical)
            self.assertEqual(self.call(0x402F4E78, physical >> 12, stack=usb.KSTACK), excluded)

    def test_fresh_linux_can_change_id_without_rtos_restart(self):
        first = self.read_uuid()
        self.cpu.mem_write(UUID_CACHE, bytes(16))
        self.assertNotEqual(first, self.read_uuid())
        self.assertEqual(self.samples, 2)

    def test_uuid_is_per_read_even_in_one_kernel(self):
        self.assertNotEqual(self.read_uuid(UUID), self.read_uuid(UUID))
        self.assertEqual(self.samples, 2)
        self.assertEqual(self.cpu.mem_read(UUID_CACHE, 16), bytes(16))

    def record(self, value):
        version = bytes(self.cpu.mem_read(0xA0560830, 32)).split(b"\0", 1)[0]
        self.assertTrue(0 < len(version) < 32)
        buf = bytearray(2048)
        buf[:len(version)] = version
        struct.pack_into("<IB", buf, 0x20, value, 3)
        return bytes(buf)

    def test_reason_does_not_distinguish_different_values(self):
        for value in (1, 2):
            self.boot_info = self.record(value)
            self.assertEqual(self.call(BOOT_REASON), 3)
            self.assertEqual(self.logs[-1], 0xA0560A10)

    def test_last_power_off_rtc_is_not_a_generation_counter(self):
        self.boot_info = self.record(100)
        self.assertEqual(self.call(SET_LAST_POWER_OFF_RTC, 100), 0)
        self.assertEqual(self.logs[-1], 0xA05AD108)
        self.assertEqual(self.write_requests, [])
        self.assertEqual(self.call(SET_LAST_POWER_OFF_RTC, 99), 0)
        self.assertEqual(self.logs[-1], 0xA05AD0D4)
        self.assertEqual(self.write_requests, [self.record(99)])


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test-boot-evidence.py base-parts [-v]")
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
