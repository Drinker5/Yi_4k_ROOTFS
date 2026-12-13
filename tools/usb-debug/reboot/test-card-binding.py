"""Stock five-volume registration and C/D writes, with modeled device boundary."""
from importlib import import_module
import sys
import unittest

wb = import_module("test-card-writeback")
usb = wb.usb
sync = wb.sync
SLOTS, LIST = 0xA14C1F68, 0xA14C2028
SD_WRITE_C, SD_WRITE_D = 0xA048D7D4, 0xA048D900
C_TABLE = 0xA0A95CA0
REGISTRY = 0xA14C21D8


class Binding(wb.WritebackBench):
    def setUp(self):
        super().setUp()
        self.driver_result = 0
        self.driver_calls = []
        self.callback_handles = []
        self.callback_results = []
        self.opens = []
        self.stubs.update({SD_WRITE_C: 0, SD_WRITE_D: 0})
        # Include the two preceding registrations. Stop at the consumer of
        # the terminated list: no mount, media discovery or device access.
        self.cpu.reg_write(usb.UC_ARM_REG_SP, usb.STACK)
        self.cpu.reg_write(usb.UC_ARM_REG_LR, usb.RETURN)
        self.cpu.emu_start(0xA032DFE0, 0xA0339D4C, count=3000000)
        self.assertEqual(self.cpu.reg_read(usb.UC_ARM_REG_PC), 0xA0339D4C)
        self.assertEqual(self.cpu.reg_read(usb.UC_ARM_REG_R0), LIST)
        slots = [self.read(LIST + 4 * i) for i in range(5)]
        self.assertEqual(slots, [SLOTS + 12 * i for i in range(5)])
        self.assertEqual(self.read(LIST + 20), 0)
        self.assertEqual(bytes(self.read(slot + 8) & 255 for slot in slots), b"abcdi")
        self.assertEqual(self.read(C_TABLE + 0x18), 0xA0330148)
        self.assertEqual(self.read(C_TABLE + 0x48 + 0x18), 0xA033017C)
        self.assertEqual(self.read(REGISTRY + 2 * 88 + 0x10C), C_TABLE)
        self.assertEqual(self.read(REGISTRY + 3 * 88 + 0x10C), C_TABLE + 0x48)
        self.handles = [self.read(slot) for slot in slots[2:4]]
        self.devices = [self.read(C_TABLE + 0x28), self.read(C_TABLE + 0x70)]
        self.assertEqual(self.opens, [(0x10300 + i, 0) for i in range(5)])
        self.assertEqual(self.handles, [0x10402, 0x10403])
        self.assertEqual(self.devices, [0x10302, 0x10303])
        self.assertEqual(self.handles,
                         [self.read(C_TABLE + 0x2C), self.read(C_TABLE + 0x74)])
        for handle, device in zip(self.handles, self.devices):
            part = REGISTRY + 64 * (handle & 0xFF)
            self.assertEqual(self.read(part + 0x68C), device)
            self.word(part + 0x6A0, 1000)  # modeled partition capacity

    def hook(self, cpu, pc, size, data):
        r = cpu.reg_read
        if pc == 0xA03390C8:
            self.opens.append((r(usb.UC_ARM_REG_R0), r(usb.UC_ARM_REG_R1)))
        elif pc in (0xA0330148, 0xA033017C):
            self.callback_handles.append((pc, r(usb.UC_ARM_REG_R0)))
        elif pc in (SD_WRITE_C, SD_WRITE_D):
            self.driver_calls.append((pc, r(usb.UC_ARM_REG_R0),
                                      r(usb.UC_ARM_REG_R1), r(usb.UC_ARM_REG_R2)))
            self.stubs[pc] = self.driver_result
        elif pc == 0xA03384F8:
            ptr = self.read(r(usb.UC_ARM_REG_SP))
            self.callback_results.append((r(usb.UC_ARM_REG_R0), self.read(ptr)))
        super().hook(cpu, pc, size, data)

    def check_path(self, index, error):
        self.driver_result = int(error)
        self.word(wb.VOLUME + 0x7634, self.handles[index])
        self.assertEqual(self.call(sync.SYNC, ord("CD"[index]), 0),
                         0xFFFFFFF4 if error else 0)
        self.assertEqual(self.driver_calls,
                         [((SD_WRITE_C, SD_WRITE_D)[index], wb.DATA, 7, 1)])
        self.assertEqual(self.callback_handles,
                         [((0xA0330148, 0xA033017C)[index], self.devices[index])])
        self.assertEqual(self.callback_results, [(0xFFFFFFFF, 0) if error else (0, 1)])
        self.assertEqual(self.read(wb.ENTRY) & 4, 4 if error else 0)

    def test_c_success(self):
        self.check_path(0, False)

    def test_c_error(self):
        self.check_path(0, True)

    def test_d_success(self):
        self.check_path(1, False)

    def test_d_error(self):
        self.check_path(1, True)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test-card-binding.py base-parts [-v]")
    unittest.main(argv=[sys.argv[0], *sys.argv[2:]])
