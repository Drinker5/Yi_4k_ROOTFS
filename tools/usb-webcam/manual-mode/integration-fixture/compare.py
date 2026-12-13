import importlib, sys, unittest
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R4
h = importlib.import_module("test-usb-handoff")
class Routes(h.PreferenceBench):
    mode = 0
    def setUp(self):
        self.visits = []
        self.bound = False
        self.sector = bytearray(self.rtos[h.DEFAULTS-h.RTOS:h.DEFAULTS-h.RTOS+512])
        self.assertEqual(self.sector[h.SERIAL], 0)
        self.sector[0x77] = self.mode  # two initial sector fixtures, not a runtime hook
        self.sector = bytes(self.sector)
        self.boot()
    def hook(self, cpu, pc, size, data):
        if pc in (0xA019F9A4, 0xA01A02D4, 0xA01A0380, 0xA0192474,
                  0xA0192540, 0xA0192550, 0xA0192554, 0xA01925E0, 0xA0192690,
                  0xA022F07C, 0xA022F4B4, 0xA0233608, 0xA04B35B0,
                  0xA04B4D68, 0xA04B6050):
            param = cpu.reg_read(UC_ARM_REG_R0)
            if pc == 0xA04B35B0:
                param = cpu.mem_read(param,1)[0]
            elif pc == 0xA0192554:
                param = cpu.reg_read(UC_ARM_REG_R4)
            self.visits.append((hex(pc),hex(param)))
        if self.bound and pc in (0xA04B4D68,0xA04B6050):
            cpu.emu_stop()
            return
        super().hook(cpu,pc,size,data)
    def run_to(self,start,stop):
        if not self.bound:
            return super().run_to(start,stop)
        self.cpu.emu_start(start,stop,count=20000)
        pc = self.cpu.reg_read(UC_ARM_REG_PC)
        self.assertIn(pc,(0xA04B4D68,0xA04B6050))
        return self.cpu.reg_read(UC_ARM_REG_R0)
    def trial(self,mode):
        self.mode = mode
        self.setUp()
        self.assertEqual(self.cpu.mem_read(h.PREF+0x77,1),bytes([mode]))
        self.assertEqual(self.read(h.USB_FLAGS)&4,0)
        self.assertEqual(self.poll_vbus(False),100)
        self.assertEqual(self.messages,[])
        before = list(self.visits)
        self.assertEqual(self.poll_vbus(True),100)
        self.assertEqual(self.messages,[(h.CONNECT,0,0)])
        self.bound = True
        self.dispatch(self.messages.pop(0))
        print("MODE",mode,"pre-attach",before,"attach",self.visits[len(before):],
              "backend stop",hex(self.cpu.reg_read(UC_ARM_REG_PC)),
              "io",self.io)
        self.assertEqual(self.cpu.reg_read(UC_ARM_REG_PC),
                         0xA04B4D68 if mode == 0 else 0xA04B6050)
    def test_compare(self):
        for mode in (0,3):
            self.trial(mode)
if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0],"-v","Routes.test_compare"])
